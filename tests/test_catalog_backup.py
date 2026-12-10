from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import sqlite3
import tarfile
from unittest.mock import Mock

import pytest

from denken3.catalog import backup
from denken3.catalog.adapt import load_document
from denken3.catalog.checkpoint import CheckpointError, build_manifest, extract_archive, sha256_file
from denken3.catalog.store import Catalog
from test_law_catalog import law_extraction
from test_power_catalog import extraction as power_extraction
from test_source_catalog import legacy


def pack(root, archive):
    with tarfile.open(archive, "w:gz") as tar:
        for path in sorted(root.iterdir()):
            tar.add(path, arcname=path.name)
    return archive


def write_manifest(root):
    (root / "checkpoint.json").write_text(json.dumps(build_manifest(root)), encoding="utf-8")


@pytest.fixture
def catalog_tree(tmp_path):
    root = tmp_path / "catalog"
    root.mkdir()
    (root / "normalized").mkdir()
    catalog = Catalog(root / "theory.sqlite3")
    for source in (legacy(), power_extraction(), law_extraction()):
        record = catalog.import_bytes(json.dumps(source).encode())
        normalized = load_document(source).model_dump(mode="json")
        (root / "normalized" / (record["document"] + ".json")).write_text(
            json.dumps(normalized, ensure_ascii=False), encoding="utf-8",
        )
    (root / "synthetic-audit.log").write_bytes(b"synthetic editorial test\n")
    write_manifest(root)
    return root


