"""Full-size, fictional Law C/D fixtures for isolated offline review only.

The R7 upper profile is used solely for format. No synthetic rule is an official
authority, no entry here is a production candidate, and no solve is approval.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from typing import Literal

from .audit import audit_key
from .circuits import SVG
from .exam import ENV, VerifiedItem, public_item, trusted
from .law_fixed import PROFILE as RECORDED
from .models import Item, digest, duplicate_signature, hashes
from .display_choices import numeric_draft, position_review, projection_checks
from .phase3_law import (PROFILE, Hold, _require, fixture, generate, verify_fragment)
from .phase3b_law_cases import CASES, authority, check_case, generate_case
from .phase3b_law_numeric import REG, check_numeric, diagram, numeric, read_parameters
from .session_ledger import Sitting

FORMAT = {
    "reference_profile": RECORDED.id,
    "reference_revision": RECORDED.revision,
    "basis": "2025-04-01",
    "paper_sha256": "51aeb8f1cbfe8e6d3667c2848a3d9fccff40a967f48aafc292fa13a13a6efbb0",
    "key_file_sha256": "76fd3715ed487d19a56b387fb402de20ee09474e9fa55b0413f9037b96af06c9",
    "minutes_evidence": "recorded-profile",
    "content": "synthetic-only",
}
TOPICS = {"statutes": "法令系", "standards": "技術基準・解釈系", "facility": "電気施設管理", "b": "B問題"}
VERSION = "law-second-pass-1"
MODES = ("C", "D")


@dataclass(frozen=True)
class Block:
    number: int
    item: Item
    svg: str
    source_hash: str | None
    link: Literal["linked", "independent", "single"]
    legal_scope: Literal["fictional", "none", "fictional-b-only"]


def _profile(profile):
    _require(profile.id == "law-r7-upper" and profile.revision == 2 and
             profile.subject == "law" and profile.session == date(2025, 8, 31) and
             profile.rules_state == "recorded-topic-and-scoring" and
             profile.a == (6,)*10 and profile.required_b == ((6, 7), (6, 7), (7, 7))
             and not profile.optional_b and profile.maximum == 100 and profile.minutes == 65
             and profile.targets == profile.graded_targets == 16, "invalid reference format")
    _require((PROFILE.minutes, PROFILE.a, PROFILE.required_b, PROFILE.optional_b) ==
             (profile.minutes, profile.a, profile.required_b, ()), "synthetic shape differs")
    return Sitting(year=2099, term="first", profile=PROFILE).rules()


def _seed(mode, seed):
    _require(mode in MODES and type(seed) is int and 0 <= seed < 2**31, "invalid request")


def _slot(mode, n, seed, *, source=False):
    if n in (1, 11):
        route = "knowledge" if n == 1 else "facility"
        item = generate(mode, route, seed, source=source)
    elif n <= 10:
        item = generate_case(mode, n, seed, source=source)
    else:
        item = numeric(mode, n, seed, source=source)
    svg = diagram(mode, read_parameters(mode, n, item)) if n == 12 else ""
    link = "single" if n <= 10 else ("independent" if n == 12 else "linked")
    scope = "fictional" if n <= 10 else ("fictional-b-only" if n == 13 else "none")
    return Block(n, item, svg, None, link, scope)


def _origin(block):
    return digest({"source_revision": VERSION, "block": block.number,
                   "source": block.item.model_dump(mode="json"), "diagram": block.svg,
                   "link": block.link, "scope": block.legal_scope, "reference": FORMAT})


def stage(mode, seed=0):
    _seed(mode, seed)
    blocks = []
    for n in range(1, 14):
        produced = _slot(mode, n, seed)
        origin = _origin(_slot("C", n, 0, source=True)) if mode == "C" else None
        blocks.append(Block(n, produced.item, produced.svg, origin, produced.link, produced.legal_scope))
    return tuple(blocks)


def _proof(block, mode, seed, *, source=False):
    item, n = block.item, block.number
    if n in (1, 11):
        return verify_fragment(item, mode, "knowledge" if n == 1 else "facility", seed,
                               authority=fixture(mode) if n == 1 else None, source=source)
    if n <= 10:
        return check_case(item, mode, n, authority(mode, n))
    proof = check_numeric(mode, n, item, block.svg)
    if n == 13:
        proof["rule"] = {"instrument": "fictional-training-only", "table": mode, "revision": 2 if mode == "D" else 1,
                         "provision_sha256": digest(REG[mode]), "publication": "2098-11-01",
                         "enforced": "2099-01-01", "end_exclusive": "2100-01-01",
                         "basis": PROFILE.legal_reference_day.isoformat(),
                         "transition": "none", "other_exception": "none"}
    return proof


def _compare(block, mode):
    if mode == "D":
        _require(block.source_hash is None, "D must not disguise a C reference")
        return None
    source = _slot("C", block.number, 0, source=True)
    _require(block.source_hash == _origin(source), "unbound synthetic C reference")
    a, b = source.item, block.item
    _require((a.subject, a.topic, a.family, a.recipe, a.recipe_version, a.objective, a.section,
              [(p.points,p.depends_on) for p in a.parts]) ==
             (b.subject, b.topic, b.family, b.recipe, b.recipe_version, b.objective, b.section,
              [(p.points,p.depends_on) for p in b.parts]), "changed skill or allocation")
    _require(duplicate_signature(a) != duplicate_signature(b) and
             all({(v.text,v.value) for v in p.choices} != {(v.text,v.value) for v in q.choices}
                 for p, q in zip(a.parts, b.parts, strict=True)), "unchanged C block or target")
    if block.number == 12:
        _require(block.svg != source.svg, "original diagram reused")
    proof = _proof(source, mode, 0, source=True)
    return {"revision": VERSION, "seed": 0, "hash": block.source_hash, "proof": digest(proof),
            "axes": ["facts", "claims"] if block.number < 11 else ["measurements", "choices"],
            "source": a.model_dump(mode="json"), "figure": source.svg}


def _proxy(block):
    n = block.number
    if n < 11:
        branches = 2 if n == 1 else 3
        return {"skill": "rule", "conditions": branches, "calculation": False,
                "estimated_seconds": 190 if n == 1 else 205, "display": "cases" if n > 1 else "text",
                "risk": "inline fictional rule; recall demand not calibrated"}
    return {"skill": "balance" if n != 13 else "boundary", "conditions": int(n == 13),
            "calculation": True, "estimated_seconds": {11: 390, 12: 350, 13: 485}[n],
            "display": "measurement-chart" if block.svg else "text",
            "risk": "wording, arithmetic load and distractors require blind evaluation"}


def _checker():
    files = ("phase3b_law.py", "phase3b_law_cases.py", "phase3b_law_numeric.py", "phase3_law.py",
             "choices.py", "knowledge/logic.py", "law_fixed.py")
    root = Path(__file__).resolve().parent
    return {name: sha256((root/name).read_bytes()).hexdigest() for name in files}


def check_frame(mode, blocks, seed=0, *, reference=RECORDED):
    """Check ordered mandatory B items, same-point swaps and joint stem identity.

    The linked numeric result in (b) is solved from the unrounded (a), NOT
    from the candidate's chosen answer. Separate scoring remains mandatory.
    """
    _seed(mode, seed)
    rules = _profile(reference)
    _require(len(blocks) == len(rules["slots"]) == 13 and
             all(isinstance(b, Block) and type(b.number) is int for b in blocks) and
             [b.number for b in blocks] == list(range(1,14)), "missing or reordered block")
    ids = [b.item.id for b in blocks]
    _require(len(set(ids)) == len({b.item.family for b in blocks}) ==
             len({duplicate_signature(b.item) for b in blocks}) == 13, "duplicate item or family")
    _require(set(b.item.topic for b in blocks) == set(TOPICS), "missing topic")
    reviews, positions = [], []
    deps = _checker()
    for block, slot in zip(blocks, rules["slots"], strict=True):
        n = block.number
        item = Item.model_validate(block.item.model_dump())
        _require(item.subject == "law" and item.section == slot["section"] and slot["group"] is None
                 and [p.points for p in item.parts] == slot["points"], "point allocation or section")
        _require(all([bool(p.explanation) and all(c.rationale.strip() for c in p.choices)
                      for p in item.parts]), "missing education record")
        expected = _slot(mode, n, seed)
        _require(item.id == expected.item.id and block.link == expected.link
                 and block.legal_scope == expected.legal_scope, "slot or dependency mismatch")
        proof = _proof(block, mode, seed)
        _require(item == expected.item and block.svg == expected.svg,
                 "regeneration differs: prompt, diagram, solution or dependencies")
        source = _compare(block, mode)
        components = hashes(item, [block.svg, ""], rules)
        positions += [next(i for i,c in enumerate(p.choices, 1) if c.id == p.answer) for p in item.parts]
        inputs = {"components": components, "slot": slot, "revision": VERSION, "mode": mode, "seed": seed,
                  "dependencies": deps, "source": block.source_hash, "proof": digest(proof),
                  "standard": digest(FORMAT), "rules": digest(rules), "audit_key": audit_key(components)}
        reviews.append({"receipt": digest(inputs), "inputs": inputs, "proof": proof, "source": source,
                        "link": block.link, "legal_scope": block.legal_scope, "figure": block.svg,
                        "demand": _proxy(block)})
    _require(len(positions) == 16 and sum(p.points for b in blocks for p in b.item.parts) == 100,
             "incomplete mandatory scoring path")
    warnings = []
    if any(n >= 4 and n*5 > len(positions)*2 for n in Counter(positions).values()):
        warnings.append("W_ANSWER_POSITION_CONCENTRATION")
    if any(len(list(g)) >= 3 for _, g in groupby(positions)):
        warnings.append("W_ANSWER_POSITION_RUN")
    return {"status": "HOLD", "synthetic": True, "scope": mode, "seed": seed,
            "rules": rules, "reference": deepcopy(FORMAT), "items": [b.item.model_dump(mode="json") for b in blocks],
            "reviews": reviews, "warnings": warnings,
            "difficulty": {"calibrated": False, "estimated_seconds": sum(r["demand"]["estimated_seconds"] for r in reviews)},
            "score_path": {"marks": 100, "mandatory": 16, "optional": 0, "independent_credit": True}}


def score(mode, blocks, selections, seed=0):
    """Local synthetic audit only; keys are (number, part.id), not a student's answer history."""
    check_frame(mode, blocks, seed)
    expected = {(b.number,p.id): p for b in blocks for p in b.item.parts}
    _require(isinstance(selections,dict) and set(selections) <= expected.keys(), "unknown scoring key")
    _require(all(v in {c.id for c in expected[k].choices} for k,v in selections.items()),
             "unknown choice")
    return sum(expected[k].points for k,v in selections.items() if v == expected[k].answer)


