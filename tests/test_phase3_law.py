"""Entirely synthetic. No network, real exam content, sign-offs or publication."""
from datetime import date, timedelta
from hashlib import sha256
import json

import pytest

from denken3 import phase3_law as law
from denken3.exam_session import THEORY
from denken3.knowledge.logic import Bindings, Result, Truth
from denken3.knowledge.models import Citation, Evidence, LegalVersion, Period, Ref
from denken3.knowledge.workflow import Registry
from denken3.models import canonical, digest
from denken3.verify import verify


def test_replay_separation_and_law_sitting():
    blind, review = law.law_packs(1)
    summary = law.law_summary(1)
    assert (digest(blind), digest(review)) == (summary["blind_sha256"], summary["review_sha256"])
    assert (summary["minutes"], summary["total_slots"], summary["optional_b"]) == (65, 13, 0)
    assert summary["complete_papers"] == summary["real_verified"] == 0
    assert summary["synthetic_C_slots"] == summary["synthetic_D_fragments"] == 2
    assert len(summary["domains"]) == 4
    assert summary["release"] == summary["expert"] == summary["rights"] == review["status"] == "HOLD"
    assert len(review["fragments"]) == len(blind["questions"]) == 4
    assert len({q["key"] for q in blind["questions"]}) == 4
    assert all(f'"{key}"' not in json.dumps(blind)
               for key in ["answer", "expected", "rationale", "explanation", "proof", "model_id", "seed", "inputs"])
    for question, row in zip(blind["questions"], review["fragments"], strict=True):
        assert question["key"] == row["key"] == digest(row["inputs"])
        assert row["inputs"]["proof_sha256"] == digest(row["proof"])
        assert (row["inputs"]["mode"] == "C") == bool(row["inputs"]["source_sha256"])
        assert row["inputs"]["slot"]["points"] == [p["points"] for p in row["item"]["parts"]]
        assert row["inputs"]["rules_sha256"] == digest(review["rules"])
        assert row["item"]["subject"] == "law"
        assert verify(law.Item.model_validate(row["item"]), review["rules"])["status"] != "audit_pending"


@pytest.mark.parametrize("seed", [0, 1, 2, 2**32-1])
def test_unique_all_options_and_negative_quantifier(seed):
    for mode in ("C", "D"):
        item = law.generate(mode, "knowledge", seed)
        proof = law.verify_fragment(item, mode, "knowledge", seed, authority=law.fixture(mode))
        assert len(proof["choices"]) == 5
        assert sum(r["answers_prompt"] for r in proof["choices"]) == 1
        for row in proof["choices"]:
            expected = (Truth.TRUE if mode == "C" else Truth.FALSE)
            assert (row["statement"] == expected) == row["answers_prompt"] == (row["id"] == item.parts[0].answer)
            assert len(row["devices"]) == (1 if mode == "C" else 2)
            assert Truth.UNKNOWN not in row["devices"]
            if mode == "D":
                assert (Truth.TRUE in row["devices"]) == row["answers_prompt"]


def test_cutoff_is_not_exam_date_and_end_is_exclusive():
    rule = law.fixture("C")
    legacy = law._parse_case("120 W・量産・旧型")
    last = rule.transition.period.end - timedelta(days=1)
    assert law._verdict(law._atom(rule, last), legacy) == Truth.FALSE
    assert law._verdict(law._atom(rule, last + timedelta(days=1)), legacy) == Truth.TRUE
    assert law._verdict(law._atom(rule, law.CONTEXT.legal_basis_date), legacy) == Truth.FALSE
    assert law._verdict(law._atom(rule, law.CONTEXT.exam_date), legacy) == Truth.TRUE
    for mode, expected in [("C", Truth.TRUE), ("D", Truth.FALSE)]:
        rule = law.fixture(mode)
        case = law._parse_case(f"{rule.threshold_w} W・量産・新型")
        assert law._verdict(law._atom(rule, last), case) == expected


def test_bad_authority_timing_and_unknown_exceptions():
    item = law.generate("C", "knowledge", 5)
    rule = law.fixture("C")
    day = law.CONTEXT.legal_basis_date
    for broken in (None, rule.citation.evidence.id, law.fixture("D"),
                   rule.model_copy(update={"exception_known": False}),
                   rule.model_copy(update={"checked": day-timedelta(days=1)}),
                   rule.model_copy(update={"enforced": day+timedelta(days=1)}),
                   rule.model_copy(update={"coverage": Period(start=rule.enforced, end=day)}),
                   rule.model_copy(update={"threshold_w": 1}),
                   rule.model_copy(update={"text": rule.text.replace("以上", "超")}),
                   rule.model_copy(update={"citation": Citation(
                       evidence=Ref(id=rule.citation.evidence.id, revision=2), locator=rule.citation.locator)})):
        with pytest.raises(law.Hold):
            law.verify_fragment(item, "C", "knowledge", 5, authority=broken)
    for profile, context in [
        (THEORY, law.CONTEXT), (law.SHAPE, law.CONTEXT), (law.PROFILE, None),
        (law.PROFILE.model_copy(update={"minutes": 90}), law.CONTEXT),
        (law.PROFILE.model_copy(update={"legal_reference_day": None}), law.CONTEXT),
        (law.PROFILE, law.CONTEXT.model_copy(update={"legal_basis_date": law.PROFILE.session})),
        (law.PROFILE, law.CONTEXT.model_copy(update={"exam_date": day})),
    ]:
        with pytest.raises(law.Hold):
            law.verify_fragment(item, "C", "knowledge", 5, authority=rule, profile=profile, context=context)


