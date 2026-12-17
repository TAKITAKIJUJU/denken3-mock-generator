# v2.5 Theory: isolated synthetic circuit smoke

The optional v2.5 environment adds Lcapy for linear analysis and Schemdraw's
native SVG backend. The separately locked core runtime and live CBT entry points
are not modified. Install both core and v2.5 hashed locks in an isolated Python
3.12 environment. Do not ingest exam data, register content, or deploy anything
as part of this smoke.

```sh
python3.12 tools/prepare_v25_lcapy.py --fetch /tmp/v25-wheels
python3.12 -m venv /tmp/v25-theory-env
. /tmp/v25-theory-env/bin/activate
python -m pip install --require-hashes --only-binary=:all: --find-links /tmp/v25-wheels \
  -r requirements.lock -r requirements-v25.lock
python -m pip check
V25_REQUIRE_ALL=1 python -m pytest -q tests/test_v25_theory*.py
(cd online && npm test)
```

The existing mobile test uses Playwright Chromium. Install a matching browser
in the operator's test environment or provide a preinstalled Chromium executable
as documented by the tests. The report's Chromium viewport is not a Brave or
AQUOS R6 device certification. The tested lock/wheel preparation targets Linux
x86-64 / CPython 3.12; it is not an Android/native installer. The reproducible
importlib wheel carries only distribution metadata for Lcapy's legacy declared
dependency. It does not provide a replacement for stdlib importlib.

## Scope and evidence

- AC: Lcapy solves the programmatically constructed linear netlist. An independently
  written SymPy solution uses the impedance/admittance of the two explicit
  topologies. Calculations use a sinusoidal steady-state RMS phasor and angular
  frequency in rad/s; the passive sign convention determines reactive power and
  leading/lagging. Pint guards dimensions. Exact equality here is algebraic
  equality, not agreement of displayed rounded numbers.
- A mutation that becomes correct at resonance (or equals another option) is an
  invalid distractor, not a second answer. Detect and discard it instead of
  calling the fixture invalid or silently converting it to an approximate value.
- Electronics: ideal feedback and a limited NPN active-region model only.
  Rail clipping and outside-active-region bias are not extrapolated.
- Figures: intended schematic/labels and viewport geometry are checked in
  isolation. This is not arbitrary-SVG semantic validation, electronic
  certification, or formal exam approval.

Lcapy uses SymPy internally. The netlist model and the hand derivation give
separate formulation paths, not independent computer-algebra implementations.
The optional SPICE diagnostic, if native ngspice is available, is not part of
the portable base gate and does not certify these fixtures. In a separate
PySpice 1.5 venv with a preinstalled native runtime, use:

```sh
LC_NUMERIC=C NGSPICE_LIBRARY_PATH=libngspice.so.0 \
  python -m denken3.engine_foundation.theory_spice
```

This path was tested on ngspice shared 44, which reports an unsupported-major
warning and a missing spinit in the test environment. Do not silently install
or overwrite a native library to make the probe pass.
