"""Wave 0 preserves source snapshots and exercises live SQLite, SMT and recipes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from itertools import product
import json
import sqlite3

from pydantic import ValidationError
import pytest

from denken3.knowledge.legal import egov_article
from denken3.knowledge.logic import Bindings, Constant, Not, Signature, Truth, prove
from denken3.knowledge.models import (
    Atom, CatalogRef, Certification, Evidence, LegalContext, LegalVersion, Period, Recipe, Ref, Review,
)
from denken3.knowledge.store import APPLICATION_ID, SCHEMA
from denken3.knowledge.workflow import Registry, artifact, recipe_sha256
from denken3.models import FixedRules

DAY = date(2026, 12, 10)
PERIOD = Period(start=date(2020, 1, 1))
YES = {"op": "truth", "value": "TRUE"}
UNKNOWN = {"op": "truth", "value": "UNKNOWN"}
RULES = FixedRules(id="synthetic", title="Fixture", mandatory=[], select_one=["ac-loop", "dc-network"],
                   total_points=100)


def ref(name, revision=1):
    return Ref(id=name, revision=revision)


def compare(name, op, value, unit="ohm"):
    return {"op": op, "left": {"kind": "variable", "name": name},
            "right": {"kind": "quantity", "value": value, "unit": unit}}


def atom(source, *, kind="synthetic", conditions=(), exceptions=(), exception_status="verified_none"):
    return Atom(origin=kind, author="Fixture author", effective=PERIOD,
                citations=[{"evidence": source, "locator": "synthetic section"}],
                signature=Signature(numbers={"r": "ohm"}), conditions=list(conditions),
                exceptions=list(exceptions), exception_status=exception_status,
                rule={"type": "numeric_rule", "description": "Synthetic resistor domain",
                      "proposition": compare("r", "gt", "0")})


def evidence(store, target, data=b"synthetic scope"):
    value = Evidence(origin="synthetic", title="Fixture", sha256=sha256(data).hexdigest())
    store.register_evidence(target, value, content=data)
    return value


def recipe(store, knowledge):
    for name in ("exam-html", "quality-gates", "logic-verifier"):
        store.register_artifact(ref(name), artifact(name))
    return Recipe(
        implementation="series-parallel", implementation_sha256=recipe_sha256(),
        author="Fixture author", scope="Ideal direct-current network",
        signature=Signature(numbers={"v": "V", "r": "ohm", "p": "ohm", "q": "ohm", "s": "ohm"}),
        input_constraints=[compare("r", "ge", "6")], knowledge=knowledge,
        template=ref("exam-html"), verifiers=[ref("quality-gates"), ref("logic-verifier")],
    )


@pytest.fixture
def registry(tmp_path):
    return Registry(tmp_path / "wave0.sqlite3")


@pytest.fixture
def configured(registry):
    evidence(registry, ref("basis"))
    registry.register_atom(ref("ohmic"), atom(ref("basis"), conditions=[compare("r", "gt", "0")],
                                               exceptions=[compare("r", "eq", "0")],
                                               exception_status="verified_with_exceptions"))
    definition = recipe(registry, [ref("ohmic")])
    registry.register_recipe(ref("dc"), definition)
    return registry, definition


@pytest.mark.parametrize("left,right", list(product(Truth, repeat=2)))
def test_k3_truth_tables_and_live_smt(left, right):
    signature = Signature()
    and_table = (("FALSE", "FALSE", "FALSE"), ("FALSE", "UNKNOWN", "UNKNOWN"),
                 ("FALSE", "UNKNOWN", "TRUE"))
    or_table = (("FALSE", "UNKNOWN", "TRUE"), ("UNKNOWN", "UNKNOWN", "TRUE"), ("TRUE", "TRUE", "TRUE"))
    values = tuple(Truth)
    indexes = values.index(left), values.index(right)
    for op, table, direct in (("and", and_table, left.conjunction), ("or", or_table, left.disjunction)):
        expected = table[indexes[0]][indexes[1]]
        assert direct(right) == expected
        from denken3.knowledge.logic import Junction

        claim = Junction(op=op, arguments=[Constant(op="truth", value=v.value) for v in (left, right)])
        assert prove(signature, [], claim).truth == expected
    negated = ("TRUE", "UNKNOWN", "FALSE")[indexes[0]]
    assert left.negate() == negated
    assert prove(signature, [], Not(op="not", argument=Constant(op="truth", value=left.value))).truth == negated


def test_actual_solver_models_bounds_unknown_and_resource_limit():
    from denken3.knowledge.logic import Compare

    signature = Signature(numbers={"r": "ohm"})
    nonnegative = Compare.model_validate(compare("r", "ge", "0"))
    positive = Compare.model_validate(compare("r", "gt", "0"))
    zero = Bindings(numbers={"r": "0"})
    assert prove(signature, [nonnegative], nonnegative).diagnostic == "entailed"
    boundary = prove(signature, [nonnegative], positive)
    assert (boundary.truth, boundary.diagnostic, boundary.counterexample) == ("UNKNOWN", "insufficient", {"r": "0"})
    assert prove(signature, [], positive, zero).diagnostic == "refuted"
    assert prove(signature, [positive], nonnegative, zero).diagnostic == "contradiction"
    assert prove(signature, [Constant.model_validate(UNKNOWN)], positive).diagnostic == "insufficient"
    assert prove(signature, [positive], nonnegative, resource_limit=1).diagnostic == "resource_limit"
    with pytest.raises(ValueError, match="matching units"):
        prove(signature, [], Compare.model_validate(compare("r", "eq", "0", "W")))


def test_real_generation_audit_boundary_and_propagation(configured):
    store, _ = configured
    store.certify(ref("dc"), Certification(tier=1, auditor="Fixture auditor", evidence="Synthetic audit",
                                           effective=PERIOD))
    report, item = store.generate(ref("candidate"), ref("dc"), seed=15, knowledge_date=DAY, rules=RULES)
    assert item.recipe == "series-parallel"
    assert report["verdict"] == "audit_pending"
    assert report["knowledge_checks"][0]["knowledge_status"] == "pending"
    assert [check["check"] for check in report["knowledge_checks"][0]["checks"]] == [
        "condition", "exception_excluded", "claim",
    ]
    assert all(check["truth"] == "TRUE" for check in report["knowledge_checks"][0]["checks"])
    review = Review(reviewer="Fixture reviewer", evidence="Test purpose only",
                    subject_sha256=report["candidate_sha256"], decision="pass")
    with pytest.raises(ValueError, match="synthetic evidence|authored knowledge"):
        store.review(ref("candidate"), review)
    with pytest.raises(ValueError, match="synthetic evidence|authored knowledge"):
        store.review(ref("ohmic"), review.model_copy(update={"subject_sha256": store.get(ref("ohmic"))["sha256"]}))
    assert store.certification(ref("dc"), day=DAY)["state"] == "certified"

    evidence(store, ref("basis", 2), b"changed basis")
    assert [entry.id for entry in store.impact(ref("basis"))] == ["basis", "candidate", "dc", "ohmic"]
    for target in ["basis", "candidate", "dc", "ohmic"]:
        assert store.get(ref(target))["status"] == "stale"
        assert store.history(ref(target))[-1]["payload"]["replacement"] == ref("basis", 2).model_dump()
    assert store.certification(ref("dc"), day=DAY)["state"] == "stale"
    with pytest.raises(ValueError, match="inactive"):
        store.generate(ref("candidate", 2), ref("dc"), seed=15, knowledge_date=DAY, rules=RULES)
    with pytest.raises(ValueError, match="inactive"):
        store.review(ref("candidate"), review)


def test_recipe_and_atom_scope_fail_closed(configured):
    store, definition = configured
    under_review = atom(ref("basis"), exception_status="unverified")
    store.register_atom(ref("unverified-rule"), under_review)
    store.register_recipe(ref("unverified-recipe"), definition.model_copy(update={"knowledge": [ref("unverified-rule")]}))
    report, _ = store.generate(ref("candidate"), ref("unverified-recipe"), seed=15, knowledge_date=DAY, rules=RULES)
    assert report["verdict"] == "hold"
    assert report["knowledge_checks"][0]["checks"][-1]["check"] == "exception_review"
    prohibited = definition.model_copy(update={"forbidden": [compare("r", "ge", "6")]})
    store.register_recipe(ref("dc", 2), prohibited)
    report, _ = store.generate(ref("forbidden"), ref("dc", 2), seed=15, knowledge_date=DAY, rules=RULES)
    assert report["verdict"] == "hold"
    assert report["recipe_checks"][-1]["truth"] == "FALSE"


def test_failed_revision_is_atomic_and_write_retries_are_idempotent(configured):
    store, definition = configured
    with store.transaction() as db:
        db.execute("""CREATE TRIGGER fail_on_event BEFORE INSERT ON events
                      WHEN NEW.reason='revision replaced'
                      BEGIN SELECT RAISE(ABORT, 'injected transaction failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="injected"):
        evidence(store, ref("basis", 2), b"changed")
    assert store.get(ref("basis"))["status"] == "recorded"
    assert store.get(ref("dc"))["status"] == "registered"
    with pytest.raises(ValueError, match="missing reference"):
        store.get(ref("basis", 2))
    with store.transaction() as db:
        db.execute("DROP TRIGGER fail_on_event")
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(lambda _: store.register_recipe(ref("dc"), definition), range(2))) == [
            store.get(ref("dc"))["sha256"],
        ] * 2
    assert len(store.history(ref("dc"))) == 1


