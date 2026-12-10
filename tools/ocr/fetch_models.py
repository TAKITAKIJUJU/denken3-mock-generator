"""Install the pinned OCR artifacts in a local model directory."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

LOCK = Path(__file__).with_name("models.lock.json")


def matches(path, model):
    if not path.is_file() or path.stat().st_size != model["bytes"]:
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == model["sha256"]


def install(directory, *, check_only=False):
    for model in json.loads(LOCK.read_text()):
        path = directory / model["file"]
        if not matches(path, model):
            if check_only:
                raise ValueError(f"missing or mismatched model: {path.name}")
            directory.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=directory, prefix=".model-", delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    with urlopen(model["url"], timeout=35) as response:
                        copyfileobj(response, stream, length=1024 * 1024)
                    stream.close()
                    if not matches(temporary, model):
                        raise ValueError(f"unexpected model size or digest: {path.name}")
                    temporary.replace(path)
                finally:
                    temporary.unlink(missing_ok=True)
        print(f"{path.name}: SHA-256 verified ({model['bytes']} bytes)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-only", action="store_true")
    options = parser.parse_args()
    install(options.directory, check_only=options.check_only)


if __name__ == "__main__":
    main()
