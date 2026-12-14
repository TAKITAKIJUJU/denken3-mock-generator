"""Bounded local review bridge; subprocess stdin is a closed, non-secret job schema.

No URL, credentials, release signature, Cloudflare binding, exam DB or source path
is accepted. Only synthetic candidates are made. Stdout is a commitment, never
the blind or expert packet. The D1 adapter records it before a second invocation.
"""
from __future__ import annotations

import argparse
from enum import IntEnum
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import mkdtemp
from typing import Literal

from pydantic import Field

from . import phase3, phase3b
from .models import Model, canonical, digest


class Exit(IntEnum):
    INTERNAL = 1
    INVALID_INPUT = 2
    DEPENDENCY_CHANGED = 3
    PACKET_MISMATCH = 4
    SOLVER_TIMEOUT = 5
    SOLVER_BUDGET = 6
    STORAGE_FAILURE = 7
    SOLVER_UNKNOWN = 8
    PREMISES_UNSAT = 9
    INSUFFICIENT = 10


class InvalidInput(ValueError):
    """Only the request envelope, not internal generator validation."""


class InputChanged(ValueError):
    """A generator dependency no longer matches the reservation."""


class PacketMismatch(ValueError):
    """An existing packet is incomplete, changed or from a different run."""


class Work(Model):
    job: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    kind: Literal["variant", "authoring"]
    subject: Literal["theory", "power", "law"]
    catalog: str = Field(pattern=r"^[a-f0-9]{64}$")
    seed: int = Field(ge=0, le=2**31 - 1)
    code: str = Field(pattern=r"^[a-f0-9]{64}$")


def version():
    dependencies = phase3.snapshot_dependencies()
    for name in ("completion-admin.mjs", "completion-jobs.mjs", "contracts.mjs",
                 "migrations/0004_generation.sql", "package-lock.json"):
        dependencies["online/" + name] = phase3._hash(phase3.ROOT / "online" / name)
    # Pin actual interpreter / installed lock versions as well as lock bytes.
    # A different environment must never inspect a prior generator's packet.
    runtime = {"python": sys.version, "implementation": sys.implementation.name}
    for line in (phase3.ROOT / "requirements.lock").read_text().splitlines():
        package, separator, _ = line.partition("==")
        if separator:
            try:
                runtime[package] = metadata.version(package)
            except metadata.PackageNotFoundError:
                runtime[package] = None
    dependencies["runtime"] = digest(runtime)
    return digest(dependencies)


def _location(key):
    here = phase3.ROOT
    for name in (".catalog-data", "completion-review"):
        here = here / name
        if here.is_symlink():
            raise ValueError("unsafe directory")
        here.mkdir(mode=0o700, exist_ok=True)
    return here / key


def _candidate(work, offset):
    seed = (work.seed + offset) % (2**31)
    mode = "C" if work.kind == "variant" else "D"
    if (work.subject, mode) == ("theory", "C"):
        # The old phase3 CLI is intentionally pinned to seed 0. Its profile
        # adapter supports bounded new seeds; keep both optional routes gated.
        from . import phase3_c as c
        name = "theory-c-alpha"
        frame = c.stage_frame(name, seed=seed)
        try:
            paper, expert = c.review_pack(name, frame)
        except ValueError as error:
            if str(error) != "frame_on_hold":
                raise
            return None, {"rejected": frame}, ["frame_on_hold"], name
        return paper, expert, [], name
    scope = "theory-d" if work.subject == "theory" else work.subject
    request = phase3b.Request(request="local-" + work.job, scope=scope, seed=seed)
    if scope in ("law", "power"):
        from .knowledge.logic import isolated_proof_arena
        with isolated_proof_arena():
            blind, expert, report = phase3b._payload(request, None)
    else:
        blind, expert, report = phase3b._payload(request, None)
    components = phase3b._components(blind, expert, scope)
    evidence = {"components": components, "report": report, "expert": expert}
    if scope == "theory-d":
        phase3b._assert_no_blind_keys(blind)
        return blind, evidence, ["structure_probes_only"], scope
    if scope == "power":
        checked = report["reports"][mode]
        if not checked["synthetic_complete"] or checked["choices_checked"] != 100:
            raise ValueError("incomplete validation")
        warnings = checked["position_warnings"]
    else:
        if report["complete_papers"] != 2 or not report["only_fictional_rules"]:
            raise ValueError("law scope")
        warnings = report["frames"][mode]["warnings"]
    return blind[mode], evidence, warnings, scope