def law_packs(seed=0, *, ordered=False):
    # Raw stage()/check_frame() remain reproducible seed-control fixtures.
    # The job adapter requests a new display revision, not a mutation of
    # those previously measured fixtures or of any source/registry object.
    blind = {"papers": {}, "synthetic": True}
    expert = {"papers": {}, "status": "HOLD", "synthetic": True, "approvals": 0}
    for mode in MODES:
        blocks = stage(mode, seed)
        review = check_frame(mode, blocks, seed)
        rows, positions, diagnostics = [], [], []
        for b, r in zip(blocks, review["reviews"], strict=True):
            item = numeric_draft(b.item) if ordered and mode == "D" else b.item
            view = public_item(VerifiedItem(item, {"figure": b.svg}))
            if ordered:
                diagnostics.extend(projection_checks(item, view, mode))
                positions.extend(next(i for i, c in enumerate(p.choices, 1) if c.id == p.answer)
                                 for p in item.parts)
            if ordered and mode == "D":
                # Underlying solve proofs are keyed by stable ID, never ordinal.
                review["items"][b.number-1] = item.model_dump(mode="json")
                pins = hashes(item, [b.svg, ""], review["rules"])
                r["inputs"].update(pre_order_receipt=r["receipt"], display_policy="numeric-asc-v1",
                                   components=pins, audit_key=audit_key(pins), rendered=digest(view))
                r["receipt"] = digest(r["inputs"])
            rows.append({**view, "number": str(b.number), "hash": r["receipt"],
                         "points": [p.points for p in item.parts]})
        if ordered:
            review["display_checks"] = diagnostics
            review["warnings"] = position_review(positions)["warnings"]
        blind["papers"][mode] = rows
        expert["papers"][mode] = review
    return blind, expert


