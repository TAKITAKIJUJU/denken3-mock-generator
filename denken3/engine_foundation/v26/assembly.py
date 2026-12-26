"""One original sitting at a time. Scores and budgets apply to each elective path."""
from collections import defaultdict
from copy import deepcopy
import math
import re

from ..natural_multiform import _run
from ..sector_assembly import FRAME
from ..theory_full_exam import DOMAINS
from .trends import SIZES, band


# Equivalences across the original, expansion and diagram families. Preserve
# narrower distinctions within a domain. A reviewed topic can add more aliases.
ALIASES = {
    "capacitance": ("cap_share_voltage", "cap_series_voltage", "cap_dielectric_voltage",
                    "cap_series_parallel_v", "plate_cap_voltage_pull"),
    "rc_transient": ("transient", "rc_transient_v", "cap_charge_current_ramp"),
    "ammeter": ("ammeter_shunt", "ammeter_true_res"),
    "voltmeter": ("voltmeter_multiplier", "voltmeter_true_res"),
    "series_resonance": ("thx_ac_series_res_f0", "thx_b_series_rlc_pair"),
    "line_charging": ("pwx_tx_charging_current", "pwx_tx_charging_var"),
    "short_circuit": ("pwx_prot_sc_mva", "pw_short_circuit_mva"),
    "feeder": ("pw_feeder_pair", "pw_b2_two_load_radial", "pw_b3_parallel_feeder_sparse"),
    "load_curve": ("load", "pw_dist_daily"),
    "power_factor": ("pw_qbank", "pwx_prot_pf_cap_kvar"),
}


def _topic(g):
    raw = g["topic"]
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("missing topic")
    # Collapse known variants even if the source uses different topic labels.
    for label in (g["family"], raw):
        if re.search(r"op[-_ ]?amp|オペアンプ|演算増幅", label, re.I):
            return "opamp"
        if label.startswith("npn_"):
            return "npn"
    for topic, members in ALIASES.items():
        if g["family"] in members and raw == g["family"]:
            return topic
    return raw.strip().casefold()


def assemble(subject, groups, **kwargs):
    return assemble_many(subject, groups, count_forms=1, **kwargs)[0]


def assemble_many(subject, groups, *, count_forms, trends=None, conflicts=(), previous=(),
                  max_seconds=15, required_comparison=None, cp27=False, fixed_slots=(),
                  coexist_families=(), profiles=None):
    from ortools.sat.python import cp_model
    if type(count_forms) is not int or not 1 <= count_forms <= 3:
        raise ValueError("invalid sitting count")
    if profiles is not None and (not cp27 or fixed_slots or len(profiles)!=count_forms):
        raise ValueError("HOLD: incompatible profiles")
    model = cp_model.CpModel()
    excluded = set(previous)
    all_used, penalties, readers = defaultdict(list), [], []
    for i in range(count_forms):
        comparison = (required_comparison[i] if isinstance(required_comparison, tuple)
                      else required_comparison)
        used, costs, read = _sitting(subject, groups, model, trends, max_seconds, comparison,
                                     cp27=cp27, fixed_slots=dict(fixed_slots[i]) if fixed_slots else {},
                                     coexist_families=coexist_families, profile=profiles[i] if profiles else None)
        readers.append(read)
        penalties.extend(costs)
        for k, expr in used.items():
            all_used[k].append(expr)
    families = defaultdict(list)
    for g in groups:
        families[g["family"]].extend(all_used[g["id"]])
    for family, terms in families.items():
        model.add(sum(terms) <= int(family not in excluded))
    for left, right in conflicts:
        model.add(sum(all_used[left]) + sum(all_used[right]) <= 1)
    if penalties:
        model.minimize(sum(penalties))
    solver, state = _run(model, max_seconds)
    if state not in ("OPTIMAL", "FEASIBLE"):
        raise ValueError(f"HOLD: assembly {state}")
    return [read(solver, state) for read in readers]


