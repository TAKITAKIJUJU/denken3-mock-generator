"""Offline C editorial intake; not an expert checker, rights grant or admission.

Only private, independently pinned files are accepted. A reviewer first returns a
receipt for display-only bytes. A second check binds that receipt to opened bytes.
The resulting content-addressed evidence is input to a separate admission review.
"""
import argparse
from datetime import date
from hashlib import sha256
import os
from pathlib import Path
import re
import tempfile

from .catalog.adapt import strict_loads
from .display_choices import inspect_choices
from .models import canonical, digest
from .session_ledger import Sitting

CHECKS = {"conditions", "options", "calculation", "explanation", "figure",
          "dependency", "basis", "attribution"}
CHANGES = {"condition", "knowledge", "inverse", "numeric", "structure", "law"}
VISIBLE = ("id", "subject", "sitting", "day")
DETAILS = ("source_paper", "occurrence", "change", "topic", "skill")
PART = ("number", "columns", "points", "prompt", "formula", "choices")
STAGES = ("opened", "blind", "preopen", "postopen")


def _require(condition):
    if not condition:
        raise ValueError("C editorial HOLD: check private revisions, frame and review")


def _text(x):
    return isinstance(x, str) and x.strip()


def _sha(x):
    return isinstance(x, str) and re.fullmatch("[a-f0-9]{64}", x) and int(x, 16)


def _raw(data):
    return sha256(data).hexdigest()


def _json(data):
    wrapped = strict_loads(b'{"payload":' + data + b"}")
    _require(len(wrapped) == 1)
    return wrapped["payload"]


def _take(record, fields):
    return {k: record[k] for k in fields}


def projection(opened):
    """Allowlist only visible fields, never the key, feedback, plan, OCR or solution diagram."""
    out = []
    for q in opened:
        row = q["row"]
        projected = _take(row, ("number", "stem", "figure"))
        projected["parts"] = []
        for p in row["parts"]:
            item = _take(p, PART)
            _require(all(isinstance(item[k], str) for k in ("number", "prompt", "formula")))
            _require(type(item["points"]) is int and item["points"] > 0)
            _require(isinstance(p["columns"], list) and all(map(_text, p["columns"])))
            item["choices"] = [_take(c, ("id", "text", "math", "cells")) for c in p["choices"]]
            for c in item["choices"]:
                _require(all(isinstance(c[k], str) for k in ("id", "text", "math")))
                _require(isinstance(c["cells"], list) and all(map(_text, c["cells"])))
            projected["parts"].append(item)
        _require(type(row["number"]) is int and isinstance(row["stem"], str)
                 and isinstance(row["figure"], str) and all(_text(q[k]) for k in VISIBLE[:3])
                 and (q["day"] is None or isinstance(q["day"], str)))
        out.append(dict(_take(q, VISIBLE), row=projected))
    _require(out and len(out) == len({q["id"] for q in out}))
    return canonical(out) + b"\n"


def _frame(ledger):
    rules = ledger["rules"]
    sitting = Sitting.model_validate_json(canonical(_take(rules, ("year", "term", "profile"))))
    _require(ledger["delivery"] == "HOLD" and ledger["sitting"] == rules["sitting"]
             and ledger["method"] == "written" and _sha(ledger["packet_hash"])
             and sitting.matches_profile()
             and sitting.profile.rules_state == "recorded-topic-and-scoring"
             and digest(sitting.rules()) == digest(rules) == ledger["rules_hash"]
             and all(_sha(ledger[k]) for k in ("db_sha256", "paper_sha256", "answer_sha256"))
             and len(rules["slots"]) == len(ledger["slots"]))
    for a, b in zip(ledger["slots"], rules["slots"], strict=True):
        _require(str(a["number"]) == b["number"] and
                 all(digest(a[k]) == digest(b[k]) for k in ("group", "section", "points")))
    return rules


