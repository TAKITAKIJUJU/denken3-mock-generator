"""Stage 3 P1: common fixed-fixture verifier registration, telemetry, and bounded resume.

Reuses stage2.quality.mutations result vocabulary without adding domain detection logic
or altering the baseline 3 missed / 7 unimplemented counts.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
import json
import os
from pathlib import Path
import platform
import time
from typing import Callable

from contracts.bank_ir import canonical, decode, digest, field, need, preflight, sha
from contracts.fault_suite import mutate
from stage2.production.isolated_runner import Entrypoint, IsolatedRunner, Limits
from .mutations import CATEGORIES, UNRESOLVED, base, checks, defaults, structural, verdict

HARNESS_SCHEMA = "offline-detector-harness/v1"
STEP_SCHEMA = "offline-detector-step/1"


@dataclass(frozen=True)
class RegisteredDetector:
    category: str
    name: str
    version: str
    code_sha256: str
    mode: str  # "in_process" | "isolated_subprocess"
    invoke: Callable[[dict], tuple[object, dict]]


class DetectorRegistry:
    """Common registration boundary for fixed in-process or isolated-subprocess detectors."""

    def __init__(self):
        self._items: dict[str, RegisteredDetector] = {}

    def register_callable(self, category: str, *, name: str, version: str,
                          code_sha256: str, fn: Callable[[dict], object]) -> None:
        if category not in CATEGORIES or not field(name) or not field(version):
            raise ValueError("invalid detector metadata")
        digest(code_sha256)
        if category in self._items:
            raise ValueError("duplicate detector category")

        def _call(packet_obj: dict) -> tuple[object, dict]:
            t0 = time.monotonic()
            try:
                out = fn(packet_obj)
                ms = max(0, int((time.monotonic() - t0) * 1000))
                return out, {"mode": "in_process", "elapsed_ms": ms, "error": None}
            except TimeoutError:
                ms = max(0, int((time.monotonic() - t0) * 1000))
                return "TIMEOUT", {"mode": "in_process", "elapsed_ms": ms, "error": "timeout"}
            except Exception:
                ms = max(0, int((time.monotonic() - t0) * 1000))
                return "ERROR", {"mode": "in_process", "elapsed_ms": ms, "error": "exception"}

        self._items[category] = RegisteredDetector(
            category=category, name=name, version=version,
            code_sha256=code_sha256, mode="in_process", invoke=_call,
        )

    def register_isolated(self, category: str, *, runner: IsolatedRunner,
                          entrypoint: Entrypoint, limits: Limits | None = None,
                          require_os_isolation: bool = True) -> None:
        if category not in CATEGORIES:
            raise ValueError("invalid detector category")
        if category in self._items:
            raise ValueError("duplicate detector category")
        runner.validate_entrypoint(entrypoint)
        cfg = (limits or Limits()).validate()

        def _call(packet_obj: dict) -> tuple[object, dict]:
            outcome = runner.run(
                entrypoint, canonical(packet_obj),
                limits=cfg, require_os_isolation=require_os_isolation,
            )
            telemetry = {
                "mode": outcome.isolation_mode,
                "elapsed_ms": outcome.elapsed_ms,
                "stdout_bytes": outcome.stdout_bytes,
                "stderr_bytes": outcome.stderr_bytes,
                "exit_code": outcome.exit_code,
                "signal": outcome.signal_number,
                "error": None if outcome.status == "PASS" else outcome.reason,
            }
            if outcome.status == "TIMEOUT":
                return "TIMEOUT", telemetry
            if outcome.status == "HOLD":
                return "HOLD", telemetry
            if outcome.status != "PASS":
                return "ERROR", telemetry
            try:
                parsed = decode(outcome.payload, limit=cfg.max_output_bytes)
                need(type(parsed) is dict and parsed.get("schema") == "detector-verdict/1", "schema")
                v = parsed.get("detected")
                if v in (True, False, "HOLD", "UNIMPLEMENTED", "N/A"):
                    return v, telemetry
                return "ERROR", {**telemetry, "error": "invalid_verdict"}
            except Exception:
                return "ERROR", {**telemetry, "error": "malformed_detector_output"}

        self._items[category] = RegisteredDetector(
            category=category, name=entrypoint.name, version=entrypoint.version,
            code_sha256=entrypoint.code_sha256, mode="isolated_subprocess", invoke=_call,
        )

    @classmethod
    def from_stage2_defaults(cls) -> DetectorRegistry:
        reg = cls()
        impl_sha = sha(Path(__file__).with_name("mutations.py").read_bytes())
        for cat, fn in checks().items():
            reg.register_callable(
                cat, name=f"stage2-default-{cat}", version="v1",
                code_sha256=impl_sha, fn=fn,
            )
        return reg

    def get(self, category: str) -> RegisteredDetector | None:
        return self._items.get(category)

    def manifest(self) -> list[dict]:
        return [
            {
                "category": cat,
                "name": det.name,
                "version": det.version,
                "code_sha256": det.code_sha256,
                "mode": det.mode,
            }
            for cat, det in sorted(self._items.items())
        ]

    def digest(self) -> str:
        return sha(canonical(self.manifest()))


def _timed_verdict(det: RegisteredDetector | None, control: dict, mutant: dict) -> tuple[str, dict]:
    if det is None:
        return "UNIMPLEMENTED", {"mode": "none", "elapsed_ms": 0, "error": "unregistered"}
    clean_val, m1 = det.invoke(deepcopy(control))
    if clean_val is True:
        return "FALSE_POSITIVE", {
            "mode": m1["mode"],
            "elapsed_ms": m1["elapsed_ms"],
            "control": m1,
            "mutant": None,
        }
    if clean_val is not False:
        mapped = clean_val if clean_val in ("TIMEOUT", "ERROR", "HOLD", "UNIMPLEMENTED", "N/A") else "ERROR"
        return mapped, {"mode": m1["mode"], "elapsed_ms": m1["elapsed_ms"], "control": m1, "mutant": None}
    mut_val, m2 = det.invoke(deepcopy(mutant))
    total_ms = m1["elapsed_ms"] + m2["elapsed_ms"]
    combined = {"mode": m2["mode"], "elapsed_ms": total_ms, "control": m1, "mutant": m2}
    if mut_val is True:
        return "DETECTED", combined
    if mut_val is False:
        return "MISSED", combined
    if mut_val in ("TIMEOUT", "ERROR", "HOLD", "UNIMPLEMENTED", "N/A"):
        return mut_val, combined
    return "ERROR", combined


def _load_checkpoint(path: Path, expected_run_sha: str) -> dict[tuple[str, str], dict]:
    if not path.exists():
        return {}
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise PermissionError("private checkpoint file required")
    restored: dict[tuple[str, str], dict] = {}
    with path.open("rb") as f:
        for raw_line in f:
            if not raw_line.strip():
                continue
            entry = decode(raw_line)
            if (type(entry) is not dict
                    or entry.get("schema") != STEP_SCHEMA
                    or entry.get("run_sha256") != expected_run_sha
                    or type(entry.get("row")) is not dict):
                raise ValueError("incompatible or corrupt checkpoint")
            row = entry["row"]
            if sha(canonical(row)) != entry.get("row_sha256"):
                raise ValueError("checkpoint digest mismatch")
            key = (row["case"], row["mode"])
            if key in restored:
                raise ValueError("duplicate checkpoint step")
            restored[key] = row
    return restored


def _append_checkpoint(path: Path, run_sha: str, row: dict) -> None:
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise PermissionError("private checkpoint file required")
    envelope = {
        "schema": STEP_SCHEMA,
        "run_sha256": run_sha,
        "row_sha256": sha(canonical(row)),
        "row": row,
    }
    line = canonical(envelope) + b"\n"
    fd = os.open(path, os.O_WRONLY | os.O_APPEND)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)


def run_harness(*, cases_registry=None, detectors: DetectorRegistry | None = None,
                checkpoint_path: Path | None = None, max_steps: int = 256) -> dict:
    """Execute fixed synthetic mutation fixtures with telemetry and finite resume."""
    if type(max_steps) is not int or not 1 <= max_steps <= 512:
        raise ValueError("invalid max_steps")
    cases_registry = defaults() if cases_registry is None else cases_registry
    detectors = DetectorRegistry.from_stage2_defaults() if detectors is None else detectors
    d, obj, rules = base()
    if preflight(d, canonical(obj), rules)["status"] != "HOLD":
        raise ValueError("unexpected approval")

    case_plan = [
        {"name": c.name, "category": c.category, "path": list(c.path), "equivalent": c.equivalent}
        for c in cases_registry.cases.values()
    ]
    run_sha = sha(canonical({
        "fixture": d["digest"],
        "cases": case_plan,
        "detectors": detectors.manifest(),
    }))
    completed = _load_checkpoint(checkpoint_path, run_sha) if checkpoint_path else {}

    rows = []
    executed_now = 0
    total_planned = len(cases_registry.cases) * 2

    for c in cases_registry.cases.values():
        changed = mutate(obj, c.path, c.value)
        new_digest = sha(canonical(changed))
        if d["digest"] == new_digest:
            raise ValueError("no change")
        for mode in ("stale", "rehash"):
            step_key = (c.name, mode)
            if step_key in completed:
                rows.append(completed[step_key])
                continue
            if executed_now >= max_steps:
                continue
            t0 = time.monotonic()
            desc = dict(d, digest=d["digest"] if mode == "stale" else new_digest)
            record = {
                "case": c.name,
                "category": c.category,
                "mode": mode,
                "mutant": new_digest,
                "descriptor": sha(canonical(desc)),
            }
            telemetry: dict = {"mode": "structural", "elapsed_ms": 0, "error": None}
            if mode == "stale":
                record.update(
                    integrity=verdict(
                        lambda pair: sha(canonical(pair[1])) != pair[0]["digest"],
                        (d, obj), (desc, changed),
                    ),
                    structure="N/A", semantics="N/A", invalidation="N/A",
                )
                telemetry["elapsed_ms"] = max(0, int((time.monotonic() - t0) * 1000))
            else:
                record.update(integrity="N/A", invalidation="N/A", structure="N/A", semantics="N/A")
                if c.equivalent:
                    if (c.path != ("meta", "qa", "quantity", "coefficient")
                            or Decimal(c.value) != Decimal(obj["meta"]["qa"]["quantity"]["coefficient"])):
                        raise ValueError("equivalence proof required")
                    record["semantics"] = "EQUIVALENT"
                    telemetry["elapsed_ms"] = max(0, int((time.monotonic() - t0) * 1000))
                elif c.category == "review_invalidation":
                    v, telemetry = _timed_verdict(detectors.get(c.category), obj, changed)
                    record["invalidation"] = v
                else:
                    if c.path[:2] != ("meta", "qa"):
                        record["structure"] = verdict(
                            lambda pair: structural(pair[0], pair[1], rules),
                            (d, obj), (desc, changed),
                        )
                    v, telemetry = _timed_verdict(detectors.get(c.category), obj, changed)
                    record["semantics"] = v
            record["telemetry"] = telemetry
            if checkpoint_path is not None:
                _append_checkpoint(checkpoint_path, run_sha, record)
            rows.append(record)
            executed_now += 1

    layers = ("integrity", "structure", "semantics", "invalidation")
    totals = {
        mode: {k: dict(Counter(row[k] for row in rows if row["mode"] == mode)) for k in layers}
        for mode in ("stale", "rehash")
    }
    complete = len(rows) == total_planned
    has_unresolved = (not complete) or (not rows) or any(
        r[layer] in UNRESOLVED for r in rows for layer in layers
    )
    quality = "HOLD" if has_unresolved else "NOT_AUTHORIZED"
    return {
        "schema": HARNESS_SCHEMA,
        "scope": "synthetic offline only",
        "release": "FORBIDDEN",
        "specialist": quality,
        "complete": complete,
        "planned_steps": total_planned,
        "completed_steps": len(rows),
        "remaining_steps": total_planned - len(rows),
        "executed_in_call": executed_now,
        "run_sha256": run_sha,
        "detectors_sha256": detectors.digest(),
        "detectors": detectors.manifest(),
        "implementation_sha256": sha(Path(__file__).read_bytes()),
        "python": platform.python_version(),
        "fixture_sha256": d["digest"],
        "categories": dict(Counter(c.category for c in cases_registry.cases.values())),
        "totals": totals,
        "results": rows,
    }
