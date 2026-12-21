"""Local NB08/NB08A blind comparison and *preview only* merge.

Run `prepare` first; give only --blind to the reviewer. Never give the
reviewer --mapping, source artifacts, logs from generation, or any model
metadata. All inputs/outputs contain study data and stay in private storage.
`merge-preview` only writes a new, non-releasable review artifact.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import unicodedata


_INPUT = "nb08a.input.v1"
_LEGACY = "nb08.explanation-drafts.v1"
_CANDIDATES = "nb08a.candidates.v1"
_GATES = "nb08a.gates.v1"
_BLIND = "nb08a.blind.v1"
_MAPPING = "nb08a.blind-map.v1"
_REVIEW = "nb08a.blind-review.v1"
_PREVIEW = "nb08a.merge-preview.v1"

_SHA = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[A-Za-z0-9_.:@+/()-]{1,180}\Z")
_REVIEW_ID = re.compile(r"[0-9a-f]{32}\Z")
_FILE_LIMIT = 64 * 1024 * 1024
_SIDES = ("A", "B")
_CORRECTNESS = ("answer", "formula_units", "distractor_alignment")
_PRESENTATION = ("beginner_tab", "exam_tab")


class ComparisonError(ValueError):
    """A static error code only; messages never contain a private row or path."""


def _must(condition, code):
    if not condition:
        raise ComparisonError(code)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _digest(obj):
    return _sha(_canonical(obj))


def _strict(raw):
    def pairs(seq):
        obj = {}
        for k, v in seq:
            _must(k not in obj, "DUPLICATE_JSON_KEY")
            obj[k] = v
        return obj

    def constant(_):
        raise ComparisonError("NONFINITE_JSON")

    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
        # Also reject overflowed exponents and unpaired surrogate escapes.
        _canonical(obj)
    except ComparisonError:
        raise
    except (ValueError, RecursionError) as exc:
        raise ComparisonError("INVALID_JSON") from exc
    return obj


def _keys(obj, fields):
    return type(obj) is dict and set(obj) == set(fields)


def _norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).split())


def _text(s):
    return isinstance(s, str) and bool(s.strip()) and "\x00" not in s


def _scalar_match(value, expected):
    return value is None if expected is None else _text(value) and _norm(value) == _norm(expected)


def _bound_sha(value):
    return isinstance(value, str) and bool(_SHA.fullmatch(value))


def _table(rows):
    _must(isinstance(rows, list) and bool(rows), "INVALID_ROWS")
    out = {}
    for row in rows:
        _must(type(row) is dict and isinstance(row.get("id"), str)
              and _ID.fullmatch(row["id"]) and row["id"] not in out, "INVALID_OR_DUPLICATE_ID")
        out[row["id"]] = row
    return out


def _check_source(row):
    key = row.get("answer_index")
    choices = row.get("choices")
    unit = row.get("reference_unit", row.get("unit_target"))
    # NB08 stores an empty source unit for dimensionless values but null in its draft.
    unit = None if unit == "" else unit
    value = row.get("reference_value")
    _must(row.get("subject") in ("theory", "power") and row.get("kind") in ("calculation", "knowledge")
          and type(key) is int and 0 <= key < 5
          and isinstance(choices, list) and len(choices) == 5 and all(_text(c) for c in choices)
          and len({_norm(c) for c in choices}) == 5 and _text(row.get("stem"))
          and (unit is None or _text(unit)) and (value is None or _text(value)), "INVALID_FROZEN_SOURCE")
    return {"kind": row["kind"], "stem": row["stem"], "choices": choices, "answer_index": key,
            "reference_result": value, "reported_unit": unit}


def _blind_draft(draft, source):
    akeys = ("why_this_rule", "steps", "unit_and_sign_pitfalls")
    bkeys = ("first_look", "fast_steps", "verification", "choice_explanations")
    fields = ("tab_a_beginner", "tab_b_exam", "related_formulas", "quality_checks",
              "source_answer_index", "source_answer_choice", "reference_result", "reported_unit")
    _must(_keys(draft, fields), "INVALID_DRAFT")
    key = source["answer_index"]
    _must(type(draft["source_answer_index"]) is int and draft["source_answer_index"] == key
          and _scalar_match(draft["source_answer_choice"], source["choices"][key])
          and _scalar_match(draft["reference_result"], source["reference_result"])
          and _scalar_match(draft["reported_unit"], source["reported_unit"]), "DRAFT_ALTERS_FROZEN_FIELDS")
    a, b = draft["tab_a_beginner"], draft["tab_b_exam"]
    _must(_keys(a, akeys) and _keys(b, bkeys), "INVALID_DRAFT_TABS")

    def texts(items, minimum=1):
        return isinstance(items, list) and len(items) >= minimum and all(_text(x) for x in items)

    _must(_text(a["why_this_rule"]) and texts(a["steps"], 1 if source["kind"] == "knowledge" else 2)
          and texts(a["unit_and_sign_pitfalls"]) and _text(b["first_look"]) and texts(b["fast_steps"])
          and _text(b["verification"]) and texts(draft["related_formulas"]), "INCOMPLETE_DRAFT_TABS")
    _must(_norm(a["why_this_rule"]) != _norm(b["first_look"])
          and [_norm(x) for x in a["steps"]] != [_norm(x) for x in b["fast_steps"]], "DUPLICATED_DRAFT_TABS")
    opts = b["choice_explanations"]
    _must(isinstance(opts, list) and len(opts) == 5, "INCOMPLETE_DRAFT_EXPLANATIONS")
    for i, opt in enumerate(opts):
        _must(_keys(opt, ("index", "is_correct", "reason", "correction"))
              and type(opt["index"]) is int and opt["index"] == i
              and opt["is_correct"] is (i == key) and _text(opt["reason"])
              and (opt["correction"] is None if i == key else _text(opt["correction"])),
              "MISALIGNED_DRAFT_EXPLANATION")
    _must(len({_norm(opt["reason"]) for opt in opts}) == 5, "DUPLICATED_DRAFT_EXPLANATION")
    # Assembly is an allowlist. Never expose model/runtime/source/provenance,
    # confidence, original scores, candidate gate status, or the pairing key.
    return {"tab_a_beginner": a, "tab_b_exam": b, "related_formulas": draft["related_formulas"]}


def _bundle(source_raw, legacy_raw, candidates_raw, gates_raw):
    source, legacy, candidates, gates = map(_strict, (source_raw, legacy_raw, candidates_raw, gates_raw))
    for obj, schema in zip((source, legacy, candidates, gates), (_INPUT, _LEGACY, _CANDIDATES, _GATES)):
        _must(type(obj) is dict and obj.get("schema") == schema, "WRONG_ARTIFACT_SCHEMA")
    _must(legacy.get("track") == "A" and legacy.get("auto_apply_prohibited") is True,
          "NOT_LEGACY_TRACK_A")
    pins = {"source_sha256": _sha(source_raw), "legacy_sha256": _sha(legacy_raw),
            "candidates_sha256": _sha(candidates_raw), "gates_sha256": _sha(gates_raw)}
    _must(candidates.get("input_sha256") == gates.get("input_sha256") == pins["source_sha256"]
          and gates.get("candidates_sha256") == pins["candidates_sha256"], "ARTIFACT_PIN_MISMATCH")
    src, old, new, gate = (_table(source.get("rows")), _table(legacy.get("entries")),
                          _table(candidates.get("entries")), _table(gates.get("entries")))
    _must(len(src) == 20 and src.keys() == new.keys() == gate.keys()
          and src.keys() <= old.keys(), "FROZEN_ID_SET_MISMATCH")
    shown = {}
    single = {}
    merge_eligible = set()
    for key, s in src.items():
        context = _check_source(s)
        l, n, g = old[key], new[key], gate[key]
        s_sha = _digest(s)
        _must(l.get("input_sha256") == n.get("input_sha256") == g.get("input_sha256") == s_sha
              and l.get("subject") == n.get("subject") == s.get("subject"), "FROZEN_ROW_MISMATCH")
        _must(l.get("entry_sha256") == _digest({k:v for k, v in l.items() if k != "entry_sha256"}),
              "LEGACY_JOURNAL_PIN_MISMATCH")
        _must(l.get("status") in ("HOLD", "DRAFT_REVIEW_REQUIRED")
              and (l.get("draft") is None if l["status"] == "HOLD" else type(l.get("draft")) is dict),
              "LEGACY_ROW_STATE_INVALID")
        _must(isinstance(g.get("errors"), list) and all(_text(err) for err in g["errors"])
              and ((g.get("status") == "PASSED" and not g["errors"] and type(n.get("draft")) is dict)
                   or (g.get("status") == "HUMAN_REVIEW_ONLY" and g["errors"]
                       and type(n.get("draft")) is dict)
                   or g.get("status") == "HOLD"), "DETERMINISTIC_GATE_STATE_INVALID")
        if s.get("hold") or key.endswith("opamp_noninv:iin") or g["status"] == "HOLD":
            continue
        if l["status"] == "HOLD":
            single[key] = (context, _blind_draft(n["draft"], context))
            continue
        pair = (_blind_draft(l["draft"], context), _blind_draft(n["draft"], context))
        if pair[0] != pair[1]:
            shown[key] = (context, pair)
            if g["status"] == "PASSED":
                merge_eligible.add(key)
    return pins, src, {k: old[k] for k in src}, new, shown, merge_eligible, single


def _build_blind(mapping_records, shown, single_records, single):
    seen = set()
    review_rows = []
    for route in mapping_records:
        _must(_keys(route, ("id", "review_id", "candidate_side")) and isinstance(route["id"], str)
              and route["id"] in shown
              and isinstance(route["review_id"], str) and _REVIEW_ID.fullmatch(route["review_id"])
              and route["review_id"] not in seen and route["candidate_side"] in _SIDES,
              "INVALID_PRIVATE_PAIRING")
        seen.add(route["review_id"])
        context, pair = shown[route["id"]]
        drafts = {side: pair[int(side == route["candidate_side"])] for side in _SIDES}
        review_rows.append({"review_id": route["review_id"], "source": context, "drafts": drafts})
    _must(len(review_rows) == len(shown) == len({row["id"] for row in mapping_records}),
          "MISSING_OR_DUPLICATE_PAIRING")
    single_rows = []
    for route in single_records:
        _must(_keys(route, ("id", "review_id")) and isinstance(route["id"], str)
              and route["id"] in single and isinstance(route["review_id"], str)
              and _REVIEW_ID.fullmatch(route["review_id"]) and route["review_id"] not in seen,
              "INVALID_PRIVATE_SINGLE")
        seen.add(route["review_id"])
        source, draft = single[route["id"]]
        single_rows.append({"review_id": route["review_id"], "source": source, "draft": draft})
    _must(len(single_rows) == len(single) == len({row["id"] for row in single_records}),
          "MISSING_OR_DUPLICATE_SINGLE")
    return {"schema": _BLIND, "private_review_only": True,
            "review_schema": _REVIEW,
            "instructions": "問題と五肢の正答は固定です。書き手を推定せず、A/Bの解説だけを同じ基準で検証してください。",
            "rubric": {"correctness_pass_fail": list(_CORRECTNESS), "presentation_scores_1_to_5": list(_PRESENTATION),
                       "winner": ["A", "B", "TIE", "NOT_EVALUATED"],
                       "criteria": {
                           "answer": "解説の結論・符号・向き・選択肢番号が固定の正答と一致する。",
                           "formula_units": "使う式・途中計算・単位換算と最終結果がすべて正しい。",
                           "distractor_alignment": "五肢を各肢に対応させ、正答の理由と全誤肢の誤り・訂正を具体的に説明する。",
                           "beginner_tab": "なぜその式を選ぶかと途中式・単位を追いやすい（1〜5点）。",
                           "exam_tab": "初動・短い手順・検算が実戦的で、初学者タブのコピーではない（1〜5点）。",
                       },
                       "adoption_threshold": {"all_correctness_checks_pass": True,
                                              "minimum_per_tab": 3,
                                              "no_lower_tab_score": True, "at_least_one_higher_tab_score": True},
                       "review_format": {"schema": _REVIEW, "blind_sha256": "<sha256 of the exact blind file>",
                          "entries": [{"review_id":"<opaque review_id>", "winner":"A | B | TIE | NOT_EVALUATED",
                             "scores": {"A": {"answer":"PASS", "formula_units":"PASS", "distractor_alignment":"PASS",
                                               "beginner_tab":4, "exam_tab":4},
                                        "B": {"answer":"PASS", "formula_units":"PASS", "distractor_alignment":"PASS",
                                               "beginner_tab":4, "exam_tab":4}}}]}},
            "entries": review_rows, "one_sided_review_only": single_rows,
            "one_sided_note": "比較相手のない下書きです。採点を記録しても差し替え・HOLD解除の対象にはなりません。"}


def prepare(source_raw, legacy_raw, candidates_raw, gates_raw):
    """Return the two separate documents. No side effects."""
    pins, _, _, _, shown, _, single = _bundle(source_raw, legacy_raw, candidates_raw, gates_raw)
    order = sorted(shown)
    random = secrets.SystemRandom()
    random.shuffle(order)
    records = [{"id": k, "review_id": secrets.token_hex(16),
                "candidate_side": random.choice(_SIDES)} for k in order]
    single_order = sorted(single)
    random.shuffle(single_order)
    singles = [{"id": k, "review_id": secrets.token_hex(16)} for k in single_order]
    blind = _build_blind(records, shown, singles, single)
    return blind, {"schema": _MAPPING, **pins, "blind_sha256": _sha(_encoded(blind)),
                   "entries": records, "one_sided": singles}


def _encoded(obj):
    return _canonical(obj) + b"\n"


def _decisions(review_raw, review_sha256, blind_sha, mapping):
    _must(_bound_sha(review_sha256) and _sha(review_raw) == review_sha256, "REVIEW_PIN_MISMATCH")
    review = _strict(review_raw)
    _must(_keys(review, ("schema", "blind_sha256", "entries")) and review["schema"] == _REVIEW
          and review["blind_sha256"] == blind_sha and isinstance(review["entries"], list), "WRONG_REVIEW_PACKET")
    routes = {r["review_id"]: r for r in mapping}
    verdicts = {}
    seen = set()
    for r in review["entries"]:
        _must(type(r) is dict and isinstance(r.get("review_id"), str) and r["review_id"] in routes
              and r["review_id"] not in seen and r.get("winner") in (*_SIDES, "TIE", "NOT_EVALUATED"),
              "INVALID_OR_DUPLICATE_REVIEW_ENTRY")
        review_id, winner = r["review_id"], r["winner"]
        seen.add(review_id)
        route = routes[review_id]
        if winner == "NOT_EVALUATED" and _keys(r, ("review_id", "winner")):
            continue
        _must(_keys(r, ("review_id", "winner", "scores")) and _keys(r["scores"], _SIDES),
              "INVALID_REVIEW_RUBRIC")
        for score in r["scores"].values():
            _must(_keys(score, (*_CORRECTNESS, *_PRESENTATION))
                  and all(score[k] in ("PASS", "FAIL") for k in _CORRECTNESS)
                  and all(type(score[k]) is int and 1 <= score[k] <= 5 for k in _PRESENTATION),
                  "INVALID_REVIEW_RUBRIC")
        if winner != route["candidate_side"]:
            continue
        candidate = r["scores"][winner]
        legacy = r["scores"]["B" if winner == "A" else "A"]
        if (all(candidate[k] == "PASS" for k in _CORRECTNESS)
                and all(candidate[k] >= max(3, legacy[k]) for k in _PRESENTATION)
                and any(candidate[k] > legacy[k] for k in _PRESENTATION)):
            verdicts[route["id"]] = review_id
    return verdicts


def merge_preview(source_raw, legacy_raw, candidates_raw, gates_raw,
                  blind_raw, mapping_raw, review_raw, *, review_sha256):
    """Build non-publishable replacements for winning, fully verified rows only."""
    pins, src, old, new, shown, merge_eligible, single = _bundle(source_raw, legacy_raw, candidates_raw, gates_raw)
    mapping = _strict(mapping_raw)
    _must(_keys(mapping, ("schema", *pins, "blind_sha256", "entries", "one_sided"))
          and mapping["schema"] == _MAPPING and isinstance(mapping["entries"], list)
          and isinstance(mapping["one_sided"], list)
          and all(mapping[k] == v for k, v in pins.items())
          and mapping["blind_sha256"] == _sha(blind_raw), "PAIRING_ARTIFACT_PIN_MISMATCH")
    _must(blind_raw == _encoded(_build_blind(mapping["entries"], shown, mapping["one_sided"], single)), "BLIND_PACKET_CONTENT_MISMATCH")
    verdicts = _decisions(review_raw, review_sha256, mapping["blind_sha256"], mapping["entries"])
    rows = []
    for item_id, source in src.items():
        legacy = old[item_id]
        hold = bool(source.get("hold") or item_id.endswith("opamp_noninv:iin") or legacy["status"] == "HOLD")
        winner = item_id in verdicts and item_id in merge_eligible and not hold
        record = {"id": item_id, "input_sha256": legacy["input_sha256"], "subject": source["subject"],
                  "status": "HOLD" if hold else "DRAFT_REVIEW_REQUIRED",
                  "selection": "KEEP_HOLD" if hold else "CANDIDATE_PREVIEW" if winner else "LEGACY",
                  "legacy_entry_sha256": legacy["entry_sha256"]}
        if not hold:
            record["draft"] = new[item_id]["draft"] if winner else legacy["draft"]
        else:
            record["reason"] = legacy.get("reason") if legacy["status"] == "HOLD" else "UNCHANGED_EXISTING_HOLD"
        rows.append(record)
    return {"schema": _PREVIEW, "preview_only": True, "auto_apply_prohibited": True,
            **pins, "blind_sha256": mapping["blind_sha256"], "mapping_sha256": _sha(mapping_raw),
            "review_sha256": review_sha256, "selection_counts": dict(Counter(r["selection"] for r in rows)),
            "entries": rows}


def _read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        _must(stat.S_ISREG(os.fstat(f.fileno()).st_mode), "INPUT_NOT_A_REGULAR_FILE")
        data = f.read(_FILE_LIMIT + 1)
        _must(len(data) <= _FILE_LIMIT, "INPUT_TOO_LARGE")
        return data


def _write_new(path, document):
    payload = _encoded(document)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "merge-preview"):
        tool = sub.add_parser(name)
        for flag in ("source", "legacy", "candidates", "gates", "blind", "mapping"):
            tool.add_argument("--" + flag, type=Path, required=True)
        if name == "merge-preview":
            tool.add_argument("--review", type=Path, required=True)
            tool.add_argument("--review-sha256", required=True)
            tool.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        files = tuple(_read(getattr(args, k)) for k in ("source", "legacy", "candidates", "gates"))
        if args.cmd == "prepare":
            _must(args.blind.resolve() != args.mapping.resolve()
                  and not os.path.lexists(args.blind) and not os.path.lexists(args.mapping),
                  "OUTPUT_MUST_BE_TWO_NEW_DISTINCT_FILES")
            blind, mapping = prepare(*files)
            _write_new(args.mapping, mapping)
            _write_new(args.blind, blind)
            summary = {"review_pairs": len(blind["entries"]), "review_single_only": len(blind["one_sided_review_only"]),
                       "unpaired_kept": 20 - len(blind["entries"])}
        else:
            preview = merge_preview(*files, _read(args.blind), _read(args.mapping), _read(args.review),
                                    review_sha256=args.review_sha256)
            _write_new(args.output, preview)
            summary = preview["selection_counts"]
    except ComparisonError as exc:
        print("HOLD: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, RecursionError):
        # Do not echo private filenames or untrusted JSON exception details.
        print("HOLD: INVALID_ARTIFACT_OR_OUTPUT_PATH", file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
