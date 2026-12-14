"""Private, deterministic empirical-D preflight. No signing, execution or network."""
from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path
import re
from typing import Protocol
import unicodedata

VERSION = "bank-draft/v1"
ORIGINS = {"R0": "source", "R1": "modified", "R2": "modified", "N": "original"}
SUBJECTS = ("theory", "power", "law")


class ContractError(ValueError):
    """Logs carry the field/reason, never raw private values."""


def need(ok, reason):
    if not ok:
        raise ContractError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    need(type(value) is str and re.fullmatch("[0-9a-f]{64}", value) and value != "0"*64,
         "sha256")
    return value


def canonical(value):
    """Internal commitment only, not a replacement for JS contract.fingerprint."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def decode(raw: bytes, limit=524288):
    def pairs(items):
        out = {}
        for k, v in items:
            need(k not in out, "duplicate_key")
            out[k] = v
        return out

    def reject(_):
        raise ContractError("noninteger")

    need(type(raw) is bytes and 0 < len(raw) <= limit, "byte_limit")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject,
                          parse_float=reject)
        canonical(data)  # also reject unpaired surrogates
        return data
    except ContractError:
        raise
    except (ValueError, RecursionError, UnicodeError):
        raise ContractError("malformed_json") from None


def read(path: Path, limit=524288):
    need(path.is_file() and not path.is_symlink(), "not_regular")
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    need(0 < len(raw) <= limit, "byte_limit")
    return raw


def field(v):
    return type(v) is str and 0 < len(v) <= 4000 and v.strip() and "\0" not in v


def day(v):
    try:
        return field(v) and len(v) == 10 and date.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def rules_for(directory: Path, subject: str):
    need(subject in SUBJECTS, "subject")
    if subject == "theory":
        return decode(read(directory/"theory-shape.json"))
    return decode(read(directory/"completion-shapes.json"))[subject]


def _norm(x):
    return " ".join(unicodedata.normalize("NFKC", x).split())


def _project(part, pts):
    need(type(part) is dict and type(part.get("points")) is int and part["points"] == pts,
         "part_points")
    need(type(part.get("correct")) is int and 1 <= part["correct"] <= 5, "key_domain")
    need(type(part.get("lines")) is list and any(field(x) for x in part["lines"]), "lesson")
    need(type(part.get("prompt")) is str and type(part.get("number")) is str, "part")
    cols, opts = part.get("columns"), part.get("choices")
    need(type(cols) is list and all(field(x) for x in cols), "columns")
    need(type(opts) is list and len(opts) == 5, "choice_count")
    ids, signatures, visible = set(), set(), []
    for o in opts:
        need(type(o) is dict and field(o.get("id")) and o["id"] not in ids, "choice_id")
        ids.add(o["id"])
        cells, text, math = o.get("cells"), o.get("text"), o.get("math")
        need(type(text) is str and type(math) is str and type(cells) is list
             and len(cells) == len(cols) and all(field(x) for x in cells), "choice_shape")
        signature = (_norm(text), _norm(math), tuple(map(_norm, cells)))
        need(any(signature) and signature not in signatures, "choice_display")
        signatures.add(signature)
        visible.append(dict(text=text, cells=cells, math=math))
    return dict(number=part["number"], points=pts, prompt=part["prompt"],
                columns=cols, choices=visible)


def _bind(c, raw, rules):
    need(type(c) is dict and type(rules) is dict, "descriptor")
    need(digest(c.get("digest")) == sha(raw), "material_changed")
    obj = decode(raw)
    need(type(obj) is dict and set(obj) == {"row", "meta"}, "packet")
    m, r = obj["meta"], obj["row"]
    need(type(m) is dict and type(r) is dict, "packet")
    s, n = c.get("subject"), c.get("targetNumber")
    need(s in SUBJECTS and rules["profile"]["subject"] == s, "subject")
    need(type(n) is str and c["number"] == r["number"] == n, "target")
    slots = [x for x in rules["slots"] if x["number"] == n]
    need(len(slots) == 1, "slot")
    shape = slots[0]
    need(c.get("section") == shape["section"] and c.get("group") == shape.get("group")
         and c["points"] == shape["points"] and all(type(v) is int and v > 0 for v in c["points"]),
         "allocation")
    for k in ("id", "family", "topic"):
        need(field(c[k]) and c[k] == m[k], k)
    need(type(c["secondary"]) is list and all(field(t) for t in c["secondary"]) and
         len(set(c["secondary"])) == len(c["secondary"]) and c["topic"] not in c["secondary"]
         and sorted(c["secondary"]) == sorted(m["secondary"]), "secondary")
    need(field(c["producer"]) and field(c["skill"]) and type(m["demand"]["skills"]) is list
         and c["skill"] in m["demand"]["skills"] and c["demand"] in ("calculation","knowledge","mixed"),
         "demand")
    need(m["legal"] is (s == "law") and c["legalAsOf"] == m["day"], "legal_flag")
    if s == "law":
        need(day(m["day"]) and m["day"] == rules["profile"]["legal_reference_day"], "legal_day")
    else:
        need(m["day"] is None, "unexpected_day")
    category, subtype = c["category"], c.get("subtype")
    need(category in ORIGINS and ORIGINS[category] == c["origin"] == m["origin"]["kind"], "origin")
    need((subtype in ("R2a","R2b","R2c") if category == "R2" else subtype is None), "subtype")
    if category == "N":
        need(not any(c.get(k) for k in ("originRef","originDay","originSitting"))
             and not any(m["origin"].get(k) for k in ("sitting","item")), "new_with_source")
    else:
        need(day(c.get("originDay")) and field(c.get("originRef")) and field(c.get("originSitting"))
             and c["originRef"] == m["origin"]["item"]
             and c["originSitting"] == m["origin"]["sitting"], "ancestry")
    need(type(r["stem"]) is str and type(r["figure"]) is str and type(r["parts"]) is list
         and len(r["parts"]) == len(shape["points"]), "row_shape")
    visible = dict(number=n, stem=r["stem"], figure=r["figure"],
                   parts=[_project(p, pts) for p, pts in zip(r["parts"],shape["points"],strict=True)])
    # No key-bearing IDs, teaching or explanations in a verifier's input.
    # A review must still check for inadvertent natural-language or image clues.
    ir = dict(schema=VERSION, status="HOLD", purpose="offline-review", subject=s,
              packet_sha256=c["digest"], descriptor_sha256=sha(canonical(c)),
              rules_sha256=sha(canonical(rules)), blind_sha256=sha(canonical(visible)),
              slot=shape, category=category, subtype=subtype, family=c["family"],
              skill=c["skill"], topic=c["topic"], secondary=c["secondary"], demand=c["demand"],
              origin_day=c.get("originDay"), reference_day=c["legalAsOf"], producer=c["producer"])
    return ir, canonical(visible)


def preflight(descriptor: dict, packet: bytes, rules: dict) -> dict:
    """Return non-authorizing JSON metadata; content is never a verdict."""
    return bind(descriptor, packet, rules)[0]


def bind(descriptor: dict, packet: bytes, rules: dict) -> tuple[dict, bytes]:
    """Explicit second return value is a *private* blind input, not HTML."""
    try:
        need(type(packet) is bytes and 0 < len(packet) <= 524288, "byte_limit")
        # Copy caller-owned data so downstream mutation cannot alter commitments.
        return _bind(decode(canonical(descriptor)), packet, decode(canonical(rules)))
    except ContractError:
        raise
    except (KeyError, TypeError, ValueError, IndexError, RecursionError, AttributeError):
        raise ContractError("schema_mismatch") from None


class Generator(Protocol):
    engine_id: str
    code_sha256: str

    def produce(self, seed: int, slot: dict) -> tuple[dict, bytes]:
        """Return descriptor, exact private packet bytes; no authorization."""
        ...


class Verifier(Protocol):
    engine_id: str
    code_sha256: str

    def solve(self, blind: bytes) -> tuple[list[int], bytes]:
        """Independently solve only the visible packet; return picks and evidence."""
        ...


def compare(generator: Generator, verifier: Verifier, seed: int, rules: dict,
            slot: dict) -> dict:
    """No transport, registration or approval. Local version IDs are not signatures."""
    need(type(seed) is int and 0 <= seed < 2**32, "seed")
    need(field(generator.engine_id) and field(verifier.engine_id)
         and generator.engine_id != verifier.engine_id
         and digest(generator.code_sha256) != digest(verifier.code_sha256), "same_engine")
    descriptor, raw = generator.produce(seed, decode(canonical(slot)))
    ir, blind = bind(descriptor, raw, rules)
    need(ir["slot"] == slot and ir["producer"] == generator.engine_id, "wrong_task")
    choices, evidence = verifier.solve(blind)
    need(type(evidence) is bytes and 0 < len(evidence) <= 524288, "evidence")
    need(type(choices) is list and len(choices) == len(slot["points"])
         and all(type(x) is int and 1 <= x <= 5 for x in choices), "verifier_result")
    matches = choices == [part["correct"] for part in decode(raw)["row"]["parts"]]
    return dict(schema="bank-comparison/v1", status="HOLD", result="agree" if matches else "disagree",
                material=sha(canonical(ir)), generator=digest(generator.code_sha256),
                verifier=digest(verifier.code_sha256), evidence=sha(evidence))


def catalog_rules(root: Path, trusted: str):
    """Only the caller's out-of-band pin determines the applicable rules."""
    need(digest(trusted) == read(root/"catalog.sha256", 128).decode("ascii").strip(), "catalog_pin")
    raw = read(root/"objects"/trusted, 16*1024*1024)
    need(sha(raw) == trusted, "catalog_bytes")
    catalog = decode(raw, 16*1024*1024)
    need(catalog["personal"]["purpose"] == "denken3-owner-only-v1", "catalog_scope")
    out = {}
    for item in catalog["courses"]:
        if item["mode"] != "D":
            continue
        rules = item["rules"]
        subject = rules["profile"]["subject"]
        need(subject in SUBJECTS and (subject not in out or out[subject] == rules), "ambiguous_rules")
        out[subject] = rules
    need(set(out) == set(SUBJECTS), "missing_rules")
    return out


