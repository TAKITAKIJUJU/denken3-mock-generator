"""Isolated law fragments. Synthetic authorities are never official LegalVersion records.

Only the shape (time, sections and points) comes from the recorded profile. The
dates, case rules, measurements and papers below are fictional. All paths, even
a locally consistent one, stay on HOLD. No signing, source DB or network access.
"""
from copy import deepcopy
from datetime import date
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
from random import Random
import re
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field

from .audit import audit_key
from .choices import normalized, numeric_issue, shown_number
from .exam import VerifiedItem, public_item
from .exam_session import SessionProfile
from .knowledge.legal import egov_article
from .knowledge.logic import Bindings, ProofUnavailable, Signature, Truth, prove
from .knowledge.models import (Atom, Citation, Contract, Evidence, LegalContext, LegalVersion,
                               Period, Ref, Transition)
from .knowledge.workflow import Registry, artifact
from .law_fixed import PROFILE as SHAPE
from .models import Choice, Item, Part, canonical, digest, hashes
from .session_ledger import Sitting
from .theory.concepts import conjunction

PROFILE = SessionProfile(
    id="synthetic-law-upper", revision=1, subject="law", session=date(2099, 8, 31),
    legal_reference_day=date(2099, 4, 1), minutes=SHAPE.minutes, a=SHAPE.a,
    required_b=SHAPE.required_b, optional_b=SHAPE.optional_b, rules_state="provisional",
    paper_url="urn:synthetic:law:paper", answers_url="urn:synthetic:law:key")
RULES = Sitting(year=2099, term="first", profile=PROFILE).rules()
CONTEXT = LegalContext(exam_date=PROFILE.session, legal_basis_date=PROFILE.legal_reference_day)
VERSION = "law-synthetic-1"
NO_STATUTE = "指定した運転条件だけで受電電力量の収支を求める。法定の容量・基準値や設置義務を仮定しない。"
SCOPE = {
    "法令系": "架空規定の対象・ただし書・附則のみ。実条文の適用判断は保留。",
    "技術基準・解釈系": "架空の解釈例と否定・組合せのみ。実省令・解釈・告示は未照合。",
    "電気施設管理": "合成の負荷調整・蓄電運用のみ。法令依存計算は保留。",
    "B問題": "合成の施設管理B親子で形式のみ。付録Bの原典・年度別配点とは未照合。",
}


class Hold(ValueError):
    """Never map a missing fact, solver cutoff or failed check to a false option."""


class ProofHold(ProofUnavailable, Hold):
    """Keep the Law HOLD interface and the cross-subject proof status."""


def _require(condition, reason):
    if not condition:
        raise Hold(reason)


def _context(profile, context):
    _require(isinstance(context, LegalContext) and isinstance(profile, SessionProfile)
             and profile.subject == "law" and profile.legal_reference_day is not None
             and context.exam_date == profile.session
             and context.legal_basis_date == profile.legal_reference_day <= context.exam_date,
             "missing or inconsistent legal basis")


def official_preflight(profile: SessionProfile, context: LegalContext, evidence: Evidence,
                       version: LegalVersion, content: bytes, *, expected_revision: str,
                       expected_locator: str, expected_sha256: str, evidence_ref: Ref, role: str):
    """Local structural inspection only; never infer approved meaning from IDs/bytes.

    This does not register anything. Official text, policy cutoff and transition
    interpretation still need separate, independent review even after this check.
    """
    _context(profile, context)
    evidence = Evidence.model_validate(evidence)
    version = LegalVersion.model_validate(version)
    day = context.legal_basis_date
    _require(evidence.origin == version.authority and evidence.sha256 == expected_sha256
             and version.official_revision_id == expected_revision
             and version.citation.evidence == evidence_ref and version.citation.locator == expected_locator
             and expected_locator.strip() and version.article.strip() and version.instrument_id.strip()
             and expected_revision.strip(),
             "unbound official version")
    evidence.check_bytes(content)
    _require(version.enforced_on and version.effective and version.effective.includes(day)
             and version.promulgated_on <= version.enforced_on <= day <= evidence.retrieved_on,
             "unconfirmed temporal coverage")
    if version.authority == "egov-v2":
        _require(role == "legislation", "wrong authority role")
        provision = expected_locator.partition(":")[0]
        parsed = egov_article(evidence, evidence_ref, content, version.article, provision=provision)
        _require(all(getattr(parsed, name) == getattr(version, name) for name in (
            "instrument_id", "official_revision_id", "promulgated_on", "instrument_promulgated_on",
            "enforced_on", "citation")), "e-Gov metadata differs")
    else:
        host = urlsplit(evidence.url).hostname
        _require(role in ("interpretation", "notice") and (host == "meti.go.jp" or host.endswith(".meti.go.jp"))
                 and version.issued_on and version.issued_on <= day, "unbound ministry material")
    _require(version.exception_status != "unverified", "exceptions unknown")
    return {"status": "HOLD", "role": role, "sha256": evidence.sha256,
            "unverified": ["authenticity", "meaning", "basis-policy", "exceptions", "transitions",
                           "specialist", "rights"]}