def test_rejects_missing_mixed_cyclic_and_foreign_key_corruption(configured):
    store, definition = configured
    with pytest.raises(ValueError, match="missing reference"):
        store.register_recipe(ref("broken"), definition.model_copy(update={"knowledge": [ref("missing")]}))
    evidence(store, ref("basis", 2), b"replacement")
    with pytest.raises(ValueError, match="inactive"):
        store.register_atom(ref("ohmic", 2), atom(ref("basis")))
    # Lower-level graph defense also applies if a future record kind allows same-kind links.
    with pytest.raises(ValueError, match="cyclic"):
        with store.transaction() as db:
            original = store._payload(store._row(db, ref("basis", 2)))
            store._register(db, ref("basis", 3), original, [(ref("basis", 2), "evidence")], status="recorded")
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with store.transaction() as db:
            db.execute("INSERT INTO dependencies VALUES ('basis', 2, 'absent', 10)")


def test_migration_keeps_history_and_refuses_foreign_database(tmp_path):
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute("PRAGMA user_version=1")
        value = Evidence(origin="synthetic", title="Historical fixture", sha256="a" * 64)
        from denken3.models import digest
        db.execute("INSERT INTO records VALUES ('old', 1, 'evidence', ?, ?, 'recorded')",
                   (value.model_dump_json(), digest(value.model_dump(mode="json"))))
        db.execute("INSERT INTO heads VALUES ('old', 1)")
        db.execute("INSERT INTO events(id,revision,to_status,reason,payload) "
                   "VALUES ('old',1,'recorded','registration before migration','null')")
    store = Registry(path)
    assert store.get(ref("old"))["status"] == "recorded"
    assert store.history(ref("old"))[0]["reason"] == "registration before migration"
    assert store.certification(ref("old")) is None
    with store.transaction(write=False) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    other = tmp_path / "catalog.sqlite3"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE documents(id TEXT)")
    before = other.read_bytes()
    with pytest.raises(ValueError, match="unrecognized"):
        Registry(other)
    with pytest.raises(ValueError, match="separate"):
        Registry(other, catalog=other)
    assert other.read_bytes() == before


