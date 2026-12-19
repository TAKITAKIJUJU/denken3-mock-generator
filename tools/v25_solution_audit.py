"""Read-only replay of canonical, independently annotated solution traces.

The operator supplies an observed receipt digest. Every referenced local
inventory is byte-pinned in that receipt; annotations never create stock.
This does not classify prose, confer admission, or register materials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from denken3.engine_foundation.solution_fingerprint import Part, Trace, audit


def _json(path, pin):
    raw = path.read_bytes()
    if not isinstance(pin, str) or hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("HOLD: snapshot byte mismatch")
    return json.loads(raw)


def _trace(principles, ops, target, dependencies, checkpoints=None):
    if checkpoints is None:
        checkpoints = []
    if (not all(type(xs) is list for xs in (principles, ops, dependencies, checkpoints))
            or any(type(row) is not list or len(row) != 3 for row in checkpoints)):
        raise ValueError("HOLD: malformed review vectors")
    return Trace(tuple(principles), tuple(ops), target, tuple(dependencies),
                 tuple(_trace(p, o, t, []) for p, o, t in checkpoints))


def replay(receipt_path, pin):
    root = receipt_path.parent
    receipt = _json(receipt_path, pin)
    if receipt.get("schema") != "solution-fingerprint-receipt/v1":
        raise ValueError("HOLD: unknown review receipt")
    inventory = []
    seen_lanes, seen_snapshots = set(), set()
    for row in receipt["inventories"]:
        lane = row["lane"]
        if (lane in seen_lanes or row["sha256"] in seen_snapshots
                or row["layout"] not in {"flat", "grouped"}):
            raise ValueError("HOLD: duplicate or invalid inventory lane")
        seen_lanes.add(lane)
        seen_snapshots.add(row["sha256"])
        paper = _json(root / row["path"], row["sha256"])
        items = paper["items"]
        if not isinstance(items, list) or not items:
            raise ValueError("HOLD: empty inventory")
        seen_items = set()
        for i, item in enumerate(items, 1):
            parts = item["parts"] if row["layout"] == "grouped" else [item]
            if (not isinstance(parts, list) or not 1 <= len(parts) <= 2
                    or not all(isinstance(p, dict) and isinstance(p.get("id"), str)
                               and p["id"].strip() for p in parts)
                    or (row["layout"] == "grouped" and str(item["number"]) != str(i))):
                raise ValueError("HOLD: item shape or order mismatch")
            ids = {p["id"] for p in parts}
            if len(ids) != len(parts) or seen_items & ids:
                raise ValueError("HOLD: duplicate part ID in lane")
            seen_items.update(ids)
            inventory.extend((lane, str(i), p) for p in range(1, len(parts)+1))
    notes = {}
    for lane, major, pos, *trace in receipt["traces"]:
        key = lane, major, pos
        if type(pos) is not int or pos < 1 or not isinstance(major, str):
            raise ValueError("HOLD: invalid review coordinate")
        if key in notes:
            raise ValueError("HOLD: duplicate review")
        notes[key] = _trace(*trace)
    if not notes.keys() <= set(inventory):
        raise ValueError("HOLD: review outside inventory")
    return audit(Part(*key, notes.get(key)) for key in inventory)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path)
    p.add_argument("sha256")
    x = p.parse_args()
    result = replay(x.receipt, x.sha256)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result["status"] == "HOLD" else 0


if __name__ == "__main__":
    raise SystemExit(main())