class FixtureRule(Contract):
    channel: Literal["synthetic"]
    mode: Literal["C", "D"]
    citation: Citation
    promulgated: date
    enforced: date
    coverage: Period
    checked: date
    threshold_w: int = Field(gt=0, le=10000)
    text: str
    exception_known: bool
    transition: Transition


def fixture(mode):
    _require(mode in ("C", "D"), "unknown mode")
    c = mode == "C"
    ref = Ref(id="synthetic-register" if c else "synthetic-guidance", revision=1)
    threshold = 120 if c else 160
    clause = "架空規定甲・登録対象" if c else "架空の解釈例乙・重点点検対象（義務ではない）"
    text = (f"【架空・実法令ではない】{clause}：定格{threshold} W{'以上' if c else '超'}の装置。"
            "ただし試作機を除く。附則：2099年6月末までは旧型も除く。")
    return FixtureRule(channel="synthetic", mode=mode, citation=Citation(evidence=ref, locator=clause),
                       promulgated=date(2098, 10, 1), enforced=date(2099, 1, 1),
                       coverage=Period(start=date(2099, 1, 1), end=date(2100, 1, 1)),
                       checked=date(2099, 8, 1), threshold_w=threshold, text=text, exception_known=True,
                       transition=Transition(period=Period(start=date(2099, 1, 1), end=date(2099, 7, 1)),
                                             condition={"op": "bool", "name": "legacy"},
                                             description="旧型の経過措置",
                                             citation=Citation(evidence=ref, locator="架空附則")))


def _gate(mode, rule, profile, context):
    _context(profile, context)
    _require(isinstance(rule, FixtureRule), "ID alone is not an authority")
    rule = FixtureRule.model_validate(rule)
    day = context.legal_basis_date
    _require(rule.promulgated <= rule.enforced <= rule.coverage.start <= day <= rule.checked
             and rule.coverage.includes(day), "rule not in force")
    _require(rule.exception_known, "exception unknown")
    _require(rule == fixture(mode) and profile == PROFILE, "stale or mixed rule/session")


def _atom(rule, day):
    """Formal interpretation, not the authoring predicate or an approval."""
    conditions = [
        {"op": "ge" if rule.mode == "C" else "gt",
         "left": {"kind": "variable", "name": "rated"},
         "right": {"kind": "quantity", "unit": "W", "value": str(rule.threshold_w)}},
        {"op": "not", "argument": {"op": "bool", "name": "prototype"}},
    ]
    if rule.transition.period.includes(day):
        conditions.append({"op": "not", "argument": rule.transition.condition.model_dump()})
    # Exceptions here determine the statement's truth, not an out-of-scope
    # solver input. The only external domain restriction is positive power.
    return Atom(origin="synthetic", author="fixture", effective=rule.coverage,
                citations=[rule.citation, rule.transition.citation],
                signature=Signature(numbers={"rated": "W"}, booleans=["prototype", "legacy"]),
                conditions=[{"op": "gt", "left": {"kind": "variable", "name": "rated"},
                             "right": {"kind": "quantity", "unit": "W", "value": "0"}}],
                rule={"type": "numeric_rule", "description": "架空例の判定（除外・附則を内包）",
                      "proposition": conjunction(conditions)}, exception_status="verified_none")


