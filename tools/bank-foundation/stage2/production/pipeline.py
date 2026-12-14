"""Local review intake: private CAS protocol + existing leased SQLite jobs, no release path."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, get_args

from contracts import bank_ir as v1
from contracts.bank_ir import ContractError, bind, canonical, day, decode, digest, field, need, sha
from ledger.batch_ledger import Ledger, Lease, Stale, job_digest
from . import ir, private_store
from .ir import (
    Draft,
    Engine,
    EvidenceClaim,
    EvidencePurpose,
    Record,
    Role,
    RoleAttestation,
    Status,
    Teaching,
    Visible,
    typed,
    validate,
)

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


def _validate_engine_list(engines_list, producer):
    checked_engines = []
    seen_roles = set()
    for item in engines_list:
        engine = decode(canonical(item))
        typed(engine, Engine)
        role = engine["role"]
        need(role not in seen_roles and field(engine["version"]) and field(engine["name"])
             and engine["name"] != producer["engine"]
             and digest(engine["code_sha256"]) != producer["recipe_sha256"], "engine")
        seen_roles.add(role)
        checked_engines.append(engine)
    return checked_engines


def _engines(checks, producer):
    need(set(checks) <= set(ROLES), "roles")
    raw_list = [checks[role].engine for role in ROLES if role in checks]
    checked = _validate_engine_list(raw_list, producer)
    need([e["role"] for e in checked] == [r for r in ROLES if r in checks], "engine_order")
    return checked


def _spec(bound, draft, key, engines, environment):
    modules = (v1.__file__, ir.__file__, private_store.__file__, __file__)
    return dict(subject=bound["subject"], input_sha256=key,
                recipe_sha256=draft["lineage"]["recipe_sha256"],
                checker_sha256=sha(canonical(engines)),
                contract_sha256=sha(canonical([sha(Path(f).read_bytes()) for f in modules])),
                environment_sha256=digest(environment))


def seal_claim(store: CAS, *, purpose: EvidencePurpose, content: bytes, subject: str,
               target_sha256: str, peer_sha256: str | None = None,
               reference_day: str | None = None, rules_sha256: str | None = None) -> str:
    """Bind raw CAS content to a specific purpose and candidate/rule version."""
    need(purpose != "verifier_output", "claim_purpose")
    content_key = _save(store, content)
    digest(target_sha256)
    if peer_sha256 is not None:
        need(purpose == "similarity_review", "claim_peer")
        digest(peer_sha256)
    else:
        need(purpose != "similarity_review", "claim_peer")
    if reference_day is not None:
        need(day(reference_day), "claim_day")
    if rules_sha256 is not None:
        digest(rules_sha256)
    claim: EvidenceClaim = dict(
        schema="production-claim/1",
        admission="HOLD",
        purpose=purpose,
        subject=subject,
        target_sha256=target_sha256,
        peer_sha256=peer_sha256,
        reference_day=reference_day,
        rules_sha256=rules_sha256,
        content_sha256=content_key,
    )
    typed(claim, EvidenceClaim)
    return _save(store, canonical(claim))


def _verify_ref(store: CAS, key: str, *, allowed_purposes: tuple[str, ...], bound: dict,
                forbidden: set[str], peer_sha256: str | None = None,
                reference_day: str | None = None,
                require_claim: bool = False) -> tuple[bytes, str, str | None]:
    need(key not in forbidden, "envelope_aliasing")
    raw = _load(store, key)
    parsed = None
    try:
        parsed = decode(raw)
    except ContractError:
        parsed = None
    if type(parsed) is dict:
        need(set(parsed) != {"row", "meta"}
             and set(parsed) != {"bound", "draft", "descriptor", "packet", "rules"},
             "envelope_aliasing")
        tag = parsed.get("schema")
        if type(tag) is str and (tag.startswith("production-") or tag == "bank-comparison/v1"):
            need(tag == "production-claim/1", "wrong_evidence_envelope")
            typed(parsed, EvidenceClaim)
            need(parsed["admission"] == "HOLD", "claim_admission")
            need(parsed["purpose"] in allowed_purposes, "claim_purpose")
            need(parsed["subject"] == bound["subject"], "claim_subject")
            need(digest(parsed["target_sha256"]) == bound["packet_sha256"], "claim_target")
            need(parsed["peer_sha256"] == peer_sha256, "claim_peer")
            if parsed["reference_day"] is not None:
                need(day(parsed["reference_day"]), "claim_day")
                if reference_day is not None:
                    need(parsed["reference_day"] == reference_day, "claim_day")
            elif reference_day is not None and "fact_source" not in allowed_purposes:
                need(False, "claim_day_missing")
            if parsed["rules_sha256"] is not None:
                need(digest(parsed["rules_sha256"]) == bound["rules_sha256"], "claim_rules")
            content_key = digest(parsed["content_sha256"])
            need(content_key not in forbidden, "envelope_aliasing")
            content = _load(store, content_key)
            return content, content_key, parsed["purpose"]
    need(not require_claim, "untyped_evidence")
    return raw, key, None


def _sources(store: CAS, draft: dict, bound: dict, *, require_claims: bool = False):
    """Check references exist, byte offsets align, and purposes/targets do not collide."""
    forbidden = {
        bound["packet_sha256"],
        bound["descriptor_sha256"],
        bound["rules_sha256"],
        bound["blind_sha256"],
        sha(canonical(draft)),
    }
    exclusive_refs: dict[str, str] = {}
    exclusive_contents: dict[str, str] = {}

    def record_exclusive(slot_id: str, purpose_group: str, ref_key: str, content_key: str):
        prev_slot = exclusive_refs.get(ref_key)
        need(prev_slot is None or prev_slot == slot_id, "purpose_collision")
        exclusive_refs[ref_key] = slot_id
        prev_group = exclusive_contents.get(content_key)
        need(prev_group is None or prev_group == purpose_group, "content_purpose_collision")
        exclusive_contents[content_key] = purpose_group

    src = draft["lineage"]["source"]
    src_day = src["reference_day"] if src is not None else bound.get("reference_day")
    if src is not None:
        for field_name, purpose in (
            ("original_sha256", "source_original"),
            ("rights_sha256", "source_rights"),
            ("key_basis_sha256", "source_key_basis"),
        ):
            _, content_key, _ = _verify_ref(
                store, src[field_name], allowed_purposes=(purpose,), bound=bound,
                forbidden=forbidden, reference_day=src["reference_day"],
                require_claim=require_claims,
            )
            record_exclusive(purpose, purpose, src[field_name], content_key)
    if draft["observation_sha256"]:
        _, content_key, _ = _verify_ref(
            store, draft["observation_sha256"], allowed_purposes=("observation",), bound=bound,
            forbidden=forbidden, reference_day=None, require_claim=require_claims,
        )
        record_exclusive("observation", "observation", draft["observation_sha256"], content_key)
    for fact in draft["facts"]:
        for span in fact["evidence"]:
            raw, _, _ = _verify_ref(
                store, span["source_sha256"],
                allowed_purposes=("fact_source", "source_original"), bound=bound,
                forbidden=forbidden, reference_day=src_day, require_claim=require_claims,
            )
            need(span["end"] <= len(raw) and
                 raw[span["start"]:span["end"]].decode("utf-8").strip(), "span_bounds")
    for peer in draft["similarities"]:
        if peer["evidence_sha256"]:
            _, content_key, _ = _verify_ref(
                store, peer["evidence_sha256"], allowed_purposes=("similarity_review",),
                bound=bound, forbidden=forbidden, peer_sha256=peer["peer_sha256"],
                reference_day=None, require_claim=require_claims,
            )
            slot_id = "similarity_review:" + peer["peer_sha256"]
            record_exclusive(slot_id, "similarity_review", peer["evidence_sha256"], content_key)


def receive(ledger: Ledger, store: CAS, draft_json: bytes, descriptor_json: bytes,
            packet: bytes, rules_json: bytes, checks: dict[Role, Adapter], environment: str) -> str:
    """Return job digest. Invalid shape/lineage or missing source refuses before queueing."""
    draft, descriptor, rules = map(decode, (draft_json, descriptor_json, rules_json))
    bound, _ = _inspect(draft, descriptor, packet, rules)
    engines = _engines(checks, draft["lineage"])
    _sources(store, draft, bound)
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
        need(type(manifest) is dict
             and set(manifest) == {"bound", "draft", "descriptor", "packet", "rules"}, "manifest")
        draft = decode(_load(store, manifest["draft"]))
        descriptor = decode(_load(store, manifest["descriptor"]))
        packet = _load(store, manifest["packet"])
        rules = decode(_load(store, manifest["rules"]))
        bound, visible = _inspect(draft, descriptor, packet, rules)
        need(manifest["bound"] == bound, "changed_binding")
        engines = _engines(checks, draft["lineage"])
        need(spec == _spec(bound, draft, spec["input_sha256"], engines, environment), "version")
        _sources(store, draft, bound)
        blind_sha = sha(visible)
        expected = tuple(part["correct"] for part in decode(packet)["row"]["parts"])
        enabled = draft["lineage"]["route"] in ENABLED
        by_role = {e["role"]: e for e in engines}
        for role in ROLES:
            ledger.assert_live(lease)
            result = _run(role, checks.get(role) if enabled else None, visible, expected)
            ledger.assert_live(lease)
            out = None
            if result.output and role in by_role:
                payload_key = _save(store, result.output)
                attestation: RoleAttestation = dict(
                    schema="production-role-evidence/1",
                    admission="HOLD",
                    purpose="verifier_output",
                    role=role,
                    job=lease.job,
                    input_sha256=spec["input_sha256"],
                    packet_sha256=bound["packet_sha256"],
                    descriptor_sha256=bound["descriptor_sha256"],
                    rules_sha256=bound["rules_sha256"],
                    blind_sha256=blind_sha,
                    environment_sha256=spec["environment_sha256"],
                    engine=by_role[role],
                    status=result.status,
                    payload_sha256=payload_key,
                )
                typed(attestation, RoleAttestation)
                out = _save(store, canonical(attestation))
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


def cached(ledger: Ledger, store: CAS, spec: dict, *, require_claims: bool = False):
    """Verify purpose-bound nested CAS before reusing a local review receipt, never an admission."""
    job = job_digest(spec)

    def verify(purpose: str, key: str, stored_spec: dict) -> bool:
        try:
            if stored_spec != spec or job_digest(stored_spec) != job:
                return False
            manifest = decode(_load(store, spec["input_sha256"]))
            if (type(manifest) is not dict
                    or set(manifest) != {"bound", "draft", "descriptor", "packet", "rules"}):
                return False
            draft = decode(_load(store, manifest["draft"]))
            if draft["lineage"]["route"] not in ENABLED:
                return False
            packet_raw = _load(store, manifest["packet"])
            bound, visible = _inspect(
                draft,
                decode(_load(store, manifest["descriptor"])),
                packet_raw,
                decode(_load(store, manifest["rules"])),
            )
            if manifest["bound"] != bound:
                return False
            _sources(store, draft, bound, require_claims=require_claims)
            forbidden = {
                spec["input_sha256"],
                manifest["draft"],
                manifest["descriptor"],
                manifest["packet"],
                manifest["rules"],
                bound["blind_sha256"],
            }
            if purpose == "artifact_sha256":
                if key != manifest["packet"] or key != bound["packet_sha256"]:
                    return False
                pkt = decode(_load(store, key))
                return type(pkt) is dict and set(pkt) == {"row", "meta"}
            if purpose != "evidence_sha256" or key in forbidden:
                return False
            data = decode(_load(store, key))
            typed(data, Record)
            checked_engines = _validate_engine_list(data["engines"], draft["lineage"])
            if (data["admission"] != "HOLD"
                    or data["job"] != job
                    or data["status"] != "PASS"
                    or data["blind_sha256"] != bound["blind_sha256"]
                    or data["blind_sha256"] != sha(visible)
                    or data["environment_sha256"] != spec["environment_sha256"]
                    or tuple(e["role"] for e in checked_engines) != ROLES
                    or tuple(o["role"] for o in data["outcomes"]) != ROLES
                    or spec != _spec(bound, draft, spec["input_sha256"],
                                     checked_engines, data["environment_sha256"])):
                return False
            seen_att = set()
            for engine, outcome in zip(checked_engines, data["outcomes"], strict=True):
                out_key = outcome["output_sha256"]
                if (outcome["status"] != "PASS" or not out_key
                        or out_key in seen_att or out_key in forbidden or out_key == key):
                    return False
                seen_att.add(out_key)
                att = decode(_load(store, out_key))
                typed(att, RoleAttestation)
                if (att["admission"] != "HOLD"
                        or att["purpose"] != "verifier_output"
                        or att["role"] != outcome["role"]
                        or att["status"] != "PASS"
                        or att["job"] != job
                        or att["input_sha256"] != spec["input_sha256"]
                        or att["packet_sha256"] != bound["packet_sha256"]
                        or att["descriptor_sha256"] != bound["descriptor_sha256"]
                        or att["rules_sha256"] != bound["rules_sha256"]
                        or att["blind_sha256"] != bound["blind_sha256"]
                        or att["environment_sha256"] != spec["environment_sha256"]
                        or att["engine"] != engine
                        or att["payload_sha256"] in forbidden
                        or att["payload_sha256"] in (key, out_key)):
                    return False
                _load(store, att["payload_sha256"])
            return True
        except Exception:
            return False

    return ledger.cached(job, verify)