def test_registry_invalidates_dependent_interpretation_on_new_revision(tmp_path):
    registry = Registry(tmp_path / "synthetic.sqlite3")
    rule = law.fixture("C")
    ref = law.bind_fixture(registry, rule)
    old = rule.citation.evidence
    assert ref in registry.impact(old)
    assert registry.get(ref)["status"] == "pending"
    data = b"synthetic amendment"
    registry.register_evidence(Ref(id=old.id, revision=2), Evidence(
        origin="synthetic", title="fixture", sha256=sha256(data).hexdigest()), content=data)
    assert registry.get(ref)["status"] == "stale"
    with pytest.raises(ValueError, match="inactive"):
        registry.evaluate(ref, Bindings(), day=law.CONTEXT.legal_basis_date)


def test_unknown_contradiction_and_budget_are_not_false(monkeypatch):
    atom = law._atom(law.fixture("C"), law.CONTEXT.legal_basis_date)
    with pytest.raises(law.Hold, match="insufficient"):
        law._verdict(atom, Bindings(numbers={"rated": "150"}, booleans={"legacy": False}))
    with pytest.raises(law.Hold, match="contradiction"):
        law._verdict(atom, Bindings(numbers={"rated": "0"}))
    case = law._parse_case("120 W・量産・新型")
    with pytest.raises(law.Hold, match="resource_limit"):
        law._verdict(atom, case, resource_limit=1)
    # Deterministic timeout injection; do not claim wall clock timeout in Z3.
    monkeypatch.setattr(law, "prove", lambda *args, **kwargs: Result(diagnostic="timeout"))
    with pytest.raises(law.Hold, match="timeout"):
        law.verify_fragment(law.generate("D", "knowledge", 4), "D", "knowledge", 4, authority=law.fixture("D"))


def test_knowledge_polarity_quantifier_missing_data_and_second_solution():
    for mode in ("C", "D"):
        rule = law.fixture(mode)
        item = law.generate(mode, "knowledge", 3)
        for kind in ("prompt", "case", "unknown", "duplicate", "reason", "locator", "wrong"):
            bad = item.model_copy(deep=True)
            part = bad.parts[0]
            key = next(c for c in part.choices if c.id == part.answer)
            other = next(c for c in part.choices if c.id != part.answer)
            if kind == "prompt":
                part.prompt = law.PROMPTS["D" if mode == "C" else "C"]
            elif kind == "case":
                other.text += "／100 W・試作・旧型"
            elif kind == "unknown":
                other.text = other.text.replace("型", "不明")
            elif kind == "duplicate":
                other.text = key.text
            elif kind == "reason":
                other.rationale = "?"
            elif kind == "locator":
                bad.law_refs = []
            else:
                part.answer = other.id
            with pytest.raises(law.Hold):
                law.verify_fragment(bad, mode, "knowledge", 3, authority=rule)


def test_energy_balance_across_both_peak_regimes():
    regimes = set()
    for seed in range(4):
        for mode in ("C", "D"):
            item = law.generate(mode, "facility", seed)
            proof = law.verify_fragment(item, mode, "facility", seed)
            assert proof["statute_not_applicable"] and not item.law_refs
            assert item.parts[1].depends_on == "a" and [p.points for p in item.parts] == [6, 7]
            a, b = (int(r["watts"]) for r in proof["independent"])
            match = law.LOAD_PATTERN.match(item.stem)
            h, high, low = map(int, match.groups())
            tail = law.SCENARIOS[mode].fullmatch(item.stem[match.end():])
            if mode == "C":
                assert a*24 == h*high+(24-h)*low
                assert (high-b)*h+(24-h)*low == int(tail[1])*24
            else:
                charge, efficiency = map(int, tail.groups())
                assert a*h*100 == (24-h)*charge*efficiency
                assert b == max(high-a, low+charge)
                regimes.add(b == high-a)
    assert regimes == {False, True}