def _tie_source(q, ledger):
    rules, s, n = _frame(ledger), q["source"], q["row"]["number"]
    profile = rules["profile"]
    _require(1 <= n <= len(rules["slots"]) and rules["sitting"] == q["sitting"]
             and q["subject"] == profile["subject"] and _sha(q["occurrence"])
             and q["source_paper"] == ledger["paper_sha256"] and s["rule"] == ledger["rules_hash"]
             and s["answers"] == ledger["answer_sha256"] and s["catalog"] == ledger["db_sha256"]
             and s["day"] == profile["legal_reference_day"]
             and s["comparison"] == "all-options-reviewed" and _sha(s["paperRender"])
             and _sha(s["keyRender"]) and type(s["answerPage"]) is int and s["answerPage"] >= 1)
    slot = ledger["slots"][n-1]
    _require(s["pages"] and s["pages"] == slot["paper_pages"]
             and all(type(i) is int and i >= 1 for i in s["pages"])
             and slot["delivery"] == "HOLD"
             and slot["editorial_pin"] == digest([ledger["packet_hash"], n, slot["candidates"]]))
    _require(len(s["official"]) == len(slot["points"])
             and all(type(x) is int and 1 <= x <= 5 for x in s["official"]))
    if "paperOnly" in s:
        # An unusable candidate stays visible in the original ledger. The
        # substitute is a separate visual witness, not a promotion of that row.
        visual = s["paperOnly"]
        _require(slot["status"] in {"ambiguous-period-or-section", "competing",
                                    "structure-review", "key-order-review", "position-only"}
                 and slot["candidates"] and s["ref"] is None
                 and q["occurrence"] == slot["editorial_pin"] == visual["editorialPin"]
                 and q["topic"].startswith(q["subject"] + ":") and _text(s["topicReason"])
                 and s["printed"] == [] and s["permutation"] == []
                 and _text(visual["reason"]) and _text(visual["reviewer"])
                 and visual["checked"] == ["source", "all-options", "figures-or-na", "answer-table"]
                 and date.fromisoformat(visual["date"]) >= date.fromisoformat(profile["session"]))
    elif slot["status"] == "official-overlay":
        # No invented DB candidate. S2's separately pinned visual supplement
        # supplies the occurrence; a distinct assessment must provide the topic.
        _require(not slot["candidates"] and slot["visual"] and s["ref"] is None
                 and q["occurrence"] == slot["editorial_pin"] and q["topic"].startswith(q["subject"] + ":")
                 and _text(s["topicReason"]) and s["printed"] == [] and s["permutation"] == [])
    else:
        _require(slot["status"] in {"position-only", "key-order-review"}
                 and len(slot["candidates"]) == 1)
        ref, = slot["candidates"]
        _require(not any(ref.get(k) for k in ("competing", "part", "ambiguous"))
                 and digest(s["ref"]) == digest(_take(ref, ("item", "revision", "ordinal", "hash")))
                 and _sha(ref["item"]) and _sha(ref["hash"])
                 and ref["occurrence_hash"] == q["occurrence"]
                 and ref["section"] == slot["section"] and ref["number"] == n
                 and q["topic"] == q["subject"] + ":" + ref["topic"])
        # Paper position -> printed database option position. No silent key substitution.
        for key, printed, perm in zip(s["official"], s["printed"], s["permutation"], strict=True):
            _require(type(printed) is int and all(type(i) is int for i in perm)
                     and sorted(perm) == [1, 2, 3, 4, 5] and perm[key-1] == printed)
    if q["subject"] == "law":
        _require(date.fromisoformat(s["day"]) <= date.fromisoformat(profile["session"])
                 and date.fromisoformat(q["day"]).isoformat() == q["day"])
        if q["change"] == "law" or s["lawStatus"] != "equipment-only":
            _require(s["lawStatus"] == "reviewed" and _sha(s["originalLaw"])
                     and _sha(s["targetLaw"]) and _text(s["exceptions"]))
    else:
        _require(q["day"] is None and s["lawStatus"] == "n/a" and q["change"] != "law")
    return slot


