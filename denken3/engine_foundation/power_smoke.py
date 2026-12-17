"""Synthetic, offline foundation fixtures. No catalog/production imports or writes."""
from __future__ import annotations

import math
import unicodedata
from decimal import Decimal
from functools import lru_cache


@lru_cache(maxsize=1)
def units():
    from pint import UnitRegistry
    return UnitRegistry(non_int_type=Decimal)


def voltage_drop(current, resistance):
    """Return the voltage drop; Pint rejects incompatible supplied quantities."""
    return (current.to("ampere") * resistance.to("ohm")).to("volt")


def sympy_mutation():
    """Check an illustrative squared-current vs linear-current mutation, exactly."""
    from sympy import symbols
    i, r = symbols("i r", positive=True)
    right, wrong = i**2 * r, i * r
    parameters = {i: 3, r: 2}
    return {
        "correct_W": int(right.subs(parameters)),
        "mutant_number": int(wrong.subs(parameters)),
        "symbolic_gap": str((right - wrong).factor()),
        "same_when_i1": right.subs(i, 1) == wrong.subs(i, 1),
    }


def threshold_band(measured_mv: int, limit_mv: int) -> str:
    """Synthetic inclusive rule, not a statement of law or an adopted threshold."""
    if any(type(x) is not int or x < 0 for x in (measured_mv, limit_mv)):
        raise ValueError("nonnegative integral millivolts required")
    return "within" if measured_mv <= limit_mv else "over"


def assemble(minutes=90):
    """Select 17 distinct synthetic items, preserve three domains, fit the budget."""
    from ortools.sat.python import cp_model

    durations = [4, 5, 6, 7] * 5
    model = cp_model.CpModel()
    take = [model.new_bool_var(f"q{i}") for i in range(len(durations))]
    used = sum(x * m for x, m in zip(take, durations))
    model.add(sum(take) == 17)
    model.add(used <= minutes)
    for day in range(3):
        model.add(sum(take[day::3]) >= 3)
    model.maximize(used)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = 5
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        return {"status": "infeasible"}
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("unverified solver status")
    picked = [i for i, b in enumerate(take) if solver.value(b)]
    return {"status": solver.status_name(status), "ids": picked,
            "minutes": sum(durations[i] for i in picked)}


def radial_grid():
    """Two-bus synthetic balanced MV equivalent, not a field network model."""
    import pandapower as pp
    from pandapower.shortcircuit import calc_sc

    net = pp.create_empty_network(f_hz=50)
    up, down = [pp.create_bus(net, vn_kv=20) for _ in range(2)]
    pp.create_ext_grid(net, up, vm_pu=1, s_sc_max_mva=1000, rx_max=0.1)
    pp.create_line_from_parameters(net, up, down, length_km=1,
                                   r_ohm_per_km=2, x_ohm_per_km=0.2,
                                   c_nf_per_km=0, max_i_ka=0.4, endtemp_degree=80)
    pp.create_load(net, down, p_mw=0.1, q_mvar=0)
    pp.runpp(net, numba=False, tolerance_mva=1e-11)
    if not net.converged:
        raise RuntimeError("no load-flow solution")
    voltage_pu = float(net.res_bus.at[down, "vm_pu"])
    source_mw = float(net.res_ext_grid.at[0, "p_mw"])
    losses_mw = float(net.res_line.at[0, "pl_mw"])
    # Sparse complex LU, not the dense auto-inverse: the latter fails on this
    # symmetric, non-Hermitian Y with pandapower 3.1.2 / SciPy 1.17.0.
    calc_sc(net, bus=down, fault="3ph", case="max", inverse_y=False)
    ikss_ka = float(net.res_bus_sc.at[down, "ikss_ka"])
    if not all(math.isfinite(x) for x in (voltage_pu, source_mw, losses_mw, ikss_ka)):
        raise ValueError("invalid grid result")
    return dict(voltage_pu=voltage_pu, drop_V=20000*(1-voltage_pu),
                source_MW=source_mw, loss_MW=losses_mw, ikss_kA=ikss_ka)


def similarity(a: str, b: str) -> float:
    """Lexical triage only; not an originality/approval rule. No private fixtures."""
    from rapidfuzz.fuzz import ratio
    return ratio(unicodedata.normalize("NFC", a), unicodedata.normalize("NFC", b))
