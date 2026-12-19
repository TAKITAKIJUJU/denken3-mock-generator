"""Bridge Registry approvals, 4-part verification hashes and Ed25519 trust to isolated Schema 2 releases.

Phase 1 scope:
- Reuses Registry active-status/dependency-chain checks, verify() 4-part hashes,
  audit_key(), canonical JSON digests, and DENKEN3_RELEASE_TRUST Ed25519
  detached-signature verification.
- Keeps separate 4-component records for publication rights (`rights`) and
  specialist approval (`specialist`), defaulting missing rights to `unknown` (HOLD).
- Produces Schema 2 packages strictly for `ISOLATED="yes"` runtime testing.

Deferred to Phase 2+:
- Production original-catalog promotion criteria and lifting the `deploy.mjs`
  `manifest.schema !== 1` deployment block.
"""

from datetime import date
import re

from .knowledge.models import ProblemReview
from pathlib import Path

from .audit import audit_key
from .exam import VerifiedItem, explanation, part_number, public_item
from .job import write_atomic
from .models import canonical, digest
from .session_ledger import Sitting
from .theory.release import _verify_signature
from .verify import CHECKER_VERSION, require_current_result, verify

COMPONENTS = ("body", "figures", "explanation", "scoring")
_LOCAL_HASH_KEY = {
    "body": "problem_core",
    "figures": "figure",
    "explanation": "explanation",
    "scoring": "scoring_rule",
}
RELEASE_PURPOSE = "denken3-schema2-release-v1"


def _portable(value):
    """Restrict signed input to the integer-only interoperable JSON domain."""
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ValueError("non-string key")
            _portable(child)
    elif isinstance(value, list):
        for child in value:
            _portable(child)
    elif value is not None and not isinstance(value, (str, bool)):
        if type(value) is not int or abs(value) > 2**53 - 1:
            raise ValueError("expected safe integer")


def release_statement(catalog):
    """Canonical Schema 2 statement signed independently under DENKEN3_RELEASE_TRUST."""
    _portable(catalog)
    stmt = {
        "courses": catalog["courses"],
        "enemies": catalog["enemies"],
        "members": catalog["members"],
        "purpose": RELEASE_PURPOSE,
        "retained": catalog["retained"],
        "schema": 2,
    }
    if "pools" in catalog:
        stmt["pools"] = catalog["pools"]
    return stmt


def project_question(entry: VerifiedItem, slot: dict):
    """Project a locally verified item into the Schema 2 R2 question JSON payload."""
    item = entry.item
    view = public_item(entry)
    parts = []
    for index, (part, shown) in enumerate(zip(item.parts, view["parts"], strict=True)):
        teaching = explanation(entry, part)
        correct = next(pos for pos, choice in enumerate(part.choices, 1) if choice.id == part.answer)
        parts.append({
            "number": part_number(item, index),
            "prompt": shown["prompt"],
            "columns": list(shown["columns"] or []),
            "choices": [{
                "id": choice["id"],
                "text": choice["text"] or "",
                "cells": list(choice["cells"] or []),
                "math": str(choice["math"] or ""),
            } for choice in shown["choices"]],
            "points": part.points,
            "correct": correct,
            "lines": list(teaching["lines"]),
            "rationales": list(teaching["rationales"]),
            "formula": str(teaching["formula"] or ""),
        })
    return {
        "number": slot["number"],
        "stem": view["stem"],
        "figure": str(view["figure"] or ""),
        "solution_figure": str(entry.result.get("solution_figure") or ""),
        "parts": parts,
    }