def test_catalog_pointer_reads_current_document_and_item_without_writes(tmp_path):
    catalog = tmp_path / "synthetic-catalog.sqlite3"
    document, fingerprint, item, item_hash = (char * 64 for char in "abcd")
    with sqlite3.connect(catalog) as db:
        db.executescript("""
            CREATE TABLE documents(id TEXT, latest_version INT);
            CREATE TABLE imports(document TEXT, revision INT, input_sha256 TEXT);
            CREATE TABLE current_items(id TEXT, document TEXT, revision INT, content_hash TEXT);
        """)
        db.execute("INSERT INTO documents VALUES (?,1)", (document,))
        db.execute("INSERT INTO imports VALUES (?,1,?)", (document, fingerprint))
        db.execute("INSERT INTO current_items VALUES (?,?,2,?)", (item, document, item_hash))
    before = catalog.read_bytes()
    store = Registry(tmp_path / "registry.sqlite3", catalog=catalog)
    pointer = CatalogRef(document=document, revision=1, input_sha256=fingerprint,
                         item=item, item_revision=2, item_content_sha256=item_hash)
    source = Evidence(origin="catalog", title="Fixture catalog", sha256=fingerprint, catalog=pointer)
    store.register_evidence(ref("source"), source)
    model = atom(ref("source"), kind="ai_analysis")
    fingerprint = store.register_atom(ref("analysis"), model)
    assert store.evaluate(ref("analysis"), Bindings(numbers={"r": "4"}), day=DAY)["knowledge_status"] == "pending"
    with pytest.raises(ValueError, match="authored knowledge"):
        store.review(ref("analysis"), Review(reviewer="Independent", evidence="fixture", decision="pass",
                                             subject_sha256=fingerprint))
    with pytest.raises(ValueError, match="item revision"):
        store.register_evidence(ref("incorrect"), source.model_copy(
            update={"catalog": pointer.model_copy(update={"item_revision": 1})}
        ))
    assert catalog.read_bytes() == before


