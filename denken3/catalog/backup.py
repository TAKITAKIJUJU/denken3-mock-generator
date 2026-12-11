"""Verify, save and restore immutable private catalog checkpoints in Cloudflare R2."""

import argparse
from contextlib import closing
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import tarfile
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit
import zlib

from .checkpoint import (
    CHUNK, MAX_ARCHIVE, SHA256, CheckpointError, build_manifest, extract_archive, verify_tree,
)

BUCKET = "denken3-private"
PREFIX = "catalog/checkpoints/v1/"
SUFFIX = ".tar.gz"
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,79}")
ENDPOINT = re.compile(r"[a-z0-9-]+(?:\.(?:eu|fedramp))?\.r2\.cloudflarestorage\.com")
ENV_VARS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "R2_ENDPOINT_URL", "R2_BUCKET")


class BackupError(ValueError):
    """A fixed, log-safe backup diagnostic."""


def _key(checkpoint):
    if not ID.fullmatch(checkpoint):
        raise BackupError("invalid checkpoint ID")
    return PREFIX + checkpoint + SUFFIX


def _copy(source, target):
    digest = hashlib.sha256()
    size = 0
    while chunk := source.read(CHUNK):
        size += len(chunk)
        if size > MAX_ARCHIVE:
            raise CheckpointError("compressed archive exceeds size limit")
        digest.update(chunk)
        target.write(chunk)
    return digest.hexdigest(), size


def _http_status(exc):
    return exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")


class R2:
    object_key = staticmethod(_key)

    def __init__(self):
        missing = [name for name in ENV_VARS if not os.environ.get(name)]
        if missing:
            raise BackupError("missing environment variables: " + ", ".join(missing))
        if os.environ["R2_BUCKET"] != BUCKET:
            raise BackupError("R2_BUCKET must identify the designated private catalog bucket")
        endpoint = os.environ["R2_ENDPOINT_URL"]
        try:
            parsed = urlsplit(endpoint)
            if (parsed.scheme != "https" or not ENDPOINT.fullmatch(parsed.hostname or "")
                    or parsed.port not in (None, 443) or parsed.username is not None
                    or parsed.password is not None
                    or parsed.path not in ("", "/") or parsed.query or parsed.fragment
                    or any(char.isspace() for char in endpoint)):
                raise ValueError
        except ValueError:
            raise BackupError("R2_ENDPOINT_URL must be an HTTPS Cloudflare S3 endpoint") from None

        try:
            import boto3
            from botocore.config import Config
        except ImportError:
            raise BackupError("install the pinned R2 dependencies from requirements-r2.lock") from None

        self.client = boto3.client(
            "s3", endpoint_url=endpoint, region_name="auto",
            aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path", "payload_signing_enabled": True},
                connect_timeout=8, read_timeout=30, retries={"mode": "standard", "total_max_attempts": 4},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def save(self, checkpoint, archive, digest, size):
        from botocore.exceptions import ClientError

        key = self.object_key(checkpoint)
        try:
            with archive.open("rb") as source:
                self.client.put_object(
                    Bucket=BUCKET, Key=key, Body=source, ContentLength=size,
                    ContentType="application/gzip", IfNoneMatch="*",
                    Metadata={"sha256": digest},
                )
        except ClientError as exc:
            if _http_status(exc) not in (409, 412):
                raise
            # An earlier attempt might have committed after its connection failed.
            with TemporaryDirectory(prefix="denken3-compare-") as directory:
                try:
                    self.download(checkpoint, Path(directory) / "archive", expected_sha256=digest)
                except CheckpointError:
                    raise BackupError("checkpoint ID already exists with different or unverifiable bytes") from None
            return "already_saved"
        return "saved"

    def download(self, checkpoint, archive, *, expected_sha256=None):
        from botocore.exceptions import IncompleteReadError, ReadTimeoutError, ResponseStreamingError

        key = self.object_key(checkpoint)
        for attempt in range(3):
            response = self.client.get_object(Bucket=BUCKET, Key=key)
            with closing(response["Body"]) as source:
                digest = response.get("Metadata", {}).get("sha256", "")
                size = response["ContentLength"]
                if not SHA256.fullmatch(digest) or not 0 < size <= MAX_ARCHIVE:
                    raise CheckpointError("missing or invalid R2 archive integrity metadata")
                if expected_sha256 is not None and expected_sha256 != digest:
                    raise CheckpointError("R2 archive SHA-256 differs from the expected value")
                try:
                    with archive.open("wb") as target:
                        observed, received = _copy(source, target)
                except (IncompleteReadError, ReadTimeoutError, ResponseStreamingError):
                    if attempt == 2:
                        raise
                else:
                    if observed != digest or received != size:
                        raise CheckpointError("downloaded archive SHA-256 or length mismatch")
                    return digest
            time.sleep(2**attempt)

    def history(self):
        result = []
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PREFIX):
            for item in page.get("Contents", []):
                key = item["Key"]
                checkpoint = key.removeprefix(PREFIX).removesuffix(SUFFIX)
                if ID.fullmatch(checkpoint) and key == _key(checkpoint):
                    result.append({
                        "checkpoint": checkpoint,
                        "saved_at": item["LastModified"].isoformat(),
                        "archive_bytes": item["Size"],
                    })
        return sorted(result, key=lambda item: (item["saved_at"], item["checkpoint"]), reverse=True)


