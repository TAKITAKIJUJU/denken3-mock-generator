"""Pre-registered CP43 constraints. Offline only. No access to evaluation rows."""

from dataclasses import dataclass
from random import Random
from statistics import median
from .knowledge import normalize


@dataclass(frozen=True)
class Profile:
    knowledge: tuple
    figures: tuple
    combinations: tuple
    target: tuple


def calibrate(subject, rows, seed):
    """Intersect current sitting ranges with Run 5 and the existing v26 floors."""
    rng = Random(seed)
    rows = [r for r in rows if r["subject"] == subject and r["split"] == "fit"]
    if len(rows) != 8 or {(r["year"], r["period"]) for r in rows} != {
        (y, t) for y in range(2022, 2026) for t in ("first", "second")
    }:
        raise ValueError("HOLD: incomplete or contaminated calibration")
    ks = [r["K_A"] for r in rows]
    figs = [r["figures"] for r in rows if r["figures"] is not None]
    combos = [
        sum(r["format"].get(k, 0) for k in ("blank", "combination"))
        for r in rows
        if "unknown" not in r["format"]
    ]
    low, high = {"theory": (4, 6), "power": (9, 11), "law": (10, 10)}[subject]
    k = max(low, min(ks)), min(high, max(ks))
    f = max({"theory": 1, "power": 3, "law": 1}[subject], min(figs)), max(figs)
    c = min(combos), max(combos)
    if any(a > b for a, b in (k, f, c)):
        raise ValueError("HOLD: no empirical intersection")
    return Profile(k, f, c, (rng.randint(*k), int(median(figs)), int(median(combos))))


def constrain(model, subject, profile, pool, used, slots, a, count, knowledge, figure):
    """Require whole-paper coverage, including both printed electives."""
    penalties = []

    def prefer(value, target):
        delta = model.new_int_var(0, len(slots), "")
        model.add_abs_equality(delta, value - target)
        penalties.append(delta)

    def combination(g):
        p = g["parts"][0]
        return g.get("format") in ("combination", "blank") or all(
            "（ア）" in o["text"] and "（イ）" in o["text"] for o in p["choices"]
        )

    for pred, indices, bounds, target in zip(
        (knowledge, figure, combination),
        (range(a), range(len(slots)), range(len(slots))),
        (profile.knowledge, profile.figures, profile.combinations),
        profile.target,
        strict=True,
    ):
        value = count(indices, pred)
        model.add_linear_constraint(value, *bounds)
        prefer(value, min(bounds[1], max(bounds[0], target)))
    for difficulty, share in (("basic", 0.35), ("stretch", 0.15)):
        prefer(
            count(range(len(slots)), lambda g: g["difficulty"] == difficulty),
            round(len(slots) * share),
        )
    # Retain both positive and negative decisions. Do not let all knowledge be triples.
    model.add(count(range(a), lambda g: knowledge(g) and not combination(g)) >= 1)
    model.add(count(range(a), lambda g: g.get("format") == "negative") >= 1)
    if subject == "law":
        model.add(count(range(a), lambda g: g.get("format") == "blank") >= 1)
    if subject == "theory":
        model.add(
            count(range(a), lambda g: knowledge(g) and g["domain"] == "electronics")
            >= 1
        )
        model.add(count(range(3, a - 3), knowledge) >= 1)
    # Exact structural duplicates are never eligible, even if topic labels differ.
    seen = {}
    for k, g in pool.items():
        signature = g.get("structural_id", g["family"])
        seen.setdefault(signature, []).append(used[k])
    for terms in seen.values():
        if len(terms) > 1:
            model.add(sum(terms) <= 1)
    return penalties


