"""Private, local review storage. Trusted, dedicated POSIX directory only; no R2."""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from contracts.bank_ir import digest, need, read, sha


class PrivateStore:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir(mode=0o700, exist_ok=True)
        need(not path.is_symlink() and path.is_dir() and not path.stat().st_mode & 0o077,
             "private_directory")

    def get(self, key: str) -> bytes:
        target = self.path / digest(key)
        need(not target.is_symlink() and not target.stat().st_mode & 0o077, "private_blob")
        raw = read(target)
        need(sha(raw) == key, "corrupt_blob")
        return raw

    def put(self, data: bytes) -> str:
        need(type(data) is bytes and 0 < len(data) <= 524288, "blob_size")
        key = sha(data)
        with NamedTemporaryFile(dir=self.path) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            try:
                os.link(f.name, self.path / key)
            except FileExistsError:
                pass  # never replace committed evidence; also verify concurrent writers
        directory = os.open(self.path, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        need(self.get(key) == data, "readback")
        return key
