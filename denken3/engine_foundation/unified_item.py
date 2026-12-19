"""Read-only interchange for private, single-mode assembly (not an ingestion API).

An adapter observes existing material; it does not grant permission. The caller must
supply an *independently obtained* pin of a trusted usage receipt. A digest computed
from the same untrusted input as the receipt is not an approval. This module has no
network, database, file-writing, cataloguing or release path. A solver witness is
never permission to publish, nor to mix origins.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

from . import natural_multiform as nm
from . import solution_fingerprint as fp

PAST, ANNUAL, ORIGINAL = "past", "annual", "original"
MODES = frozenset((PAST, ANNUAL, ORIGINAL))
SCOPE = "isolated-assembly"
RECEIPT_SCHEMA = "unified-item-use/v1"
ITEM_SCHEMA = "unified-item/v1"
NATIVE_STATUS = {
    PAST: "past-mode-approved",
    ANNUAL: "annual-owner-active",
    ORIGINAL: "isolated-candidate",
}


def _need(ok, message):
    if not ok:
        raise ValueError("HOLD: " + message)


def _label(value):
    return (type(value) is str and 0 < len(value) <= 256
            and value == value.strip() and value.isprintable()
            and value.lower() not in fp.UNREVIEWED)


def _sha(value):
    return type(value) is str and bool(re.fullmatch("[0-9a-f]{64}", value))


def digest_json(obj):
    """Existing canonical UTF-8 JSON convention, for observed payloads/bindings."""
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class UnifiedItem:
    """Observation only; item_id+version names the actual adapted material.

    source_id identifies a concrete primary question (including sitting); source_version
    is its observed edition/pin. Originals must not masquerade as a past question.
    The mode adapter checks these against native data. No problem/answer text is copied.
    """
    mode: str
    subject: str
    item_id: str
    version: str
    content_sha256: str
    source_id: str | None
    source_version: str | None
    route: tuple[str, ...]
    stock: nm.Stock
    traces: tuple[fp.Trace, ...]
    # Observation of a native status, never independent authority for this use.
    native_status: str | None = None

    def __post_init__(self):
        _need(_label(self.mode) and self.mode in MODES and _label(self.subject)
              and self.subject in nm.SUBJECT_DOMAINS, "unsupported mode/subject")
        _need(self.native_status is None or self.native_status == NATIVE_STATUS[self.mode],
              "contradictory native approval status")
        _need(_label(self.item_id) and _label(self.version) and _sha(self.content_sha256),
              "missing identity, edition or observed material digest")
        if self.mode == ORIGINAL:
            _need(self.source_id is None and self.source_version is None,
                  "an original cannot claim an official source question")
        else:
            _need(_label(self.source_id) and _label(self.source_version),
                  "missing official question/edition")
        _need(type(self.route) is tuple and all(map(_label, self.route))
              and bool(self.route) == (self.mode == ANNUAL), "invalid transformation path")
        s = self.stock
        _need(type(s) is nm.Stock and _label(s.key) and len(s.key) <= 120
              and _label(s.family) and _label(s.section) and _label(s.kind)
              and _label(s.domain) and nm._valid_sig(s.signature, nm.SUBJECT_DOMAINS[self.subject]),
              "missing/invalid assembly metadata")
        _need(type(self.traces) is tuple and len(self.traces) == len(s.field_positions)
              and all(type(t) is fp.Trace for t in self.traces),
              "every displayed subquestion needs a reviewed trace")
        _need(all(all(prior < ordinal for prior in t.dependencies)
                  for ordinal, t in enumerate(self.traces, 1)), "invalid subquestion dependency")

    @property
    def parts(self):
        return tuple(fp.Part(self.mode, self.stock.key, i, trace)
                     for i, trace in enumerate(self.traces, 1))

    @property
    def binding_sha256(self):
        return digest_json({"schema": ITEM_SCHEMA, "trace_schema": fp.SCHEMA, "item": asdict(self)})

    @property
    def identity(self):
        return self.mode, self.subject, self.item_id, self.version


@dataclass(frozen=True)
class UseAdmission:
    identity: tuple[str, str, str, str]
    binding_sha256: str
    status: str
    scope: str


@dataclass(frozen=True)
class Projection:
    """Use stock and conflicts *together*. items/admissions retain evidence by stock key.

    This is a planning projection: it is not the original year's ordered/scored frame,
    instruction to revise a sitting, or assurance of psychometrically equivalent forms.
    """
    stock: tuple[nm.Stock, ...]
    conflicts: tuple[tuple[str, str], ...]
    items: tuple[UnifiedItem, ...]
    admissions: tuple[UseAdmission, ...]


def _unique_object(pairs):
    obj = {}
    for k, v in pairs:
        _need(k not in obj, "ambiguous receipt JSON")
        obj[k] = v
    return obj


def _read_usage(raw, pin):
    _need(type(raw) is bytes and _sha(pin) and sha256(raw).hexdigest() == pin,
          "untrusted usage receipt")
    manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    _need(type(manifest) is dict and set(manifest) == {"schema", "scope", "rows"}
          and manifest["schema"] == RECEIPT_SCHEMA and manifest["scope"] == SCOPE
          and type(manifest["rows"]) is list, "wrong receipt scope or contract")
    out = {}
    for row in manifest["rows"]:
        fields = ("mode", "subject", "item_id", "version")
        _need(type(row) is dict and set(row) == {*fields, "binding_sha256", "status"}
              and all(_label(row[k]) for k in fields) and row["mode"] in MODES
              and row["subject"] in nm.SUBJECT_DOMAINS and _sha(row["binding_sha256"])
              and type(row["status"]) is str and bool(row["status"].strip()),
              "malformed usage record")
        key = tuple(row[k] for k in fields)
        _need(key not in out, "ambiguous usage decision")
        out[key] = UseAdmission(key, row["binding_sha256"], row["status"], SCOPE)
    return out


def project(items, *, mode, subject, receipt_bytes, receipt_sha256):
    """Fail before solving on unknown provenance, missing approval or missing traces.

    A full or intermediate fingerprint match is an incompatibility edge, not a reason
    to discard all other stock. At most one related major may appear in the witness.
    """
    rows = tuple(items)
    _need(_label(mode) and mode in MODES and _label(subject) and subject in nm.SUBJECT_DOMAINS
          and 0 < len(rows) <= nm.MAX_STOCK, "empty/unsupported assembly scope")
    decisions = _read_usage(receipt_bytes, receipt_sha256)
    admissions, edges = [], set()
    seen_ids, seen_keys, seen_payloads = set(), set(), set()
    for row in rows:
        _need(type(row) is UnifiedItem and row.mode == mode and row.subject == subject,
              "mixed or invalid assembly source")
        _need(row.item_id not in seen_ids and row.stock.key not in seen_keys,
              "ambiguous item or solver key")
        _need(row.content_sha256 not in seen_payloads, "duplicate observed material")
        seen_payloads.add(row.content_sha256)
        seen_ids.add(row.item_id)
        seen_keys.add(row.stock.key)
        use = decisions.get(row.identity)
        _need(use is not None and use.status == "APPROVED"
              and use.binding_sha256 == row.binding_sha256, "missing, denied or stale use decision")
        admissions.append(use)

    report = fp.audit(p for r in rows for p in r.parts)
    _need(not report["unknown"], "unreviewed solution trace")
    for a, b in report["duplicates"] + report["overlap_review"]:
        edges.add(tuple(sorted((a[1], b[1]))))
    return Projection(tuple(r.stock for r in rows), tuple(sorted(edges)), rows, tuple(admissions))


def solve_items(items, targets, *, mode, subject, receipt_bytes, receipt_sha256,
                max_seconds=15, require_power_sparse=False):
    """All modes use the existing solver; one subject and one mode per isolated run."""
    stock = project(items, mode=mode, subject=subject, receipt_bytes=receipt_bytes,
                    receipt_sha256=receipt_sha256)
    return nm.solve(subject, stock.stock, targets, conflicts=stock.conflicts,
                    max_seconds=max_seconds, require_power_sparse=require_power_sparse)


def solve_guarded_items(items, targets, *, mode, subject, receipt_bytes, receipt_sha256,
                        structure_receipt_bytes, structure_receipt_sha256, fixed_forms=(),
                        max_seconds=15, require_power_sparse=False):
    """Assemble a single-origin portfolio inside reviewed written-exam structure bands.

    fixed_forms is a prefix of exact displayed orders of stock keys. No record, slot,
    or choice permutation is synthesized. Each fixed and generated frame counts *all*
    displayed majors for structural limits (not just a scored elective route).
    A feasible witness is not a measurement of actual difficulty or a right of use.
    Use solve_items instead for the unmodified historical isolated assembly path.
    """
    projection = project(items, mode=mode, subject=subject, receipt_bytes=receipt_bytes,
                         receipt_sha256=receipt_sha256)
    return _solve_guarded_projection(projection, targets, subject=subject,
                                     structure_receipt_bytes=structure_receipt_bytes,
                                     structure_receipt_sha256=structure_receipt_sha256,
                                     fixed_forms=fixed_forms, max_seconds=max_seconds,
                                     require_power_sparse=require_power_sparse)


def _solve_guarded_projection(projection, targets, *, subject, structure_receipt_bytes,
                              structure_receipt_sha256, fixed_forms, max_seconds,
                              require_power_sparse, extra_constraints=None,
                              form_symmetry_keys=None):
    """Internal shared CP model; only entry points verify the purpose-specific receipts."""
    from . import form_guard as fg

    targets = tuple(targets)
    _need(1 <= len(targets) <= min(nm.MAX_FORMS, fg.REFERENCE_FORMS),
          "unsupported structural portfolio size")
    shapes = fg.load_profiles(projection.items, raw=structure_receipt_bytes,
                              pin=structure_receipt_sha256)
    stock = projection.stock
    width = 18 if subject == "theory" else 17
    _need(type(fixed_forms) in (list, tuple) and len(fixed_forms) <= len(targets),
          "invalid fixed portfolio")
    for keys in fixed_forms:
        _need(type(keys) in (list, tuple) and len(keys) == width
              and all(type(k) is str and k in shapes for k in keys)
              and len(set(keys)) == width, "missing, unknown or duplicate fixed major")
    frozen = tuple(tuple(keys) for keys in fixed_forms)
    per_form = fg.limits(subject, 1)
    portfolio = fg.limits(subject, len(targets))
    stop = {"state": "HOLD", "forms": [], "approval": False}
    if not per_form or not portfolio:
        return {**stop, "reason": "official_structure_profile_unavailable"}
    for i, keys in enumerate(frozen):
        audit = fg.assess([[shapes[k] for k in keys]], subject=subject)
        if audit["state"] != "REVIEW":
            return {**stop, "reason": "fixed_form_outside_structure_band",
                    "fixed_form": i + 1, "structure_audit": audit}

    # Linear coefficients are derived once, exclusively from receipt-bound annotations.
    metrics = sorted(set(per_form) | set(portfolio))
    eligible = {m: {i for i, row in enumerate(stock) if fg.contribution(shapes[row.key], m)}
                for m in metrics}

    def constrain_actual(model, frames):
        totals = {m: [] for m in metrics}
        for slots in frames:
            # Reuse the same slot-selection variables as the subtype/answer-position
            # model. A bad first choice is not a reason to discard a feasible alternative.
            for m in metrics:
                expr = sum(x for physical, _, _ in slots for i, x in physical if i in eligible[m])
                totals[m].append(expr)
                if m in per_form:
                    model.add_linear_constraint(expr, *per_form[m])
        if len(frames) > 1:
            for m, band in portfolio.items():
                model.add_linear_constraint(sum(totals[m]), *band)
        if extra_constraints is not None:
            extra_constraints(model, frames)

    sym_keys = form_symmetry_keys
    if sym_keys is None and extra_constraints is None:
        sym_keys = (None,) * len(targets)

    result = nm._solve(subject, stock, targets, projection.conflicts, max_seconds,
                       require_power_sparse, None, constrain_actual=constrain_actual,
                       fixed_forms=frozen, form_symmetry_keys=sym_keys)
    if result["state"] != "FEASIBLE":
        return result
    chosen = tuple(tuple(f["keys"]) for f in result["forms"])
    audit = fg.assess([[shapes[k] for k in keys] for keys in chosen], subject=subject)
    if chosen[:len(frozen)] != frozen or audit["state"] != "REVIEW":
        # A witness that disagrees with the independent integer-count audit is unusable.
        return {**stop, "reason": "structure_witness_disagreement", "structure_audit": audit}
    return {**result, "structure_audit": audit, "fixed_forms_preserved": len(frozen)}