def test_legal_versions_and_transitions(registry):
    law_id = "339AC0000000170"
    version = law_id + "_20261202_508AC0000000068"
    document = {"law_info": {"law_id": law_id, "promulgation_date": "1964-07-11"},
                "revision_info": {"law_revision_id": version, "amendment_enforcement_date": "2026-12-02",
                                  "current_revision_status": "CurrentEnforced"},
                "law_full_text": {"tag": "Law", "children": [
                    {"tag": "LawBody", "children": [{"tag": "MainProvision", "children": [
                        {"tag": "Article", "attr": {"Num": "1"}, "children": []}]}]}]}}
    raw = json.dumps(document).encode()
    source = Evidence(origin="egov-v2", title="Synthetic e-Gov response", sha256=sha256(raw).hexdigest(),
                      url=f"https://laws.e-gov.go.jp/api/2/law_data/{law_id}", retrieved_on=DAY)
    registry.register_evidence(ref("api"), source, content=raw)
    version = egov_article(source, ref("api"), raw, "1")
    assert version.effective.end == date(2026, 12, 11)
    with pytest.raises(ValueError, match="digest mismatch"):
        egov_article(source, ref("api"), raw + b" ", "1")
    with pytest.raises(ValueError, match="not found"):
        egov_article(source, ref("api"), raw, "2")
    registry.register_legal(ref("legal"), version)
    norm = Atom(origin="authored", author="Fixture author", effective=PERIOD,
                citations=[version.citation], signature=Signature(),
                rule={"type": "conditional_norm", "modality": "obligation", "legal": ref("legal"),
                      "description": "Fixture norm", "proposition": YES})
    registry.register_atom(ref("norm"), norm)
    context = LegalContext(exam_date=DAY, legal_basis_date=DAY)
    result = registry.evaluate(ref("norm"), Bindings(), day=DAY, legal_context=context)
    assert result["checks"][0]["truth"] == "UNKNOWN"
    with pytest.raises(ValueError, match="outside confirmed coverage"):
        registry.evaluate(ref("norm"), Bindings(), day=DAY, legal_context=context.model_copy(
            update={"legal_basis_date": date(2026, 12, 11)}))
    version2 = version.model_dump()
    version2.update(applicability=YES, exception_status="verified_none", transitions=[{
        "period": {"start": DAY, "end": date(2026, 12, 11)}, "condition": YES,
        "description": "Synthetic transition", "citation": version.citation,
    }])
    registry.register_legal(ref("legal", 2), LegalVersion.model_validate(version2))
    assert registry.get(ref("norm"))["status"] == "stale"
    norm2 = norm.model_dump()
    norm2["rule"]["legal"] = ref("legal", 2)
    registry.register_atom(ref("norm", 2), Atom.model_validate(norm2))
    result = registry.evaluate(ref("norm", 2), Bindings(), day=DAY, legal_context=context)
    assert result["checks"][-1]["truth"] == "FALSE"
    assert result["checks"][-1]["check"] == "exception_excluded"