def _sitting(subject, groups, model, trends, max_seconds, required_comparison, *,
             cp27=False, fixed_slots=None, coexist_families=(), profile=None):
    """groups come from trusted generators or validated knowledge, never arbitrary AI JSON."""

    if subject not in SIZES:
        raise ValueError("unsupported subject")
    a, size = SIZES[subject]
    theory = subject == "theory"
    law = subject == "law"
    if theory:
        awards, pairs, minutes, domains = (5,) * a, ((5, 5),) * 4, 90, DOMAINS
    else:
        awards, pairs, minutes, domains = FRAME[subject]
    scores = [(x,) for x in awards] + list(pairs)
    routes = [list(range(16)) + [i] for i in (16, 17)] if theory else [list(range(size))]
    if (type(max_seconds) not in (int, float) or not 0 < max_seconds <= 120
            or not 0 < len(groups) <= 1024):
        raise ValueError("invalid solver bounds")
    pool, topics, positions = {}, defaultdict(list), {}
    for g in groups:
        key, family, section = g["id"], g["family"], g["section"]
        fields = g["parts"]
        kind = g["source_type"]
        if (not key or key in pool or not family or section not in ("A", "B")
                or g.get("subject", subject) != subject
                or g["domain"] not in domains or len(fields) != (1 if section == "A" else 2)
                or type(g["minutes"]) is not int or not 1 <= g["minutes"] <= minutes
                or g["difficulty"] not in ("basic", "standard", "stretch")
                or kind not in ("knowledge", "calculation")
                or kind == "knowledge" and ((theory and not cp27) or section != "A")
                or law and ((section == "A") != (kind == "knowledge")
                            or (section == "B") != (g["domain"] == "facility_management"))
                or any(type(p["answer_index"]) is not int or not 0 <= p["answer_index"] < 5
                       or len(p["choices"]) != 5 or
                       p.get("kind") == "opamp_noninv" and p.get("target") == "iin"
                       for p in fields)):
            raise ValueError("invalid or unsupported candidate")
        pool[key] = g
        positions[key] = [p["answer_index"] for p in fields]
        topics[(g["family"] if cp27 and not profile and g["family"] in ALIASES["feeder"] else _topic(g))].append(key)

    slots = []
    for n in range(size):
        section = "A" if n < a else "B"
        row = {k: model.new_bool_var("") for k, g in pool.items()
               if g["section"] == section and (n >= 3 or g["difficulty"] == "basic")
               and (not cp27 or n not in (fixed_slots or {}) or k == fixed_slots[n])}
        model.add_exactly_one(row.values())
        slots.append(row)

    def count(indices, predicate):
        return sum(x for i in indices for k, x in slots[i].items() if predicate(pool[k]))

    used = {k: sum(s.get(k, 0) for s in slots) for k in pool}
    edges = set(zip(range(size - 1), range(1, size)))
    if cp27:
        by_family = defaultdict(list)
        for k, g in pool.items():
            by_family[g["family"]].append(used[k])
        for left, right in coexist_families:
            model.add(sum(by_family[left]) + sum(by_family[right]) <= 1)
    if theory:
        edges.add((15, 17))
        for domain in domains:
            model.add(count([16, 17], lambda g: g["domain"] == domain) <= 1)
    for keys in topics.values():
        model.add(sum(used[k] for k in keys) <= 2)
        if len(keys) > 1:
            for i, j in edges:
                model.add(sum(slots[h].get(k, 0) for h in (i, j) for k in keys) <= 1)

    middle = range(3, a - 3)
    model.add(count(middle, lambda g: g["difficulty"] != "basic") >= len(middle) // 2 + 1)
    model.add(count(middle, lambda g: g["difficulty"] == "stretch") >= 1)
    model.add(count(range(a - 3, a), lambda g: g["difficulty"] == "basic") >= 1)

    def figure(g):
        return any(p.get("svg") for p in g["parts"])

    def knowledge(g):
        return g["source_type"] == "knowledge"

    if required_comparison is not None:
        # Constrain the new reading family, not just the presence of an older
        # diagram. Selecting an arbitrary drawing must not satisfy this gate.
        model.add(count(range(a), lambda g: g["family"] == required_comparison and
                        g["source_type"] == "calculation" and figure(g) and
                        all(c["text"].startswith("（ア）") and "（イ）" in c["text"]
                            for c in g["parts"][0]["choices"])) == 1)

    if cp27 and theory:
        if not profile:
            model.add_linear_constraint(count(range(a), knowledge), 4, 5)
        basics = {"dc_work", "wire_density", "scope_period", "meter_absolute",
                  "uniform_flux", "field_force", "wave_frequency", "phase_total"}
        model.add(count(range(a), lambda g: g["family"] in basics) <= 2)
        for i in range(size):
            if i not in (0, 1, 2, a-3, a-2, a-1):
                for k, x in slots[i].items():
                    if pool[k]["family"] in basics :
                        model.add(x == 0)
    if cp27 and subject == "power":
        for i in range(3,a-3):
            for k,x in slots[i].items():
                if pool[k]["family"] == "relay":
                    model.add(x == 0)
    if cp27 and law and not fixed_slots:
        model.add_linear_constraint(count(range(a), lambda g: g["domain"] == "technical_standards"), 6, 7)
    if subject == "power":
        # Default 10/14, adjustable within the floor by reviewed calibration.
        model.add(count(range(a), knowledge) >= 8)
        model.add(count(range(a), figure) >= 3)
        model.add(count(range(a, size), lambda g: g.get("sparse_verified") is True) >= 1)
    if law:
        model.add(count(range(a, size), figure) >= 1)

    workload_shortfalls = []
    for route in routes:
        work = sum(x * pool[k]["minutes"] for n in route for k, x in slots[n].items())
        model.add_linear_constraint(work, math.ceil(minutes * 0.75), minutes - 5)
        if profile:
            shortfall = model.new_int_var(0, minutes, "")
            model.add_max_equality(shortfall, [0, math.ceil(minutes * .85) - work])
            workload_shortfalls.append(shortfall)
        model.add(count(route, lambda g: g["difficulty"] == "stretch") <= 4)
        for domain in domains:
            low, high = (2, 4) if theory else (1, 4)
            if law:
                low, high = 2, 8
            model.add_linear_constraint(count(route, lambda g: g["domain"] == domain), low, high)
        for answer in range(5):
            seq = [sum(x for k, x in slots[n].items() if positions[k][part] == answer)
                   for n in route for part in range(len(scores[n]))]
            low, high = (3, 5) if theory else (3, 4) if law else (4, 4)
            model.add_linear_constraint(sum(seq), low, high)
            for i in range(len(seq) - 2):
                model.add(sum(seq[i:i + 3]) <= 2)

    penalties = workload_shortfalls
    if profile:
        from .profile import constrain
        penalties.extend(constrain(model, subject, profile, pool, used, slots, a, count, knowledge, figure))
    for zone in ("A", "opening", "middle", "late", "B"):
        indices = [i for i in range(size) if band(subject, i + 1) == zone or zone == "A" and i < a]
        rate = trends.calibration.get((subject, zone)) if trends else None
        if not rate:
            if zone == "A" and subject == "power" and not profile:
                model.add(count(indices, knowledge) == 10)
            continue
        for pred, observed in ((knowledge, rate.knowledge), (figure, rate.figures),
                               (lambda g: not knowledge(g), rate.calculations)):
            diff = model.new_int_var(0, len(indices), "")
            model.add_abs_equality(diff, count(indices, pred) - round(len(indices)*observed/rate.count))
            penalties.append(diff)
    def read(solver, state):
        majors = []
        for n, slot in enumerate(slots):
            g = deepcopy(pool[next(k for k, x in slot.items() if solver.value(x))])
            g.update(question_number=n + 1, elective=theory and n >= 16)
            for p, points in zip(g["parts"], scores[n], strict=True):
                p["points"] = points
            majors.append(g)
        paths = [dict(numbers=[n + 1 for n in route],
                      points=sum(sum(scores[n]) for n in route),
                      estimated_minutes=sum(majors[n]["minutes"] for n in route)) for route in routes]
        return dict(subject=subject, origin="original", approval=False, state=state,
                    time_minutes=minutes, majors=majors, scored_routes=paths)
    return used, penalties, read
