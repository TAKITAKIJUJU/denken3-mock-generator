"""Owner-approved Route 1: original-only 3x2 natural mock generator & verifier.

Separate entrypoint from tools/phase2a_dot.py (which remains untouched for the
3-origin mixed contract). Builds fresh Theory (3 forms x 18 majors) and Power
(3 forms x 17 majors) original-only mocks with:
  - zero family reuse across all 3 forms in each subject,
  - validated explanation-2way/v1 on every single subquestion,
  - 3 distinct pandapower_NR_SuperLU sparse-LU verified families across Power's 3 forms,
  - official 31-year + recent-6-sitting domain balance & answer-position balance
    enforced via natural_multiform.solve (CP-SAT),
  - strict preservation of the opamp_noninv:iin HOLD boundary,
  - fail-closed refusal to write inside any .git repository tree.

Never prints or logs question stems, answers, or explanations.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
import random
import tempfile
import zipfile

import sympy as sp

from . import bank_ac
from . import bank_electronics
from . import full_families
from . import natural_multiform as nm
from . import original_expansion_pool as exp
from . import power_calc
from . import power_sparse_third as sp3
from . import sector_assembly as sa
from . import theory_full_exam as tfe
from .bank_blind import solve_learner_blind
from .bank_corpus import max_similarity
from .bank_engineering import format_choice, too_close
from .bank_learner import render_learner
from .bank_svg import render_learner_svg
from .explanation2way import validate_explanation2way
from .theory_bank import (
    PAST_THRESHOLD,
    PEER_THRESHOLD,
    STAGES,
    _fingerprint,
    _format_learner_five,
    learner_blind_projection,
)
from .twoway_calculation import project_calculation_2way

SCHEMA = "original-natural-mock-batch/v1"
POWER_DOMAINS = sa.FRAME["power"][3]
THEORY_DOMAINS = tfe.DOMAINS

_POWER_SECOND_B_KINDS = (
    "pw_b2_two_load_radial",
    "pw_b2_daily_reservoir",
    "pw_b2_extraction_balance",
)


def _hash(obj) -> str:
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(f"HOLD: {msg}")


def _require_outside_git(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    for parent in (resolved, *resolved.parents):
        if (parent / ".git").exists():
            raise ValueError("HOLD: output path must be outside any git repository")
    return resolved


def _offline_corpus(subject: str, count: int) -> tuple[str, ...]:
    return tuple(f"__offline_placeholder_{subject}_{i:04d}__" for i in range(count))


def load_optional_corpus_zip(corpus_zip: Path | None) -> tuple[tuple[str, ...], tuple[str, ...], dict]:
    """Load real private replay corpus stems when provided, else explicit offline placeholders."""
    if corpus_zip is None:
        return (
            _offline_corpus("theory", 579),
            _offline_corpus("power", 539),
            {"checked": False, "mode": "offline_unchecked", "zip_sha256": None},
        )
    zpath = Path(corpus_zip).expanduser().resolve()
    _require(zpath.is_file(), "corpus zip not found")
    zhash = sha256(zpath.read_bytes()).hexdigest()
    theory_stems = None
    power_stems = None
    with zipfile.ZipFile(zpath, "r") as zf:
        for name in zf.namelist():
            low = name.lower()
            if not low.endswith(".json"):
                continue
            try:
                data = json.loads(zf.read(name).decode("utf-8"))
            except Exception:
                continue
            rows = None
            if isinstance(data, list) and all(isinstance(x, str) and x.strip() for x in data):
                rows = tuple(data)
            elif isinstance(data, dict):
                for key in ("stems", "occurrences", "items", "questions"):
                    val = data.get(key)
                    if isinstance(val, list) and val:
                        if all(isinstance(x, str) and x.strip() for x in val):
                            rows = tuple(val)
                            break
                        if all(isinstance(x, dict) and isinstance(x.get("stem"), str) and x["stem"].strip() for x in val):
                            rows = tuple(x["stem"] for x in val)
                            break
            if rows is None:
                continue
            if len(rows) == 579 and ("theory" in low or theory_stems is None):
                theory_stems = rows
            elif len(rows) == 539 and ("power" in low or power_stems is None):
                power_stems = rows
    _require(theory_stems is not None and len(theory_stems) == 579, "corpus zip missing 579 Theory stems")
    _require(power_stems is not None and len(power_stems) == 539, "corpus zip missing 539 Power stems")
    return (
        theory_stems,
        power_stems,
        {"checked": True, "mode": "private_corpus_replay", "zip_sha256": zhash},
    )


def _assert_no_forbidden_route(group: dict) -> None:
    for part in group["parts"]:
        if part.get("kind") == "opamp_noninv" and part.get("target") == "iin":
            raise ValueError("HOLD: forbidden opamp_noninv:iin route detected")


def _make_legacy_single_a(kind: str, seed: int, corpus: tuple[str, ...]) -> dict | None:
    """Generate a single-part A candidate for non-PAIR legacy families (zener, parallel_resonance)."""
    engine = bank_electronics if kind == "zener" else bank_ac
    domain = "electronics" if kind == "zener" else "ac"
    rng = random.Random(int(_fingerprint(["route1/legacyA/1", kind, seed])[:16], 16))
    for attempt in range(8):
        try:
            case = engine.make_case(kind, rng, (seed + attempt) % 3)
            ans, mutations, steps = engine.author(case)
            if sp.simplify(engine.verify(case) - ans) != 0:
                continue
            rng.shuffle(mutations)
            options, pos, reasons, removed = _format_learner_five(ans, mutations, rng, case["target"])
            part = dict(
                case,
                id=f"legA-{seed}-{attempt}-{kind}",
                domain=domain,
                unit_target=case["target"],
                case_fingerprint=_fingerprint([case, seed, attempt]),
                stem=render_learner(case),
                choices=options,
                answer_index=pos,
                answer_id=options[pos]["id"],
                distractor_reasons=reasons,
                removed_distractors=removed,
                steps=steps,
                svg=render_learner_svg(case),
                exact_answer=str(ans),
                status="candidate",
                gates_passed=True,
                points=5,
            )
            past = max_similarity(part["stem"], corpus)
            if past >= PAST_THRESHOLD:
                continue
            if solve_learner_blind(learner_blind_projection(part)) != part["answer_id"]:
                continue
            part.update(
                past_score=past,
                peer_score=0.0,
                gates=dict(
                    zip(
                        STAGES,
                        (
                            "exact_match",
                            "five_separated_3sf",
                            "below_threshold",
                            "below_threshold",
                            "exactly_one_displayed_choice",
                            "schemdraw_generated",
                        ),
                    )
                ),
            )
            part = project_calculation_2way(part)
            part["gates"] = {**part["gates"], "explanation2way": "validated"}
            group = tfe._group("A", [part])
            group["family"] = kind
            group["source_type"] = "calculation"
            return group
        except (ArithmeticError, ValueError, TypeError, RuntimeError, KeyError):
            continue
    return None


def _finalize_candidates(raw_items: list[tuple[dict, str]], prefix: str) -> list[dict]:
    """Batch-project display choices once via online/contracts.mjs and deduplicate by (family, positions)."""
    groups = [g for g, _ in raw_items]
    invalid = tfe._project_choices(groups) if groups else {}
    candidates: list[dict] = []
    seen_sig: set[tuple] = set()
    for g, family in raw_items:
        if any(p["id"] in invalid for p in g["parts"]):
            continue
        positions = tuple(p["answer_index"] + 1 for p in g["parts"])
        sig = (family, positions)
        if sig in seen_sig:
            continue
        seen_sig.add(sig)
        g["id"] = f"{prefix}-{_hash([family, g['id'], positions, len(candidates)])[:20]}"
        candidates.append(g)
    return candidates


def _build_theory_candidates(seed: int, corpus: tuple[str, ...], corpus_checked: bool, *, variants: int = 4) -> list[dict]:
    """Build multi-variant Theory candidates across all 55 distinct original families."""
    raw_items: list[tuple[dict, str]] = []

    def collect(group: dict, family: str) -> None:
        _assert_no_forbidden_route(group)
        g = deepcopy(group)
        g["family"] = family
        g["source_type"] = "calculation"
        for p in g["parts"]:
            p["points"] = 5
            if "unit_target" not in p:
                p["unit_target"] = p["target"]
            if not corpus_checked:
                p["gates"] = {**p.get("gates", {}), "past_similarity": "offline_unchecked"}
        raw_items.append((g, family))

    exp_a = [s for s in exp.A_SPECS if s.subject == "theory"]
    exp_b = [s for s in exp.B_SPECS if s.subject == "theory"]
    real_corpus = corpus if corpus_checked else ()

    for v in range(variants):
        vseed = seed + v * 1009

        # 1. Existing 35 full_families Theory A
        for k in full_families.KINDS:
            row = full_families.make_extension(k, vseed, corpus, (), require_2way=True)
            if row.get("status") == "candidate" and row.get("gates_passed") is True:
                grp = tfe._group("A", [row])
                collect(grp, k)

        # 2. Existing 2 non-PAIR legacy Theory A (zener, parallel_resonance)
        for k in ("zener", "parallel_resonance"):
            grp = _make_legacy_single_a(k, vseed, corpus)
            if grp is not None:
                collect(grp, k)

        # 3. Additive 6 Theory A (fast pure SymPy)
        for spec in exp_a:
            try:
                grp = exp.generate_a_group(spec, vseed, corpus=real_corpus)
                collect(grp, spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

        # 4. Existing 7 Theory B pairs (opamp_noninv uses gain+vout; NEVER iin)
        pair_groups, _ = tfe.pair_candidates(vseed, corpus)
        for pg in pair_groups:
            try:
                proj_parts = [project_calculation_2way(p) for p in pg["parts"]]
                for p in proj_parts:
                    p["gates"] = {**p["gates"], "explanation2way": "validated"}
                pg2 = {**pg, "parts": proj_parts}
                collect(pg2, pg2["kind"])
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

        # 5. Additive 5 Theory B pairs
        for spec in exp_b:
            try:
                grp = exp.generate_b_group(spec, vseed, corpus=real_corpus)
                collect(grp, spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

    # Extra fast deterministic draws on pure-SymPy expansion pool to span natural 1..5 positions
    for v in range(variants, max(variants * 8, 32)):
        vseed = seed + v * 1009
        for spec in exp_a:
            try:
                collect(exp.generate_a_group(spec, vseed, corpus=real_corpus), spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue
        for spec in exp_b:
            try:
                collect(exp.generate_b_group(spec, vseed, corpus=real_corpus), spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

    return _finalize_candidates(raw_items, "th")


def _build_power_candidates(seed: int, corpus: tuple[str, ...], corpus_checked: bool, *, variants: int = 4) -> list[dict]:
    """Build multi-variant Power candidates across all 51 distinct original families (incl. 3 sparse-LU)."""
    raw_items: list[tuple[dict, str]] = []

    def collect(group: dict, family: str) -> None:
        g = deepcopy(group)
        g["family"] = family
        g["source_type"] = "calculation"
        for p in g["parts"]:
            p["points"] = 5
            if "unit_target" not in p:
                p["unit_target"] = p["target"]
            if not corpus_checked:
                p["gates"] = {**p.get("gates", {}), "past_similarity": "offline_unchecked"}
        raw_items.append((g, family))

    exp_a = [s for s in exp.A_SPECS if s.subject == "power"]
    exp_b = [s for s in exp.B_SPECS if s.subject == "power"]
    real_corpus = corpus if corpus_checked else ()

    for v in range(variants):
        vseed = seed + v * 1009

        # 1. Existing 23 power_blueprints (20 A + 3 B, incl. sparse #1 pw_feeder_pair)
        for pg in power_calc.generate_power_groups(vseed, corpus, require_2way=True):
            collect(pg, pg["kind"])

        # 2. Existing 3 power_second_b wrapped with 2WAY (incl. sparse #2 pw_b2_two_load_radial)
        for kind in _POWER_SECOND_B_KINDS:
            try:
                grp = exp.generate_power_second_b_with_2way(kind, vseed, corpus=real_corpus)
                collect(grp, kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

        # 3. New 3rd pandapower_NR_SuperLU sparse-LU Power B family
        try:
            grp = sp3.generate_group(vseed, corpus=real_corpus)
            collect(grp, sp3.KIND)
        except (ArithmeticError, ValueError, TypeError, RuntimeError):
            continue

        # 4. Additive 22 Power A
        for spec in exp_a:
            try:
                grp = exp.generate_a_group(spec, vseed, corpus=real_corpus)
                collect(grp, spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

        # 5. Additive 2 Power B
        for spec in exp_b:
            try:
                grp = exp.generate_b_group(spec, vseed, corpus=real_corpus)
                collect(grp, spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

    # Extra fast deterministic draws on pure-SymPy expansion pool to span natural 1..5 positions
    for v in range(variants, max(variants * 8, 32)):
        vseed = seed + v * 1009
        for spec in exp_a:
            try:
                collect(exp.generate_a_group(spec, vseed, corpus=real_corpus), spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue
        for spec in exp_b:
            try:
                collect(exp.generate_b_group(spec, vseed, corpus=real_corpus), spec.kind)
            except (ArithmeticError, ValueError, TypeError, RuntimeError):
                continue

    return _finalize_candidates(raw_items, "pw")


def _candidate_conflicts(candidates: list[dict]) -> list[tuple[str, str]]:
    """Pairwise stem-similarity conflicts between candidates of different families."""
    conflicts: list[tuple[str, str]] = []
    stems = [tuple(p["stem"] for p in g["parts"]) for g in candidates]
    for i, j in itertools.combinations(range(len(candidates)), 2):
        if candidates[i]["family"] == candidates[j]["family"]:
            continue
        if any(max_similarity(s, stems[j]) >= PEER_THRESHOLD for s in stems[i]):
            conflicts.append((candidates[i]["id"], candidates[j]["id"]))
    return conflicts


def _to_stock(candidates: list[dict], subject: str) -> list[nm.Stock]:
    rows = []
    for g in candidates:
        rows.append(
            nm.Stock(
                key=g["id"],
                family=g["family"],
                section=g["section"],
                kind="C",
                domain=g["domain"],
                field_positions=tuple(p["answer_index"] + 1 for p in g["parts"]),
                sparse_verified=(sa._sparse(g) if subject == "power" else False),
            )
        )
    return rows


def _solve_subject_three_forms(subject: str, candidates: list[dict], *, max_seconds: int = 30) -> tuple[list[dict], dict]:
    """Assemble 3 non-overlapping forms via natural_multiform.solve (zero relaxation)."""
    stock = _to_stock(candidates, subject)
    by_key = {g["id"]: g for g in candidates}
    conflicts = _candidate_conflicts(candidates)
    if subject == "theory":
        targets = tuple(
            nm.Target(
                sitting=f"original-theory-{i + 1}",
                a={"C": 14},
                b={"C": 4},
                b_slots=("C", "C", "C", "C"),
            )
            for i in range(3)
        )
        res = nm.solve(
            "theory",
            stock,
            targets,
            conflicts=conflicts,
            max_seconds=max_seconds,
            require_power_sparse=False,
        )
    else:
        targets = tuple(
            nm.Target(
                sitting=f"original-power-{i + 1}",
                a={"C": 14},
                b={"C": 3},
                b_slots=None,
            )
            for i in range(3)
        )
        res = nm.solve(
            "power",
            stock,
            targets,
            conflicts=conflicts,
            max_seconds=max_seconds,
            require_power_sparse=True,
        )
    _require(res.get("state") == "FEASIBLE" and len(res.get("forms", [])) == 3,
             f"{subject} CP-SAT solve failed: state={res.get('state')} proof={res.get('proof')}")

    forms = []
    for form_idx, fmeta in enumerate(res["forms"], start=1):
        majors = []
        for qnum, key in enumerate(fmeta["keys"], start=1):
            g = deepcopy(by_key[key])
            g["question_number"] = qnum
            g["elective"] = bool(subject == "theory" and qnum in (17, 18))
            g["sparse_verified"] = bool(sa._sparse(g) if subject == "power" else False)
            majors.append(g)
        forms.append(
            {
                "form_id": f"{subject}-original-form-{form_idx}",
                "sitting": fmeta["sitting"],
                "subject": subject,
                "mode": "過去問傾向の自然再現模試",
                "origin": "original",
                "time_minutes": 90,
                "majors": majors,
                "scored_routes": fmeta["scored_routes"],
                "verified_sparse_lu_majors": fmeta["verified_sparse_lu_majors"],
            }
        )
    return forms, {
        "state": res["state"],
        "candidate_instances": len(candidates),
        "distinct_families_available": len({g["family"] for g in candidates}),
        "conflicts_count": len(conflicts),
    }


def generate(
    output_path: str | Path,
    *,
    seed: int = 20261221,
    corpus_zip: str | Path | None = None,
    variants: int = 4,
    max_seconds: int = 30,
) -> dict:
    """Generate and verify a 3-form Theory + 3-form Power original-only batch outside Git."""
    _require(type(seed) is int and 0 <= seed < 2**64, "seed must be uint64 integer")
    out = _require_outside_git(Path(output_path))
    th_corpus, pw_corpus, corpus_meta = load_optional_corpus_zip(Path(corpus_zip) if corpus_zip else None)
    checked = bool(corpus_meta["checked"])

    th_candidates = _build_theory_candidates(seed, th_corpus, checked, variants=variants)
    pw_candidates = _build_power_candidates(seed, pw_corpus, checked, variants=variants)

    th_forms, th_solver = _solve_subject_three_forms("theory", th_candidates, max_seconds=max_seconds)
    pw_forms, pw_solver = _solve_subject_three_forms("power", pw_candidates, max_seconds=max_seconds)

    payload = {
        "schema": SCHEMA,
        "route": "route1_original_only",
        "mode_label": "過去問傾向の自然再現模試",
        "origin": "original",
        "approval": False,
        "seed": seed,
        "corpus": corpus_meta,
        "subjects": {
            "theory": {
                "subject_label": "理論",
                "forms": th_forms,
                "solver": th_solver,
            },
            "power": {
                "subject_label": "電力",
                "forms": pw_forms,
                "solver": pw_solver,
            },
        },
    }

    old_umask = os.umask(0o077)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(out.parent),
            prefix=".orig_nat_mock_",
            suffix=".tmp",
            delete=False,
        ) as tf:
            tmp_path = Path(tf.name)
            json.dump(payload, tf, ensure_ascii=False, indent=2)
            tf.flush()
            os.fsync(tf.fileno())
        try:
            summary = verify(tmp_path)
            os.replace(tmp_path, out)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink()
            raise
    finally:
        os.umask(old_umask)
    return summary


def verify(batch_path: str | Path) -> dict:
    """Independently read back and verify a Route 1 original-only 3x2 batch."""
    path = Path(batch_path).expanduser().resolve()
    _require(path.is_file(), "batch file not found")
    data = json.loads(path.read_text(encoding="utf-8"))
    _require(data.get("schema") == SCHEMA, "invalid batch schema")
    _require(data.get("origin") == "original", "batch origin must be original")
    _require(data.get("approval") is False, "approval must remain false")

    subjects = data.get("subjects")
    _require(isinstance(subjects, dict) and set(subjects) == {"theory", "power"}, "expected theory and power subjects")

    summary: dict = {
        "status": "PASS",
        "schema": SCHEMA,
        "approval": False,
        "corpus_checked": bool(data.get("corpus", {}).get("checked")),
        "subjects": {},
    }

    all_part_ids: set[str] = set()
    all_fingerprints: set[str] = set()

    for subject, expected_majors, expected_b, domains in (
        ("theory", 18, 4, THEORY_DOMAINS),
        ("power", 17, 3, POWER_DOMAINS),
    ):
        sdata = subjects[subject]
        forms = sdata.get("forms")
        _require(isinstance(forms, list) and len(forms) == 3, f"{subject}: expected exactly 3 forms")

        used_families: set[str] = set()
        sparse_families: list[str] = []
        form_summaries = []

        # Collect all parts for single batch Node inspectDisplayLabels verification
        all_subject_groups = [m for f in forms for m in f.get("majors", [])]
        display_errors = tfe._project_choices(deepcopy(all_subject_groups))
        _require(not display_errors, f"{subject}: display contract errors on {len(display_errors)} parts")

        for fidx, form in enumerate(forms, start=1):
            majors = form.get("majors")
            _require(isinstance(majors, list) and len(majors) == expected_majors,
                     f"{subject} form {fidx}: expected {expected_majors} majors")

            form_sparse: list[str] = []
            part_count = 0

            for m_idx, m in enumerate(majors):
                sec = "A" if m_idx < 14 else "B"
                _require(m.get("section") == sec, f"{subject} form {fidx} Q{m_idx + 1}: section mismatch")
                dom = m.get("domain")
                _require(dom in domains, f"{subject} form {fidx} Q{m_idx + 1}: invalid domain {dom}")
                fam = m.get("family") or m.get("kind")
                _require(isinstance(fam, str) and fam, f"{subject} form {fidx} Q{m_idx + 1}: missing family")
                _require(fam not in used_families, f"{subject}: repeated family across forms ({fam})")
                used_families.add(fam)

                parts = m.get("parts")
                _require(isinstance(parts, list) and len(parts) == (1 if sec == "A" else 2),
                         f"{subject} form {fidx} Q{m_idx + 1}: invalid part count")

                if subject == "power" and sa._sparse(m):
                    form_sparse.append(fam)
                    sparse_families.append(fam)

                for p in parts:
                    part_count += 1
                    _require(not (p.get("kind") == "opamp_noninv" and p.get("target") == "iin"),
                             "forbidden opamp_noninv:iin route present")
                    _require(p.get("status") == "candidate" and p.get("gates_passed") is True,
                             f"{subject}: uncertified part {p.get('id')}")
                    pid = p.get("id")
                    fp = p.get("case_fingerprint")
                    _require(isinstance(pid, str) and pid and pid not in all_part_ids, f"duplicate part id {pid}")
                    _require(isinstance(fp, str) and fp and fp not in all_fingerprints, f"duplicate case_fingerprint {fp}")
                    all_part_ids.add(pid)
                    all_fingerprints.add(fp)

                    choices = p.get("choices")
                    ans_idx = p.get("answer_index")
                    ans_id = p.get("answer_id")
                    _require(isinstance(choices, list) and len(choices) == 5, f"{pid}: expected 5 choices")
                    _require(type(ans_idx) is int and 0 <= ans_idx < 5, f"{pid}: invalid answer_index")
                    _require(choices[ans_idx].get("id") == ans_id, f"{pid}: answer_id mismatch")
                    ids = [c.get("id") for c in choices]
                    texts = [c.get("text") for c in choices]
                    _require(len(set(ids)) == 5 and len(set(texts)) == 5, f"{pid}: duplicate choices")

                    unit_t = p.get("unit_target") or p.get("target")
                    for x, y in itertools.combinations(choices, 2):
                        _require(not too_close(x["text"], y["text"], unit_t), f"{pid}: choices too close")

                    exact_expr = sp.sympify(p["exact_answer"])
                    expected_label = format_choice(exact_expr, unit_t)
                    _require(choices[ans_idx]["text"] == expected_label, f"{pid}: winning choice text mismatch")

                    ex2 = p.get("explanation2way")
                    _require(isinstance(ex2, dict), f"{pid}: missing explanation2way")
                    validate_explanation2way(ex2, expected_kind="calculation", correct_index=ans_idx)

            # Check Theory elective domains distinct
            if subject == "theory":
                _require(majors[16]["domain"] != majors[17]["domain"],
                         f"theory form {fidx}: Q17 and Q18 share domain")

            # Check Power sparse-LU per form
            if subject == "power":
                _require(len(form_sparse) >= 1, f"power form {fidx}: missing pandapower_NR_SuperLU sparse major")

            # Check every scored route: domain bounds, answer-position bounds, no 3-consecutive
            route_domains = {}
            route_positions = {}
            for rname, scored in nm._routes(subject).items():
                dc = Counter(majors[n]["domain"] for n in scored)
                lo_d, hi_d = (2, 4) if subject == "theory" else (1, 4)
                for d in domains:
                    _require(lo_d <= dc[d] <= hi_d, f"{subject} form {fidx} route {rname}: domain {d} count {dc[d]} out of [{lo_d},{hi_d}]")
                route_domains[rname] = {d: dc[d] for d in domains}

                seq = [p["answer_index"] + 1 for n in scored for p in majors[n]["parts"]]
                pc = Counter(seq)
                lo_p, hi_p = (3, 5) if subject == "theory" else (4, 4)
                for k in range(1, 6):
                    _require(lo_p <= pc[k] <= hi_p, f"{subject} form {fidx} route {rname}: pos {k} count {pc[k]} out of [{lo_p},{hi_p}]")
                for idx in range(len(seq) - 2):
                    _require(not (seq[idx] == seq[idx + 1] == seq[idx + 2]),
                             f"{subject} form {fidx} route {rname}: 3 consecutive answer positions at {idx}")
                route_positions[rname] = {str(k): pc[k] for k in range(1, 6)}

            form_summaries.append(
                {
                    "form_id": form.get("form_id"),
                    "majors": len(majors),
                    "subquestions": part_count,
                    "a_majors": 14,
                    "b_majors": expected_b,
                    "domains": route_domains,
                    "answer_positions": route_positions,
                    "sparse_lu_families": form_sparse,
                }
            )

        if subject == "power":
            _require(len(set(sparse_families)) >= 3,
                     f"power: expected >= 3 distinct sparse-LU families across 3 forms, got {sparse_families}")

        summary["subjects"][subject] = {
            "forms_count": len(forms),
            "unique_families_across_3_forms": len(used_families),
            "sparse_lu_families_across_3_forms": sparse_families,
            "forms": form_summaries,
        }

    return summary