def bind_fixture(registry, rule):
    """Use the existing provenance DAG without counterfeiting an official channel."""
    _gate(rule.mode, rule, PROFILE, CONTEXT)
    data = canonical(rule.model_dump(mode="json"))
    evidence = Evidence(origin="synthetic", title=rule.citation.locator, sha256=sha256(data).hexdigest())
    source = rule.citation.evidence
    ref = Ref(id=f"atom-{source.id}", revision=source.revision)
    registry.register_evidence(source, evidence, content=data)
    registry.register_atom(ref, _atom(rule, CONTEXT.legal_basis_date))
    return ref


def _verdict(atom, bindings, *, timeout_ms=250, resource_limit=100000):
    result = prove(atom.signature, atom.conditions, atom.rule.proposition, bindings,
                   timeout_ms=timeout_ms, resource_limit=resource_limit)
    if result.truth == Truth.UNKNOWN:
        raise ProofHold(result.diagnostic)
    _require(set(bindings.booleans) == set(atom.signature.booleans)
             and set(bindings.numbers) == set(atom.signature.numbers), "unknown case fields")
    return Truth(result.truth)


PROMPTS = {
    "C": "対象に該当する装置はどれか。",
    "D": "「2台とも対象外である」とする説明が誤っている組はどれか。",
}
CASE = re.compile(r"([1-9][0-9]{0,4}) W・(試作|量産)・(旧型|新型)")


def _parse_case(text):
    match = CASE.fullmatch(text)
    _require(match, "unknown device or exception")
    power, kind, vintage = match.groups()
    return Bindings(numbers={"rated": power}, booleans={"prototype": kind == "試作", "legacy": vintage == "旧型"})


def _knowledge(mode, index):
    rule = fixture(mode)
    threshold = rule.threshold_w
    step = index + 1
    # Cases are explicit finite domains; no inference about omitted devices.
    qualifying = (threshold + (step if mode == "D" or index % 2 else 0), False, False)
    excluded = [(threshold-step, False, False), (threshold+step, True, False),
                (threshold+2*step, False, True), (threshold, True, True)]
    if mode == "C":
        groups = [(case,) for case in [qualifying, *excluded]]
    else:
        # Five distinct pairs. Avoid a single unpaired device standing out
        # purely because it is the only case not repeated elsewhere.
        groups = [(qualifying, (threshold, False, True)),
                  ((threshold, False, False), (threshold+3*step, False, True)),
                  (excluded[0], (threshold+4*step, True, False)),
                  ((threshold+3*step, True, False), (threshold-2*step, False, False)),
                  ((threshold+step, True, True), (threshold-3*step, False, False))]
    options = []
    for group in groups:
        texts, reasons = [], []
        for watts, prototype, legacy in group:
            texts.append(f"{watts} W・{'試作' if prototype else '量産'}・{'旧型' if legacy else '新型'}")
            if prototype:
                reasons.append("試作のため除外")
            elif legacy:
                reasons.append("旧型のため附則で除外")
            elif watts < threshold or (mode == "D" and watts == threshold):
                reasons.append("定格が対象範囲に届かない")
            else:
                reasons.append("定格条件を満たし除外なし")
        options.append(("／".join(texts), "、".join(reasons) + "。"))
    return rule.text + f"基準日：{CONTEXT.legal_basis_date}。", options


def _check_knowledge(item, rule, profile, context):
    _gate(rule.mode, rule, profile, context)
    atom = _atom(rule, context.legal_basis_date)
    part, = item.parts
    _require(part.prompt == PROMPTS[rule.mode] and item.law_refs == [rule.citation.evidence.id]
             and item.stem == rule.text + f"基準日：{context.legal_basis_date}。", "polarity or evidence")
    negative = part.prompt == PROMPTS["D"]
    rows = []
    for option in part.choices:
        cases = option.text.split("／") if option.text else []
        _require(len(cases) == (2 if negative else 1), "quantifier scope")
        results = [_verdict(atom, _parse_case(case)) for case in cases]
        truth = results[0] if not negative else results[0].negate().conjunction(results[1].negate())
        rows.append({"id": option.id, "devices": results, "statement": truth,
                     "answers_prompt": truth == (Truth.FALSE if negative else Truth.TRUE)})
    _require([row["id"] for row in rows if row["answers_prompt"]] == [part.answer],
             "nonunique or wrong truth selection")
    return {"choices": rows, "basis": rule.model_dump(mode="json"), "predicate": atom.model_dump(mode="json"),
            "expert_review": "unverified"}


