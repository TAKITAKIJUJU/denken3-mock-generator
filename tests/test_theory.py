"""Wave 1/2 theory, with live SymPy, Z3, SQLite, OpenSSL and rendering."""

from datetime import date
from hashlib import sha256
from itertools import combinations
import json
import shutil
import sqlite3
import subprocess

from playwright.sync_api import sync_playwright
import pytest

from denken3.audit import BlindResponse, audit_key
from denken3.exam import VerifiedItem, build
from denken3.knowledge.logic import Signature
from denken3.knowledge.models import Atom, Evidence, Period, ProblemReview, Recipe, Ref, Review
from denken3.knowledge.workflow import Registry, artifact, recipe_sha256
from denken3.models import canonical, digest
from denken3.theory.__main__ import intake
from denken3.theory.fixed import A, B_CHOICE, ORDER, RULES, RULES_V2, RULES_V4, check_blueprint, order_for, prepare
from denken3.theory.generate import IMPLEMENTATIONS, generate, signature_for
from denken3.theory.release import Release, deliver, load_items, signing_statement
from denken3.theory.similarity import circuit_match, compare
from denken3.theory.source import Analyzer
from denken3.verify import verify

RULES_DICT = RULES.model_dump()
DAY = date(2025, 8, 31)
YES = {"op": "truth", "value": "TRUE"}


@pytest.mark.parametrize("name", IMPLEMENTATIONS)
def test_all_recipes_are_seeded_and_independently_checked(name):
    for seed in (0, 17, 2025):
        item = generate(name, seed)
        assert item == generate(name, seed)
        result = verify(item, RULES_DICT)
        assert result["status"] == "audit_pending", result["diagnostics"]
        assert result["verification"][0]["status"] == "pass"
    if item.section == "B":
        assert len(item.parts) == 2
    assert all(len(part.choices) == 5 for part in item.parts)


@pytest.mark.parametrize(("name", "code"), (
    ("rc-half-time", "E_IND_SOLVER_MISMATCH"),
    ("plate-gap", "E_IND_SOLVER_MISMATCH"),
    ("diode-direction", "E_KNOWLEDGE_EVIDENCE"),
    ("logic-gate-b", "E_KNOWLEDGE_EVIDENCE"),
))
def test_corrupt_answer_is_rejected(name, code):
    item = generate(name, 103)
    if item.kind == "numeric":
        item.parts[0].expected = "0"
    else:
        damaged = item.parts[0]
        damaged.answer = next(choice.id for choice in damaged.choices if choice.id != damaged.answer)
    result = verify(item, RULES_DICT)
    assert result["status"] == "rejected"
    assert code in {issue["code"] for issue in result["diagnostics"]}


def test_corrupt_stem_input_and_diagram_are_rejected():
    item = generate("loaded-divider", 103)
    assert verify(item, RULES_DICT, supplied_svg="<svg/>")["status"] == "rejected"
    item.stem += "負荷を取り外して測る。"
    assert "E_THEORY_PRESENTATION" in {issue["code"] for issue in verify(item, RULES_DICT)["diagnostics"]}
    item.parameters["r"] = "0"
    assert "E_THEORY_INVALID" in {issue["code"] for issue in verify(item, RULES_DICT)["diagnostics"]}


def test_similarity_respects_terminals_and_thinking_path():
    circuit = generate("series-parallel-b", 19)
    renamed = circuit.model_copy(deep=True)
    labels = {node: f"n-{index}" for index, node in enumerate(circuit.circuit.layout)}
    graph = renamed.circuit
    graph.ground = labels[graph.ground]
    graph.layout = {labels[node]: position for node, position in graph.layout.items()}
    for edge in graph.components:
        edge.plus, edge.minus = labels[edge.plus], labels[edge.minus]
    assert circuit_match(circuit, renamed)
    source = next(edge for edge in graph.components if edge.kind == "source")
    source.plus, source.minus = source.minus, source.plus
    assert not circuit_match(circuit, renamed)
    assert compare(generate("logic-gate", 1), generate("logic-gate-b", 2))["class"] == "variant"
    assert compare(generate("meter-series", 3), generate("meter-shunt", 3))["class"] == "distinct"


