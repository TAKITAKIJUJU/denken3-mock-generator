"""Knowledge and recipe registration, model checks and audit transitions."""

from datetime import date
from pathlib import Path
from typing import Annotated

from pydantic import Field, validate_call

from .. import recipes, verify as gates
from ..audit import audit_key
from ..exam import ROOT
from ..job import file_digest
from ..models import FixedRules, digest
from ..theory.generate import HISTORICAL_ONLY, IMPLEMENTATIONS, registered_question, signature_for
from .logic import Bindings, Not, prove
from .models import (Artifact, Atom, Candidate, CausalRule, Certification, Evidence, LegalVersion,
                     LegalContext, NormRule, ProblemReview, Recipe, Ref, Review)
from .store import ANCESTORS, KnowledgeStore

ARTIFACTS = {
    "exam-html": ("template", ("templates/exam.html.j2", "templates/blind.html.j2", "denken3/exam.py")),
    "quality-gates": ("verifier", ("denken3/verify.py", "denken3/circuits.py", "denken3/choices.py",
                                    "denken3/models.py", "denken3/audit.py", "denken3/theory/generate.py",
                                    "denken3/theory/numeric.py", "denken3/theory/advanced.py",
                                    "denken3/theory/concepts.py", "denken3/theory/compose.py",
                                    "denken3/theory/figures.py", "denken3/theory/knowledge_formats.py",
                                    "denken3/theory/skills.py", "denken3/theory/fixed.py", "requirements.lock")),
    "logic-verifier": ("verifier", ("denken3/knowledge/logic.py", "denken3/knowledge/models.py",
                                     "denken3/knowledge/workflow.py", "denken3/theory/concepts.py",
                                     "requirements.lock")),
}
RECIPE_SIGNATURES = {"rl-loop": {"v": "V", "r": "ohm", "l": "H", "f": "Hz"},
                     "series-parallel": {"v": "V", "r": "ohm", "p": "ohm", "q": "ohm", "s": "ohm"}}


def artifact(implementation):
    kind, files = ARTIFACTS[implementation]
    return Artifact(kind=kind, implementation=implementation,
                    sha256=digest({name: file_digest(ROOT / name) for name in files}))


def recipe_sha256(implementation=None):
    recipe_code = file_digest(Path(recipes.__file__))
    if implementation not in IMPLEMENTATIONS:
        return recipe_code
    files = ("generate.py", "numeric.py", "advanced.py", "concepts.py", "compose.py", "figures.py", "knowledge_formats.py")
    return digest([recipe_code, {name: file_digest(ROOT / "denken3" / "theory" / name) for name in files}])


def check_artifact(payload):
    if payload != artifact(payload.implementation):
        raise ValueError("registered artifact does not match installed code")


def check_recipe(payload):
    expected = (signature_for(payload.implementation) if payload.implementation in IMPLEMENTATIONS
                else RECIPE_SIGNATURES[payload.implementation])
    if (payload.implementation_sha256 != recipe_sha256(payload.implementation) or
            payload.signature.numbers != expected or payload.signature.booleans):
        raise ValueError("registered recipe does not match the installed implementation and input signature")


def _project(signature, bindings):
    return Bindings(numbers={key: value for key, value in bindings.numbers.items() if key in signature.numbers},
                    booleans={key: value for key, value in bindings.booleans.items() if key in signature.booleans})


def _outcome(result):
    return result.model_dump(mode="json")


def _scope(signature, conditions, exceptions, bindings):
    bindings = _project(signature, bindings)
    checks = []
    for expression in conditions:
        result = prove(signature, [], expression, bindings)
        checks.append({"check": "condition", **_outcome(result)})
    for expression in exceptions:
        result = prove(signature, [], Not(op="not", argument=expression), bindings)
        checks.append({"check": "exception_excluded", **_outcome(result)})
    return checks


