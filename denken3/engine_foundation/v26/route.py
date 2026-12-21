"""Private-only entry point. No files are written and no release status is inferred."""
from copy import deepcopy

import sympy as sp

from .. import original_expansion_pool as expansion
from .. import original_natural_mock as legacy
from .. import power_sparse_third as sparse
from .. import power_second_b as second
from .. import theory_full_exam as theory
from .. import workload_calibration as workload
from ..bank_engineering import format_choice, parse_choice
from ..sector_assembly import _sparse
from .assembly import assemble
from .diagrams import A, FORMULAS, facility, reading
from .knowledge import validate
from .numeric import nearest


def _chain(g):
    """Re-evaluate supported v2.5 dependencies in SI using actual 3sf labels."""
    p, q = g["parts"]
    if g["family"] in theory.PAIRS:
        engine = legacy.bank_electronics if g["family"] in legacy.bank_electronics.SCHEMA else legacy.bank_ac
        if p["params"] != q["params"] or (p["target"], q["target"]) != theory.PAIRS[g["family"]]:
            raise ValueError("invalid pair conditions")
        a, b = engine.verify(p), engine.verify(q)

        def transform(v):
            return theory._unrounded_dependency(g["family"], p["params"], v)
    elif g["family"] in second.SPECS:
        k = g["family"]
        raw = second._read_table(p["svg"], second.SPECS[k].headings)
        a, b = second._independent(k, raw)

        def transform(v):
            if k.endswith("radial"):
                return v**2 * raw[4] / (raw[2] + raw[4])**2
            if k.endswith("reservoir"):
                t, _, flow, area, head, eta = raw
                return 98 * head * eta * (flow + area*v/(3600*(24-t)))
            mass, h0, h1, h2, _, _, eta = raw
            return 10 * eta * mass * (h0 - v*h1 - (1-v)*h2)
    elif g["family"] in {"pw_feeder_pair", "pw_heat_pair", "pw_turbine_pair"}:
        k = g["family"].removeprefix("pw_")
        params = p["params"]
        (a, b), raw = legacy.power_calc._author(k, [params[str(i)] for i in range(len(params))])

        def transform(v):
            if k == "feeder_pair":
                return (raw[0]-v)*raw[2]/v
            return v * (raw[3] if k == "heat_pair" else 1-raw[2])
    elif g["family"] == sparse.KIND:
        raw = sparse._read_table(p["svg"], sparse.HEADINGS)
        a, b = sparse._independent_nodal(raw)
        def transform(v):
            return v * (1000*raw[0]-v) / raw[3]
    else:
        spec = next((s for s in expansion.B_SPECS if s.kind == g["family"]), None)
        if not spec:
            return False
        raw = tuple(sp.Rational(p["params"][f"x{i}"]) for i in range(len(spec.samples[0])))
        a, b = spec.verify_fn(raw)
        def transform(v):
            return spec.dep_fn(raw, v)
    if (p.get("params") != q.get("params") or
            (p.get("svg") != q.get("svg") and g["family"] not in theory.PAIRS)):
        raise ValueError("inconsistent chain inputs")
    for field, value in ((p, a), (q, b)):
        if field["choices"][field["answer_index"]]["text"] != format_choice(value, field["unit_target"]):
            raise ValueError("modified printed value")
    rounded = parse_choice(p["choices"][p["answer_index"]]["text"], p["unit_target"])
    choices = [parse_choice(c["text"], q["unit_target"]) for c in q["choices"]]
    return (sp.simplify(transform(a)-b) == 0 and
            nearest(b, choices) == nearest(transform(rounded), choices) == q["answer_index"])


def estimate(group):
    """A provisional time/effort proxy, never an observed completion time."""
    family = group["family"]
    if group["section"] == "B":
        return family, "standard", 8
    try:
        level = int(workload._code(group)[1])
    except ValueError:
        # New families without an operation code use the number of givens.
        size = len(group["parts"][0].get("params", {}))
        level = 1 if size <= 2 else 2 if size <= 4 else 3
    return family, ("basic", "standard", "stretch")[level-1], level+2


def adapt(groups, metadata=None):
    """Use independently annotated family metadata. Unknown B dependencies stay out."""
    for original in groups:
        g = deepcopy(original)
        legacy._assert_no_forbidden_route(g)
        if metadata is not None and g["family"] not in metadata:
            continue
        if g["section"] == "B":
            if not _chain(g):
                continue
            g["dependency"] = {"from": "a", "to": "b", "rounded_verified": True}
        topic, difficulty, minutes = estimate(g) if metadata is None else metadata[g["family"]]
        g.update(topic=topic, difficulty=difficulty, minutes=minutes, sparse_verified=_sparse(g))
        yield g


def generate(subject, *, seed, as_of, registry, drafts=(), formulas=None,
             calculations=None, metadata=None, trends=None, previous=(), variants=8):
    """calculations are trusted in-process Route 1 groups. AI drafts cannot supply them."""
    if not 1 <= variants <= 32:
        raise ValueError("variant count")
    pool = [validate(row, registry, as_of=as_of) for row in drafts]
    if any(g["subject"] != subject for g in pool):
        raise ValueError("cross-subject draft")
    if subject == "law":
        if formulas is None or not FORMULAS.keys() <= formulas.keys():
            raise ValueError("missing reviewed facility sources")
        for kind in FORMULAS:
            pool.extend(facility(kind, seed+i, formulas, as_of) for i in range(variants))
    else:
        if calculations is None:
            build = {"theory": legacy._build_theory_candidates, "power": legacy._build_power_candidates}[subject]
            corpus = legacy._offline_corpus(subject, 579 if subject == "theory" else 539)
            calculations = build(seed, corpus, False, variants=1)
        pool.extend(adapt(calculations, metadata))
        for kind in A[subject]:
            pool.extend(reading(subject, kind, seed+i) for i in range(variants))
    form = assemble(subject, pool, trends=trends, previous=previous,
                    conflicts=legacy._candidate_conflicts(pool))
    form.update(schema="natural-mock/v2.6", as_of=as_of, seed=seed, status="audit_pending",
                past_similarity="not_certified")
    return form