def test_source_analyzer_ranks_official_leads_and_protects_the_snapshot(tmp_path):
    path = tmp_path / "catalog.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript("""
        CREATE TABLE documents(id TEXT,subject TEXT,topic TEXT,latest_version INT,latest_input TEXT);
        CREATE TABLE current_items(id TEXT,document TEXT,revision INT,content_hash TEXT,blockers INT,body TEXT);
        CREATE TABLE occurrences(item TEXT,revision INT,code TEXT,year INT,session TEXT);
        """)
        document = "a" * 64
        fingerprint = "b" * 64
        db.execute("INSERT INTO documents VALUES (?,?,?,?,?)", (document, "theory", "静電気", 1, fingerprint))
        db.execute("INSERT INTO current_items VALUES (?,?,?,?,?,?)",
                   ("c"*64, document, 1, "d"*64, 1, '{"stem":"private source text"}'))
        db.executemany("INSERT INTO occurrences VALUES (?,1,?,?,?)", [
            ("c"*64, "R6上-A1", 2024, "first"), ("c"*64, "R7上-B17", 2025, "first"),
        ])
    before = path.read_bytes()
    item = generate("dielectric-insertion", 19)
    leads = list(Analyzer(path).select(item, preferred="R7上-B17"))
    assert leads[0].score == "official-topic-and-scoring"
    assert leads[1].score == "unresolved"
    assert "private source text" not in json.dumps(leads[0].metadata(item))
    assert path.read_bytes() == before


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    root = tmp_path_factory.mktemp("theory-fixed")
    summary = prepare(root)
    return root, summary


def test_fixed_blind_projection_and_audit_intake(prepared):
    root, summary = prepared
    items = load_items(root)
    assert len(A) == 14 and len(B_CHOICE) == 2
    assert len(summary["topic_counts"]) == 9
    assert summary["shape"]["maximum"] == 100
    assert not (root / "exam.html").exists()
    assert not [pair for pair in combinations(items.values(), 2) if compare(*pair)["class"] == "variant"]
    html = (root / "blind.html").read_text()
    assert html.count("<section>") == 18
    assert html.count("<li>") == 110
    assert html.count("<code>") == 18
    for token in ("exam-data", "solution", "source_refs", "model_id", "math", "recipe_version"):
        assert token not in html
    entries = {name: VerifiedItem(item, verify(item, RULES_DICT)) for name, item in items.items()}
    with pytest.raises(ValueError, match="review or signed release"):
        build(RULES_DICT, entries)

    first = entries[ORDER[0]]
    response = BlindResponse(question="Q1", audit_input_hash=audit_key(first.result["hashes"]),
                             independent_answer=[1], reasoning="Isolated response fixture.", defects=[], confidence="high")
    assert set(intake(root, [response])) == {"Q1"}
    with pytest.raises(ValueError, match="duplicate"):
        intake(root, [response, response])
    damaged = first.item.model_copy(deep=True)
    damaged.parts[0].points = 10
    entries[ORDER[0]] = VerifiedItem(damaged, verify(damaged, RULES_DICT))
    with pytest.raises(ValueError, match="allocation"):
        check_blueprint(RULES, entries)


def _review(store, ref, item, fingerprint):
    result = verify(item, RULES_V4.model_dump())
    store.review(ref, ProblemReview(
        reviewer="Fixture reviewer", evidence="Synthetic proof of gate behavior only",
        subject_sha256=fingerprint, decision="pass", method="human_specialist",
        explanation_evidence="Fixture explanation evidence", scoring_evidence="Fixture scoring evidence",
        independent_answer=BlindResponse(
            question=digest(item.model_dump(mode="json")), audit_input_hash=audit_key(result["hashes"]),
            independent_answer=[next(i for i, choice in enumerate(part.choices, 1) if choice.id == part.answer)
                                for part in item.parts],
            reasoning="Fixture answer checked outside the submission pathway.", defects=[], confidence="high",
        ),
    ))


def test_release_requires_live_approval_and_independent_signature(prepared, tmp_path, monkeypatch):
    from denken3.assembly import AssemblyUnavailable, Slot, propose, propose_distinct
    from denken3.exam_session import THEORY

    historical, _ = prepared
    root = tmp_path / "r4"
    prepare(root, revision=4)
    items = load_items(root)
    registry = Registry(tmp_path / "integration.sqlite3")
    order = order_for(RULES_V4)
    references = {name: Ref(id=f"candidate-{name}", revision=1) for name in order}
    with pytest.raises(ValueError, match="superseded"):
        signing_statement(registry, load_items(historical), references)
    output = tmp_path / "released.html"
    raw = b"<!doctype html><html>isolated fixture</html>"
    evidence = Ref(id="source", revision=1)
    registry.register_evidence(evidence, Evidence(origin="ministry-html", title="Integration fixture",
                                                  sha256=sha256(raw).hexdigest(), retrieved_on=DAY,
                                                  url="https://www.meti.go.jp/test.html"), content=raw)
    templates = {key: Ref(id=key, revision=1) for key in ("exam-html", "quality-gates", "logic-verifier")}
    for key, ref in templates.items():
        registry.register_artifact(ref, artifact(key))
    atom = Ref(id="atom", revision=1)
    registered = registry.register_atom(atom, Atom(
        origin="authored", author="Fixture author", effective=Period(start=DAY),
        citations=[{"evidence": evidence, "locator": "fixture"}], signature=Signature(),
        exception_status="verified_none", rule={"type":"numeric_rule", "description":"Fixture", "proposition":YES},
    ))
    registry.review(atom, Review(decision="pass", reviewer="Fixture reviewer", subject_sha256=registered,
                                 evidence="Synthetic professional-review stand-in for gate test only"))

    placeholder = Release(references=references, signature="0"*128)
    for name in order:
        recipe_ref = Ref(id=f"recipe-{name}", revision=1)
        registry.register_recipe(recipe_ref, Recipe(
            implementation=name, implementation_sha256=recipe_sha256(name),
            author="Fixture author", scope="Gate fixture", signature=Signature(numbers=signature_for(name)),
            input_constraints=[YES], knowledge=[atom], template=templates["exam-html"],
            verifiers=[templates["quality-gates"], templates["logic-verifier"]],
        ))
        report, rebuilt = registry.generate(references[name], recipe_ref, seed=items[name].seed,
                                            knowledge_date=DAY, rules=RULES_V4, presentation_revision=4)
        assert rebuilt == items[name]
        if name == order[0]:
            with pytest.raises(ValueError, match="unapproved"):
                deliver(registry, items, placeholder, output)
            assert not output.exists()
        _review(registry, references[name], items[name], report["candidate_sha256"])

    bank = {name: (item, references[name], RULES_V4.model_dump()) for name, item in items.items()}
    slots = [Slot(item.section, tuple(part.points for part in item.parts), item.topic) for item in items.values()]
    assembly = propose(registry, bank, THEORY, slots, seed=731)
    assert assembly["status"] == "proposal-only" and assembly["maximum"] == 100
    assert len(assembly["mandatory"]) == 16 and len(assembly["optional"]) == 2
    proposals = propose_distinct(registry, bank, THEORY, slots, seeds=[17,18], count=2)
    assert len(proposals["patterns"]) == 1 and not proposals["complete"]
    from denken3.theory.release_teaching import teaching_binding
    with pytest.raises(ValueError, match="teaching edition"):
        deliver(registry, items, placeholder, output)
    teaching = teaching_binding({name: VerifiedItem(item, verify(item, RULES_V4.model_dump()))
                                 for name, item in items.items()})
    teaching_review = Review(decision="pass", reviewer="Synthetic specialist fixture",
                             subject_sha256=digest(teaching), evidence="Fixture versioned explanation review")
    placeholder = placeholder.model_copy(update={"teaching_review":teaching_review})
    monkeypatch.delenv("DENKEN3_RELEASE_TRUST", raising=False)
    with pytest.raises(ValueError, match="trust key"):
        deliver(registry, items, placeholder, output)
    private = tmp_path / "test-private.pem"
    public = tmp_path / "test-public.pem"
    statement = tmp_path / "statement.json"
    signature = tmp_path / "signature.bin"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", private], check=True)
    subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True)
    monkeypatch.setenv("DENKEN3_RELEASE_TRUST", str(public))
    with pytest.raises(ValueError, match="signature"):
        deliver(registry, items, placeholder, output)
    statement.write_bytes(canonical(signing_statement(registry, items, references, teaching_review)))
    subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", private, "-rawin", "-in", statement,
                    "-out", signature], check=True)
    signed = Release(references=references, signature=signature.read_bytes().hex(), teaching_review=teaching_review)
    assert deliver(registry, items, signed, output)["status"] == "delivered"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"), args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.route("https://theory.test/fixed", lambda route: route.fulfill(
            body=output.read_text(), content_type="text/html; charset=utf-8"))
        page.goto("https://theory.test/fixed")
        assert page.locator("article[data-item]").count() == 18
        assert page.locator("html").evaluate("(root) => root.scrollWidth") <= 390
        assert page.get_by_text("ジュール損", exact=False).count() == 0
        payload = json.loads(page.locator("#exam-data").text_content())
        for choice in payload["optional"]:
            page.locator("#selection").select_option(choice)
            page.evaluate("""(data) => {
                for (const answers of Object.values(data.items)) {
                    for (const choice of Object.values(answers)) {
                        document.querySelector('input[value="' + choice.answer + '"]').checked = true;
                    }
                }
            }""", payload)
            page.get_by_role("button", name="採点する", exact=True).click()
            assert "100 / 100" in page.locator("#score").inner_text()
            assert page.locator("#review math").count() > 0
            assert page.locator("#review").get_by_text("ジュール損", exact=False).is_visible()
            page.locator("#retry").click()
        browser.close()

    registry.revoke(atom, "Gate fixture lost its evidence")
    with pytest.raises(AssemblyUnavailable, match="insufficient unused families"):
        propose(registry, bank, THEORY, slots, seed=731)
    with pytest.raises(ValueError, match="inactive"):
        deliver(registry, items, signed, tmp_path / "stale.html")
    assert not (tmp_path / "stale.html").exists()


def test_parameter_boundaries_have_matching_independent_solutions():
    import sympy as sp
    from denken3.theory.numeric import NUMERIC, independent, values

    for name, recipe in NUMERIC.items():
        for boundary in (min, max):
            inputs = values(recipe, {key: str(boundary(pool)) for key, pool in recipe.pool.items()})
            assert all(sp.simplify(forward-confirmed).equals(0) for forward, confirmed in
                       zip(recipe.forward(**inputs), independent(name, inputs), strict=True)), name


def test_revised_pack_requires_new_audit_even_for_retained_recipe(tmp_path, prepared):
    original, _ = prepared
    revised = tmp_path / "r2"
    summary = prepare(revised, revision=2)
    items = load_items(revised)
    assert summary["replacement_count"] == 12
    assert all(item.revision == 2 for item in items.values())
    old = load_items(original)["capacitor-energy"]
    identical_presentation = old.model_copy(update={"revision": 2})
    assert audit_key(verify(old, RULES_DICT)["hashes"]) != audit_key(
        verify(identical_presentation, RULES_V2.model_dump())["hashes"])
    stale = BlindResponse(question="Q1", audit_input_hash=audit_key(verify(old, RULES_DICT)["hashes"]),
                          independent_answer=[1], reasoning="Historical fixture.", defects=[], confidence="high")
    with pytest.raises(ValueError, match="mismatched audit response"):
        intake(revised, [stale])
    assert set(intake(original, [stale])) == {"Q1"}


def test_new_models_solve_at_bounds_and_across_saturation_regimes():
    import sympy as sp
    from denken3.theory.advanced import ADVANCED, solve
    from denken3.theory.numeric import values

    for name, recipe in ADVANCED.items():
        for boundary in (min, max):
            p = values(recipe, {key: str(boundary(pool)) for key, pool in recipe.pool.items()})
            assert all(sp.simplify(answer - separate) == 0
                       for answer, separate in zip(recipe.forward(**p), solve(name, p), strict=True)), name
    name = "opamp-saturation-criterion"
    unsaturated = {"v": 2, "g": 4, "f": 5, "l": 12}
    saturated = {"v": 6, "g": 2, "f": 9, "l": 5}
    for scenario in (unsaturated, saturated):
        p = {key: sp.Integer(value) for key, value in scenario.items()}
        assert solve(name, p) == ADVANCED[name].forward(**p)


@pytest.mark.parametrize("name", ("separate-meter-adapters", "dielectric-two-boundaries"))
def test_audit_condition_cannot_be_removed_without_rejection(name):
    candidate = generate(name, 17)
    original = candidate.stem
    candidate.stem = original.replace("別々に1個ずつ", "1個だけ").replace("真空（比誘電率1）", "媒質")
    assert candidate.stem != original
    result = verify(candidate, RULES_V2.model_dump())
    assert result["status"] == "rejected"
    assert any(record["code"] == "E_THEORY_PRESENTATION" for record in result["diagnostics"])


def test_flagged_audit_recipes_cannot_be_registered_for_new_use(tmp_path):
    registry = Registry(tmp_path / "retired.sqlite3")
    for name in ("meter-dual-range", "dielectric-insertion"):
        with pytest.raises(ValueError, match="superseded"):
            registry.register_recipe(Ref(id=name, revision=1), Recipe(
                implementation=name, implementation_sha256=recipe_sha256(name),
                author="Test workflow", scope="Historical recipe only",
                signature=Signature(numbers=signature_for(name)), input_constraints=[YES],
                knowledge=[Ref(id="atom", revision=1)], template=Ref(id="template", revision=1),
                verifiers=[Ref(id="quality", revision=1), Ref(id="logic", revision=1)],
            ))