class Registry(KnowledgeStore):
    def register_evidence(self, ref: Ref, payload: Evidence, *, content: bytes | None = None):
        payload = Evidence.model_validate(payload)
        if payload.catalog:
            self._check_catalog(payload.catalog)
        elif content is None:
            raise ValueError("source bytes required")
        else:
            payload.check_bytes(content)
        with self.transaction() as db:
            return self._register(db, ref, payload, [], status="recorded")

    def register_legal(self, ref: Ref, payload: LegalVersion):
        payload = LegalVersion.model_validate(payload)
        with self.transaction() as db:
            source = self._payload(self._active(db, payload.citation.evidence, kind="evidence"))
            if source.origin != payload.authority:
                raise ValueError("legal authority differs from its source channel")
            citations = [payload.citation, *(entry.citation for entry in payload.transitions)]
            return self._register(db, ref, payload, [(c.evidence, "evidence") for c in citations], status="pending")

    def register_atom(self, ref: Ref, payload: Atom):
        payload = Atom.model_validate(payload)
        links = [(citation.evidence, "evidence") for citation in payload.citations]
        links.extend((prerequisite, "atom") for prerequisite in payload.prerequisites)
        if isinstance(payload.rule, NormRule):
            links.append((payload.rule.legal, "legal"))
        with self.transaction() as db:
            if isinstance(payload.rule, NormRule):
                legal = self._payload(self._active(db, payload.rule.legal, kind="legal"))
                if (set(legal.signature.booleans) - set(payload.signature.booleans)
                        or any(payload.signature.numbers.get(key) != unit
                               for key, unit in legal.signature.numbers.items())):
                    raise ValueError("legal symbols do not bind to the knowledge signature")
            sources = [self._payload(self._active(db, link, kind="evidence"))
                       for link, kind in links if kind == "evidence"]
            if payload.origin == "ai_analysis" and not any(source.catalog for source in sources):
                raise ValueError("catalog AI analysis requires catalog provenance")
            if payload.origin != "synthetic" and all(source.origin == "synthetic" for source in sources):
                raise ValueError("synthetic evidence requires synthetic knowledge provenance")
            return self._register(db, ref, payload, links, status="pending")

    def register_artifact(self, ref: Ref, payload: Artifact):
        check_artifact(payload)
        with self.transaction() as db:
            return self._register(db, ref, payload, [], status="recorded")

    def register_recipe(self, ref: Ref, payload: Recipe):
        payload = Recipe.model_validate(payload)
        if payload.implementation in HISTORICAL_ONLY:
            raise ValueError("the audited recipe has been superseded")
        check_recipe(payload)
        links = [(atom, "atom") for atom in payload.knowledge]
        links += [(payload.template, "template"), *((v, "verifier") for v in payload.verifiers)]
        with self.transaction() as db:
            verifiers = {self._payload(self._active(db, candidate, kind="verifier")).implementation
                         for candidate in payload.verifiers}
            if verifiers != {"quality-gates", "logic-verifier"}:
                raise ValueError("recipe must use both independent quality and logic verifiers")
            for atom_ref in payload.knowledge:
                self._active(db, atom_ref, kind="atom")
                chain = self._validate_chain(db, atom_ref, date.today(), None, check_periods=False)
                for row in chain:
                    if row["kind"] not in {"atom", "legal"}:
                        continue
                    signature = self._payload(row).signature
                    if signature.booleans or any(payload.signature.numbers.get(key) != unit
                                                 for key, unit in signature.numbers.items()):
                        raise ValueError("knowledge symbols do not bind to recipe inputs")
            return self._register(db, ref, payload, links, status="registered")

    def certify(self, ref: Ref, certificate: Certification):
        certificate = Certification.model_validate(certificate)
        with self.transaction() as db:
            row = self._active(db, ref, kind="recipe")
            recipe = self._payload(row)
            self._validate_chain(db, ref, certificate.effective.start, None, check_periods=False)
            if recipe.author.strip().casefold() == certificate.auditor.strip().casefold():
                raise ValueError("recipe certification requires an independent auditor")
            db.execute("INSERT INTO certifications(id, revision, body) VALUES (?, ?, ?)",
                       (*ref.key(), certificate.model_dump_json()))
            self._event(db, ref, row["status"], row["status"], "certification recorded",
                        certificate.model_dump(mode="json"))

    @staticmethod
    def _atom_checks(atom, bindings, legal=None):
        conditions = [*atom.conditions]
        if isinstance(atom.rule, CausalRule):
            conditions.append(atom.rule.cause)
        checks = _scope(atom.signature, conditions, atom.exceptions, bindings)
        if atom.exception_status == "unverified":
            checks.append({"check": "exception_review", "truth": "UNKNOWN", "diagnostic": "insufficient"})
        if legal:
            checks += _scope(legal.signature, [legal.applicability],
                             [*legal.exceptions, *(entry.condition for entry in legal.transitions)], bindings)
            if legal.exception_status == "unverified":
                checks.append({"check": "legal_exception_review", "truth": "UNKNOWN", "diagnostic": "insufficient"})
        if all(check["truth"] == "TRUE" for check in checks):
            result = prove(atom.signature, conditions, atom.rule.proposition, _project(atom.signature, bindings))
            checks.append({"check": "claim", **_outcome(result)})
        return checks

    def evaluate(self, ref: Ref, bindings: Bindings, *, day, legal_context=None):
        """Return model diagnostics alongside the recorded knowledge review state."""
        with self.transaction(write=False) as db:
            self._validate_chain(db, ref, day, legal_context)
            row = self._active(db, ref, kind="atom")
            atom = self._payload(row)
            if (bindings.numbers.keys() - atom.signature.numbers.keys()
                    or bindings.booleans.keys() - set(atom.signature.booleans)):
                raise ValueError("binding for an undeclared atom symbol")
            legal = self._payload(self._row(db, atom.rule.legal)) if isinstance(atom.rule, NormRule) else None
            legal = self._applicable_legal(legal, legal_context)
            return {"knowledge_status": row["status"], "checks": self._atom_checks(atom, bindings, legal)}

    @staticmethod
    def _applicable_legal(legal, context):
        if legal is None:
            return None
        return legal.model_copy(update={"transitions": [entry for entry in legal.transitions
                                                       if entry.period.includes(context.legal_basis_date)]})

    @validate_call
    def generate(self, ref: Ref, recipe: Ref, *, seed: Annotated[int, Field(strict=True, ge=0, le=2**32-1)],
                 knowledge_date: date, rules: FixedRules, legal_context: LegalContext | None = None,
                 presentation_revision: Annotated[int, Field(strict=True, ge=1, le=100)] | None = None):
        """Run the installed recipe, SMT checks and independent local verifier on one candidate."""
        with self.transaction(write=False) as db:
            chain = self._validate_chain(db, recipe, knowledge_date, legal_context)
            definition = self._payload(self._active(db, recipe, kind="recipe"))
            atoms = []
            for row in sorted(chain, key=lambda entry: entry["id"]):
                if row["kind"] != "atom":
                    continue
                candidate = Ref(id=row["id"], revision=row["revision"])
                atom = self._payload(row)
                legal = self._payload(self._row(db, atom.rule.legal)) if isinstance(atom.rule, NormRule) else None
                atoms.append((candidate, atom, self._applicable_legal(legal, legal_context), row["status"]))

        item = registered_question(definition.implementation, seed, revision=presentation_revision or ref.revision)
        if definition.implementation in IMPLEMENTATIONS:
            item = item.model_copy(update={"revision": presentation_revision or ref.revision})
        bindings = Bindings(numbers=item.parameters)
        recipe_checks = _scope(definition.signature, definition.input_constraints, definition.forbidden, bindings)
        knowledge_checks = [{"ref": atom_ref.model_dump(), "knowledge_status": status,
                             "checks": self._atom_checks(atom, bindings, legal)}
                            for atom_ref, atom, legal, status in atoms]
        verification = gates.verify(item, rules.model_dump(mode="json"))
        verdict = verification["status"]
        if verdict == "audit_pending" and (any(check["truth"] != "TRUE" for check in recipe_checks) or
                any(check["truth"] != "TRUE" for row in knowledge_checks for check in row["checks"])):
            verdict = "hold"
        evidence = {"recipe_checks": recipe_checks, "knowledge_checks": knowledge_checks, "verdict": verdict,
                    "local_diagnostics": verification["diagnostics"],
                    "audit_input_sha256": audit_key(verification["hashes"])}
        payload = Candidate(recipe=recipe, seed=seed, author=definition.author, knowledge_date=knowledge_date,
                            presentation_revision=presentation_revision,
                            legal_context=legal_context, input_sha256=digest(item.model_dump(mode="json")),
                            rules_sha256=digest(rules.model_dump(mode="json")), local_hashes=verification["hashes"],
                            audit_input_sha256=evidence["audit_input_sha256"], verdict=verdict)
        with self.transaction() as db:
            # Recheck snapshot after solving so a concurrent revocation cannot be bypassed.
            self._validate_chain(db, recipe, knowledge_date, legal_context)
            existing = db.execute("SELECT 1 FROM records WHERE (id, revision)=(?, ?)", ref.key()).fetchone()
            fingerprint = self._register(db, ref, payload, [(recipe, "recipe")], status=verdict)
            if not existing:
                self._event(db, ref, verdict, verdict, "local verification", evidence)
        return {"candidate_sha256": fingerprint, **evidence}, item

    def review(self, ref: Ref, review: Review | ProblemReview):
        review = type(review).model_validate(review)
        with self.transaction() as db:
            row = self._active(db, ref)
            payload = self._payload(row)
            transitions = {"atom": "specialist_verified", "legal": "specialist_verified",
                           "problem": "approved"}
            required = "audit_pending" if row["kind"] == "problem" else "pending"
            if (row["kind"] not in transitions or row["status"] != required
                    or row["sha256"] != review.subject_sha256):
                raise ValueError("review does not match a pending revision")
            self._validate_chain(db, ref, date.today(), None, check_periods=False)
            if review.decision == "reject":
                self._invalidate(db, ref, "review rejected dependency", include_root=False)
                self._transition(db, ref, row, "rejected",
                                 "independent review rejected", review.model_dump(mode="json"))
                return
            if isinstance(payload, (Atom, Candidate)) and payload.author.strip().casefold() == review.reviewer.strip().casefold():
                raise ValueError("review must be independent of the author")
            ancestors = db.execute(ANCESTORS + "SELECT r.* FROM records r JOIN ancestors USING(id, revision)",
                                   ref.key()).fetchall()
            for ancestor in ancestors:
                value = self._payload(self._active(db, Ref(id=ancestor["id"], revision=ancestor["revision"])))
                if isinstance(value, Evidence):
                    if value.catalog:
                        self._check_catalog(value.catalog)
                    if value.origin == "synthetic":
                        raise ValueError("synthetic evidence cannot support professional approval")
                if isinstance(value, Atom) and value.origin in ("synthetic", "ai_analysis"):
                    raise ValueError("review an authored knowledge revision with independent evidence")
                if isinstance(value, (Atom, LegalVersion)) and value.exception_status == "unverified":
                    raise ValueError("exception review is unresolved")
                if isinstance(value, LegalVersion) and value.effective is None:
                    raise ValueError("legal coverage is unresolved")
                review_requires_ancestor = isinstance(payload, (Candidate, Atom)) and (
                    ancestor["id"], ancestor["revision"]) != ref.key()
                if review_requires_ancestor:
                    if isinstance(value, (Atom, LegalVersion)) and ancestor["status"] != "specialist_verified":
                        raise ValueError("knowledge and legal reviews are required")
                if isinstance(value, Artifact):
                    check_artifact(value)
                if isinstance(value, Recipe):
                    check_recipe(value)
            if isinstance(payload, Candidate):
                self._validate_chain(db, ref, date.today(), payload.legal_context)
                self._check_problem_review(db, ref, payload, review)
            self._transition(db, ref, row, transitions[row["kind"]], "independent review recorded",
                             review.model_dump(mode="json"))


    def _check_problem_review(self, db, ref, candidate, review):
        if not isinstance(review, ProblemReview):
            raise ValueError("problem approval requires a bound independent specialist answer")
        response = review.independent_answer
        if response.question != candidate.input_sha256 or response.audit_input_hash != candidate.audit_input_sha256:
            raise ValueError("specialist answer is bound to a different problem")
        recipe = self._payload(self._active(db, candidate.recipe, kind="recipe"))
        item = registered_question(recipe.implementation, candidate.seed, revision=candidate.presentation_revision or ref.revision)
        if recipe.implementation in IMPLEMENTATIONS:
            item = item.model_copy(update={"revision": candidate.presentation_revision or ref.revision})
        if digest(item.model_dump(mode="json")) != candidate.input_sha256:
            raise ValueError("regenerated problem differs from locally verified input")
        expected = [next(index for index, choice in enumerate(part.choices, 1) if choice.id == part.answer)
                    for part in item.parts]
        if response.defects or response.confidence == "low" or response.independent_answer != expected:
            raise ValueError("independent answer did not clear specialist review")

    def approval_status(self, ref: Ref):
        """Check current eligibility for future use without mutating frozen artifacts."""
        with self.transaction(write=False) as db:
            row = self._row(db, ref)
            if row["kind"] != "problem" or row["status"] != "approved":
                return row["status"]
            problem = self._payload(row)
            try:
                self._validate_chain(db, ref, date.today(), problem.legal_context)
            except ValueError:
                return "stale"
            return "approved"
