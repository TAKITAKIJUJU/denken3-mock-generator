"""Synthetic theory benchmark entry point; no production generation or approval.

The netlist solver, independent formula reference, electronics benchmarks and
SVG renderer are kept separate. This facade is opt-in and never reads private
exam data or binds to any online service.
"""
from .theory_circuit import (
    ACCase, ACResult, ac_mutations, rc_step_smoke, solve_netlist, solve_reference,
)
from .theory_electronics import ElectronicsResult, inverting_opamp, npn_bias

__all__ = [
    "ACCase", "ACResult", "ElectronicsResult", "ac_mutations", "inverting_opamp",
    "npn_bias", "rc_step_smoke", "solve_netlist", "solve_reference",
]
