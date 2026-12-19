"""Evidence gate for *mixed, isolated* assembly, not an issuer of approvals.

Supply two separately reviewed documents and pins from trusted channels, not
hashes calculated from an untrusted candidate submission. Usage approval is
not a checkpoint review; neither grants release rights. A verified pin proves
byte identity, not the reviewer’s authority or that an exam was inspected.
The old single-origin use receipt is deliberately not accepted.

One grant and one ordered review per item, exactly covering this input
snapshot. Each part, including both B subparts, explicitly records either no
intermediate after review, or an ordered list of all reviewed intermediates.
An absent/unknown review is never interpreted as an empty list.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from hashlib import sha256
from itertools import combinations, islice
import json
import re

from . import natural_multiform as nm
from . import solution_fingerprint as fp
from . import unified_item as ui

SCOPE = "mixed-isolated-assembly"
USAGE_SCHEMA = "mixed-use/v1"
CHECKPOINT_SCHEMA = "mixed-checkpoint-review/v1"
_COORD = re.compile(r"(theory|power):([1-9][0-9]{3}):(annual|first|second):([1-9][0-9]?)", re.ASCII)
_FIELDS = ("mode", "subject", "item_id", "version")


def _need(ok, reason):
    if not ok:
        raise ValueError("HOLD: " + reason)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _need(key not in result, "duplicate receipt JSON property")
        result[key] = value
    return result


def _bad_constant(_):
    raise ValueError("non-finite JSON number")


def _read(raw, pin, schema, payload_key):
    _need(type(raw) is bytes and 0 < len(raw) <= 16 * 1024**2
          and type(pin) is str and sha256(raw).hexdigest() == pin, "missing/stale mixed receipt pin")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_bad_constant)
    except (ValueError, RecursionError) as exc:
        raise ValueError("HOLD: invalid mixed receipt JSON") from exc
    _need(type(doc) is dict and set(doc) == {"schema", "scope", "rows"}
          and doc["schema"] == schema and doc["scope"] == SCOPE
          and type(doc["rows"]) is list and 0 < len(doc["rows"]) <= nm.MAX_STOCK,
          "wrong mixed receipt scope, schema or inventory size")
    out = {}
    for row in doc["rows"]:
        _need(type(row) is dict and set(row) == {*_FIELDS, "binding_sha256", payload_key}
              and all(type(row[k]) is str for k in _FIELDS)
              and type(row["binding_sha256"]) is str, "malformed mixed receipt row")
        identity = tuple(row[k] for k in _FIELDS)
        _need(identity not in out, "ambiguous mixed receipt row")
        out[identity] = row
    return out


def _checkpoint_review(item, parts):
    _need(type(parts) is list and len(parts) == len(item.traces), "incomplete part review")
    for n, (p, trace) in enumerate(zip(parts, item.traces, strict=True), 1):
        _need(type(p) is dict and set(p) == {"ordinal", "review", "trace_sha256", "checkpoint_sha256"}
              and type(p["ordinal"]) is int and p["ordinal"] == n, "unordered or malformed part review")
        checkpoints = [ui.digest_json(asdict(c)) for c in trace.checkpoints]
        expected = "reviewed_present" if checkpoints else "reviewed_none"
        _need(p["review"] == expected and p["trace_sha256"] == ui.digest_json(asdict(trace))
              and p["checkpoint_sha256"] == checkpoints, "unreviewed, stale or incomplete intermediate trace")


def project_mixed(items, *, subject, usage_bytes, usage_pin, checkpoint_bytes, checkpoint_pin):
    """Return stock **with** all prohibited pairs; never solve from stock alone.

    Fingerprint/local-step conflicts exclude co-selection, not alternative stock.
    Additionally, an official occurrence and its transforms compete for the same
    single slot in the entire portfolio, independently of edition, stock alias,
    wording, and annotation changes. Only canonical native occurrence coordinates
    are comparable; ambiguous coordinates fail closed.
    """
    _need(type(subject) is str and subject in nm.SUBJECT_DOMAINS, "unsupported mixed subject")
    rows = tuple(islice(items, nm.MAX_STOCK + 1))
    _need(0 < len(rows) <= nm.MAX_STOCK and all(type(r) is ui.UnifiedItem for r in rows),
          "empty, oversized or unsupported mixed inventory")
    grants = _read(usage_bytes, usage_pin, USAGE_SCHEMA, "status")
    reviews = _read(checkpoint_bytes, checkpoint_pin, CHECKPOINT_SCHEMA, "parts")
    identities = {r.identity for r in rows}
    _need(len(identities) == len(rows) and identities == grants.keys() == reviews.keys(),
          "duplicate identity or receipt coverage mismatch")
    _need(len({r.stock.key for r in rows}) == len(rows)
          and len({r.content_sha256 for r in rows}) == len(rows), "duplicate stock key or payload")
    approvals = []
    # These are incompatible *choices*, not assertions of identical full text.
    lineage = defaultdict(list)
    versions = defaultdict(list)
    for r in rows:
        _need(r.subject == subject and r.native_status == ui.NATIVE_STATUS[r.mode],
              "wrong subject or unverified native status")
        g, v = grants[r.identity], reviews[r.identity]
        binding = r.binding_sha256
        _need(g["status"] == "APPROVED" and g["binding_sha256"] == v["binding_sha256"] == binding,
              "missing, denied or stale mixed admission")
        _checkpoint_review(r, v["parts"])
        if r.mode != ui.ORIGINAL:
            m = _COORD.fullmatch(r.source_id)
            _need(m and m.group(1) == subject and int(m.group(2)) >= 1900,
                  "noncanonical or wrong-subject source coordinate")
            lineage[r.source_id].append(r.stock.key)
        versions[(r.mode, r.item_id)].append(r.stock.key)
        approvals.append(ui.UseAdmission(r.identity, binding, g["status"], SCOPE))

    audit = fp.audit(p for r in rows for p in r.parts)
    _need(not audit["unknown"], "unknown fingerprint part")
    edges = {tuple(sorted((a[1], b[1]))) for a, b in audit["duplicates"] + audit["overlap_review"]}
    for groups in (lineage, versions):
        for keys in groups.values():
            edges.update(combinations(sorted(keys), 2))
    return ui.Projection(tuple(r.stock for r in rows), tuple(sorted(edges)), rows, tuple(approvals))
