"""Read native, local papers without authorizing them or opening a mutable store.

All functions select an actual paper position, not a caller-authored duplicate.
Stock (only fields not exposed in the paper need independent annotation) and
ordered subquestion traces must be covered by unified_item.project's **detached**
use receipt. No inferred trace, synthetic fallback, cross-mode permission or
learner payload is returned. Reject other native versions rather than guessing.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
from functools import wraps

from .natural_multiform import Stock
from .sector_assembly import _sparse
from .unified_item import ANNUAL, NATIVE_STATUS, ORIGINAL, PAST, UnifiedItem, digest_json


def _require(ok, why):
    if not ok:
        raise ValueError("HOLD: " + why)


def _strict(fn):
    @wraps(fn)
    def validated(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (KeyError, TypeError, AttributeError, IndexError, EOFError, OSError,
                ValueError, OverflowError) as exc:
            if isinstance(exc, ValueError) and str(exc).startswith("HOLD:"):
                raise
            raise ValueError("HOLD: invalid native material or annotations") from exc
    return validated


def _sha(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _sitting(subject, year, term):
    _require(subject in ("theory", "power") and type(year) is int and 1900 <= year <= 9999
             and term in ("annual", "first", "second"), "invalid official sitting")
    return f"{subject}:{year}:{term}"


def _number(n):
    if type(n) is str and re.fullmatch(r"[1-9][0-9]?", n):
        return int(n)
    _require(type(n) is int and 1 <= n <= 99, "invalid paper position")
    return n


def _select(rows, number, position):
    _require(type(rows) is list and 1 <= len(rows) <= 99, "invalid frame")
    slots = [_number(position(row)) for row in rows]
    _require(len(set(slots)) == len(slots) and _number(number) in slots, "absent or duplicate position")
    return rows[slots.index(_number(number))]


def _parts(row, section, stock):
    _active(row)
    parts = row["parts"]
    _require(type(stock) is Stock and section == stock.section and section in ("A", "B")
             and type(parts) is list and len(parts) == (1 if section == "A" else 2)
             and all(type(p) is dict and type(p.get("choices")) is list
                     and len(p["choices"]) == 5 for p in parts), "part or section mismatch")
    for part in parts:
        _active(part)
    return parts


def _printed(row, section, stock):
    parts = _parts(row, section, stock)
    _require([p["number"] for p in parts] == ([""] if section == "A" else ["(a)", "(b)"])
             and all(type(p["correct"]) is int and 1 <= p["correct"] <= 5 for p in parts)
             and tuple(p["correct"] for p in parts) == stock.field_positions,
             "native part order or printed position mismatch")


def _active(native):
    _require(native.get("hold", False) is False
             and native.get("withdrawn", False) is False
             and native.get("revoked", False) is False
             and native.get("state", "active") in ("active", "approved", "candidate")
             and native.get("status", "approved") in ("active", "approved", "candidate"),
             "native material unavailable")


def _unique(pairs):
    obj = {}
    for k, v in pairs:
        _require(k not in obj, "duplicate JSON field in archive")
        obj[k] = v
    return obj


@_strict
def adapt_past(manifest, archive_bytes, number, *, stock, traces):
    """tools/owner_past.py gzip-backed editions. A key-only catalog without its
    backing material is not enough. 'catalog:' is a catalog edition, NOT a PDF attestation.
    """
    _active(manifest)
    _require("archive" in manifest and "keys" not in manifest and "slots" not in manifest,
             "fixed-key edition requires verified material bindings, not a catalog index")
    _require(manifest["kind"] == "past" and manifest.get("status", "approved") == "approved"
             and _sha(manifest["catalog"]) and _sha(manifest["archive"])
             and type(archive_bytes) is bytes and len(archive_bytes) <= 32 * 1024**2
             and hashlib.sha256(archive_bytes).hexdigest() == manifest["archive"], "past archive binding")
    subject, year = manifest["subject"], manifest["year"]
    sitting = _sitting(subject, year, manifest["term"])
    # The archive is a single sitting, not the whole corpus. Cap decompressed input too.
    with gzip.GzipFile(fileobj=io.BytesIO(archive_bytes)) as f:
        raw = f.read(32 * 1024**2 + 1)
    _require(len(raw) <= 32 * 1024**2, "oversize sitting archive")
    rows = json.loads(raw, object_pairs_hook=_unique)
    row = _select(rows, number, lambda r: r["number"])
    _require(type(manifest["count"]) is int and len(rows) == manifest["count"]
             and [str(_number(r["number"])) for r in rows] == manifest["numbers"]
             and all(type(p) is int for p in manifest["partCounts"])
             and [len(r["parts"]) for r in rows] == manifest["partCounts"], "past frame drift")
    n = _number(number)
    key = f"{sitting}:{n}"
    _require(stock.key == key, "past coordinate mismatch")
    # Pre-2003 section numbering differed; don't reinterpret those positions using modern rules.
    section = ("A" if n <= 14 else "B") if year >= 2003 else stock.section
    _printed(row, section, stock)
    return UnifiedItem(PAST, subject, key, manifest["archive"], digest_json(row), key,
                       "catalog:" + manifest["catalog"], (), stock, traces, NATIVE_STATUS[PAST])


@_strict
def adapt_annual(package, number, *, stock, traces):
    """Read a native c_personal_sets.admit result. Its original, mode-specific
    approval is required but does not by itself grant a new assembly use.
    """
    p, a = package["pkg"], package["approval"]
    rules = p["rules"]
    subject = a["subject"]
    sitting = _sitting(subject, rules["year"], rules["term"])
    for native in (package, p, rules, a):
        _active(native)
    _require(a["policy"] == "personal_study_approved" and a["state"] == "active"
             and a["scope"] == "owner-isolated" and a["rights"] == "official-written-educational"
             and type(a["uses"]) is list and "C" in a["uses"]
             and _sha(a["paperSha"]) and _sha(a["evidenceSha"]) and _sha(a["answersSha"])
             and a["sitting"] == rules["sitting"] == sitting and rules["profile"]["subject"] == subject
             and p["schema"] == "c-sitting-v2" and p["frameSha"] == digest_json(rules)
             and p["set_id"] == a["set_id"] and type(a["set_id"]) is str and bool(a["set_id"].strip())
             and type(p["revision"]) is int and type(a["revision"]) is int
             and p["revision"] == a["revision"] > 0
             and a["packageSha"] == digest_json(p), "annual package, source or admission mismatch")
    it = _select(p["items"], number, lambda q: q["row"]["number"])
    slot = _select(rules["slots"], number, lambda q: q["number"])
    for native in (it, slot):
        _active(native)
    _require([_number(x["row"]["number"]) for x in p["items"]]
             == [_number(s["number"]) for s in rules["slots"]], "annual official frame drift")
    _require(it["subject"] == subject and it["sitting"] == sitting and it["source_paper"] == a["paperSha"]
             and _sha(it["occurrence"]) and _sha(it["evidence"])
             and type(it["change"]) is str and re.fullmatch("[a-z][a-z0-9_-]*", it["change"])
             and it["id"] == stock.key and [part["points"] for part in it["row"]["parts"]] == slot["points"],
             "annual item lineage or scored position mismatch")
    _printed(it["row"], slot["section"], stock)
    return UnifiedItem(ANNUAL, subject, it["id"], a["packageSha"], digest_json(it),
                       f"{sitting}:{_number(number)}", a["paperSha"],
                       (a["set_id"], "r"+str(a["revision"]), it["change"], it["occurrence"], it["evidence"]),
                       stock, traces, NATIVE_STATUS[ANNUAL])


@_strict
def adapt_original(frame, number, *, stock, traces):
    """Read native theory-elective/sector original frames, not source-derived/drill frames."""
    _active(frame)
    _require(frame["mode"] == "original" and frame["presentation"] == "learner"
             and frame.get("approval", "isolated_only") == "isolated_only", "not an isolated original")
    if frame["schema"] == "v25-theory-elective-exam/1":
        subject = "theory"
        _require(frame.get("subject", subject) == subject, "contradictory original subject")
    else:
        _require(frame["schema"] == "v25-sector-set/1" and frame["subject"] == "power"
                 and frame.get("approval") == "isolated_only", "unsupported original frame")
        subject = "power"
    g = _select(frame["items"], number, lambda r: r["number"])
    _active(g)
    parts = _parts(g, g["section"], stock)
    _require(g["id"] == stock.key and g["domain"] == stock.domain
             and g["kind"] == stock.family and g.get("family", g["kind"]) == stock.family
             and type(g["id"]) is str and sum(i["id"] == g["id"] for i in frame["items"]) == 1,
             "original item/stock mismatch")
    forbidden = ("source_id", "source_version", "source_paper", "occurrence", "origin", "route")
    _require(not any(k in block for block in (frame, g, *parts) for k in forbidden),
             "contradictory original lineage")
    for part in parts:
        _require(part["status"] == "candidate" and part["gates_passed"] is True
                 and type(part["id"]) is str and part["id"].strip()
                 and type(part["answer_index"]) is int and 0 <= part["answer_index"] < 5
                 and all(type(c["id"]) is str and c["id"].strip() for c in part["choices"])
                 and len({c["id"] for c in part["choices"]}) == 5
                 and part["choices"][part["answer_index"]]["id"] == part["answer_id"],
                 "unreviewed or ambiguous original subquestion")
    _require(len({p["id"] for p in parts}) == len(parts)
             and tuple(p["answer_index"]+1 for p in parts) == stock.field_positions
             and (not stock.sparse_verified or (subject == "power" and _sparse(g))),
             "original ordered answers or sparse verification mismatch")
    tag = {"calculation": "C", "mixed": "M", "knowledge": "K"}
    _require("source_type" not in g or stock.kind == tag[g["source_type"]], "original item kind mismatch")
    return UnifiedItem(ORIGINAL, subject, g["id"], digest_json(frame), digest_json(g),
                       None, None, (), stock, traces, NATIVE_STATUS[ORIGINAL])


@_strict
def adapt_past_fixed(manifest, catalog_bytes, material_bytes, number, *, stock, traces):
    """online/past-launch.mjs fixed official course, when its original CAS objects are available.

    A catalog key is a digest of {object,meta,rules,slot}, NOT of the question.
    Verify both links and the actual rules/slot before projecting the native question.
    """
    _active(manifest)
    _require(manifest["kind"] == "past" and manifest["hold"] is False
             and manifest["status"] == "approved" and "archive" not in manifest
             and type(catalog_bytes) is bytes and len(catalog_bytes) <= 32 * 1024**2
             and hashlib.sha256(catalog_bytes).hexdigest() == manifest["catalog"],
             "missing or mismatched fixed official catalog")
    bank = json.loads(catalog_bytes, object_pairs_hook=_unique)
    subject, year, term = manifest["subject"], manifest["year"], manifest["term"]
    sitting, n = _sitting(subject, year, term), _number(number)
    keys = manifest["keys"]
    _require(bank["schema"] == 2 and type(keys) is list and 1 <= n <= len(keys) <= 99
             and len(set(keys)) == len(keys) and all(map(_sha, keys)), "invalid fixed official keys")
    courses = [c for c in bank["courses"] if c.get("keys") == keys and c.get("mode") == "A"]
    _require(len(courses) == 1, "absent or ambiguous native fixed course")
    course = courses[0]
    rules = course["rules"]
    _active(course)
    _active(rules)
    _require((rules["sitting"], rules["year"], rules["term"], rules["profile"]["subject"])
             == (sitting, year, term, subject)
             and [s["number"] for s in rules["slots"]] == [str(j+1) for j in range(len(keys))],
             "wrong fixed sitting or slot order")
    slot, key = rules["slots"][n-1], keys[n-1]
    member = bank["members"][key]
    binding = member["binding"]
    meta, section = binding["meta"], slot["section"]
    origin = meta["origin"]
    _active(slot)
    _require(member["state"] == "owner-personal" and member["scope"] == "official-written-educational"
             and not any(member.get(flag, False) is not False for flag in ("hold","withdrawn","revoked"))
             and digest_json(binding) == key and binding["rules"] == digest_json(rules)
             and binding["slot"] == str(n) and len(slot["points"]) == (1 if section == "A" else 2)
             and origin["kind"] == "source" and origin["status"] == "official-written"
             and origin["position"] == section+str(n) and origin["sitting"] == sitting
             and origin["item"] == meta["id"],
             "unbound fixed official material")
    _active(meta)
    _require(type(material_bytes) is bytes and len(material_bytes) <= 8 * 1024**2
             and hashlib.sha256(material_bytes).hexdigest() == binding["object"], "wrong fixed official object")
    row = json.loads(material_bytes, object_pairs_hook=_unique)
    _require(row["number"] == str(n) and [p["points"] for p in row["parts"]] == slot["points"]
             and all(manifest["slots"][f"{n}.{j}"] == {"correct":p["correct"],"fallback":"official"}
                     for j,p in enumerate(row["parts"], 1)), "fixed official score/part mismatch")
    _require(type(stock) is Stock and stock.key == f"{sitting}:{n}", "missing fixed official stock review")
    _printed(row, section, stock)
    return UnifiedItem(PAST, subject, meta["id"], key, binding["object"], stock.key,
                       "catalog:" + manifest["catalog"], (), stock, traces, NATIVE_STATUS[PAST])