def schema2_versions(question: dict, sitting_rules: dict):
    """Compute the 4 component SHA-256 digests expected by online/contracts.mjs."""
    from .engine_foundation.explanation2way import validate_explanation2way
    parts = question["parts"]
    if "explanationPolicy" in question or any("explanation2way" in p for p in parts):
        if question.get("explanationPolicy", "explanation-2way/v1") != "explanation-2way/v1":
            raise ValueError("HOLD_EXPLANATION_2WAY")
        for part in parts:
            if "explanation2way" not in part:
                raise ValueError("HOLD_EXPLANATION_2WAY")
            validate_explanation2way(part["explanation2way"], correct_index=part["correct"] - 1)
    return {
        "body": digest([
            question["number"],
            question["stem"],
            [[p["number"], p["prompt"], p["columns"], p["choices"]] for p in question["parts"]],
        ]),
        "figures": digest([question["figure"], question["solution_figure"]]),
        "explanation": digest([[p["lines"], p["rationales"], p["formula"]]
                               + ([p["teaching"]] if "teaching" in p else [])
                               + ([{"explanation2way": p["explanation2way"]}] if "explanation2way" in p else [])
                               for p in question["parts"]]),
        "scoring": digest([sitting_rules, [[p["points"], p["correct"]] for p in question["parts"]]]),
    }


def _specialist_status(registry, db, item, item_rules, ref, sitting_rules):
    entry = VerifiedItem(item, verify(item, item_rules))
    local_hashes = require_current_result(item, item_rules, entry.result)
    mapped_local = {comp: local_hashes[key] for comp, key in _LOCAL_HASH_KEY.items()}
    base_audit = {
        "checkerVersion": CHECKER_VERSION,
        "candidateRef": ref.model_dump(mode="json"),
        "candidateSha256": "0" * 64,
        "dependencySha256": "0" * 64,
        "localHashes": mapped_local,
        "auditInputHash": audit_key(local_hashes),
    }

    def fail(decision, evidence, has_legal=False):
        return decision, base_audit, "0" * 64, {comp: evidence for comp in COMPONENTS}, has_legal

    try:
        row = registry._row(db, ref)
        candidate = registry._payload(row)
    except ValueError as exc:
        return fail("stale", str(exc)), entry

    has_legal_ctx = getattr(candidate, "legal_context", None) is not None
    base_audit["candidateSha256"] = row["sha256"]
    if row["kind"] != "problem":
        return fail("hold", "reference is not a problem candidate", has_legal_ctx), entry
    if row["status"] == "stale":
        return fail("stale", "candidate or ancestor dependency is stale", has_legal_ctx), entry
    if row["status"] == "rejected":
        return fail("rejected", "candidate was rejected by specialist review", has_legal_ctx), entry
    if row["status"] != "approved":
        decision = "pending" if row["status"] == "audit_pending" else "hold"
        return fail(decision, f"candidate status is {row['status']}", has_legal_ctx), entry

    if (candidate.verdict != "audit_pending"
            or (candidate.presentation_revision or ref.revision) != item.revision
            or candidate.input_sha256 != digest(item.model_dump(mode="json"))
            or candidate.rules_sha256 != digest(item_rules)
            or candidate.local_hashes != local_hashes
            or candidate.audit_input_sha256 != audit_key(local_hashes)):
        return fail("stale", "verified presentation or rules differ from approved candidate", has_legal_ctx), entry

    profile = sitting_rules["profile"]
    legal_required = item.kind == "law" or has_legal_ctx or profile["subject"] == "law"
    if item.kind == "law" and not has_legal_ctx:
        return fail("hold", "missing approved legal context"), entry
    if legal_required:
        ref_day = profile.get("legal_reference_day")
        if not ref_day or ref_day > profile["session"]:
            return fail("hold", "missing or post-session legal_reference_day", has_legal_ctx), entry
        if candidate.legal_context and date.fromisoformat(ref_day) != candidate.legal_context.legal_basis_date:
            return fail("hold", "legal_reference_day differs from approved legal_context", has_legal_ctx), entry

    try:
        registry._active(db, ref, kind="problem")
        chain = registry._validate_chain(db, ref, date.today(), candidate.legal_context)
    except ValueError as exc:
        return fail("stale", str(exc), has_legal_ctx), entry

    base_audit["dependencySha256"] = digest([
        [r["id"], r["revision"], r["kind"], r["status"], r["sha256"]]
        for r in sorted(chain, key=lambda r: (r["id"], r["revision"]))
    ])
    review_row = db.execute(
        """SELECT payload FROM events WHERE (id, revision)=(?, ?)
           AND to_status='approved' ORDER BY sequence DESC LIMIT 1""",
        ref.key(),
    ).fetchone()
    if review_row is None:
        return fail("hold", "missing independent approval event", has_legal_ctx), entry

    try:
        review = ProblemReview.model_validate_json(review_row["payload"])
        if (review.decision != "pass" or review.subject_sha256 != row["sha256"]
                or candidate.author.strip().casefold() == review.reviewer.casefold()):
            raise ValueError("mismatched approval")
        registry._check_problem_review(db, ref, candidate, review)
    except ValueError:
        return fail("hold", "invalid independent review", has_legal_ctx), entry
    review_sha = digest(review.model_dump(mode="json"))
    evidences = {
        "body": review.evidence, "figures": review.evidence,
        "explanation": review.explanation_evidence, "scoring": review.scoring_evidence,
    }
    return ("approved", base_audit, review_sha, evidences, candidate.legal_context is not None), entry


