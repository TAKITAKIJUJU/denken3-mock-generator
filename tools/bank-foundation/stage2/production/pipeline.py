"""Local review intake: private CAS protocol + existing leased SQLite jobs, no release path."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, get_args

from contracts import bank_ir as v1
from contracts.bank_ir import bind, canonical, decode, digest, field, need, sha
from ledger.batch_ledger import Ledger, Lease, Stale, job_digest
from . import ir, private_store
from .ir import Draft, Engine, Record, Role, Status, Teaching, Visible, typed, validate

ROLES = get_args(Role)
# Receive existing authored packets, not a new autonomous generator.
ENABLED = ("source", "recipe")


class CAS(Protocol):
    def put(self, data: bytes) -> str: ...
    def get(self, key: str) -> bytes: ...


@dataclass(frozen=True)
class Result:
    status: Status
    output: bytes = b""
    picks: tuple[int, ...] = ()


class Adapter(Protocol):
    engine: Engine

    def check(self, visible: bytes) -> Result:
        """Input is a separate serialized Visible. Solver MUST return independent picks."""
        ...


def _load(store: CAS, key: str) -> bytes:
    data = store.get(digest(key))
    need(type(data) is bytes and 0 < len(data) <= 524288 and sha(data) == key, "cas")
    return data


def _save(store: CAS, raw: bytes) -> str:
    need(type(raw) is bytes and 0 < len(raw) <= 524288, "size")
    key = store.put(raw)
    need(key == sha(raw) and _load(store, key) == raw, "cas_readback")
    return key


def _inspect(draft, descriptor, packet, rules):
    bound, visible = bind(descriptor, packet, rules)
    validate(draft, bound)
    typed(decode(visible), Visible)
    row = decode(packet)["row"]
    lesson = {"solution_figure": row.get("solution_figure", ""),
              "lines_by_part": [p["lines"] for p in row["parts"]]}
    typed(lesson, Teaching)
    return bound, visible


def _engines(checks, producer):
    need(set(checks) <= set(ROLES), "roles")
    engines = []
    for role in ROLES:
        if role not in checks:
            continue
        engine = decode(canonical(checks[role].engine))
        typed(engine, Engine)
        need(engine["role"] == role and field(engine["version"]) and field(engine["name"])
             and engine["name"] != producer["engine"] and
             digest(engine["code_sha256"]) != producer["recipe_sha256"], "engine")
        engines.append(engine)
    return engines


def _spec(bound, draft, key, engines, environment):
    modules = (v1.__file__, ir.__file__, private_store.__file__, __file__)
    return dict(subject=bound["subject"], input_sha256=key,
                recipe_sha256=draft["lineage"]["recipe_sha256"],
                checker_sha256=sha(canonical(engines)),
                contract_sha256=sha(canonical([sha(Path(f).read_bytes()) for f in modules])),
                environment_sha256=digest(environment))


def _sources(store, draft):
    """Check references exist and byte offsets align; no authority or semantic claim."""
    src = draft["lineage"]["source"]
    if src is not None:
        for name in ("original_sha256", "rights_sha256", "key_basis_sha256"):
            _load(store, src[name])
    if draft["observation_sha256"]:
        _load(store, draft["observation_sha256"])
    for fact in draft["facts"]:
        for span in fact["evidence"]:
            raw = _load(store, span["source_sha256"])
            need(span["end"] <= len(raw) and
                 raw[span["start"]:span["end"]].decode("utf-8").strip(), "span_bounds")
    for peer in draft["similarities"]:
        if peer["evidence_sha256"]:
            _load(store, peer["evidence_sha256"])


def receive(ledger: Ledger, store: CAS, draft_json: bytes, descriptor_json: bytes,
            packet: bytes, rules_json: bytes, checks: dict[Role, Adapter], environment: str) -> str:
    """Return job digest. Invalid shape/lineage or missing source refuses before queueing."""
    draft, descriptor, rules = map(decode, (draft_json, descriptor_json, rules_json))
    bound, _ = _inspect(draft, descriptor, packet, rules)
    engines = _engines(checks, draft["lineage"])
    _sources(store, draft)
    manifest = dict(bound=bound, draft=_save(store, draft_json), descriptor=_save(store, descriptor_json),
                    packet=_save(store, packet), rules=_save(store, rules_json))
    key = _save(store, canonical(manifest))
    return ledger.enqueue(_spec(bound, draft, key, engines, environment))


def _run(role, adapter, visible, expected):
    if adapter is None:
        return Result("UNSUPPORTED")
    try:
        result = adapter.check(visible)
        need(type(result) is Result and type(result.output) is bytes and len(result.output) <= 524288,
             "adapter")
        typed(result.status, Status)
        if result.status == "PASS":
            need(result.output, "empty_evidence")
            if role == "solver":
                need(type(result.picks) is tuple and len(result.picks) == len(expected)
                     and all(type(v) is int and 1 <= v <= 5 for v in result.picks), "picks")
                if result.picks != expected:
                    return Result("FAIL", result.output)
        return result
    except TimeoutError:
        return Result("TIMEOUT")
    except Exception:
        return Result("ERROR")


@dataclass(frozen=True)
class Receipt:
    state: str
    status: Status
    evidence_sha256: str


def process(ledger: Ledger, store: CAS, lease: Lease, checks: dict[Role, Adapter],
            environment: str) -> Receipt:
    """One finite claim. Process interruptions recover by existing lease expiry."""
    ledger.assert_live(lease)
    spec = lease.spec
    engines, outcomes, blind_sha, manifest = [], [], None, None
    try:
        need(lease.job == job_digest(spec), "lease")
        manifest = decode(_load(store, spec["input_sha256"]))
        draft = decode(_load(store, manifest["draft"]))
        descriptor = decode(_load(store, manifest["descriptor"]))
        packet = _load(store, manifest["packet"])
        rules = decode(_load(store, manifest["rules"]))
        bound, visible = _inspect(draft, descriptor, packet, rules)
        need(manifest["bound"] == bound, "changed_binding")
        engines = _engines(checks, draft["lineage"])
        need(spec == _spec(bound, draft, spec["input_sha256"], engines, environment), "version")
        _sources(store, draft)
        blind_sha = sha(visible)
        expected = tuple(part["correct"] for part in decode(packet)["row"]["parts"])
        enabled = draft["lineage"]["route"] in ENABLED
        for role in ROLES:
            ledger.assert_live(lease)
            result = _run(role, checks.get(role) if enabled else None, visible, expected)
            ledger.assert_live(lease)
            out = _save(store, result.output) if result.output else None
            outcomes.append(dict(role=role, status=result.status, output_sha256=out))
        need(engines == _engines(checks, draft["lineage"]), "adapter_drift")
        statuses = {o["status"] for o in outcomes}
        status = next(v for v in ("FAIL", "ERROR", "TIMEOUT", "UNSUPPORTED", "HOLD", "PASS")
                      if v in statuses)
    except Stale:
        raise
    except Exception:
        status = "ERROR"  # no input data or exception message in evidence
    ledger.assert_live(lease)
    record: Record = dict(schema="production-evidence/2", admission="HOLD", job=lease.job,
                          environment_sha256=spec["environment_sha256"], blind_sha256=blind_sha,
                          engines=engines, outcomes=outcomes, status=status)
    typed(record, Record)
    evidence = _save(store, canonical(record))
    if status == "PASS":
        state = ledger.settle(lease, dict(artifact_sha256=manifest["packet"], evidence_sha256=evidence))
    else:
        state = ledger.settle(lease, failure="invalid" if status == "FAIL" else "hold")
    return Receipt(state, status, evidence)


def cached(ledger: Ledger, store: CAS, spec: dict):
    """Verify nested CAS before reusing a local review receipt, never an admission."""
    job = job_digest(spec)
    def verify(key):
        try:
            data = decode(_load(store, key))
            manifest = decode(_load(store, spec["input_sha256"]))
            if key == manifest["packet"]:
                return True
            typed(data, Record)
            draft = decode(_load(store, manifest["draft"]))
            _sources(store, draft)
            bound, _ = _inspect(draft, decode(_load(store, manifest["descriptor"])),
                                _load(store, manifest["packet"]), decode(_load(store, manifest["rules"])))
            return (data["job"] == job and data["status"] == "PASS"
                    and data["blind_sha256"] == bound["blind_sha256"]
                    and spec == _spec(bound, draft, spec["input_sha256"], data["engines"],
                                      data["environment_sha256"])
                    and tuple(o["role"] for o in data["outcomes"]) == ROLES
                    and all(o["status"] == "PASS" and _load(store, o["output_sha256"])
                            for o in data["outcomes"]))
        except Exception:
            return False
    return ledger.cached(job, verify)