def ledger_request(ir: dict, *, recipe: str, checker: str, environment: str) -> dict:
    """Matches offline ledger.batch_ledger.Ledger.enqueue; not an authority."""
    need(ir.get("schema") == VERSION and ir.get("status") == "HOLD" and ir.get("subject") in SUBJECTS,
         "not_draft")
    need(digest(recipe) != digest(checker), "same_engine")
    return dict(subject=ir["subject"], input_sha256=sha(canonical(ir)), recipe_sha256=recipe,
                checker_sha256=checker, contract_sha256=sha(Path(__file__).read_bytes()),
                environment_sha256=digest(environment))


def ledger_result(spec: dict, material: bytes, ir: dict, comparison: dict) -> dict:
    """Both blobs must be stored outside the ledger by the caller before return."""
    need(sha(material) == ir["packet_sha256"] and spec["input_sha256"] == sha(canonical(ir))
         and ir["status"] == "HOLD" and spec["subject"] == ir["subject"]
         and spec["contract_sha256"] == sha(Path(__file__).read_bytes())
         and comparison["schema"] == "bank-comparison/v1" and comparison["status"] == "HOLD"
         and comparison["result"] == "agree" and comparison["generator"] == spec["recipe_sha256"]
         and comparison["verifier"] == spec["checker_sha256"]
         and comparison["material"] == spec["input_sha256"], "hold")
    digest(comparison["evidence"])
    return dict(artifact_sha256=sha(material), evidence_sha256=sha(canonical(comparison)))
