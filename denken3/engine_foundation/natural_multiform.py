"""Experimental joint original-exam assembly from independently checked stock.

This optimizer only compares metadata. A caller must independently verify the
original bank and pin the receipt before projecting it to Stock; a solver result
never confers content approval, changes scoring, or registers a course.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
from typing import Mapping

from .sector_assembly import FRAME
from .theory_full_exam import DOMAINS

TYPES = ("C", "M", "K")
SUBJECT_DOMAINS = {"theory": DOMAINS, "power": FRAME["power"][3]}
MAX_FORMS = 9
MAX_STOCK = 1024


@dataclass(frozen=True)
class Signature:
    section: str
    kind: str
    domain: str
    field_positions: tuple[int, ...]
    sparse_verified: bool = False


@dataclass(frozen=True)
class Stock:
    key: str
    family: str
    section: str
    kind: str
    domain: str
    field_positions: tuple[int, ...]
    sparse_verified: bool = False

    @property
    def signature(self):
        return Signature(self.section, self.kind, self.domain, self.field_positions, self.sparse_verified)


@dataclass(frozen=True)
class Target:
    sitting: str
    a: Mapping[str, int]
    b: Mapping[str, int]
    b_slots: tuple[str, ...] | None


def _counts(vals):
    c = Counter(vals)
    return {k: c[k] for k in (*TYPES, "U")}


def _valid_sig(sig, domains):
    return (type(sig.sparse_verified) is bool and (not sig.sparse_verified or sig.kind != "K") and sig.section in {"A", "B"} and sig.kind in TYPES and sig.domain in domains
            and type(sig.field_positions) is tuple
            and len(sig.field_positions) == (1 if sig.section == "A" else 2)
            and all(type(x) is int and 1 <= x <= 5 for x in sig.field_positions))


def _check(subject, stock, targets, max_seconds):
    if subject not in SUBJECT_DOMAINS or not 1 <= len(targets) <= MAX_FORMS or len(stock) > MAX_STOCK:
        raise ValueError("unsupported subject or bounded workload")
    if (isinstance(max_seconds, bool) or not isinstance(max_seconds, (int, float)) or
            not math.isfinite(max_seconds) or not 0 <= max_seconds <= 600):
        raise ValueError("invalid time bound")
    keys = set()
    for item in stock:
        if (not isinstance(item, Stock) or not isinstance(item.key, str) or not item.key or
                not isinstance(item.family, str) or not item.family or
                not _valid_sig(item.signature, SUBJECT_DOMAINS[subject]) or item.key in keys):
            raise ValueError("invalid stock row or duplicate item key")
        keys.add(item.key)
    issues = []
    for i, row in enumerate(targets):
        if (row is None or not isinstance(row, Target) or not isinstance(row.sitting, str)
                or not row.sitting or row.a is None or row.b is None):
            issues.append({"form": i+1, "reason": "missing_profile"})
            continue
        for m, n in ((row.a, 14), (row.b, 4 if subject == "theory" else 3)):
            if (not isinstance(m, Mapping) or not set(m) <= {*TYPES, "U"} or
                    any(type(x) is not int or x < 0 for x in m.values()) or sum(m.values()) != n):
                raise ValueError("invalid official profile counts")
        if subject == "theory":
            if row.b_slots is None:
                issues.append({"form": i+1, "reason": "missing_elective_positions"})
                continue
            if (type(row.b_slots) is not tuple or len(row.b_slots) != 4 or
                    not set(row.b_slots) <= {*TYPES, "U"} or
                    any(_counts(row.b_slots)[k] != row.b.get(k, 0) for k in (*TYPES, "U"))):
                raise ValueError("inconsistent official elective positions")
        elif row.b_slots is not None:
            raise ValueError("unexpected elective positions for fixed-B subject")
        if row.a.get("U", 0) or row.b.get("U", 0):
            issues.append({"form": i+1, "reason": "unresolved_official_item_type"})
    return issues


def _routes(subject):
    if subject == "theory":
        return {"17": tuple(range(17)), "18": (*range(16), 17)}
    return {"fixed": tuple(range(17))}


def _candidate_fits(stock_row, subject, target, n):
    section = "A" if n < 14 else "B"
    counts = target.a if section == "A" else target.b
    return (stock_row.section == section and counts.get(stock_row.kind, 0) > 0 and
            (section == "A" or subject != "theory" or stock_row.kind == target.b_slots[n-14]))


def shortage_lower_bound(stock, targets):
    # Sections/types are disjoint demands. Families occurring in several pools
    # can make this a loose bound, but cannot make it an overestimate.
    needs = Counter()
    for target in targets:
        needs.update({(s, k): m.get(k, 0) for s, m in (("A", target.a), ("B", target.b)) for k in TYPES})
    have = defaultdict(set)
    for item in stock:
        have[item.section, item.kind].add(item.family)
    rows = [{"section": s, "kind": k, "required": v, "distinct_available": len(have[s, k]),
             "deficit_lower_bound": max(0, v-len(have[s, k]))} for (s, k),v in needs.items()]
    overall = max(0, sum(needs.values()) - len({item.family for item in stock}))
    return max(overall, sum(x["deficit_lower_bound"] for x in rows)), rows


def _conflicts(stock, pairs):
    keys = {item.key for item in stock}
    out = set()
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(not isinstance(k, str) or k not in keys for k in pair)
                or pair[0] == pair[1]):
            raise ValueError("invalid stock incompatibility pair")
        out.add(tuple(sorted(pair)))
    return sorted(out)


def _make_model(subject, stock, targets, conflicts, extra_signatures=None, cap=None, require_power_sparse=False):
    from ortools.sat.python import cp_model as cp

    model = cp.CpModel()
    domains = SUBJECT_DOMAINS[subject]
    nslots = 18 if subject == "theory" else 17
    uses = defaultdict(list)
    item_uses = defaultdict(list)
    fslots = []
    all_extras = []
    facet_names = ("kind", "domain", "first", "second")
    facet_vals = (TYPES, domains, tuple(range(1,6)), tuple(range(1,6)))

    for j, target in enumerate(targets):
        slots, free_assumptions, actual_sparse = [], [], []
        for n in range(nslots):
            features = defaultdict(list)
            physical = []
            for idx, item in enumerate(stock):
                if not _candidate_fits(item, subject, target, n):
                    continue
                x = model.new_bool_var(f"f{j}_n{n}_i{idx}")
                uses[item.family].append(x)
                item_uses[item.key].append(x)
                if item.sparse_verified:
                    features["sparse", True].append(x)
                    actual_sparse.append(x)
                physical.append((idx, x))
                for name, value in zip(facet_names, (item.kind, item.domain, *item.field_positions)):
                    features[name, value].append(x)
            extra = None
            if cap is not None:
                extra = model.new_bool_var(f"f{j}_n{n}_extra")
                all_extras.append(extra)
                candidate_facets = {}
                section = "A" if n < 14 else "B"
                allowed = None if extra_signatures is None else [
                    s for s in extra_signatures if _candidate_fits(s, subject, target, n)]
                for name, values in zip(facet_names[:3 if section == "A" else 4], facet_vals):
                    flags = []
                    for value in values:
                        if name == "kind" and (
                            not (target.a if section == "A" else target.b).get(value, 0)
                            or section == "B" and subject == "theory" and value != target.b_slots[n-14]
                        ):
                            continue
                        z = model.new_bool_var(f"extra_{j}_{n}_{name}_{value}")
                        candidate_facets[name, value] = z
                        features[name, value].append(z)
                        flags.append(z)
                    model.add(sum(flags) == extra)
                if require_power_sparse:
                    sparse = model.new_bool_var(f"extra_{j}_{n}_sparse")
                    model.add(sparse <= extra)
                    if ("kind", "K") in candidate_facets:
                        model.add(sparse + candidate_facets["kind", "K"] <= 1)
                    if allowed is None:
                        free_assumptions.append(sparse)
                    features["sparse", True].append(sparse)
                if allowed is not None:
                    matches = []
                    for p, sig in enumerate(allowed):
                        r = model.new_bool_var(f"extra_{j}_{n}_sig{p}")
                        matches.append(r)
                        if require_power_sparse:
                            model.add(sparse == sig.sparse_verified).only_enforce_if(r)
                        for name, value in zip(facet_names, (sig.kind, sig.domain, *sig.field_positions)):
                            model.add_implication(r, candidate_facets[name, value])
                    model.add(sum(matches) == extra)
                model.add(sum(x for _, x in physical) + extra == 1)
            else:
                model.add_exactly_one(x for _, x in physical)
            slots.append((physical, extra, features))
        fslots.append(slots)
        if require_power_sparse:
            model.add(sum(v for _, _, fs in slots for v in fs["sparse", True]) >= 1)
            if free_assumptions:
                # The unrestricted diagnostic needs only one extra certificate,
                # and none when the selected actual stock already contains one.
                model.add_at_most_one(free_assumptions)
                for v in actual_sparse:
                    model.add(sum(free_assumptions) + v <= 1)

        for section, expect in (("A", target.a), ("B", target.b)):
            indices = range(14) if section == "A" else range(14, nslots)
            for k in TYPES:
                model.add(sum(v for n in indices for v in slots[n][2]["kind", k]) == expect.get(k, 0))
        if subject == "theory":
            for d in domains:
                model.add(sum([*slots[16][2]["domain", d], *slots[17][2]["domain", d]]) <= 1)
        for scored in _routes(subject).values():
            for d in domains:
                c = sum(v for n in scored for v in slots[n][2]["domain", d])
                model.add(c >= (2 if subject == "theory" else 1))
                model.add(c <= 4)
            ordered = [(n,p) for n in scored for p in (("first",) if n < 14 else ("first", "second"))]
            for k in range(1,6):
                counts = [sum(slots[n][2][p,k]) for n,p in ordered]
                total = sum(counts)
                model.add(total >= (3 if subject == "theory" else 4))
                model.add(total <= (5 if subject == "theory" else 4))
                for start in range(len(counts)-2):
                    model.add(sum(counts[start:start+3]) <= 2)
    for xs in uses.values():
        # All forms share one family budget. Local matching followed by deleting
        # duplicates can miss globally feasible plans.
        model.add_at_most_one(xs)
    for left, right in conflicts:
        # Guard independently flagged lexical or item-part matches across forms.
        model.add_at_most_one([*item_uses[left], *item_uses[right]])
    if cap is not None:
        lower, _ = shortage_lower_bound(stock, targets)
        model.add(sum(all_extras) <= cap)
        model.add(sum(all_extras) >= lower)
        model.minimize(sum(all_extras))
    return model, fslots, all_extras


def _make_factored_actual_model(subject, stock, targets, conflicts, *,
                                require_power_sparse=False, fixed_forms=(),
                                form_symmetry_keys=None):
    """Exact zero-relaxation reformulation for actual-stock multi-form solves.

    For unfixed forms, all form-level constraints on section A depend only on the
    chosen set of 14 A items; only the 3-consecutive answer-position constraint
    depends on A-slot order, and solely through each item's 1..5 answer position.
    Factoring section A into item-presence booleans yA[j, i] and slot-position
    booleans pA[j, n, k] eliminates intra-form A-slot permutation symmetries and
    keeps every 3-consecutive constraint to 3 variables without relaxing any hard
    constraint. Inter-form symmetry breaking applies solely to unfixed forms with
    identical targets and caller-verified identical extra constraints.
    """
    from ortools.sat.python import cp_model as cp

    model = cp.CpModel()
    domains = SUBJECT_DOMAINS[subject]
    nslots = 18 if subject == "theory" else 17
    key_to_idx = {item.key: idx for idx, item in enumerate(stock)}
    item_uses = defaultdict(list)
    fslots = []
    a_pos_vars = []
    b_slot_vars = []
    slot14_idx = [None] * len(targets)
    factored_a_forms = 0

    for j, target in enumerate(targets):
        if j < len(fixed_forms):
            fkeys = fixed_forms[j]
            if len(fkeys) != nslots or any(k not in key_to_idx for k in fkeys):
                raise ValueError("invalid fixed form keys")
            slots = []
            for n, key in enumerate(fkeys):
                idx = key_to_idx[key]
                item = stock[idx]
                features = defaultdict(list)
                physical = []
                if _candidate_fits(item, subject, target, n):
                    x = model.new_bool_var(f"fix_f{j}_n{n}_i{idx}")
                    model.add(x == 1)
                    physical.append((idx, x))
                    item_uses[idx].append(x)
                    if item.sparse_verified:
                        features["sparse", True].append(x)
                    for name, value in zip(("kind", "domain", "first", "second"),
                                           (item.kind, item.domain, *item.field_positions)):
                        features[name, value].append(x)
                model.add_exactly_one(x for _, x in physical)
                slots.append((physical, None, features))
            fslots.append(slots)
            a_pos_vars.append(None)
            b_slot_vars.append(None)
            if require_power_sparse:
                model.add(sum(v for _, _, fs in slots for v in fs["sparse", True]) >= 1)
            for section, expect in (("A", target.a), ("B", target.b)):
                indices = range(14) if section == "A" else range(14, nslots)
                for k in TYPES:
                    model.add(sum(v for n in indices for v in slots[n][2]["kind", k]) == expect.get(k, 0))
            if subject == "theory":
                for d in domains:
                    model.add(sum([*slots[16][2]["domain", d], *slots[17][2]["domain", d]]) <= 1)
            for scored in _routes(subject).values():
                for d in domains:
                    c = sum(v for n in scored for v in slots[n][2]["domain", d])
                    model.add(c >= (2 if subject == "theory" else 1))
                    model.add(c <= 4)
                ordered = [(n, p) for n in scored for p in (("first",) if n < 14 else ("first", "second"))]
                for k in range(1, 6):
                    counts = [sum(slots[n][2][p, k]) for n, p in ordered]
                    total = sum(counts)
                    model.add(total >= (3 if subject == "theory" else 4))
                    model.add(total <= (5 if subject == "theory" else 4))
                    for start in range(len(counts) - 2):
                        model.add(sum(counts[start:start + 3]) <= 2)
            continue

        factored_a_forms += 1
        a_phys = []
        a_by_kind = defaultdict(list)
        a_by_domain = defaultdict(list)
        a_by_pos = defaultdict(list)
        sparse_vars = []
        for idx, item in enumerate(stock):
            if not _candidate_fits(item, subject, target, 0):
                continue
            y = model.new_bool_var(f"yA_f{j}_i{idx}")
            a_phys.append((idx, y))
            item_uses[idx].append(y)
            a_by_kind[item.kind].append(y)
            a_by_domain[item.domain].append(y)
            a_by_pos[item.field_positions[0]].append(y)
            if item.sparse_verified:
                sparse_vars.append(y)
        model.add(sum(y for _, y in a_phys) == 14)
        for k in TYPES:
            model.add(sum(a_by_kind[k]) == target.a.get(k, 0))

        p_a = {}
        for n in range(14):
            row_p = []
            for k in range(1, 6):
                pv = model.new_bool_var(f"pA_f{j}_n{n}_k{k}")
                p_a[n, k] = pv
                row_p.append(pv)
            model.add_exactly_one(row_p)
        for k in range(1, 6):
            model.add(sum(p_a[n, k] for n in range(14)) == sum(a_by_pos[k]))

        b_by_kind = defaultdict(list)
        b_domain_at = defaultdict(lambda: defaultdict(list))
        b_pos_var = {}
        b_slots_j = {}
        slots = [(a_phys, None, {})]
        for n in range(14, nslots):
            phys = []
            pos_lists = {(p_idx, k): [] for p_idx in (0, 1) for k in range(1, 6)}
            for idx, item in enumerate(stock):
                if not _candidate_fits(item, subject, target, n):
                    continue
                x = model.new_bool_var(f"xB_f{j}_n{n}_i{idx}")
                phys.append((idx, x))
                item_uses[idx].append(x)
                b_by_kind[item.kind].append(x)
                b_domain_at[n][item.domain].append(x)
                pos_lists[0, item.field_positions[0]].append(x)
                pos_lists[1, item.field_positions[1]].append(x)
                if item.sparse_verified:
                    sparse_vars.append(x)
            model.add_exactly_one(x for _, x in phys)
            b_slots_j[n] = phys
            slots.append((phys, None, {}))
            for p_idx in (0, 1):
                for k in range(1, 6):
                    if pos_lists[p_idx, k]:
                        bv = model.new_bool_var(f"pB_f{j}_n{n}_p{p_idx}_k{k}")
                        model.add(bv == sum(pos_lists[p_idx, k]))
                    else:
                        bv = model.new_constant(0)
                    b_pos_var[n, p_idx, k] = bv
            if n == 14 and phys:
                slot14_idx[j] = sum(idx * x for idx, x in phys)

        for k in TYPES:
            model.add(sum(b_by_kind[k]) == target.b.get(k, 0))
        if require_power_sparse:
            model.add(sum(sparse_vars) >= 1)
        if subject == "theory":
            for d in domains:
                model.add(sum(b_domain_at[16][d]) + sum(b_domain_at[17][d]) <= 1)

        for scored in _routes(subject).values():
            b_scored = [n for n in scored if n >= 14]
            for d in domains:
                c = sum(a_by_domain[d]) + sum(v for n in b_scored for v in b_domain_at[n][d])
                model.add(c >= (2 if subject == "theory" else 1))
                model.add(c <= 4)
            for k in range(1, 6):
                seq = [p_a[n, k] for n in range(14)]
                for n in b_scored:
                    seq.append(b_pos_var[n, 0, k])
                    seq.append(b_pos_var[n, 1, k])
                total = sum(a_by_pos[k]) + sum(b_pos_var[n, p_idx, k] for n in b_scored for p_idx in (0, 1))
                model.add(total >= (3 if subject == "theory" else 4))
                model.add(total <= (5 if subject == "theory" else 4))
                for start in range(len(seq) - 2):
                    model.add(seq[start] + seq[start + 1] + seq[start + 2] <= 2)

        fslots.append(slots)
        a_pos_vars.append(p_a)
        b_slot_vars.append(b_slots_j)

    u = {}
    by_family = defaultdict(list)
    for idx, item in enumerate(stock):
        xs = item_uses[idx]
        if not xs:
            continue
        if len(xs) == 1:
            u[idx] = xs[0]
        else:
            uv = model.new_bool_var(f"u_{idx}")
            model.add(sum(xs) == uv)
            u[idx] = uv
        by_family[item.family].append(u[idx])
    for fvars in by_family.values():
        if len(fvars) > 1:
            model.add_at_most_one(fvars)
    for left, right in conflicts:
        li, ri = key_to_idx[left], key_to_idx[right]
        if li in u and ri in u:
            model.add(u[li] + u[ri] <= 1)

    symmetry_pairs = 0
    if form_symmetry_keys is not None:
        if len(form_symmetry_keys) != len(targets):
            raise ValueError("invalid form symmetry metadata")
        groups = defaultdict(list)
        for j in range(len(fixed_forms), len(targets)):
            if slot14_idx[j] is None:
                continue
            t = targets[j]
            sig = (tuple(sorted(t.a.items())), tuple(sorted(t.b.items())), t.b_slots, form_symmetry_keys[j])
            groups[sig].append(j)
        for js in groups.values():
            for j1, j2 in zip(js, js[1:]):
                model.add(slot14_idx[j1] < slot14_idx[j2])
                symmetry_pairs += 1

    return model, fslots, a_pos_vars, b_slot_vars, factored_a_forms, symmetry_pairs


def _verify_actual_witness(subject, stock, targets, conflicts, chosen_forms, *,
                           require_power_sparse=False, fixed_forms=()):
    """Independent post-solve verification of every hard assembly constraint."""
    domains = SUBJECT_DOMAINS[subject]
    nslots = 18 if subject == "theory" else 17
    used_keys, used_families = set(), set()
    if len(chosen_forms) != len(targets):
        raise RuntimeError("witness form count mismatch")
    for j, (target, chosen) in enumerate(zip(targets, chosen_forms, strict=True)):
        if len(chosen) != nslots:
            raise RuntimeError("witness slot count mismatch")
        if j < len(fixed_forms) and tuple(item.key for item in chosen) != tuple(fixed_forms[j]):
            raise RuntimeError("witness violates fixed prefix order")
        for item in chosen:
            if item.key in used_keys or item.family in used_families:
                raise RuntimeError("witness repeats item or family")
            used_keys.add(item.key)
            used_families.add(item.family)
        if any(item.section != "A" for item in chosen[:14]) or any(item.section != "B" for item in chosen[14:]):
            raise RuntimeError("witness section mismatch")
        for sec_items, expect in ((chosen[:14], target.a), (chosen[14:], target.b)):
            c = Counter(item.kind for item in sec_items)
            if any(c[k] != expect.get(k, 0) for k in TYPES):
                raise RuntimeError("witness kind count mismatch")
        if subject == "theory":
            if tuple(item.kind for item in chosen[14:]) != target.b_slots:
                raise RuntimeError("witness B slot kind mismatch")
            if chosen[16].domain == chosen[17].domain:
                raise RuntimeError("witness elective B domains collide")
        if require_power_sparse and not any(item.sparse_verified for item in chosen):
            raise RuntimeError("witness missing sparse-LU requirement")
        for scored in _routes(subject).values():
            dc = Counter(chosen[n].domain for n in scored)
            if any(not ((2 if subject == "theory" else 1) <= dc[d] <= 4) for d in domains):
                raise RuntimeError("witness domain count out of bounds")
            seq = [pos for n in scored for pos in chosen[n].field_positions]
            pc = Counter(seq)
            lo, hi = (3, 5) if subject == "theory" else (4, 4)
            if any(not (lo <= pc[k] <= hi) for k in range(1, 6)):
                raise RuntimeError("witness answer position count out of bounds")
            if any(seq[i] == seq[i + 1] == seq[i + 2] for i in range(len(seq) - 2)):
                raise RuntimeError("witness has three consecutive identical answer positions")
    for left, right in conflicts:
        if left in used_keys and right in used_keys:
            raise RuntimeError("witness violates conflict pair")


def _run(model, max_seconds):
    from ortools.sat.python import cp_model as cp

    solver = cp.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = max_seconds
    status = solver.status_name(solver.solve(model))
    if status == "MODEL_INVALID":
        raise ValueError("invalid optimizer model")
    return solver, status


def solve(subject, stock, targets, *, conflicts=(), max_seconds=15, require_power_sparse=False):
    return _solve(subject, stock, targets, conflicts, max_seconds, require_power_sparse, None)


def solve_frozen_pair(subject, stock, targets, *, frozen_keys, second_slot_keys,
                      conflicts=(), max_seconds=15, require_power_sparse=False):
    """Fix the exact first display order; restrict each second slot to audited item keys.

    Stock must be projected *from* an immutable, independently pinned packet, including
    the displayed choice positions. The witness is only an order of these unchanged
    records: no permutations of choices or fabricated signatures are possible.
    Each second-slot whitelist is mandatory: empty means shortage, not unrestricted.
    This is a portfolio calculation, not admission or a legal/empirical calibration.
    """
    stock, targets = tuple(stock), tuple(targets)
    size = 18 if subject == "theory" else 17
    def ordered(x):
        return isinstance(x, (list, tuple))
    if (len(targets) != 2 or not ordered(frozen_keys) or len(frozen_keys) != size
            or not ordered(second_slot_keys) or len(second_slot_keys) != size):
        raise ValueError("expected two profiles and complete ordered first/second frame metadata")
    keys = {s.key for s in stock}
    if (any(not isinstance(k,str) or k not in keys for k in frozen_keys)
            or len(set(frozen_keys)) != size):
        raise ValueError("unknown or duplicate frozen first key")
    domains = []
    for cell in second_slot_keys:
        if (not isinstance(cell,(list,tuple,set,frozenset))
                or any(not isinstance(k,str) or k not in keys for k in cell)
                or len(cell) != len(set(cell))):
            raise ValueError("bad second slot whitelist")
        domains.append(frozenset(cell))
    x = _solve(subject, stock, targets, conflicts, max_seconds, require_power_sparse,
               (tuple(frozenset((k,)) for k in frozen_keys), tuple(domains)))
    if x["state"] == "FEASIBLE":
        if (x["forms"][0]["keys"] != list(frozen_keys) or
                any(k not in members for k,members in zip(x["forms"][1]["keys"],domains))):
            raise RuntimeError("witness violates sealed portfolio order")
    return {**x, "frozen_first": True, "second_slots_reviewed": True}


def _solve(subject, stock, targets, conflicts, max_seconds, require_power_sparse, slot_keys,
           *, constrain_actual=None, fixed_forms=(), form_symmetry_keys=None):
    """Global witness on actual unmodified stock. No witness unless solved."""
    stock, targets = tuple(stock), tuple(targets)
    if type(require_power_sparse) is not bool or require_power_sparse and subject != "power":
        raise ValueError("sparse-LU requirement is Power-only")
    issues = _check(subject, stock, targets, max_seconds)
    if issues:
        return {"state": "PROFILE_UNRESOLVED", "issues": issues, "forms": [], "approval": False}
    conflicts = _conflicts(stock, conflicts)
    lower, counts = shortage_lower_bound(stock, targets)
    result = {"lower_bound_extra_families": lower, "family_counts": counts, "forms": [], "approval": False,
              "requires_verified_sparse_lu": require_power_sparse}
    if lower > 0:
        return {**result, "state": "INFEASIBLE", "proof": "distinct_family_count"}
    if slot_keys is not None:
        model, slots, _ = _make_model(subject, stock, targets, conflicts,
                                      require_power_sparse=require_power_sparse)
        # Masks constrain the same model as normal assembly, not two independent
        # solves with a subtract-and-refill pass. Never broaden a failed mask.
        for frame, masks in zip(slots, slot_keys, strict=True):
            for (physical, _, _), allowed in zip(frame, masks, strict=True):
                model.add(sum(v for i, v in physical if stock[i].key in allowed) == 1)
        if constrain_actual is not None:
            constrain_actual(model, slots)
        a_pos_vars = b_slot_vars = None
        factored_a_forms = symmetry_pairs = 0
    else:
        sym_keys = form_symmetry_keys
        if sym_keys is None and constrain_actual is None:
            sym_keys = (None,) * len(targets)
        model, slots, a_pos_vars, b_slot_vars, factored_a_forms, symmetry_pairs = _make_factored_actual_model(
            subject, stock, targets, conflicts,
            require_power_sparse=require_power_sparse,
            fixed_forms=fixed_forms,
            form_symmetry_keys=sym_keys,
        )
        if constrain_actual is not None:
            # The guarded unified path adds constraints to THIS actual-stock model.
            # Never apply them to the hypothetical shortage/extra-signature model.
            constrain_actual(model, slots)
    solver, state = _run(model, max_seconds)
    diagnostics = {
        "raw_status": state,
        "variables": len(model.proto.variables),
        "constraints": len(model.proto.constraints),
        "branches": solver.num_branches,
        "conflicts": solver.num_conflicts,
        "wall_seconds": round(solver.wall_time, 6),
        "factored_a_forms": factored_a_forms,
        "symmetry_pairs": symmetry_pairs,
    }
    if state not in {"FEASIBLE", "OPTIMAL"}:
        return {**result, "state": state, "proof": "cp_sat", "solver_diagnostics": diagnostics}
    nslots = 18 if subject == "theory" else 17
    chosen_forms = []
    forms = []
    for j, (target, rows) in enumerate(zip(targets, slots, strict=True)):
        if a_pos_vars is None or a_pos_vars[j] is None:
            chosen = [next(stock[i] for i, v in pairs if solver.value(v)) for pairs, _, _ in rows]
        else:
            a_phys = rows[0][0]
            by_pos = defaultdict(list)
            for idx, y in a_phys:
                if solver.value(y):
                    by_pos[stock[idx].field_positions[0]].append(stock[idx])
            p_a = a_pos_vars[j]
            a_chosen = []
            for n in range(14):
                k = next(k for k in range(1, 6) if solver.value(p_a[n, k]))
                a_chosen.append(by_pos[k].pop(0))
            b_chosen = [
                next(stock[idx] for idx, x in b_slot_vars[j][n] if solver.value(x))
                for n in range(14, nslots)
            ]
            chosen = a_chosen + b_chosen
        chosen_forms.append(chosen)
        form = {"sitting": target.sitting, "keys": [item.key for item in chosen],
                "offered_majors": len(chosen), "scored_routes": {},
                "verified_sparse_lu_majors": sum(item.sparse_verified for item in chosen)}
        for opt, seq in _routes(subject).items():
            form["scored_routes"][opt] = {
                "scored_majors": len(seq), "score_fields": sum(len(chosen[n].field_positions) for n in seq),
                "points": 100, "time_minutes": 90}
        forms.append(form)
    _verify_actual_witness(subject, stock, targets, conflicts, chosen_forms,
                           require_power_sparse=require_power_sparse,
                           fixed_forms=fixed_forms if slot_keys is None else ())
    return {**result, "state": "FEASIBLE", "solver_state": state, "forms": forms,
            "proof": "cp_sat", "solver_diagnostics": diagnostics}


def shortfall(subject, stock, targets, *, extras_cap=48, signatures=None, conflicts=(),
              max_seconds=20, require_power_sparse=False):
    """Prove a minimum within a finite metadata model; never release hypothetical items.

    By default, an extra family may have any compatible subject-domain,
    independently reviewed calculation/mixed/knowledge type, and any answer
    positions. Restrict signatures if only a narrower development space is in
    scope. Each chosen hypothetical slot consumes a *new* distinct family.
    """
    stock, targets = tuple(stock), tuple(targets)
    if type(require_power_sparse) is not bool or require_power_sparse and subject != "power":
        raise ValueError("sparse-LU requirement is Power-only")
    issues = _check(subject, stock, targets, max_seconds)
    if issues:
        return {"state": "PROFILE_UNRESOLVED", "issues": issues, "minimum": None, "approval": False}
    if type(extras_cap) is not int or not 0 <= extras_cap <= MAX_FORMS * 18:
        raise ValueError("invalid extra family bound")
    if signatures is not None:
        signatures = tuple(dict.fromkeys(signatures))
        if len(signatures) > 2_000 or any(not isinstance(s, Signature) or not
                _valid_sig(s, SUBJECT_DOMAINS[subject]) for s in signatures):
            raise ValueError("invalid hypothetical signature")
    conflicts = _conflicts(stock, conflicts)
    lower, counts = shortage_lower_bound(stock, targets)
    result = {"lower_bound": lower, "upper_bound": None, "minimum": None, "family_counts": counts,
              "extra_family_cap": extras_cap, "model": "cartesian_signature_envelope" if signatures is None else
              "explicit_signatures", "approval": False, "hypothetical": True,
              "requires_verified_sparse_lu": require_power_sparse}
    if lower > extras_cap:
        return {**result, "state": "INFEASIBLE_WITHIN_BOUND", "proof": "distinct_family_count"}
    model, slots, extras = _make_model(subject, stock, targets, conflicts, signatures, extras_cap,
                                      require_power_sparse=require_power_sparse)
    solver, state = _run(model, max_seconds)
    if state == "INFEASIBLE":
        return {**result, "state": "INFEASIBLE_WITHIN_BOUND", "proof": "cp_sat"}
    if state not in {"FEASIBLE", "OPTIMAL"}:
        return {**result, "state": state}
    upper = sum(solver.value(v) for v in extras)
    bound = max(lower, min(upper, math.ceil(solver.best_objective_bound)))
    plan = []
    for target, rows in zip(targets, slots):
        summary = Counter()
        for n, (_,x,features) in enumerate(rows):
            if not solver.value(x):
                continue
            meta = {q: value for (q,value),v in features.items() if sum(solver.value(k) for k in v)}
            summary["A" if n < 14 else "B", meta["kind"], meta["domain"], "sparse" in meta] += 1
        plan.append({"sitting": target.sitting, "extra_signatures": [
            {"section": s, "kind": k, "domain": d, "assumes_sparse_lu": sparse, "count": c}
            for (s,k,d,sparse),c in sorted(summary.items())]})
    demonstrated_min = upper if bound == upper or state == "OPTIMAL" else None
    return {**result, "lower_bound": bound, "upper_bound": upper, "minimum": demonstrated_min,
            "state": "MINIMUM_PROVED" if demonstrated_min is not None else "BOUNDS_ONLY",
            "in_model_only": True, "hypothetical_plan": plan, "proof": "cp_sat"}
