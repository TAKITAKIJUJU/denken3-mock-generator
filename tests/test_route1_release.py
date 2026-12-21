from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from tools.route1_release import check_expression, pinned, read_batch


def test_private_inputs_and_exact_bytes(tmp_path):
    source = tmp_path / "input"
    source.write_bytes(b"test")
    digest = sha256(b"test").hexdigest()
    assert pinned(source, digest) == b"test"
    with pytest.raises(ValueError, match="SHA-256"):
        pinned(source, "0" * 64)
    (tmp_path / ".git").mkdir()
    with pytest.raises(ValueError, match="outside"):
        pinned(source, digest)
    for expr in ["x.y", "sqrt(pi).__class__", "eval(1)", "1 and 2"]:
        with pytest.raises(ValueError):
            check_expression(expr)


def test_ambiguous_archive():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("one/batch.json", "{}")
        archive.writestr("two/route1_original_natural_mock.json", "{}")
    with pytest.raises(ValueError, match="batch.json"):
        read_batch(data.getvalue())


def test_route1_private_projection(tmp_path):
    from denken3.engine_foundation.original_natural_mock import generate

    root = Path(__file__).resolve().parents[1] / "online"
    theory = json.loads((root / "theory-shape.json").read_bytes())
    power = json.loads((root / "completion-shapes.json").read_bytes())["power"]
    owner = {"personal": {"purpose": "denken3-owner-only-v1"},
             "courses": [{"mode": "D", "rules": rules} for rules in [theory, power]]}
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps(owner))
    source = tmp_path / "batch.json"
    generate(source)
    archive = tmp_path / "batch.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(source, "private/route1_original_natural_mock.json")
    output = tmp_path / "result"

    def run(file, *options):
        return subprocess.run(
            [sys.executable, "-m", "tools.route1_release", str(file),
             "--sha256", sha256(file.read_bytes()).hexdigest(), "--catalog", str(catalog),
             "--catalog-sha256", sha256(catalog.read_bytes()).hexdigest(),
             "--output", str(output), *options], capture_output=True, text=True,
        )

    refusal = run(source, "--review", str(catalog),
                  "--review-sha256", sha256(catalog.read_bytes()).hexdigest())
    assert refusal.returncode and not output.exists()
    assert "HOLD" in refusal.stderr and not refusal.stdout
    result = run(archive)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == dict(verified=True, rows=105, forms=6, released=False, objects=0)
    assert not (output / "ORIGINAL_MOCK_RELEASES.json").exists()
    assert not (output / "cbt").exists()
    packets = list((output / "review/packets").iterdir())
    assert len(packets) == 105
    assert all(p.name == sha256(p.read_bytes()).hexdigest() for p in packets)
    assert all(p.stat().st_mode & 0o077 == 0 for p in packets)
    assert run(archive).returncode != 0