def _render(work):
    # Never mark a D comparison baseline as genuine new authorship. Position
    # diagnostics are editorial signals; no choice permutation is attempted.
    comparisons, outputs = [], {}
    for i in range(2):
        blind, expert, warnings, scope = _candidate(work, i)
        row = {"ordinal": i, "seed": (work.seed + i) % (2**31),
               "source": "synthetic/" + scope, "warnings": warnings,
               "eligibleForReview": blind is not None, "expert": digest(expert)}
        if blind is not None:
            path = f"blind/{i}.html" if isinstance(blind, str) else f"blind/{i}.json"
            outputs[path] = blind.encode() if isinstance(blind, str) else canonical(blind)
            row["blind"] = digest(blind)
        outputs[f"expert/{i}.json"] = canonical(expert)
        comparisons.append(row)
    candidates = [r for r in comparisons if r["eligibleForReview"]]
    chosen = min(candidates, key=lambda r: (len(r["warnings"]), r["ordinal"]), default=None)
    for r in comparisons:
        if r is chosen:
            r["reason"] = "fewest_flags_then_first"
        elif not r["eligibleForReview"]:
            r["reason"] = "incomplete_or_blocked"
        elif len(r["warnings"]) > len(chosen["warnings"]):
            r["reason"] = "more_flags"
        else:
            r["reason"] = "later_tie"
    if not candidates:
        # No blind packet is available. An empty index explicitly records
        # this case; no source or unverified answer fills a missing frame.
        outputs["blind/unavailable.json"] = canonical({"papers": []})
    reason = ("authoring_unavailable" if work.kind == "authoring"
              else "editor_review" if not chosen or chosen["warnings"] else "review_pending")
    outputs["expert/comparison.json"] = canonical({
        "candidates": comparisons, "selection": chosen["ordinal"] if chosen else None,
        "mode": "variant" if work.kind == "variant" else "reference_only_not_new_authorship",
        "reason": reason, "rights": "unknown", "specialist": "pending", "delivery": "HOLD",
    })
    return outputs, reason


def execute(work: Work, action: str):
    if action not in ("prepare", "inspect") or work.code != version():
        raise InputChanged("input changed")
    payload = work.model_dump()
    key = digest(payload)
    path = _location(key)
    expected, reason = _render(work)
    if version() != work.code:
        raise InputChanged("inputs changed during evaluation")
    from hashlib import sha256
    manifest = {"schema": "completion-review-v1", "request": payload, "reason": reason,
                "outputs": {k: sha256(v).hexdigest() for k, v in expected.items()}}
    if action == "prepare" and not path.exists() and not path.is_symlink():
        stack = Path(mkdtemp(prefix=".working-", dir=path.parent))
        try:
            for directory in ("blind", "expert"):
                (stack / directory).mkdir(mode=0o700)
            for name, content in expected.items():
                phase3._store(stack / name, content)
            phase3._store(stack / "manifest.json", manifest)
            stack.rename(path)
        finally:
            if stack.exists():
                shutil.rmtree(stack)
    # Rebuild both candidates from the pinned input in a fresh process on
    # inspect, instead of trusting claims made in a local manifest.
    try:
        matches = (path.is_dir() and not path.is_symlink()
                   and canonical(phase3._json(path / "manifest.json")) == canonical(manifest)
                   and phase3.private_files(path) == manifest["outputs"])
    except (ValueError, FileNotFoundError, NotADirectoryError) as exc:
        raise PacketMismatch("review readback mismatch") from exc
    if not matches:
        raise PacketMismatch("review readback mismatch")
    if version() != work.code:
        raise InputChanged("inputs changed during readback")
    return {"input": key, "output": digest(manifest), "reason": reason, "compared": 2,
            "approval": "pending", "delivery": "HOLD"}


def _exit_code(exc):
    if isinstance(exc, InputChanged):
        return Exit.DEPENDENCY_CHANGED
    if isinstance(exc, PacketMismatch):
        return Exit.PACKET_MISMATCH
    if isinstance(exc, InvalidInput):
        return Exit.INVALID_INPUT
    if isinstance(exc, OSError):
        return Exit.STORAGE_FAILURE
    from .knowledge.logic import ProofUnavailable
    if isinstance(exc, ProofUnavailable):
        # Only contradictory *premises* are inconsistent. UNSAT for the
        # negated conclusion of a valid proof is ordinary success in prove().
        return {"timeout": Exit.SOLVER_TIMEOUT, "resource_limit": Exit.SOLVER_BUDGET,
                "contradiction": Exit.PREMISES_UNSAT,
                "insufficient": Exit.INSUFFICIENT}.get(exc.diagnostic, Exit.SOLVER_UNKNOWN)
    if isinstance(exc, ValueError):
        # Compatibility with earlier non-typed producers, exact tokens only.
        for prefix in ("", "equipment HOLD: ", "wire HOLD: "):
            if exc.args == (prefix + "timeout",):
                return Exit.SOLVER_TIMEOUT
            if exc.args == (prefix + "resource_limit",):
                return Exit.SOLVER_BUDGET
    return Exit.INTERNAL


def _read_work(raw):
    if len(raw) > 2048:
        raise InvalidInput()
    def unique(pairs):
        doc = dict(pairs)
        if len(doc) != len(pairs):
            raise InvalidInput()
        return doc

    try:
        return Work.model_validate(json.loads(raw.decode("utf-8"), object_pairs_hook=unique))
    except (ValueError, RecursionError) as exc:
        raise InvalidInput() from exc


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["version", "prepare", "inspect"])
    action = cli.parse_args().action
    try:
        if action == "version":
            result = {"code": version()}
        else:
            result = execute(_read_work(sys.stdin.buffer.read(2049)), action)
        print(canonical(result).decode(), flush=True)
    except Exception as exc:
        # The private Node adapter branches only on fixed exit codes. Never
        # serialize a traceback, a path, a solver expression or a work packet.
        cli.exit(int(_exit_code(exc)), '{"error":"review_unavailable"}\n')


if __name__ == "__main__":
    main()
