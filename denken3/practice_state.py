"""Private seal loading and persistent attempt state."""

from pathlib import Path
import re

from .personal_intake import read_json


def read_seal(path: Path):
    seal = read_json(path)
    if set(seal) != {"inventory", "allowlist"} or not all(
            isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in seal.values()):
        raise ValueError("malformed practice seal")
    return seal["inventory"], seal["allowlist"]