def build_member(registry, db, item, item_rules, ref, slot, sitting_rules, rights_spec,
                 *, mode="D", origin=None, binding_rules=None, binding_slot=None, demand_meta=None):
    """Build a Schema 2 member entry + R2 question payload with separate rights and specialist gates."""
    (spec_decision, audit, review_sha, spec_evidences, has_legal_ctx), entry = _specialist_status(
        registry, db, item, item_rules, ref, sitting_rules
    )
    comp_rules = binding_rules if binding_rules is not None else sitting_rules
    question = project_question(entry, slot)
    q_bytes = canonical(question)
    obj_hash = digest(question)
    comp_versions = schema2_versions(question, comp_rules)

    profile = sitting_rules["profile"]
    legal_flag = item.kind == "law" or has_legal_ctx
    day = profile.get("legal_reference_day") if (legal_flag or profile["subject"] == "law") else None
    meta = {
        "id": item.id,
        "family": item.family,
        "revision": item.revision,
        "origin": origin if origin is not None else {"kind": "original"},
        "topic": item.topic,
        "secondary": [],
        "legal": legal_flag,
        "day": day,
    }
    if demand_meta is not None:
        meta["demand"] = demand_meta
    binding = {
        "object": obj_hash,
        "meta": meta,
        "rules": digest(comp_rules),
        "slot": binding_slot if binding_slot is not None else slot["number"],
    }
    member_key = digest(binding)

    rights = {}
    specialist = {}
    for comp in COMPONENTS:
        r_entry = (rights_spec or {}).get(comp) or {}
        r_dec = r_entry.get("decision") or "unknown"
        r_ev = r_entry.get("evidence")
        if (not isinstance(r_ev, str) or not r_ev.strip()
                or r_ev.strip().casefold() == "publication rights unconfirmed"
                or r_entry.get("target") != member_key or r_entry.get("version") != comp_versions[comp]
                or r_entry.get("sourceHash") != audit["localHashes"][comp]):
            if r_dec == "approved":
                r_dec = "unknown"
            r_ev = ""
        rights[comp] = {
            "component": comp,
            "gate": "rights",
            "decision": r_dec,
            "target": member_key,
            "version": comp_versions[comp],
            "sourceHash": audit["localHashes"][comp],
            "evidence": r_ev,
        }
        specialist[comp] = {
            "component": comp,
            "gate": "specialist",
            "decision": spec_decision,
            "target": member_key,
            "version": comp_versions[comp],
            "sourceHash": audit["localHashes"][comp],
            "reviewSha256": review_sha,
            "evidence": spec_evidences[comp],
        }

    all_decisions = [rights[c]["decision"] for c in COMPONENTS] + [specialist[c]["decision"] for c in COMPONENTS]
    if all(d == "approved" for d in all_decisions):
        state = "approved"
    elif any(d in {"revoked", "rejected"} for d in all_decisions):
        state = "revoked"
    elif any(d == "stale" for d in all_decisions):
        state = "stale"
    else:
        state = "HOLD"

    member = {
        "binding": binding,
        "state": state,
        "versions": comp_versions,
        "audit": audit,
        "rights": rights,
        "specialist": specialist,
    }
    return member_key, member, obj_hash, q_bytes