def validate_selection(form, profile):
    """Recount from printed positions, independently of the solver model."""
    s = form["subject"]
    a, size, minutes = {
        "theory": (14, 18, 90),
        "power": (14, 17, 90),
        "law": (10, 13, 65),
    }[s]
    rows = form["majors"]
    if (
        len(rows) != size
        or len({g["family"] for g in rows}) != size
        or form["approval"] is not False
        or form["time_minutes"] != minutes
    ):
        raise ValueError("HOLD: form shape")
    totals = [0, 0, 0]
    for i, g in enumerate(rows):
        if (
            g["section"] != ("A" if i < a else "B")
            or g["question_number"] != i + 1
            or g["elective"] != (s == "theory" and i >= 16)
        ):
            raise ValueError("HOLD: placement")
        expected = (
            ((6,) if i < a else ((6, 7) if i < 12 else (7, 7)))
            if s == "law"
            else ((5,) if i < a else (5, 5))
        )
        if tuple(p["points"] for p in g["parts"]) != expected:
            raise ValueError("HOLD: points")
        if i >= a and (
            g["source_type"] != "calculation"
            or g.get("dependency", {}).get("rounded_verified") is not True
        ):
            raise ValueError("HOLD: dependency")
        for p in g["parts"]:
            choices = [normalize(o["text"]) for o in p["choices"]]
            if (
                len(choices) != 5
                or len(set(choices)) != 5
                or not all(choices)
                or type(p["answer_index"]) != int
                or p["answer_index"] not in range(5)
            ):
                raise ValueError("HOLD: choices")
        totals[0] += g["source_type"] == "knowledge"
        totals[1] += any(p.get("svg") for p in g["parts"])
        totals[2] += g.get("format") in ("combination", "blank") or all(
            "（ア）" in c["text"] and "（イ）" in c["text"]
            for c in g["parts"][0]["choices"]
        )
    for x, (lo, hi) in zip(
        totals, (profile.knowledge, profile.figures, profile.combinations), strict=True
    ):
        if not lo <= x <= hi:
            raise ValueError("HOLD: distribution")
    paths = []
    for omit in [18, 17] if s == "theory" else [None]:
        route = [g for g in rows if g["question_number"] != omit]
        marks = [p for g in route for p in g["parts"]]
        counts = [p["answer_index"] for p in marks]
        lo, hi = {"theory": (3, 5), "power": (4, 4), "law": (3, 4)}[s]
        time = sum(g["minutes"] for g in route)
        if (
            sum(p["points"] for p in marks) != 100
            or not minutes * 0.75 <= time <= minutes - 5
            or any(not lo <= counts.count(k) <= hi for k in range(5))
            or any(i == j == k for i, j, k in zip(counts, counts[1:], counts[2:]))
        ):
            raise ValueError("HOLD: scored route")
        paths.append(
            dict(
                numbers=[g["question_number"] for g in route],
                points=100,
                estimated_minutes=time,
            )
        )
    if paths != form["scored_routes"]:
        raise ValueError("HOLD: route mismatch")
    return totals


def assemble_review_batch(
    subject,
    pool,
    ledger,
    *,
    seed,
    previous,
    coexist,
    comparisons,
    count=3,
    max_seconds=90,
):
    """Private review point for already solver-checked and evidence-bound candidates.

    An empty previous set is appropriate only in an isolated capacity experiment.
    The caller retains the signed registry and all answer evidence outside Git.
    """
    from .assembly import assemble_many
    from .decisions import verify_combination
    from ..original_natural_mock import _candidate_conflicts
    from ..sector_assembly import _sparse
    from tools.v25_theory_cbt_svg import project

    if previous is None or not ledger or type(seed) != int or not 1 <= count <= 3:
        raise ValueError("HOLD: missing inventory, calibration or seed")
    previous = set(previous)
    groups = [g for g in pool if g["family"] not in previous]
    if len(comparisons or ()) != (0 if subject == "law" else count):
        raise ValueError("HOLD: incomplete comparison series")
    for g in groups:
        if g.get("approval") or g.get("subject", subject) != subject:
            raise ValueError("HOLD: release or subject mismatch")
        if g.get("sparse_verified") and not _sparse(g):
            raise ValueError("HOLD: missing sparse certificate")
        if g["source_type"] == "knowledge" and not g.get("evidence"):
            raise ValueError("HOLD: no evidence")
        if "proof" in g:
            verify_combination(g)
        for p in g["parts"]:
            if p.get("svg"):
                project(p["svg"])
    profiles = [calibrate(subject, ledger, seed + i) for i in range(count)]
    Random(seed).shuffle(groups)
    forms = assemble_many(
        subject,
        groups,
        count_forms=count,
        cp27=True,
        profiles=profiles,
        conflicts=_candidate_conflicts(groups),
        coexist_families=coexist,
        previous=previous,
        required_comparison=comparisons,
        max_seconds=max_seconds,
    )
    used = set(previous)
    for form, profile in zip(forms, profiles, strict=True):
        validate_selection(form, profile)
        for g in form["majors"]:
            if g["family"] in used:
                raise ValueError("HOLD: overlapping series")
            used.add(g["family"])
        form.update(
            schema="natural-mock/v2.6",
            status="audit_pending",
            as_of="2026-04-01",
            past_similarity="not_certified",
        )
    return forms
