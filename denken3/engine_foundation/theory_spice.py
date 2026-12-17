"""Optional Linux ngspice-shared interoperability check, no production inputs.

This fixed synthetic operating point is not part of the required Python lock.
Use a disposable environment with PySpice==1.5 and an existing shared library.
For a versioned-only installation, run (no root or system symlinks needed):

    LC_NUMERIC=C NGSPICE_LIBRARY_PATH=libngspice.so.0 \\
      python -m denken3.engine_foundation.theory_spice

Prints PASS, UNAVAILABLE, or FAIL as JSON. Unavailable is not a passing check.
A passing resistor divider does not certify other devices or analyses.
"""
from __future__ import annotations

import json
from importlib import metadata
from math import isclose


def _operating_point() -> dict:
    if metadata.version("PySpice") != "1.5":
        raise RuntimeError("This optional check targets PySpice==1.5.")
    from PySpice.Spice.Netlist import Circuit

    circuit = Circuit("Synthetic divider DC operating point")
    circuit.V("s", "source", circuit.gnd, 12)
    circuit.R("top", "source", "middle", 1000)
    circuit.R("bottom", "middle", circuit.gnd, 2000)
    sim = circuit.simulator(simulator="ngspice-shared", temperature=25, nominal_temperature=25)
    op = sim.operating_point()
    voltage = float(op.nodes["middle"].as_ndarray()[0])
    source_current = float(op.branches["vs"].as_ndarray()[0])
    expected_v, expected_a = 12 * 2000 / (1000 + 2000), -12 / (1000 + 2000)
    matched = isclose(voltage, expected_v, rel_tol=0, abs_tol=1e-11) and isclose(
        source_current, expected_a, rel_tol=0, abs_tol=1e-14
    )
    return {
        "status": "PASS" if matched else "FAIL",
        "scope": "synthetic_dc_divider_only",
        "pyspice": metadata.version("PySpice"),
        "ngspice_shared_major": sim.ngspice.ngspice_version,
        "input": {"source_v": 12, "upper_ohm": 1000, "lower_ohm": 2000},
        "observed": {"midpoint_v": voltage, "source_current_a": source_current},
        "expected": {"midpoint_v": expected_v, "source_current_a": expected_a},
    }


def main() -> int:
    try:
        result = _operating_point()
    except (ImportError, metadata.PackageNotFoundError, OSError) as exc:
        result = {"status": "UNAVAILABLE", "reason": type(exc).__name__}
    except (RuntimeError, ValueError, KeyError) as exc:
        result = {"status": "FAIL", "reason": type(exc).__name__}
    print(json.dumps(result, allow_nan=False))
    return {"PASS": 0, "UNAVAILABLE": 2, "FAIL": 1}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