def build_signed_catalog(registry: object, sitting: Sitting, items_with_refs, item_rules: dict,
                         rights_by_item: dict, *, label: str, note: str, mode: str = "D",
                         origins: dict | None = None, signature: str | None = None,
                         out_dir: Path | None = None, retained=(), extra_members: dict | None = None,
                         enemies=(), require_all_approved: bool = True):
    """Build (and optionally verify & write) an isolated signed Schema 2 catalog package."""
    sitting_rules = sitting.rules()
    slots = sitting_rules["slots"]
    if len(items_with_refs) != len(slots):
        raise ValueError("items_with_refs count must match Sitting slots")

    profile = sitting.profile
    if profile.subject == "law" and not profile.legal_reference_day:
        raise ValueError("HOLD: missing legal_reference_day")
    if profile.rules_state == "provisional" or not sitting.matches_profile():
        raise ValueError("HOLD: unconfirmed or mismatched sitting")
    # The current Registry bridge verifies authored items only. Source evidence
    # needs an independent catalog join before signed A/C can be enabled.
    if mode != "D" or origins:
        raise ValueError("HOLD: unsupported signed provenance")
    mandatory = len(profile.a) + len(profile.required_b)
    ids = [item.id for item, _ in items_with_refs]
    if (ids[:mandatory] != item_rules["mandatory"] or ids[mandatory:] != item_rules["select_one"]
            or item_rules["total_points"] != profile.maximum
            or len(set(ids)) != len(ids) or len({item.family for item, _ in items_with_refs}) != len(ids)):
        raise ValueError("HOLD: approved scoring routes differ")
    if extra_members:
        raise ValueError("HOLD: extra members require live Registry revalidation")
    members = {}
    objects = {}
    keys = []
    with registry.transaction(write=False) as db:
        for slot, (item, ref) in zip(slots, items_with_refs, strict=True):
            if (item.subject != profile.subject or item.section != slot["section"]
                    or [p.points for p in item.parts] != slot["points"]):
                raise ValueError("HOLD: subject or scoring slot differs")
            key, member, obj_hash, q_bytes = build_member(
                registry, db, item, item_rules, ref, slot, sitting_rules,
                rights_by_item.get(item.id), mode=mode,
                origin=(origins or {}).get(item.id),
            )
            if require_all_approved and member["state"] != "approved":
                raise ValueError(f"member {item.id} is not approved for Schema 2 release: {member['state']}")
            members[key] = member
            objects[obj_hash] = q_bytes
            keys.append(key)

        p = sitting.profile
        required = len(p.a) + len(p.required_b)
        choices = [required + i for i in range(len(p.optional_b))]
        listed = sum(len(s["points"]) for s in slots)
        excluded = max(0, len(choices) - 1)
        course = {
            "label": label,
            "note": note,
            "rules": sitting_rules,
            "mode": mode,
            "keys": keys,
            "choices": choices,
            "shuffled": False,
            "seconds": p.minutes * 60,
            "maximum": p.maximum,
            "count": len(slots),
            "listed": listed,
            "graded": listed - 2 * excluded,
            "gradedQuestions": len(slots) - excluded,
            "optional": len(choices),
            "select": 1 if choices else 0,
        }
        catalog = {
            "schema": 2,
            "members": members,
            "courses": [course],
            "retained": list(retained),
            "drills": {},
            "enemies": [list(pair) for pair in enemies],
        }
        if any(c["keys"] != keys or c["rules"] != sitting_rules for c in retained):
            raise ValueError("HOLD: retained members require live revalidation")
        statement = release_statement(catalog)
        if signature is not None:
            if not re.fullmatch("[0-9a-f]{128}", signature):
                raise ValueError("invalid signature format")
            _verify_signature(statement, signature)
            catalog["release"] = {"purpose": RELEASE_PURPOSE, "signature": signature}
            cat_bytes = canonical(catalog)
            cat_hash = digest(catalog)
            objects[cat_hash] = cat_bytes
            if out_dir is not None:
                out_path = Path(out_dir)
                for obj_key, raw in objects.items():
                    write_atomic(out_path / "objects" / obj_key, raw, immutable=True)
                write_atomic(out_path / "catalog.sha256", (cat_hash + "\n").encode())
            return cat_hash, catalog, statement, objects
        return None, catalog, statement, objects