def test_rejects_damaged_ast_dates_and_evidence(registry):
    with pytest.raises(ValidationError, match="matching units"):
        raw = atom(ref("basis")).model_dump()
        raw["rule"]["proposition"] = compare("r", "ge", "2", "V")
        Atom.model_validate(raw)
    with pytest.raises(ValidationError):
        Period(start=DAY, end=DAY)
    raw = b"<!doctype html><html>synthetic</html>"
    source = Evidence(origin="ministry-html", title="Synthetic response", sha256=sha256(raw).hexdigest(),
                      url="https://www.meti.go.jp/example.html", retrieved_on=DAY)
    with pytest.raises(ValueError, match="digest mismatch"):
        registry.register_evidence(ref("ministry"), source, content=b"bad")
    registry.register_evidence(ref("ministry"), source, content=raw)
    assert registry.get(ref("ministry"))["status"] == "recorded"


def test_missing_dependency_index_and_public_cycle_guard(configured):
    store, _ = configured
    second = atom(ref("basis")).model_copy(update={"prerequisites": [ref("ohmic")]})
    store.register_atom(ref("second"), second)
    cyclic = atom(ref("basis")).model_copy(update={"prerequisites": [ref("second")]})
    with pytest.raises(ValueError, match="cyclic"):
        store.register_atom(ref("ohmic", 2), cyclic)
    with store.transaction() as db:
        db.execute("DELETE FROM dependencies WHERE id='second' AND input_id='ohmic'")
    with pytest.raises(ValueError, match="dependency index"):
        store.evaluate(ref("second"), Bindings(numbers={"r": "8"}), day=DAY)


def test_approval_only_with_knowledge_review_and_bound_specialist_answer(registry):
    from denken3.audit import BlindResponse
    from denken3.knowledge.models import ProblemReview

    # Isolated fixture simulates accepted external evidence. It contains no real
    # ministry material, and none of these reviews leave the temporary database.
    raw = b"<!doctype html><html>invented expert reference for a test</html>"
    source = Evidence(origin="ministry-html", title="Test fixture", sha256=sha256(raw).hexdigest(),
                      url="https://www.meti.go.jp/synthetic-test", retrieved_on=DAY)
    registry.register_evidence(ref("basis"), source, content=raw)
    knowledge = registry.register_atom(ref("ohmic"), atom(ref("basis"), kind="authored"))
    registry.register_recipe(ref("dc"), recipe(registry, [ref("ohmic")]))
    report, item = registry.generate(ref("candidate"), ref("dc"), seed=15, knowledge_date=DAY, rules=RULES)
    review = Review(reviewer="Independent fixture reviewer", evidence="Fixture evidence",
                    subject_sha256=report["candidate_sha256"], decision="pass")
    with pytest.raises(ValueError, match="knowledge and legal reviews"):
        registry.review(ref("candidate"), review)
    registry.review(ref("ohmic"), review.model_copy(update={"subject_sha256": knowledge}))
    with pytest.raises(ValueError, match="independent specialist answer"):
        registry.review(ref("candidate"), review)

    response = BlindResponse(question=registry.get(ref("candidate"))["body"]["input_sha256"],
                             audit_input_hash="0" * 64,
                             independent_answer=[
                                 next(i for i, choice in enumerate(part.choices, 1) if choice.id == part.answer)
                                 for part in item.parts
                             ], reasoning="Fixture assessment", defects=[], confidence="high")
    specialist = ProblemReview(**review.model_dump(), independent_answer=response,
                               method="human_specialist", explanation_evidence="Fixture explanation review",
                               scoring_evidence="Fixture scoring review")
    with pytest.raises(ValueError, match="different problem"):
        registry.review(ref("candidate"), specialist)

    specialist = specialist.model_copy(update={"independent_answer": response.model_copy(
        update={"audit_input_hash": report["audit_input_sha256"]})})
    registry.review(ref("candidate"), specialist)
    assert registry.approval_status(ref("candidate")) == "approved"
    registry.revoke(ref("quality-gates"), "Verifier withdrawn")
    assert registry.approval_status(ref("candidate")) == "stale"
    assert registry.get(ref("candidate"))["body"]["input_sha256"] == response.question
    with pytest.raises(ValueError, match="inactive"):
        registry.review(ref("candidate"), specialist)


