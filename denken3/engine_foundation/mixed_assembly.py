"""Synthetic or isolated mixed-origin exam assembly; no publication or scoring path.

The caller must obtain independently trusted pins for use permissions, trace review,
shape review, the original frozen portfolio, and the reviewed mix plan. Computing a pin from untrusted input
is not approval. Origin totals are an explicit planning input, never a claim about
the observed reuse rate, actual time, or difficulty of the real CBT.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from hashlib import sha256
from itertools import islice
import json

from . import form_guard as fg
from . import mixed_admission
from . import natural_multiform as nm
from . import unified_item as ui

PLAN_SCHEMA = "mixed-assembly-plan/v1"
FIXED_SCHEMA = "mixed-fixed-portfolio/v1"
_ORIGINS = tuple(sorted(ui.MODES))


def target_digest(target):
    """Canonical binding for an ordered plan row's original target, not an approval."""
    ui._need(type(target) is nm.Target and ui._label(target.sitting)
             and isinstance(target.a, Mapping) and isinstance(target.b, Mapping),
             "missing explicit per-sitting target")
    return ui.digest_json({"sitting": target.sitting, "a": dict(target.a), "b": dict(target.b),
                           "b_slots": target.b_slots})


def _pinned_object(raw, pin, name):
    ui._need(type(raw) is bytes and len(raw) <= 256_000 and ui._sha(pin)
             and sha256(raw).hexdigest() == pin, "untrusted " + name)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=ui._unique_object)
    except (ValueError, RecursionError) as exc:
        raise ValueError("HOLD: malformed " + name) from exc


def _plan(subject, targets, projection, raw, pin, baseline_bytes, baseline_pin):
    plan = _pinned_object(raw, pin, "mixed plan")
    baseline = _pinned_object(baseline_bytes, baseline_pin, "fixed-portfolio evidence")
    ui._need(type(baseline) is dict and set(baseline) == {"schema", "subject", "forms"}
             and baseline["schema"] == FIXED_SCHEMA and baseline["subject"] == subject
             and type(baseline["forms"]) is list and len(baseline["forms"]) < len(targets),
             "malformed or unsupported fixed portfolio")
    ui._need(type(plan) is dict and set(plan) == {"schema", "subject", "forms"}
             and plan["schema"] == PLAN_SCHEMA and plan["subject"] == subject
             and type(plan["forms"]) is list and len(plan["forms"]) == len(targets),
             "wrong subject or mixed plan contract")
    lookup = {item.stock.key: item for item in projection.items}
    seen, used, frozen = set(), set(), []
    width = fg.SUBJECT_SIZE[subject]
    for index, (form, target) in enumerate(zip(plan["forms"], targets, strict=True)):
        ui._need(type(form) is dict
                 and set(form) == {"sitting", "version", "target_sha256", "origins", "fixed"}
                 and ui._label(form["sitting"]) and form["sitting"] == target.sitting
                 and form["sitting"] not in seen and ui._label(form["version"])
                 and ui._sha(form["target_sha256"]) and form["target_sha256"] == target_digest(target),
                 "unbound, duplicate, reordered or stale sitting")
        seen.add(form["sitting"])
        mix = form["origins"]
        ui._need(type(mix) is dict and set(mix) == ui.MODES
                 and all(type(n) is int and 0 <= n <= width for n in mix.values())
                 and sum(mix.values()) == width, "missing or invalid exact origin budget")
        fixed = form["fixed"]
        if fixed is None:
            continue
        ui._need(index == len(frozen) and type(fixed) is list and len(fixed) == width,
                 "fixed sittings must be complete and form a prefix")
        keys = []
        for slot, ref in enumerate(fixed):
            ui._need(type(ref) is dict and set(ref) == {"key", "binding_sha256"}
                     and type(ref["key"]) is str and ref["key"] in lookup
                     and ref["key"] not in used, "unknown or repeated fixed major")
            item = lookup[ref["key"]]
            ui._need(ui._sha(ref["binding_sha256"]) and ref["binding_sha256"] == item.binding_sha256
                     and item.stock.section == ("A" if slot < 14 else "B"),
                     "fixed item edition, slot or observed payload differs")
            used.add(ref["key"])
            keys.append(ref["key"])
        ui._need(Counter(lookup[k].mode for k in keys) == Counter(mix),
                 "fixed origin counts disagree with plan")
        frozen.append(tuple(keys))
    certified = [{k: f[k] for k in ("sitting", "version", "fixed")}
                 for f in plan["forms"][:len(frozen)]]
    ui._need(certified == baseline["forms"], "fixed prefix differs from independent sealed portfolio")
    ui._need(len(frozen) < len(targets), "nothing left to assemble")
    ui._need(all(any(f["origins"][mode] for f in plan["forms"]) for mode in _ORIGINS),
             "portfolio does not span all three origins")
    return plan["forms"], tuple(frozen)