def law_html(blind, mode):
    _require(mode in MODES and blind.get("synthetic") is True, "unknown projection")
    questions = deepcopy(blind["papers"][mode])
    _require(len(questions) == 13 and [q["number"] for q in questions] == [str(n) for n in range(1,14)],
             "incomplete blind view")
    for question in questions:
        question["figure"] = trusted(question["figure"], SVG, "svg")
        question["number"] = "問" + question["number"] + "（" + "＋".join(map(str, question["points"])) + "点）"
    html = ENV.get_template("blind.html.j2").render(questions=questions)
    # Passive, offline examiner copy. No scoring scripts, form values or solutions.
    return (html.replace("<h1>独立監査用</h1>", "<h1>法規・合成" + mode +
                         "（審査用）</h1><p>65分・全問必答・100点。すべて架空の規定。実法令の学習用ではありません。</p>")
            .replace("<table>", "<table data-law-part>").replace("<ol>", "<ol data-law-part>")
            .replace("</style>", "table{table-layout:fixed;font-size:.95rem}th,td{padding:.2rem;overflow-wrap:anywhere}"
                     "tr>:first-child{width:2.3rem}svg{display:block;margin:auto}</style>"))


def law_summary(seed=0, *, ordered=False):
    blind, expert = law_packs(seed, ordered=ordered)
    return _law_summary(seed, blind, expert)


def _law_summary(seed, blind, expert):
    """Project a just-verified pack without regenerating it."""
    return {"subject": "law", "seed": seed, "synthetic": True, "only_fictional_rules": True,
            "minutes": 65, "complete_papers": 2, "domains": list(TOPICS.values()),
            "frames": {mode: {"slots": len(paper["items"]), "targets": paper["score_path"]["mandatory"],
                              "points": paper["score_path"]["marks"], "warnings": paper["warnings"],
                              "topics": dict(Counter(TOPICS[it["topic"]] for it in paper["items"])),
                              "estimated_seconds": paper["difficulty"]["estimated_seconds"]}
                       for mode, paper in expert["papers"].items()},
            "real_verified": 0, "calibrated": False, "expert": "HOLD", "rights": "HOLD", "release": "HOLD",
            "blind_sha256": digest(blind), "review_sha256": digest(expert)}
