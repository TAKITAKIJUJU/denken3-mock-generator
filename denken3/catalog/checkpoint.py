"""Validate and extract private source catalog checkpoints without changing the catalog."""

from collections import Counter
from contextlib import closing
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import shutil
import sqlite3
import tarfile

SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_ARCHIVE = 256 * 1024**2
MAX_TAR = 1024**3
MAX_MEMBER = 256 * 1024**2
MAX_MEMBERS = 4096
CHUNK = 1024**2
COUNTS = ("documents", "pages_reported", "items", "targets", "choices", "occurrences")
INITIAL_COUNTS = {
    "theory": (9, 1014, 476, 569, 2845, 562),
    "power": (9, 900, 453, 521, 2605, 529),
    "law": (4, 546, 253, 323, 1615, 300),
}


class CheckpointError(ValueError):
    """A fixed, log-safe checkpoint diagnostic."""


def sha256_file(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


class _BoundedTarInfo(tarfile.TarInfo):
    @classmethod
    def frombuf(cls, buf, encoding, errors):
        try:
            member = super().frombuf(buf, encoding, errors)
        except (tarfile.InvalidHeaderError, tarfile.TruncatedHeaderError, tarfile.EmptyHeaderError):
            raise CheckpointError("malformed or incomplete tar header") from None
        if member.type == tarfile.GNUTYPE_SPARSE:
            raise CheckpointError("sparse files are not allowed")
        limit = MAX_MEMBER if member.isreg() else CHUNK
        if not 0 <= member.size <= limit:
            raise CheckpointError("tar member exceeds size limit")
        return member

    def _reject_pax_sparse(self, *args):
        raise CheckpointError("sparse files are not allowed")

    # Reject GNU PAX sparse maps before tarfile reads the map from the stream.
    _proc_gnusparse_00 = _proc_gnusparse_01 = _proc_gnusparse_10 = _reject_pax_sparse


class _BoundedTarStream:
    def __init__(self, stream):
        self.stream = stream
        self.remaining = MAX_TAR

    def read(self, size):
        data = self.stream.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise CheckpointError("expanded tar exceeds size limit")
        return data


def extract_archive(archive, root):
    """Write only new regular files or directories into an empty private staging root."""
    if archive.stat().st_size > MAX_ARCHIVE:
        raise CheckpointError("compressed archive exceeds size limit")
    if any(root.iterdir()):
        raise CheckpointError("archive staging directory must be empty")
    seen = set()
    with gzip.open(archive, "rb") as compressed:
        stream = _BoundedTarStream(compressed)
        with tarfile.open(fileobj=stream, mode="r|", tarinfo=_BoundedTarInfo, errorlevel=2) as tar:
            for index, member in enumerate(tar, 1):
                if index > MAX_MEMBERS:
                    raise CheckpointError("too many archive members")
                parts = member.name.split("/")
                if (any(not part or part.startswith(".") or ":" in part for part in parts)
                        or "\\" in member.name
                        or any(not char.isprintable() for char in member.name)):
                    raise CheckpointError("unsafe archive path")
                path = root.joinpath(*parts)
                if path in seen:
                    raise CheckpointError("duplicate archive member")
                seen.add(path)
                if member.isdir() and member.size == 0:
                    path.mkdir(mode=0o700, parents=True, exist_ok=True)
                elif member.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and not member.issparse():
                    if not 0 <= member.size <= MAX_MEMBER:
                        raise CheckpointError("tar member exceeds size limit")
                    if path.name.endswith((".sqlite3-journal", ".sqlite3-wal", ".sqlite3-shm")):
                        raise CheckpointError("SQLite sidecars are not allowed")
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with tar.extractfile(member) as source, path.open("xb") as target:
                        shutil.copyfileobj(source, target, length=CHUNK)
                else:
                    raise CheckpointError("unsupported archive member type")
            # tarfile consumes the first zero block. Check the second block and
            # any padding through its buffer, then finish gzip checksum validation.
            if tar.fileobj.read(tarfile.BLOCKSIZE) != bytes(tarfile.BLOCKSIZE):
                raise CheckpointError("missing tar end marker")
            while padding := tar.fileobj.read(CHUNK):
                if padding.strip(b"\0"):
                    raise CheckpointError("unexpected data after tar end marker")


def _decode_json(raw):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise CheckpointError("duplicate JSON field")
            result[key] = value
        return result

    return json.loads(raw, object_pairs_hook=unique_object)


def _database(root):
    databases = list(root.glob("*.sqlite3"))
    if len(databases) != 1 or not databases[0].is_file():
        raise CheckpointError("checkpoint must contain one top-level SQLite catalog")
    return databases[0]


def _catalog_state(database):
    uri = database.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise CheckpointError("SQLite integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise CheckpointError("SQLite foreign key check failed")
        if db.execute("PRAGMA user_version").fetchone() != (1,):
            raise CheckpointError("unsupported SQLite catalog version")

        by_subject = {}
        documents = {}
        for ident, subject, topic, filename, pages, revision, fingerprint in db.execute("""
            SELECT id, subject, topic, filename, json_extract(source, '$.reported_pages'),
                   latest_version, latest_input FROM documents
        """):
            if (not SHA256.fullmatch(ident) or subject not in INITIAL_COUNTS
                    or type(pages) is not int or pages < 1):
                raise CheckpointError("invalid document identity, subject or page count")
            if db.execute("""
                SELECT input_sha256 FROM imports WHERE document=? AND revision=?
            """, (ident, revision)).fetchone() != (fingerprint,):
                raise CheckpointError("SQLite document revision does not match its import")
            documents[ident] = (subject, topic, filename, pages, revision, fingerprint)
            totals = by_subject.setdefault(subject, Counter())
            totals.update(documents=1, pages_reported=pages)
            totals["items"] += db.execute(
                "SELECT count(*) FROM current_items WHERE document=?", (ident,)
            ).fetchone()[0]
            for table in ("targets", "choices", "occurrences"):
                totals[table] += db.execute(f"""
                    SELECT count(*) FROM {table} t JOIN current_items c
                    ON c.id=t.item AND c.revision=t.revision WHERE c.document=?
                """, (ident,)).fetchone()[0]
    return documents, {subject: dict(counts) for subject, counts in by_subject.items()}


def _snapshot_state(root, database):
    documents, by_subject = _catalog_state(database)
    normalized = root / "normalized"
    expected = {normalized / f"{ident}.json" for ident in documents}
    if not normalized.is_dir() or set(normalized.iterdir()) != expected:
        raise CheckpointError("normalized file set does not match SQLite documents")
    entries = []
    for ident, (subject, topic, filename, pages, revision, fingerprint) in sorted(documents.items()):
        path = normalized / f"{ident}.json"
        raw = path.read_bytes()
        doc = _decode_json(raw)
        if (doc.get("subject"), doc.get("topic"), doc["source"].get("filename"),
                doc["source"].get("reported_pages")) != (subject, topic, filename, pages):
            raise CheckpointError("normalized document identity does not match SQLite")
        entries.append(dict(document=ident, topic=topic, document_revision=revision,
                            catalog_input_fingerprint=fingerprint, normalized_sha256=sha256(raw).hexdigest()))
    return entries, by_subject


def _require_subjects(by_subject, initial):
    if set(by_subject) != set(INITIAL_COUNTS):
        observed = ", ".join(f"{subject} {counts['documents']}" for subject, counts in sorted(by_subject.items()))
        raise CheckpointError(f"required subjects are theory, power and law; observed: {observed or 'none'}")
    if initial and any(tuple(by_subject[subject][key] for key in COUNTS) != expected
                       for subject, expected in INITIAL_COUNTS.items()):
        raise CheckpointError("counts differ from the initial 22-document checkpoint")


def verify_tree(root, *, initial=False):
    """Check the supplied manifest, all document hashes and the read-only SQLite snapshot."""
    database = _database(root)
    manifests = [root / name for name in ("checkpoint.json", "complete-checkpoint.json")
                 if (root / name).is_file()]
    if len(manifests) != 1:
        raise CheckpointError("archive must contain one checkpoint manifest")
    checkpoint = _decode_json(manifests[0].read_bytes())
    if checkpoint.get("sqlite_sha256") != sha256_file(database):
        raise CheckpointError("SQLite SHA-256 differs from the checkpoint manifest")
    actual, by_subject = _snapshot_state(root, database)
    declared = {}
    for entry in checkpoint["documents"]:
        ident = entry["document"]
        if ident in declared:
            raise CheckpointError("duplicate document in checkpoint manifest")
        declared[ident] = entry
    if set(declared) != {entry["document"] for entry in actual}:
        raise CheckpointError("manifest document set does not match SQLite")
    for expected in actual:
        entry = declared[expected["document"]]
        if entry.get("normalized_sha256") != expected["normalized_sha256"]:
            raise CheckpointError("normalized document SHA-256 differs from the checkpoint manifest")
        if any(key in entry and entry[key] != expected[key]
               for key in ("topic", "document_revision", "catalog_input_fingerprint")):
            raise CheckpointError("checkpoint document metadata does not match SQLite")
    _require_subjects(by_subject, initial)
    return {
        "database": database.name,
        "sqlite_sha256": checkpoint["sqlite_sha256"],
        "normalized_hashes_verified": len(actual),
        "counts": {key: sum(counts[key] for counts in by_subject.values()) for key in COUNTS},
        "by_subject": by_subject,
    }


def build_manifest(root):
    """Generate the checkpoint manifest from a quiescent, curated private export."""
    database = _database(root)
    if any(database.with_name(database.name + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise CheckpointError("close all SQLite writers and finish journaling before making a checkpoint")
    docs, by_subject = _snapshot_state(root, database)
    _require_subjects(by_subject, False)
    return {"sqlite_sha256": sha256_file(database), "documents": docs}