def solve_mixed(items, targets, *, subject, usage_bytes, usage_pin,
                checkpoint_bytes, checkpoint_pin, structure_bytes, structure_pin,
                plan_bytes, plan_pin, fixed_bytes, fixed_pin, max_seconds=15, require_power_sparse=False):
    """One CP-SAT solve on all 3..5 frames, including immutable reviewed prefixes.

    No candidates are auto-approved, relabelled, filtered to hide missing evidence,
    reordered inside a fixed form, or silently substituted for rejected stock.
    Bad evidence raises ValueError; a proved shortage, solver timeout, fixed-frame
    conflict or witness/guard discrepancy returns no forms. Even success is not
    approval to release, and the three parent modes are unchanged.
    """
    targets = tuple(islice(targets, 6))
    ui._need(ui._label(subject) and subject in fg.SUBJECT_SIZE and 3 <= len(targets) <= 5,
             "mixed assembly requires one supported subject and 3 to 5 total forms")
    ui._need(all(type(t) is nm.Target and ui._label(t.sitting) for t in targets),
             "missing mixed target")
    projection = mixed_admission.project_mixed(items, subject=subject, usage_bytes=usage_bytes,
                                              usage_pin=usage_pin, checkpoint_bytes=checkpoint_bytes,
                                              checkpoint_pin=checkpoint_pin)
    forms, frozen = _plan(subject, targets, projection, plan_bytes, plan_pin, fixed_bytes, fixed_pin)
    lookup = {item.stock.key: item for item in projection.items}
    selected_fixed = {key for keys in frozen for key in keys}
    stop = {"state": "HOLD", "forms": [], "approval": False}
    if any(a in selected_fixed and b in selected_fixed for a, b in projection.conflicts):
        return {**stop, "reason": "fixed_fingerprint_or_source_conflict"}
    by_origin = {mode: {i for i, row in enumerate(projection.items) if row.mode == mode}
                 for mode in _ORIGINS}

    def constrain_origins(model, frames):
        for form, slots in zip(forms, frames, strict=True):
            for mode, indices in by_origin.items():
                count = sum(x for physical, _, _ in slots for i, x in physical if i in indices)
                model.add(count == form["origins"][mode])

    origin_sym_keys = tuple(tuple(sorted(form["origins"].items())) for form in forms)
    result = ui._solve_guarded_projection(projection, targets, subject=subject,
                                          structure_receipt_bytes=structure_bytes,
                                          structure_receipt_sha256=structure_pin,
                                          fixed_forms=frozen, max_seconds=max_seconds,
                                          require_power_sparse=require_power_sparse,
                                          extra_constraints=constrain_origins,
                                          form_symmetry_keys=origin_sym_keys)
    if result["state"] != "FEASIBLE":
        return result
    # Audit the returned global assignment, not just CP-SAT's constraint status.
    selected = [key for frame in result["forms"] for key in frame["keys"]]
    selected_set = set(selected)
    families = {lookup[k].stock.family for k in selected}
    if (len(selected_set) != len(selected) or len(families) != len(selected)
            or any(a in selected_set and b in selected_set for a, b in projection.conflicts)):
        return {**stop, "reason": "mixed_conflict_witness_disagreement"}
    observed = []
    for n, (spec, frame) in enumerate(zip(forms, result["forms"], strict=True)):
        keys = frame["keys"]
        counts = dict.fromkeys(_ORIGINS, 0)
        for key in keys:
            counts[lookup[key].mode] += 1
        bindings = [{"key": k, "binding_sha256": lookup[k].binding_sha256} for k in keys]
        if (counts != spec["origins"] or frame["sitting"] != spec["sitting"]
                or n < len(frozen) and bindings != spec["fixed"]):
            return {**stop, "reason": "mixed_plan_witness_disagreement"}
        observed.append({**frame, "version": spec["version"], "origins": counts,
                         "fixed": n < len(frozen), "bindings": bindings})
    return {**result, "forms": observed, "plan_sha256": plan_pin, "fixed_sha256": fixed_pin, "approval": False}