LOAD = "【合成】毎日、昼の{} hは{} W、残りの夜間は{} Wを一定に受電する。"
TAIL = {
    "C": "昼だけ一律に負荷を減らし、1日平均を{} Wにする。",
    "D": "蓄電池を夜は一定の{} Wで充電し、昼は一定の出力で放電する。"
         "往復効率{} %、1日ごとに残量は元に戻り、容量・出力は十分とする。",
}
# Independent display reader: do not consume generation parameters or answers.
LOAD_PATTERN = re.compile(r"【合成】毎日、昼の([0-9]{1,2}) hは([0-9]{1,5}) W、残りの夜間は([0-9]{1,5}) Wを一定に受電する。")
SCENARIOS = {
    "C": re.compile(r"昼だけ一律に負荷を減らし、1日平均を([0-9]{1,5}) Wにする。"),
    "D": re.compile(r"蓄電池を夜は一定の([0-9]{1,5}) Wで充電し、昼は一定の出力で放電する。"
                    r"往復効率([0-9]{1,3}) %、1日ごとに残量は元に戻り、容量・出力は十分とする。"),
}


def _facility(mode, index):
    if mode == "C":
        h = (4, 6, 8, 16, 18)[index]
        low, high, cut = 240, 840, 120 + 24*index
        average = (high*h + low*(24-h)) // 24
        target = average - cut*h // 24
        delta = average - target
        stem = LOAD.format(h, high, low) + TAIL[mode].format(target)
        a = ("削減前の1日平均受電電力", [
            "昼夜の長さが違うので、電力ではなく電力量を足して24時間で割る。",
            f"夜は24−{h}＝{24-h} h。({high}×{h}＋{low}×{24-h}) Wh÷24 h＝{average} W。"],
            [(average, "1日の電力量を時間で割った値。"), ((high+low)//2, "昼夜を同じ長さとみなした。"),
             (high+low-average, "昼と夜の時間を入れ替えた。"), (high*h//24, "夜の消費を無視した。"),
             (high, "最大値と平均値を取り違えた。")])
        b = ("目標を満たすため昼に削減する電力（aの結果を使用）", [
            f"1日の削減量は({average}−{target}) W×24 h＝{delta*24} Wh。",
            f"削減できるのは昼だけなので、{delta*24} Wh÷{h} h＝{cut} W。夜はそのまま。"],
            [(cut, "減らす時間帯だけで必要量を負担する。"), (delta, "24時間ずっと減らす場合。"),
             (delta*24//(24-h), "夜間の長さで割った。"), (high-target, "昼の電力を目標平均まで落とした。"),
             (high-cut, "削減した後に残る昼の電力。")])
    else:
        h, low = 8, 300
        charge, efficiency = 60*(index+1), 80 if index <= 2 else 90
        high = low + (2 if index % 2 else 4)*charge
        out = charge*(24-h)*efficiency // (100*h)
        day, night = high-out, low+charge
        stem = LOAD.format(h, high, low) + TAIL[mode].format(charge, efficiency)
        a = ("蓄電池が昼に負荷に供給する電力", [
            f"夜の入力は{charge} W×{24-h} h。往復効率は電力量に一度だけ掛ける。",
            f"昼の出力は{charge}×{24-h}×({efficiency}÷100)÷{h}＝{out} W。"],
            [(out, "放電時間で割った平均値が一定出力。"), (charge, "充電電力をそのまま転記した。"),
             (charge*2, "損失を無視した。"), (out//2, "充放電時間を等しいとみなした。"),
             (out//4, "時間比を逆に掛けた。")])
        b = ("蓄電池導入後の最大受電電力（aの結果を使用）", [
            f"昼は放電分を引き{high}−{out}＝{day} W、夜は充電分を足し{low}＋{charge}＝{night} W。",
            f"最大になる時間帯は変わり得る。両方を比べ、大きい方の{max(day, night)} Wを選ぶ。"],
            [(max(day, night), "二つの時間帯の大きい方。"), (min(day, night), "小さい方を選んだ。"),
             (high, "導入前の最大値を使った。"), (high+out, "昼の放電を消費とみなした。"),
             (low, "夜だけを見て充電負荷も無視した。")])
    return stem, (a, b)


def _solve_display(mode, stem):
    match = LOAD_PATTERN.match(stem)
    _require(match, "load or unit")
    h, high, low = map(int, match.groups())
    tail = SCENARIOS[mode].fullmatch(stem[match.end():])
    _require(tail and 0 < h < 24 and high > low > 0, "physical domain")
    if mode == "C":
        target = int(tail[1])
        # Constant base load plus daytime increment. Invert the target
        # directly, rather than using the author's average-to-reduction route.
        base = low + F(h, 24)*(high-low)
        new_day = F(24*target - low*(24-h), h)
        _require(0 < new_day < high, "infeasible demand reduction")
        return base, high-new_day
    charge, eta = map(int, tail.groups())
    _require(charge > 0 and 0 < eta < 100, "storage constraints")
    incoming = charge*(24-h)
    loss = F(incoming*(100-eta), 100)
    day = F(high*h - incoming + loss, h)
    _require(day > 0, "reverse power")
    return high-day, max(day, low+charge)


def _check_facility(item, mode):
    _require(not item.law_refs and item.parts[1].depends_on == item.parts[0].id, "statute or dependence")
    rows = []
    for part, exact in zip(item.parts, _solve_display(mode, item.stem), strict=True):
        # Only exact displayed integer fixtures; no unmodelled rounding or substitution in (b).
        _require(part.mode == "exact" and part.unit == "W" and part.expected is not None,
                 "unit or precision")
        values = {c.id: normalized(shown_number(c, part.places, part.significant), c.unit, "W")
                  for c in part.choices}
        _require(len(set(values.values())) == 5 and [k for k, v in values.items() if v == exact] == [part.answer]
                 and F(part.expected) == exact and not numeric_issue(part), "independent displayed value mismatch")
        rows.append({"watts": str(exact), "choices_watts": {k: str(v) for k, v in values.items()}})
    return {"independent": rows, "statute_not_applicable": NO_STATUTE}


def generate(mode, route, seed, *, source=False):
    _require(type(seed) is int and 0 <= seed < 2**32 and type(source) is bool and mode in ("C", "D")
             and route in ("knowledge", "facility") and (not source or mode == "C"), "request")
    slot = (0 if route == "knowledge" else len(PROFILE.a)) + int(mode == "D")
    points = RULES["slots"][slot]["points"]
    index = 0 if source else 1 + seed % 4
    ident = f"synthetic-law-{mode.lower()}-{route}" + ("-source" if source else "")
    rng = Random(f"{ident}:{seed}")
    knowledge = route == "knowledge"
    if knowledge:
        stem, options = _knowledge(mode, index)
        steps = ["基準日は附則適用中。旧型と試作を先に外し、定格の境界を確認する。",
                 "「以上」は境界を含む。" if mode == "C" else
                 "「超」は境界を含まない。どちらか1台でも対象なら『2台とも対象外』は誤り。"]
        targets = [(PROMPTS[mode], steps, options)]
        objective = "境界・例外・経過措置" if mode == "C" else "例外と有限集合の全称命題の否定"
        topic = "statutes" if mode == "C" else "standards"
    else:
        stem, targets = _facility(mode, index)
        objective = "時間加重平均と削減量の逆算" if mode == "C" else "蓄電損失・時間帯別ピークの再評価"
        topic = "facility"
    parts = []
    for n, ((prompt, steps, options), award) in enumerate(zip(targets, points, strict=True)):
        choices = []
        for i, (value, reason) in enumerate(options):
            fields = {"text": value} if knowledge else {
                "value": str(value), "unit": "W", "model_id": f"error-{i}" if i else None}
            choices.append(Choice(id="k-" + digest([ident, seed, n, i])[:12], rationale=reason, **fields))
        answer = choices[0].id
        rng.shuffle(choices)
        parts.append(Part(id="b" if n else "a", prompt=prompt, explanation=steps, choices=choices,
                          answer=answer, points=award, depends_on="a" if n else None,
                          expected=None if knowledge else str(options[0][0]), unit=None if knowledge else "W",
                          places=0))
    return Item(id=ident, subject="law", family=ident.removesuffix("-source"), recipe=ident.removesuffix("-source"),
                recipe_version=VERSION, seed=seed, kind="law" if knowledge else "numeric", topic=topic,
                objective=objective, section="A" if knowledge else "B", stem=stem, parts=parts,
                source_refs=["isolated-synthetic"], law_refs=[fixture(mode).citation.evidence.id] if knowledge else [])


def verify_fragment(item, mode, route, seed, *, authority=None, profile=PROFILE, context=CONTEXT, source=False):
    """Never consult a supplied key to solve. Exact regeneration also binds prompts and reasons."""
    item = Item.model_validate(item.model_dump())
    expected = generate(mode, route, seed, source=source)
    _context(profile, context)
    _require(profile == PROFILE and context == CONTEXT and item.section == expected.section, "session mismatch")
    if route == "knowledge":
        _gate(mode, authority, profile, context)
        proof = _check_knowledge(item, authority, profile, context)
    else:
        _require(authority is None, "unexpected law dependency")
        proof = _check_facility(item, mode)
    _require(item == expected, "recipe, content, reason or points changed")
    return proof


def law_packs(seed=0):
    """Private pair: four representative fragments, not a deliverable exam sitting."""
    blind, review = [], []
    with TemporaryDirectory() as path:
        registry = Registry(Path(path) / "fiction.sqlite3")
        for mode in ("C", "D"):
            rule = fixture(mode)
            atom_ref = bind_fixture(registry, rule)
            for route in ("knowledge", "facility"):
                authority = rule if route == "knowledge" else None
                item = generate(mode, route, seed)
                proof = verify_fragment(item, mode, route, seed, authority=authority)
                if authority:
                    for choice, row in zip(item.parts[0].choices, proof["choices"], strict=True):
                        for case, truth in zip(choice.text.split("／"), row["devices"], strict=True):
                            test = registry.evaluate(atom_ref, _parse_case(case), day=CONTEXT.legal_basis_date)
                            _require(test["knowledge_status"] == "pending"
                                     and test["checks"][-1]["truth"] == truth, "authority DAG mismatch")
                origin = None
                if mode == "C":
                    original = generate(mode, route, 0, source=True)
                    verify_fragment(original, mode, route, 0, authority=authority, source=True)
                    _require(original.objective == item.objective and original.family == item.family and
                             [p.points for p in original.parts] == [p.points for p in item.parts] and
                             {c.text or c.value for c in original.parts[0].choices} !=
                             {c.text or c.value for c in item.parts[0].choices}, "no change or skill drift")
                    origin = digest(original.model_dump(mode="json"))
                components = hashes(item, ["", ""], RULES)
                slot = (0 if route == "knowledge" else len(PROFILE.a)) + int(mode == "D")
                inputs = {"mode": mode, "route": route, "source_sha256": origin,
                          "slot": deepcopy(RULES["slots"][slot]), "seed": seed,
                          "source_seed": 0 if origin else None,
                          "source_revision": original.revision if origin else None,
                          "rules_sha256": digest(RULES), "version": VERSION, "components": components,
                          "logic_sha256": artifact("logic-verifier").sha256,
                          "quality_sha256": artifact("quality-gates").sha256,
                          "recipe_checker_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
                          "proof_sha256": digest(proof), "audit_key": audit_key(components)}
                key = digest(inputs)
                view = public_item(VerifiedItem(item, {"figure": ""}))
                blind.append({"key": key, "question": view})
                review.append({"key": key, "inputs": inputs, "item": item.model_dump(mode="json"), "proof": proof})
    return ({"synthetic": True, "questions": blind},
            {"synthetic": True, "status": "HOLD", "rules": deepcopy(RULES), "fragments": review})


def law_summary(seed=0):
    blind, review = law_packs(seed)
    modes = [r["inputs"]["mode"] for r in review["fragments"]]
    return {"subject": "law", "seed": seed, "synthetic": True, "minutes": PROFILE.minutes,
            "total_slots": len(RULES["slots"]), "optional_b": len(PROFILE.optional_b),
            "synthetic_C_slots": modes.count("C"), "synthetic_D_fragments": modes.count("D"),
            "complete_papers": 0,
            "real_verified": 0, "expert": "HOLD", "rights": "HOLD", "release": "HOLD",
            "domains": dict(SCOPE), "blind_sha256": digest(blind), "review_sha256": digest(review)}