@pytest.mark.parametrize("tier", [0, 1, 2])
def test_certification_has_its_own_validity_and_explicit_revocation(configured, tier):
    store, _ = configured
    certificate = Certification(tier=tier, auditor="Independent auditor", evidence="Fixture evidence",
                                effective=Period(start=DAY, end=date(2026, 12, 11)))
    store.certify(ref("dc"), certificate)
    assert store.certification(ref("dc"), day=DAY)["state"] == "certified"
    assert store.certification(ref("dc"), day=date(2026, 12, 11))["state"] == "inactive"
    assert store.revoke_certification(ref("dc"), "Withdraw test certificate")
    assert not store.revoke_certification(ref("dc"), "Repeat test withdrawal")
    assert store.certification(ref("dc"), day=DAY)["state"] == "stale"
    assert store.get(ref("dc"))["status"] == "registered"


def test_live_solver_wall_clock_timeout():
    from random import Random
    from denken3.knowledge.logic import Compare

    random = Random(0)
    signature = Signature(numbers={f"x-{i}": "1" for i in range(32)})
    premises = [
        Compare(op="le", left={"kind": "linear", "unit": "1",
                               "terms": {name: str(random.randint(-9, 9)) for name in signature.numbers}},
                right={"kind": "quantity", "unit": "1", "value": "1"})
        for _ in range(96)
    ]
    claim = Compare.model_validate(compare("x-0", "gt", "0", "1"))
    assert prove(signature, premises, claim, timeout_ms=1, resource_limit=250_000).diagnostic == "timeout"


@pytest.mark.parametrize("rule_type", ["attribute_comparison", "causal"])
def test_typed_comparison_and_causal_knowledge(configured, rule_type):
    store, _ = configured
    draft = atom(ref("basis")).model_dump()
    proposition = compare("r", "gt", "1")
    variant = ({"left_attribute": "r", "right_attribute": "threshold"} if rule_type == "attribute_comparison"
               else {"cause": compare("r", "gt", "0")})
    draft["rule"] = {"type": rule_type, "description": "Fixture relation", "proposition": proposition, **variant}
    relation = ref("relation")
    store.register_atom(relation, Atom.model_validate(draft))
    assert store.evaluate(relation, Bindings(numbers={"r": "2"}), day=DAY)["checks"][-1]["truth"] == "TRUE"
    result = store.evaluate(relation, Bindings(numbers={"r": "0"}), day=DAY)
    assert result["checks"][-1]["truth"] == "FALSE"
    assert result["checks"][-1]["check"] == ("condition" if rule_type == "causal" else "claim")


def test_ministry_pdf_legal_record_is_distinct_from_egov(registry):
    from denken3.knowledge.models import Citation

    raw = b"%PDF-1.7\nFixture marker only, not an official document"
    source = Evidence(origin="ministry-pdf", title="Fixture notice", sha256=sha256(raw).hexdigest(),
                      url="https://www.meti.go.jp/example.pdf", retrieved_on=DAY)
    registry.register_evidence(ref("notice-source"), source, content=raw)
    notice = LegalVersion(authority="ministry-pdf", instrument_id="Fixture notice", official_revision_id="1",
                          article="1", paragraph="2", item_label="3", promulgated_on=DAY, issued_on=DAY,
                          enforced_on=DAY, effective=Period(start=DAY),
                          citation=Citation(evidence=ref("notice-source"), locator="page 2, item 3"),
                          applicability=UNKNOWN)
    registry.register_legal(ref("notice"), notice)
    assert registry.get(ref("notice"))["status"] == "pending"
    with pytest.raises(ValueError, match="differs from its source channel"):
        registry.register_legal(ref("bad-channel"), notice.model_copy(update={"authority": "egov-v2"}))
