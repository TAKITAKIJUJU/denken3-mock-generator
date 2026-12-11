from hashlib import sha256
import json

import pytest

from denken3.catalog.backup import _key
from denken3.catalog.checkpoint import CheckpointError
from denken3.knowledge.store import KnowledgeStore
from denken3.private_checkpoint import PrivateR2, pack, verify_archive


def test_private_workspace_pack_and_checked_readback(tmp_path):
    candidate = tmp_path / "candidate"
    (candidate / "staged").mkdir(parents=True)
    inputs = [{"item": "example"}]
    workspace = {"summary": {"revision": 4, "seed": 31}, "inputs": inputs}
    (candidate / "review-workspace.json").write_text(json.dumps(workspace))
    (candidate / "blind.html").write_bytes(b"<p>Synthetic fixture</p>")
    (candidate / "staged/example.json").write_bytes(b"{}")
    audit = tmp_path / "audit"
    audit.mkdir()
    for name in ("r4-audit-original.json", "r4-audit-cli.json", "r4-receipt.json"):
        (audit / name).write_bytes(b"[]")
    digest = lambda path: sha256(path.read_bytes()).hexdigest()
    (audit / "r4-freeze.json").write_text(json.dumps({
        "revision": 4, "seed": 31, "inputs": inputs,
        "workspace_sha256": digest(candidate / "review-workspace.json"),
        "html_sha256": digest(candidate / "blind.html"),
        "original_sha256": digest(audit / "r4-audit-original.json"),
        "cli_sha256": digest(audit / "r4-audit-cli.json"),
    }))
    registry = tmp_path / "registry.sqlite3"
    KnowledgeStore(registry)
    requirements = tmp_path / "requirements.lock"
    requirements.write_text("synthetic lock")
    archive = tmp_path / "pack.tar.gz"

    def build():
        return pack(candidate, registry, audit, archive, commit="a" * 40,
                    requirements=requirements, subject="theory")

    result = build()
    assert result["archive_sha256"] == digest(archive)
    isolated = tmp_path / "isolated"
    isolated.mkdir()
    assert verify_archive(archive, isolated)["files_verified"] == 8
    with pytest.raises(CheckpointError, match="already exists"):
        build()
    assert digest(archive) == result["archive_sha256"]
    (candidate / "staged/foreign.json").symlink_to(requirements)
    with pytest.raises(CheckpointError, match="invalid private workspace input"):
        build()


def test_private_keys_cannot_overlap_initial_catalog():
    checkpoint = "three-subjects-complete-2026-12-10"
    assert PrivateR2.object_key(checkpoint).startswith("private-workspaces/checkpoints/v1/")
    assert PrivateR2.object_key(checkpoint) != _key(checkpoint)
    with pytest.raises(ValueError, match="invalid checkpoint ID"):
        PrivateR2.object_key("../catalog")
