"""Private writer contract, exercised only on synthetic metadata and dummy choices."""
from dataclasses import asdict, replace
from hashlib import sha256
import json

import pytest

from tools import phase2a_dot as dot
from test_v25_mixed_assembly import _stock, _evidence


def write(path, doc):
    raw = json.dumps(doc, sort_keys=True).encode()
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def fixture(root, *, fixed=0, hold=False):
    pins = {}
    for subject in dot.SUBJECTS:
        directory = root / subject
        (directory / "objects").mkdir(parents=True)
        rows, notes, targets = _stock(3, subject)
        for i, row in enumerate(rows):
            stock = row.stock
            sparse = subject == "power" and i % 17 < 9 and row.mode == "original"
            stock = replace(stock, sparse_verified=sparse)
            parts = []
            for n, pos in enumerate(stock.field_positions):
                part = dict(choices=[{"id": str(j)} for j in range(1, 6)])
                if row.mode == "original":
                    part.update(status="candidate", gates_passed=True,
                                answer_index=pos-1, answer_id=str(pos))
                    if sparse:
                        part["verification"] = {"pandapower_NR_SuperLU": dict(
                            sparse_lu_solves=1, newton_iterations=1, final_jacobian_residual_check=True)}
                else:
                    part.update(number="" if stock.section == "A" else ("(a)", "(b)")[n], correct=pos)
                parts.append(part)
            native = dict(parts=parts, section=stock.section, id=stock.key, kind=stock.family)
            if row.mode == "annual":
                native = {"row": native}
            if hold and subject == "power" and i == 0:
                native.update(family="opamp_noninv", target="iin")
            digest = dot.ui.digest_json(native)
            write(directory / "objects" / (digest + ".json"), native)
            rows[i] = replace(row, stock=stock, content_sha256=digest)
            notes[i]["binding_sha256"] = rows[i].binding_sha256
        docs = _evidence(rows, notes, targets, fixed=fixed)
        docs["stock"] = dict(items=list(map(asdict, rows)), targets=list(map(asdict, targets)))
        pins[subject] = {k: write(directory / (k + ".json"), v) for k, v in docs.items()}
    return write(root / "pins.json", pins)


def test_new_private_batch_and_readback(tmp_path):
    pin = fixture(tmp_path)
    out = tmp_path / "batch.json"
    dot.run("generate", tmp_path, pin, out)
    assert out.stat().st_mode & 0o077 == 0
    dot.run("verify", tmp_path, pin, out)
    batch = json.loads(out.read_bytes())
    assert batch["approval"] is False
    assert [len(frame["majors"]) for s in dot.SUBJECTS for frame in batch[s]] == [18]*3 + [17]*3
    with pytest.raises(ValueError):
        dot.run("generate", tmp_path, pin, out)
    batch["theory"][0]["majors"][0]["native"] = {}
    write(out, batch)
    with pytest.raises(ValueError):
        dot.run("verify", tmp_path, pin, out)


@pytest.mark.parametrize("defect", ["hold", "fixed", "pin", "receipt", "object"])
def test_no_partial_output(tmp_path, defect):
    pin = fixture(tmp_path, fixed=int(defect == "fixed"), hold=defect == "hold")
    if defect == "pin":
        pin = "0" * 64
    if defect == "receipt":
        (tmp_path / "power/usage.json").write_bytes(b"{}")
    if defect == "object":
        next((tmp_path / "power/objects").glob("*.json")).write_bytes(b"{}")
    out = tmp_path / "batch.json"
    with pytest.raises(ValueError):
        dot.run("generate", tmp_path, pin, out)
    assert not out.exists()


def test_readback_failure_never_publishes(tmp_path, monkeypatch):
    pin = fixture(tmp_path)
    out = tmp_path / "batch.json"
    real = dot.portfolio

    def reject_saved(root, subject, pins, saved=None):
        if saved is not None and subject == "power":
            raise ValueError("HOLD")
        return real(root, subject, pins, saved)

    monkeypatch.setattr(dot, "portfolio", reject_saved)
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError):
        dot.run("generate", tmp_path, pin, out)
    assert set(tmp_path.iterdir()) == before
