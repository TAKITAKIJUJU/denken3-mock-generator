"""Owner-only assembly of two fresh, isolated portfolios. No network or approval.

Inputs are externally pinned observations from unified_adapters and independent
review receipts. See docs/phase2a_handoff_status.md for the private layout.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from denken3.engine_foundation import form_guard, mixed_admission, mixed_assembly
from denken3.engine_foundation import natural_multiform as nm
from denken3.engine_foundation import unified_adapters as adapters
from denken3.engine_foundation import unified_item as ui
from denken3.engine_foundation.solution_fingerprint import Trace

SUBJECTS = ("theory", "power")
DOCS = ("usage", "checkpoint", "structure", "plan", "fixed")


def require(ok):
    if not ok:
        raise ValueError("HOLD")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=ui._unique_object)


def pinned(path, pin):
    raw = path.read_bytes()
    require(ui._sha(pin) and sha256(raw).hexdigest() == pin)
    return raw


def trace(d):
    return Trace(tuple(d["principles"]), tuple(d["operations"]), d["target"],
                 tuple(d["dependencies"]), tuple(map(trace, d["checkpoints"])))


def observation(d):
    stock = nm.Stock(**{**d["stock"], "field_positions": tuple(d["stock"]["field_positions"])})
    item = ui.UnifiedItem(**{**d, "stock": stock, "route": tuple(d["route"]),
                             "traces": tuple(map(trace, d["traces"]))})
    require(ui.digest_json(asdict(item)) == ui.digest_json(d))
    return item


def material(root, item):
    # Fixed past editions bind exact object bytes. Other adapters bind canonical JSON.
    raw = (root / "objects" / (item.content_sha256 + ".json")).read_bytes()
    native = decode(raw)
    require(ui.digest_json(native) == item.content_sha256 or
            (item.mode == ui.PAST and sha256(raw).hexdigest() == item.content_sha256))
    adapters._active(native)
    row = native["row"] if item.mode == ui.ANNUAL else native
    stock = item.stock
    if stock.sparse_verified:
        require(item.subject == "power" and adapters._sparse(row))
    if item.mode == ui.ORIGINAL:
        parts = adapters._parts(row, row["section"], stock)
        require(row["id"] == stock.key and row["kind"] == stock.family)
        for part, position in zip(parts, stock.field_positions, strict=True):
            require(part["gates_passed"] is True and part["status"] == "candidate"
                    and type(part["answer_index"]) is int and part["answer_index"] + 1 == position
                    and part["choices"][position - 1]["id"] == part["answer_id"])
    else:
        adapters._printed(row, stock.section, stock)
    tags = json.dumps([asdict(item), native], ensure_ascii=False).lower()
    require(not ("opamp_noninv" in tags and "iin" in tags))
    return native


def portfolio(root, subject, pins, saved=None):
    require(set(pins) == {"stock", *DOCS})
    data = decode(pinned(root / "stock.json", pins["stock"]))
    require(set(data) == {"items", "targets"} and len(data["targets"]) == 3)
    rows = tuple(map(observation, data["items"]))
    targets = tuple(nm.Target(**{**t, "b_slots": None if t["b_slots"] is None else tuple(t["b_slots"])})
                    for t in data["targets"])
    args = {}
    for name in DOCS:
        args[name + "_bytes"] = pinned(root / (name + ".json"), pins[name])
        args[name + "_pin"] = pins[name]
    require(decode(args["fixed_bytes"])["forms"] == [])
    sparse = subject == "power"
    if saved is None:
        result = mixed_assembly.solve_mixed(rows, targets, subject=subject, **args,
                                            max_seconds=45, require_power_sparse=sparse)
        require(result["state"] == "FEASIBLE" and result["approval"] is False)
        orders = [f["keys"] for f in result["forms"]]
    else:
        orders = [[m["key"] for m in f["majors"]] for f in saved]
    # Recheck the actual ordered witness, including on read-back, without a second solve.
    projection = mixed_admission.project_mixed(rows, subject=subject, **{
        k: v for k, v in args.items() if k.startswith(("usage_", "checkpoint_"))})
    specs, frozen = mixed_assembly._plan(subject, targets, projection, args["plan_bytes"],
                                         pins["plan"], args["fixed_bytes"], pins["fixed"])
    require(not frozen and not nm._check(subject, projection.stock, targets, 45))
    by_key = {r.stock.key: r for r in rows}
    chosen = [[by_key[k].stock for k in keys] for keys in orders]
    nm._verify_actual_witness(subject, projection.stock, targets, projection.conflicts,
                              chosen, require_power_sparse=sparse)
    shapes = form_guard.load_profiles(rows, raw=args["structure_bytes"], pin=pins["structure"])
    audit = form_guard.assess([[shapes[k] for k in keys] for keys in orders], subject=subject)
    require(audit["state"] == "REVIEW")
    forms = []
    for spec, order in zip(specs, orders, strict=True):
        require(Counter(by_key[k].mode for k in order) == spec["origins"])
        majors = []
        for k in order:
            r = by_key[k]
            majors.append(dict(key=k, binding_sha256=r.binding_sha256, mode=r.mode,
                               content_sha256=r.content_sha256, native=material(root, r)))
        forms.append(dict(sitting=spec["sitting"], version=spec["version"], majors=majors))
    return forms


def run(action, root, pin, output):
    require(action in ("generate", "verify"))
    for path in (root.resolve(), output.resolve().parent):
        require(path.is_dir() and not any((p / ".git").exists() for p in (path, *path.parents)))
    pins = decode(pinned(root / "pins.json", pin))
    require(set(pins) == set(SUBJECTS))
    verify = action == "verify"
    if not verify:
        require(not output.exists())
    saved = decode(output.read_bytes()) if verify else {}
    batch = dict(schema="isolated-six/v1", approval=False, inputs_sha256=pin)
    for subject in SUBJECTS:
        if verify:
            require(type(saved[subject]) is list)
        batch[subject] = portfolio(root / subject, subject, pins[subject], saved.get(subject))
    if verify:
        require(ui.digest_json(batch) == ui.digest_json(saved))
        return
    # Publish one private file only after both subjects pass. Never replace an existing run.
    with NamedTemporaryFile(dir=output.parent) as tmp:
        tmp.write(json.dumps(batch, ensure_ascii=False, allow_nan=False).encode())
        tmp.flush()
        os.fsync(tmp.fileno())
        # Check the actual serialized file before creating the requested output path.
        run("verify", root, pin, Path(tmp.name))
        os.link(tmp.name, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "verify"))
    parser.add_argument("root", type=Path)
    parser.add_argument("pin")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        run(args.action, args.root, args.pin, args.output)
    except Exception:
        parser.exit(1, "HOLD: check private inputs, pins, inventory and destination\n")
    print("PASS theory=3 power=3 approval=false")


if __name__ == "__main__":
    main()