def _item(q, view, ledger, review, checked):
    slot = _tie_source(q, ledger)
    if "paperOnly" in q["source"]:
        _require(checked["paperOnlySha256"] == digest(q["source"]["paperOnly"]))
    row, plan = q["row"], q["plan"]
    _require(set(row) == {"number", "stem", "figure", "solution_figure", "parts"}
             and isinstance(row["solution_figure"], str)
             and type(q["revision"]) is int and q["revision"] > 0 and _text(q["skill"])
             and q["change"] in CHANGES and plan["difficulty"] in ("uncalibrated", "estimated")
             and all(_text(plan[k]) for k in ("reason", "conditions", "method"))
             and isinstance(plan["secondary"], list) and all(map(_text, plan["secondary"]))
             and plan["diagram"] == ("reviewed" if row["figure"] or row["solution_figure"] else "none"))
    _require(checked["openedHash"] == digest(q) and checked["visibleHash"] == digest(view)
             and checked["sourcePages"] == q["source"]["pages"]
             and checked["originalOptionsMapping"] == q["source"]["permutation"]
             and checked["sourceQuestionURL"] == ledger["rules"]["profile"]["paper_url"]
             and checked["sourceAnswerURL"] == ledger["rules"]["profile"]["answers_url"]
             and checked["optionsChecked"] == 5 * len(slot["points"]))
    _require(review["blindHash"] == digest(view) and review["figHash"] == _raw(row["figure"].encode())
             and review["holds"] == [] and checked["holds"] == [] and checked["verdict"] == "MATCH"
             and set(checked["checks"]) >= CHECKS)
    flags = []
    parts = zip(row["parts"], view["row"]["parts"], slot["points"], review["parts"],
                review["indices"], plan["units"], plan["rounding"], plan["dependencies"], strict=True)
    for i, (p, shown, points, proof, choice, unit, rounding, deps) in enumerate(parts):
        _require(set(p) - {"correct", "lines", "rationales", "teaching"} == set(PART)
                 and type(p["points"]) is int and p["points"] == points
                 and p["number"] == ("" if slot["section"] == "A" else ("(a)", "(b)")[i])
                 and _text(p["prompt"]) and _text(unit) and _text(rounding)
                 and isinstance(deps, list) and all(type(j) is int and 1 <= j <= i for j in deps)
                 and len(deps) == len(set(deps)) and proof["visiblePartSha256"] == digest(shown)
                 and p["choices"] == shown["choices"] and proof["unique"] is True
                 and all(type(k) is int for k in (p["correct"], proof["choice"], choice))
                 and 1 <= choice <= 5 and p["correct"] == proof["choice"] == choice
                 and digest(proof["option_verdicts"]) == digest([j == choice for j in range(1, 6)])
                 and _text(proof["method"]) and isinstance(p["lines"], list) and p["lines"]
                 and all(map(_text, p["lines"])))
        for texts in (p["rationales"], proof["judgements"]):
            _require(isinstance(texts, list) and len(texts) == 5 and all(map(_text, texts)))
        if q["subject"] == "law":
            _require(_text(p["teaching"]["basis"]) and p["teaching"]["referenceDay"] == q["day"])
        report = _screen(p, row["figure"])
        _require(not report["errors"])
        flags.extend(report["warnings"])
    return flags


def _screen(part, figure):
    labels, ids = [], []
    for choice in part["choices"]:
        _require(len(choice["cells"]) == len(part["columns"]))
        labels.append(("／".join(choice["cells"]) if part["columns"] else choice["text"]) + choice["math"])
        ids.append(choice["id"])
    return inspect_choices(labels, mode="C", correct=part["correct"], ids=ids, figure=figure)