def pool_member_rules(subject: str, legal_reference_day: str | None = None) -> dict:
    """Canonical member-level scoring binding rules shared by Schema 2 pools of a subject."""
    return {
        "legal_reference_day": legal_reference_day,
        "schema": "pool-member-v1",
        "subject": subject,
    }


def build_signed_pool_catalog(
    registry: object,
    *,
    sitting: Sitting,
    pool_candidates,
    pool_rights: dict,
    variable_pool: dict | None = None,
    drill_pool: dict | None = None,
    fixed_course: dict | None = None,
    enemies=(),
    retained=(),
    signature: str | None = None,
    out_dir: Path | None = None,
    require_all_approved: bool = True,
):
    """Build (and optionally sign & write) a Schema 2 catalog with live Registry-revalidated pools and fixed D course."""
    profile = sitting.profile
    if profile.subject == "law" and not profile.legal_reference_day:
        raise ValueError("HOLD: missing legal_reference_day")
    if profile.rules_state == "provisional" or not sitting.matches_profile():
        raise ValueError("HOLD: unconfirmed or mismatched sitting")
    sitting_rules = sitting.rules()
    m_rules = pool_member_rules(profile.subject, profile.legal_reference_day)

    members = {}
    objects = {}
    courses = []
    pools = []
    pool_keys_by_item = {}

    # Materialize once: the caller may pass a generator, and later ordering
    # must contain the exact same validated entries.
    pool_candidates = tuple(pool_candidates)
    with registry.transaction(write=False) as db:
        if fixed_course is not None:
            fc_items = fixed_course["items_with_refs"]
            fc_rules = fixed_course["item_rules"]
            fc_rights = fixed_course["rights_by_item"]
            slots = sitting_rules["slots"]
            if len(fc_items) != len(slots):
                raise ValueError("fixed_course items_with_refs count must match Sitting slots")
            mandatory = len(profile.a) + len(profile.required_b)
            ids = [item.id for item, _ in fc_items]
            if (ids[:mandatory] != fc_rules["mandatory"] or ids[mandatory:] != fc_rules["select_one"]
                    or fc_rules["total_points"] != profile.maximum
                    or len(set(ids)) != len(ids) or len({item.family for item, _ in fc_items}) != len(ids)):
                raise ValueError("HOLD: approved scoring routes differ")
            fc_keys = []
            for slot, (item, ref) in zip(slots, fc_items, strict=True):
                if (item.subject != profile.subject or item.section != slot["section"]
                        or [p.points for p in item.parts] != slot["points"]):
                    raise ValueError("HOLD: subject or scoring slot differs")
                key, member, obj_hash, q_bytes = build_member(
                    registry, db, item, fc_rules, ref, slot, sitting_rules,
                    fc_rights.get(item.id), mode="D",
                )
                if require_all_approved and member["state"] != "approved":
                    raise ValueError(f"member {item.id} is not approved for Schema 2 release: {member['state']}")
                members[key] = member
                objects[obj_hash] = q_bytes
                fc_keys.append(key)
            required = len(profile.a) + len(profile.required_b)
            choices = [required + i for i in range(len(profile.optional_b))]
            listed = sum(len(s["points"]) for s in slots)
            excluded = max(0, len(choices) - 1)
            courses.append({
                "label": fixed_course["label"],
                "note": fixed_course["note"],
                "rules": sitting_rules,
                "mode": "D",
                "keys": fc_keys,
                "choices": choices,
                "shuffled": False,
                "seconds": profile.minutes * 60,
                "maximum": profile.maximum,
                "count": len(slots),
                "listed": listed,
                "graded": listed - 2 * excluded,
                "gradedQuestions": len(slots) - excluded,
                "optional": len(choices),
                "select": 1 if choices else 0,
            })

        seen_pool_ids = set()
        for entry in pool_candidates:
            item, ref, item_rules, demand_meta = entry
            if item.id in seen_pool_ids:
                raise ValueError("duplicate pool candidate id")
            seen_pool_ids.add(item.id)
            if item.subject != profile.subject:
                raise ValueError("HOLD: pool candidate subject differs")
            points = [p.points for p in item.parts]
            if len(points) != (1 if item.section == "A" else 2) or any(pt <= 0 for pt in points):
                raise ValueError("HOLD: invalid pool candidate parts")
            slot_stub = {"number": "", "section": item.section, "points": points}
            b_slot = f"{item.section}:{'+'.join(str(pt) for pt in points)}"
            key, member, obj_hash, q_bytes = build_member(
                registry, db, item, item_rules, ref, slot_stub, sitting_rules,
                pool_rights.get(item.id), mode="D",
                binding_rules=m_rules, binding_slot=b_slot, demand_meta=demand_meta,
            )
            if require_all_approved and member["state"] != "approved":
                raise ValueError(f"pool member {item.id} is not approved for Schema 2 release: {member['state']}")
            members[key] = member
            objects[obj_hash] = q_bytes
            pool_keys_by_item[item.id] = key

        ordered_pool_keys = [pool_keys_by_item[entry[0].id] for entry in pool_candidates]
        if variable_pool is not None:
            if variable_pool.get("mode", "D") != "D" or variable_pool.get("synthetic", False):
                raise ValueError("HOLD: signed variable pool must be non-synthetic Mode D")
            vp_keys = [pool_keys_by_item[i] for i in variable_pool["item_ids"]] if "item_ids" in variable_pool else ordered_pool_keys
            pools.append({
                "id": variable_pool["id"],
                "contractVersion": 1,
                "active": bool(variable_pool.get("active", True)),
                "synthetic": False,
                "kind": "variable_mock",
                "mode": "D",
                "subject": profile.subject,
                "label": variable_pool["label"],
                "note": variable_pool["note"],
                "rules": sitting_rules,
                "memberRules": m_rules,
                "keys": vp_keys,
                "constraints": variable_pool.get("constraints", {}),
            })
        if drill_pool is not None:
            if drill_pool.get("mode", "E") != "E" or drill_pool.get("synthetic", False):
                raise ValueError("HOLD: signed topic drill pool must be non-synthetic Mode E")
            dp_keys = [pool_keys_by_item[i] for i in drill_pool["item_ids"]] if "item_ids" in drill_pool else ordered_pool_keys
            pools.append({
                "id": drill_pool["id"],
                "contractVersion": 1,
                "active": bool(drill_pool.get("active", True)),
                "synthetic": False,
                "kind": "topic_drill",
                "mode": "E",
                "subject": profile.subject,
                "label": drill_pool["label"],
                "note": drill_pool["note"],
                "rules": {
                    "schema": "topic-drill-v1",
                    "revision": int(drill_pool.get("revision", 1)),
                    "subject": profile.subject,
                    "secondsPerQuestion": int(drill_pool.get("seconds_per_question", 240)),
                    "minSeconds": int(drill_pool.get("min_seconds", 600)),
                    "maxQuestions": int(drill_pool.get("max_questions", 8)),
                    "legal_reference_day": profile.legal_reference_day,
                },
                "memberRules": m_rules,
                "topics": list(drill_pool["topics"]),
                "keys": dp_keys,
            })

        enemy_pairs = []
        for a, b in enemies:
            ka = pool_keys_by_item.get(a, a)
            kb = pool_keys_by_item.get(b, b)
            if ka not in members or kb not in members or ka == kb:
                raise ValueError("invalid enemy pair")
            enemy_pairs.append([ka, kb])

        if retained:
            raise ValueError("HOLD: retained members require live revalidation")

        catalog = {
            "schema": 2,
            "members": members,
            "courses": courses,
            "pools": pools,
            "retained": [],
            "drills": {},
            "enemies": enemy_pairs,
        }
        statement = release_statement(catalog)
        if signature is not None:
            if not re.fullmatch("[0-9a-f]{128}", signature):
                raise ValueError("invalid signature format")
            _verify_signature(statement, signature)
            catalog["release"] = {"purpose": RELEASE_PURPOSE, "signature": signature}
            cat_bytes = canonical(catalog)
            cat_hash = digest(catalog)
            objects[cat_hash] = cat_bytes
            if out_dir is not None:
                out_path = Path(out_dir)
                for obj_key, raw in objects.items():
                    write_atomic(out_path / "objects" / obj_key, raw, immutable=True)
                write_atomic(out_path / "catalog.sha256", (cat_hash + "\n").encode())
            return cat_hash, catalog, statement, objects
        return None, catalog, statement, objects