def validate_archive(archive, stage, *, initial=False):
    extract_archive(archive, stage)
    return verify_tree(stage, initial=initial)


def save_checkpoint(r2, checkpoint, archive, *, initial=False):
    _key(checkpoint)
    return save_archive(r2, checkpoint, archive,
                        lambda snapshot, stage: validate_archive(snapshot, stage, initial=initial))


def save_archive(r2, checkpoint, archive, validate):
    with TemporaryDirectory(prefix="denken3-backup-") as directory:
        stage = Path(directory)
        snapshot = stage / "archive"
        with archive.open("rb") as source, snapshot.open("xb") as target:
            digest, size = _copy(source, target)
        extracted = stage / "extracted"
        extracted.mkdir()
        verified = validate(snapshot, extracted)
        state = r2.save(checkpoint, snapshot, digest, size)
    return {"checkpoint": checkpoint, "status": state, "archive_sha256": digest, **verified}


def restore_checkpoint(r2, checkpoint, destination, *, expected_sha256=None, initial=False):
    _key(checkpoint)
    return restore_archive(r2, checkpoint, destination, expected_sha256=expected_sha256,
                           validate=lambda archive, stage: validate_archive(archive, stage, initial=initial))


def restore_archive(r2, checkpoint, destination, *, expected_sha256, validate):
    if os.path.lexists(destination):
        raise BackupError("restore destination already exists")
    with TemporaryDirectory(prefix=".denken3-restore-", dir=destination.parent) as directory:
        stage = Path(directory)
        archive = stage / "archive"
        digest = r2.download(checkpoint, archive, expected_sha256=expected_sha256)
        extracted = stage / "extracted"
        extracted.mkdir(mode=0o700)
        verified = validate(archive, extracted)
        # Reserve the destination atomically. Replacing this empty directory publishes
        # the verified tree at once while preserving any directory created concurrently.
        try:
            destination.mkdir(mode=0o700)
        except FileExistsError:
            raise BackupError("restore destination already exists") from None
        try:
            extracted.replace(destination)
        except OSError:
            destination.rmdir()
            raise
    return {"checkpoint": checkpoint, "archive_sha256": digest, **verified}


def _diagnostic(exc):
    if isinstance(exc, (BackupError, CheckpointError)):
        return str(exc)
    if isinstance(exc, sqlite3.Error):
        return "SQLite file or schema could not be verified"
    if isinstance(exc, (tarfile.TarError, EOFError, zlib.error)):
        return "invalid or truncated gzip tar archive"
    if isinstance(exc, (ValueError, TypeError, KeyError, AttributeError, RecursionError)):
        return "invalid archive or checkpoint metadata"
    if isinstance(exc, OSError):
        return "local file access or archive format error"

    try:
        from botocore.exceptions import (
            BotoCoreError, ClientError, ConnectTimeoutError, EndpointConnectionError,
            ProxyConnectionError, SSLError,
        )
    except ImportError:
        return "unexpected local checkpoint error"

    if isinstance(exc, ClientError):
        status = _http_status(exc)
        code = exc.response.get("Error", {}).get("Code")
        auth = {
            "AccessDenied", "AuthorizationHeaderMalformed", "ExpiredToken",
            "InvalidAccessKeyId", "RequestTimeTooSkewed", "SignatureDoesNotMatch",
        }
        if code in auth:
            return f"R2 rejected authorization or request signing ({code})"
        if status in (403, 404, 409, 412, 429, 500, 502, 503, 504):
            return f"R2 request failed with HTTP {status}"
        return "R2 returned an unexpected response"
    if isinstance(exc, ProxyConnectionError):
        return "R2 proxy connection failed"
    if isinstance(exc, SSLError):
        return "R2 TLS validation failed"
    if isinstance(exc, (EndpointConnectionError, ConnectTimeoutError)):
        return "R2 endpoint could not be reached"
    if isinstance(exc, BotoCoreError):
        return "R2 SDK failed while configuring or transferring the request"
    return "unexpected backup or restore error"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("verify", "save", "restore"):
        command = commands.add_parser(name)
        command.add_argument("--initial", action="store_true", help="require the initial 22-document counts")
        if name != "verify":
            command.add_argument("checkpoint")
        if name == "restore":
            command.add_argument("destination", type=Path)
            command.add_argument("--sha256", help="independently recorded compressed archive SHA-256")
        else:
            command.add_argument("archive", type=Path)
    manifest = commands.add_parser("manifest")
    manifest.add_argument("directory", type=Path)
    commands.add_parser("history")
    args = parser.parse_args(argv)
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    try:
        if args.action == "verify":
            with TemporaryDirectory(prefix="denken3-verify-") as directory:
                value = validate_archive(args.archive, Path(directory), initial=args.initial)
        elif args.action == "manifest":
            value = build_manifest(args.directory.resolve())
        elif args.action == "history":
            value = R2().history()
        elif args.action == "save":
            value = save_checkpoint(R2(), args.checkpoint, args.archive, initial=args.initial)
        else:
            if args.sha256 is not None and not SHA256.fullmatch(args.sha256):
                raise BackupError("expected SHA-256 must be 64 lowercase hexadecimal digits")
            value = restore_checkpoint(R2(), args.checkpoint, args.destination,
                                       expected_sha256=args.sha256, initial=args.initial)
    except Exception as exc:
        parser.exit(1, f"{_diagnostic(exc)}\n")
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