def test_corrupted_load_and_review_bindings():
    for mode in ("C", "D"):
        item = law.generate(mode, "facility", 0)
        for kind in ("watts", "time", "sign", "zero", "answer", "id", "explanation", "points", "unit",
                     "tampered", "interval", "dependency", "authority"):
            bad = item.model_copy(deep=True)
            a, b = bad.parts
            if kind == "watts":
                bad.stem = bad.stem.replace(" W", " kW")
            elif kind == "time":
                bad.stem = law.re.sub(r"昼の[0-9]+ h", "昼の24 h", bad.stem)
            elif kind == "sign":
                bad.stem = bad.stem.replace("は", "は−", 1)
            elif kind == "zero":
                bad.stem = law.re.sub(r"[0-9]+ (W|%)", "0 W", bad.stem)
            elif kind == "answer":
                b.answer = next(c.id for c in b.choices if c.id != b.answer)
            elif kind == "id":
                bad.id = "other"
            elif kind == "explanation":
                a.explanation = ["?"]
            elif kind == "points":
                b.points = 6
            elif kind == "unit":
                b.choices[0].unit = "mW"
            elif kind == "tampered":
                other = next(c for c in a.choices if c.id != a.answer)
                other.value = a.expected
            elif kind == "interval":
                b.interval = ["0", "88888"]
            elif kind == "dependency":
                b.depends_on = None
            else:
                bad.law_refs = ["fiction"]
            with pytest.raises(ValueError):
                law.verify_fragment(bad, mode, "facility", 0)
    with pytest.raises(law.Hold):
        law._solve_display("D", law.LOAD.format(8, 500, 200) + law.TAIL["D"].format(100, 101))
    for seed in (-1, True, 2**32):
        with pytest.raises(law.Hold):
            law.generate("C", "facility", seed)


def test_fictional_egov_shape_inconsistent_amendment_and_identity():
    """No HTTP. Reserved test content shaped like the law API, never an authority."""
    ref = Ref(id="synthetic-payload", revision=1)
    instrument = "Z"*15
    revision = instrument + "_synthetic"
    content = canonical({
        "law_info": {"law_id": instrument, "promulgation_date": "2098-06-01"},
        "revision_info": {"law_revision_id": revision, "amendment_enforcement_date": "2099-01-01",
                          "amendment_promulgate_date": "2098-10-01",
                          "current_revision_status": "CurrentEnforced"},
        "law_full_text": {"tag": "Law", "children": [{"tag": "MainProvision", "children": [
            {"tag": "Article", "attr": {"Num": "1"}, "children": ["SYNTHETIC"]}]}]},
    })
    source = Evidence(origin="egov-v2", title="SYNTHETIC", sha256=sha256(content).hexdigest(),
                      url=f"https://laws.e-gov.go.jp/api/2/law_data/{instrument}", retrieved_on=date(2099, 7, 1))
    version = law.egov_article(source, ref, content, "1").model_copy(update={"exception_status": "verified_none"})
    kwargs = dict(profile=law.PROFILE, context=law.CONTEXT, evidence=source, version=version, content=content,
                  expected_revision=revision, expected_locator="main:1", expected_sha256=source.sha256,
                  evidence_ref=ref, role="legislation")
    assert law.official_preflight(**kwargs)["status"] == "HOLD"
    for changes in [{"expected_revision": revision + "-new"}, {"role": "notice"}, {"expected_locator": "main:2"},
                    {"expected_sha256": "f"*64}, {"content": content+b" "},
                    {"version": version.model_copy(update={"exception_status": "unverified"})},
                    {"version": version.model_copy(update={"enforced_on": date(2098, 12, 31)})}]:
        with pytest.raises(ValueError):
            law.official_preflight(**(kwargs | changes))


def test_ministry_document_not_law_or_approval():
    ref = Ref(id="synthetic-notice", revision=1)
    raw = b"<html>SYNTHETIC</html>"
    source = Evidence(origin="ministry-html", title="SYNTHETIC", sha256=sha256(raw).hexdigest(),
                      url="https://www.meti.go.jp/synthetic-not-a-document", retrieved_on=date(2099, 7, 1))
    version = LegalVersion(authority=source.origin, instrument_id="not-law", official_revision_id="fake-v1",
                           article="A", citation=Citation(evidence=ref, locator="synthetic:A"),
                           promulgated_on=date(2099, 1, 1), enforced_on=date(2099, 2, 1),
                           issued_on=date(2099, 1, 1), effective=Period(start=date(2099, 2, 1)),
                           applicability={"op": "truth", "value": "UNKNOWN"}, exception_status="verified_none")
    kwargs = dict(profile=law.PROFILE, context=law.CONTEXT, evidence=source, version=version, content=raw,
                  expected_revision="fake-v1", expected_locator="synthetic:A", evidence_ref=ref,
                  expected_sha256=source.sha256, role="interpretation")
    assert law.official_preflight(**kwargs)["status"] == "HOLD"
    for changes in [{"role": "legislation"}, {"version": version.model_copy(update={"issued_on": None})},
                    {"evidence": source.model_copy(update={"url": "https://other.go.jp/synthetic"})}]:
        with pytest.raises(law.Hold):
            law.official_preflight(**(kwargs | changes))