def _save(path, data):
    """Publish immutable bytes atomically, or resume only if identical."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            _require(not path.is_symlink() and path.is_file() and path.read_bytes() == data)
    finally:
        Path(tmp.name).unlink()


def _validated(ledgers, packets, pins):
    """Bytes and externally retained SHA-256 pins; no supplied code is executed."""
    values = {**packets, **ledgers}
    _require(set(packets) == set(STAGES) and not set(packets).intersection(ledgers)
             and set(values) == set(pins) and all(_raw(v) == pins[k] for k, v in values.items()))
    opened, blind, pre, post = [_json(packets[k]) for k in STAGES]
    reviewer, ids = pre["reviewer"], {q["id"] for q in opened}
    _require(projection(opened) == packets["blind"] and _text(reviewer) and reviewer == post["reviewer"]
             and pre["blindSha256"] == pins["blind"] and pre["indexOrigin"] == 1
             and post["blindReceiptSha256"] == pins["preopen"] and post["openedSha256"] == pins["opened"]
             and set(pre["byId"]) == set(post["byId"]) == ids)
    parsed = {k: _json(v) for k, v in ledgers.items()}
    sessions = {q["sitting"] for q in opened}
    _require(set(ledgers) == sessions | {name + ".packet" for name in sessions})
    for name in sessions:
        ledger, packet = parsed[name], parsed[name + ".packet"]
        _require(digest(packet) == ledger["packet_hash"] and name == packet["sitting"]
                 and packet["rules_hash"] == digest(packet["rules"]) == ledger["rules_hash"]
                 and packet["paper_sha256"] == ledger["paper_sha256"]
                 and packet["answer_sha256"] == ledger["answer_sha256"]
                 and packet["catalog"] == ledger["db_sha256"]
                 and packet["corrections"] == "none-found-in-listing")
    held = []
    for q, visible in zip(opened, blind, strict=True):
        ident, sitting = q["id"], q["sitting"]
        _require(_text(q["author"]) and q["author"].strip().casefold() != reviewer.strip().casefold())
        flags = _item(q, visible, parsed[sitting], pre["byId"][ident], post["byId"][ident])
        packet, n = parsed[sitting + ".packet"], q["row"]["number"]
        transcription = packet["rows"][n-1]
        _require(q["source"]["answerPage"] in packet["key_pages"]
                 and str(transcription["number"]) == str(n)
                 and transcription["paper_pages"] == q["source"]["pages"]
                 and digest(transcription["positions"]) == digest(q["source"]["official"]))
        witness = dict(schema="c-slot-proof-v1", delivery="HOLD", pins=pins, draft=q, flags=flags)
        held.append(witness)
    return held


def reconcile(ledgers, packets, pins, dest):
    held = _validated(ledgers, packets, pins)
    values = {**packets, **ledgers}
    # Publish after validation. A partial filesystem failure is safe to replay.
    for k, data in values.items():
        _save(dest / "evidence" / pins[k], data)
    for witness in held:
        q = witness["draft"]
        _save(dest / "evidence" / digest(witness), canonical(witness))
        _save(dest / "slots" / digest([q["sitting"], q["id"], q["revision"]]),
              canonical({"evidence": digest(witness), "delivery": "HOLD"}))
    return [digest(w) for w in held]


def read_witness(dest, proof, batches):
    """Verify the files, including the blinded batch. Cache only within this operation."""
    def read(key):
        _require(_sha(key))
        path = dest / "evidence" / key
        _require(not path.is_symlink())
        data = path.read_bytes()
        _require(_raw(data) == key)
        return data
    record = _json(read(proof))
    pins = record["pins"]
    batch = digest(pins)
    if batch not in batches:
        packets = {k: read(pins[k]) for k in STAGES}
        ledgers = {k: read(v) for k, v in pins.items() if k not in STAGES}
        batches[batch] = {digest(w) for w in _validated(ledgers, packets, pins)}
    _require(proof in batches[batch])
    _require(record["schema"] == "c-slot-proof-v1" and record["delivery"] == "HOLD")
    return record, _json(read(pins[record["draft"]["sitting"]]))


def compare_transcript(packet, data, pin):
    """Require independent re-entry of the full keyed table, not a score or PDF hash alone.

    The operator is responsible for obtaining the second read independently.
    This comparison cannot attest who read an image, or that both reads are true.
    """
    _require(_raw(data) == pin)
    observed = _json(data)
    expected = _take(packet, ("sitting", "answer_sha256", "key_pages"))
    expected["rows"] = [_take(r, ("number", "positions")) for r in packet["rows"]]
    _require(digest(expected) == digest(observed)
             and len(expected["rows"]) == len(packet["rules"]["slots"]))
    for row, slot in zip(expected["rows"], packet["rules"]["slots"], strict=True):
        _require(row["number"] == slot["number"] and type(row["positions"]) is list
                 and len(row["positions"]) == len(slot["points"])
                 and all(type(p) is int and 1 <= p <= 5 for p in row["positions"]))


def assemble(dest, proofs, revision, *, set_id=None, transcript=None):
    """One externally selected reviewed variant per complete slot. Not an admission."""
    _require(proofs and type(revision) is int and 0 < revision < 2**53)
    _require(set_id is None or isinstance(set_id, str) and re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", set_id))
    _require(transcript is None if set_id is None else _sha(transcript))
    items, rules, occurrences = {}, None, set()
    batches = {}
    for proof in proofs:
        record, ledger = read_witness(dest, proof, batches)
        _require(record["flags"] == [])
        q = record["draft"]
        original = _frame(ledger)
        if rules is None:
            rules = dict(original, profile=dict(original["profile"], legal_reference_day=q["day"]))
            source_day = q["source"]["day"]
            source_pin = record["pins"][q["sitting"]]
            if set_id is not None:
                name = rules["sitting"]
                path = dest / (name.replace(":", "-") + ".transcript.json")
                _require(not path.is_symlink())
                data = path.read_bytes()
                key = record["pins"][name + ".packet"]
                src = dest / "evidence" / key
                original_packet = src.read_bytes()
                _require(_raw(original_packet) == key and not src.is_symlink())
                compare_transcript(_json(original_packet), data, transcript)
                _save(dest / "evidence" / transcript, data)
        _require(record["pins"][q["sitting"]] == source_pin and q["day"] == rules["profile"]["legal_reference_day"]
                 and q["sitting"] == rules["sitting"] and q["occurrence"] not in occurrences)
        occurrences.add(q["occurrence"])
        n = str(q["row"]["number"])
        _require(n not in items)
        items[n] = dict(_take(q, VISIBLE + DETAILS), evidence=proof, row=q["row"])
    _require(set(items) == {s["number"] for s in rules["slots"]}
             and len({x["id"] for x in items.values()}) == len(items))
    pkg = dict(schema="c-sitting-v1", revision=revision, rules=rules, sourceDay=source_day,
               frameSha=digest(rules), items=[items[s["number"]] for s in rules["slots"]])
    key = [rules["sitting"], revision]
    if set_id is not None:
        pkg.update(schema="c-sitting-v2", set_id=set_id, keyTranscriptSha256=transcript)
        key.insert(1, set_id)
    _save(dest / "pending" / digest(key), canonical(pkg))
    return pkg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("blind", "check", "package"))
    parser.add_argument("private", type=Path)
    parser.add_argument("request", type=Path, help="Private request JSON, separately pinned by operator")
    parser.add_argument("pin", help="Trusted SHA-256 for the exact request bytes")
    args = parser.parse_args()
    try:
        raw = args.request.read_bytes()
        _require(_raw(raw) == args.pin)
        r = strict_loads(raw)
        root = args.private
        if args.action == "blind":
            opened = (root / "opened.json").read_bytes()
            _require(_raw(opened) == r["opened"])
            blind = projection(_json(opened))
            _save(root / "blind.json", blind)
            print("Blind projection:", _raw(blind))
        elif args.action == "check":
            packets = {k: (root / (k + ".json")).read_bytes() for k in STAGES}
            ledgers = {}
            for name in set(r) - set(STAGES):
                session = name.removesuffix(".packet")
                _require(re.fullmatch("(theory|power|law):[0-9]{4}:(first|second|annual)", session))
                suffix = ".ledger.json" if session == name else ".packet.json"
                ledgers[name] = (root / (session.replace(":", "-") + suffix)).read_bytes()
            keys = reconcile(ledgers, packets, r, root)
            _save(root / "results" / args.pin, canonical({"proofs": keys, "delivery": "HOLD"}))
            print("Independent comparison only, delivery HOLD. Slots:", len(keys))
        else:
            _require(set(r) == {"proofs", "revision"} or
                     (set(r) == {"proofs", "revision", "set_id", "transcript"} and r["set_id"] is not None))
            pkg = assemble(root, r["proofs"], r["revision"], set_id=r.get("set_id"),
                           transcript=r.get("transcript"))
            print("Pending external admission, delivery HOLD:", digest(pkg))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
        raise SystemExit("HOLD: invalid or incomplete private C inputs / revision conflict") from None


if __name__ == "__main__":
    main()