def hashes(root):
    return {p.relative_to(root): sha256_file(p) for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def r2():
    exceptions = pytest.importorskip("botocore.exceptions")
    instance = backup.R2.__new__(backup.R2)
    instance.client = Mock()
    uploaded = {}

    def put_object(**kwargs):
        assert kwargs["Bucket"] == backup.BUCKET
        assert kwargs["IfNoneMatch"] == "*"
        key = kwargs["Key"]
        if key in uploaded:
            raise exceptions.ClientError({"ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject")
        uploaded[key] = (kwargs["Body"].read(), kwargs["Metadata"])

    def get_object(**kwargs):
        assert kwargs["Bucket"] == backup.BUCKET
        content, metadata = uploaded[kwargs["Key"]]
        return {"ContentLength": len(content), "Body": io.BytesIO(content), "Metadata": metadata}

    instance.client.put_object.side_effect = put_object
    instance.client.get_object.side_effect = get_object
    return instance, uploaded


def test_round_trip_and_no_overwrite(catalog_tree, tmp_path, r2):
    store, _ = r2
    archive = pack(catalog_tree, tmp_path / "complete.tar.gz")
    saved = backup.save_checkpoint(store, "xyz", archive)
    assert saved["status"] == "saved"
    assert saved["counts"] == dict(documents=3, pages_reported=15, items=3,
                                   targets=3, choices=15, occurrences=4)
    assert saved["normalized_hashes_verified"] == 3
    assert backup.save_checkpoint(store, "xyz", archive)["status"] == "already_saved"
    destination = tmp_path / "restored"
    restored = backup.restore_checkpoint(store, "xyz", destination, expected_sha256=saved["archive_sha256"])
    assert restored["archive_sha256"] == sha256_file(archive)
    assert hashes(destination) == hashes(catalog_tree)

    with pytest.raises(backup.BackupError, match="destination already exists"):
        backup.restore_checkpoint(store, "xyz", destination)


def test_different_archive_cannot_reuse_checkpoint(catalog_tree, tmp_path, r2):
    store, uploaded = r2
    archive = pack(catalog_tree, tmp_path / "first.tar.gz")
    backup.save_checkpoint(store, "xyz", archive)
    (catalog_tree / "new-audit.log").write_bytes(b"second run")
    alternate = pack(catalog_tree, tmp_path / "second.tar.gz")

    with pytest.raises(backup.BackupError, match="already exists"):
        backup.save_checkpoint(store, "xyz", alternate)
    assert uploaded[backup._key("xyz")][0] == archive.read_bytes()
    store.client.delete_object.assert_not_called()


@pytest.mark.parametrize("corrupt", ["archive", "normalized", "sqlite", "foreign_key", "initial"])
def test_verify_precedes_upload(catalog_tree, tmp_path, corrupt):
    destination = tmp_path / "complete.tar.gz"
    store = Mock()
    error = {
        "archive": OSError,
        "normalized": CheckpointError,
        "sqlite": CheckpointError,
        "foreign_key": CheckpointError,
        "initial": CheckpointError,
    }[corrupt]
    if corrupt == "normalized":
        document = next((catalog_tree / "normalized").iterdir())
        document.write_bytes(document.read_bytes() + b" ")
    if corrupt == "sqlite":
        (catalog_tree / "theory.sqlite3").write_bytes(b"not SQLite")
    if corrupt == "foreign_key":
        path = catalog_tree / "theory.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("INSERT INTO occurrences VALUES('orphan',1,1,'x',NULL,'x',NULL,'{}')")
        manifest = catalog_tree / "checkpoint.json"
        data = json.loads(manifest.read_bytes())
        data["sqlite_sha256"] = sha256_file(path)
        manifest.write_text(json.dumps(data), encoding="utf-8")
    pack(catalog_tree, destination)
    if corrupt == "archive":
        destination.write_bytes(b"bad archive")
    with pytest.raises(error):
        backup.save_checkpoint(store, "xyz", destination, initial=(corrupt == "initial"))
    store.save.assert_not_called()


@pytest.mark.parametrize("name, kind", [
    ("../escape", tarfile.REGTYPE),
    ("/abs", tarfile.REGTYPE),
    ("bad/../../escape", tarfile.REGTYPE),
    ("bad\\escape", tarfile.REGTYPE),
    (".git/hooks/pre-commit", tarfile.REGTYPE),
    ("sqlite.sqlite3-wal", tarfile.REGTYPE),
    ("symbolic", tarfile.SYMTYPE),
    ("hard", tarfile.LNKTYPE),
    ("fifo", tarfile.FIFOTYPE),
    ("sparse", tarfile.GNUTYPE_SPARSE),
])
def test_rejects_unsafe_tar_entries(tmp_path, name, kind):
    archive = tmp_path / "input.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.type = kind
        info.linkname = "../target"
        tar.addfile(info)
    stage = tmp_path / "stage"
    stage.mkdir()
    with pytest.raises(CheckpointError):
        extract_archive(archive, stage)
    assert not list(stage.iterdir())


def test_rejects_non_padding_after_tar(tmp_path):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        tar.addfile(tarfile.TarInfo("allowed"))
    archive = tmp_path / "input.tar.gz"
    archive.write_bytes(gzip.compress(stream.getvalue() + b"unexpected"))
    stage = tmp_path / "stage"
    stage.mkdir()
    with pytest.raises(CheckpointError, match="after tar end marker"):
        extract_archive(archive, stage)


def test_rejects_duplicate_archive_entries(tmp_path):
    archive = tmp_path / "input.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for body in (b"original", b"overwrite"):
            item = tarfile.TarInfo("entry")
            item.size = len(body)
            tar.addfile(item, io.BytesIO(body))
    stage = tmp_path / "stage"
    stage.mkdir()
    with pytest.raises(CheckpointError, match="duplicate"):
        extract_archive(archive, stage)
    assert (stage / "entry").read_bytes() == b"original"


def test_corrupt_download_is_not_published(catalog_tree, tmp_path, r2):
    store, uploaded = r2
    archive = pack(catalog_tree, tmp_path / "complete.tar.gz")
    backup.save_checkpoint(store, "xyz", archive)
    key = backup._key("xyz")
    initial, metadata = uploaded[key]
    uploaded[key] = (initial[:-1] + bytes([initial[-1] ^ 1]), metadata)
    target = tmp_path / "restored"
    with pytest.raises(CheckpointError, match="SHA-256"):
        backup.restore_checkpoint(store, "xyz", target)
    assert not target.exists()
    assert not list(tmp_path.glob(".denken3-restore-*"))


def test_stream_failure_restarts_download(tmp_path, r2, monkeypatch):
    store, _ = r2
    errors = pytest.importorskip("botocore.exceptions")
    broken = Mock()
    broken.read.side_effect = errors.ReadTimeoutError(endpoint_url="https://redacted.invalid")
    good = b"checkpoint"
    response = {"ContentLength": len(good), "Metadata": {"sha256": hashlib.sha256(good).hexdigest()}}
    store.client.get_object.side_effect = [
        {**response, "Body": broken},
        {**response, "Body": io.BytesIO(good)},
    ]
    monkeypatch.setattr(backup.time, "sleep", lambda _: None)

    path = tmp_path / "download"
    assert store.download("xyz", path) == response["Metadata"]["sha256"]
    assert path.read_bytes() == good
    broken.close.assert_called_once()


def test_history_uses_the_checkpoint_prefix_and_all_pages(r2):
    store, _ = r2
    date = datetime(2026, 12, 10, tzinfo=timezone.utc)
    paginator = store.client.get_paginator.return_value
    paginator.paginate.return_value = [
        {"Contents": [{"Key": "setup/connectivity-test.txt", "Size": 1, "LastModified": date}]},
        {"Contents": [{"Key": backup._key("first"), "Size": 42, "LastModified": date}]},
    ]
    assert store.history() == [{"checkpoint": "first", "archive_bytes": 42, "saved_at": date.isoformat()}]
    paginator.paginate.assert_called_once_with(Bucket=backup.BUCKET, Prefix=backup.PREFIX)


def test_configuration_rejects_other_bucket_or_endpoint_without_logging_secrets(monkeypatch, capsys):
    for name in backup.ENV_VARS:
        monkeypatch.setenv(name, "sentinel-value")
    with pytest.raises(SystemExit):
        backup.main(["history"])
    assert "R2_BUCKET" in capsys.readouterr().err
    monkeypatch.setenv("R2_BUCKET", backup.BUCKET)
    monkeypatch.setenv("R2_ENDPOINT_URL", "https://sentinel-value@elsewhere.invalid/")
    with pytest.raises(SystemExit):
        backup.main(["history"])
    captured = capsys.readouterr()
    assert "R2_ENDPOINT_URL" in captured.err
    assert "sentinel-value" not in captured.err + captured.out
