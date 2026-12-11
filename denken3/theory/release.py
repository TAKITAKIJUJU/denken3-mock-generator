"""Fail-closed delivery using a live Wave 0 ledger and an independent release signature."""

from datetime import date
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from pydantic import Field

from ..exam import VerifiedItem, _build
from ..job import write_atomic
from ..knowledge.models import Ref, Review
from ..knowledge.workflow import Registry
from ..models import ID, Item, Model, canonical, digest
from ..verify import verify
from .fixed import ACTIVE_REVISION, RULES_V4, SESSION, check_blueprint, order_for, rules_for
from .source import ANSWER, PAPER
from . import release_teaching


class Release(Model):
    references: dict[ID, Ref] = Field(min_length=18, max_length=18)
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")
    teaching_review: Review | None = None


def load_items(directory):
    path = Path(directory)
    workspace = json.loads((path / "review-workspace.json").read_text())
    blueprint = rules_for(workspace["summary"]["revision"])
    if workspace["rules"] != blueprint.model_dump():
        raise ValueError("workspace rules differ from the official blueprint")
    return {name: Item.model_validate_json((path / "staged" / f"{name}.json").read_bytes())
            for name in order_for(blueprint)}


def _verify_signature(statement, signature):
    # Trust root deployment is an administrator operation. A release package only
    # carries signatures and references, never the authority's public key.
    configured = os.environ.get("DENKEN3_RELEASE_TRUST")
    if not configured or not Path(configured).is_absolute() or not Path(configured).is_file():
        raise ValueError("independently provisioned release trust key is required")
    key = subprocess.run(["openssl", "pkey", "-pubin", "-in", configured, "-outform", "DER"],
                         check=False, capture_output=True, timeout=10)
    ed25519_prefix = bytes.fromhex("302a300506032b6570032100")
    if key.returncode or len(key.stdout) != len(ed25519_prefix)+32 or not key.stdout.startswith(ed25519_prefix):
        raise ValueError("release trust key must be an Ed25519 public key")
    with TemporaryDirectory(prefix="denken3-release-") as tmp:
        payload = Path(tmp) / "statement"
        detached = Path(tmp) / "signature"
        payload.write_bytes(canonical(statement))
        detached.write_bytes(bytes.fromhex(signature))
        result = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", configured,
                                 "-rawin", "-in", str(payload), "-sigfile", str(detached)],
                                check=False, capture_output=True, timeout=10)
    if result.returncode != 0:
        raise ValueError("independent release signature does not match the current approvals")


def _statement(registry, db, entries, references, rules, teaching_review):
    if references.keys() != entries.keys() or len({ref.key() for ref in references.values()}) != len(entries):
        raise ValueError("one distinct candidate approval is required per item")
    approvals = []
    for name in order_for(RULES_V4):
        entry, ref = entries[name], references[name]
        row = registry._active(db, ref, kind="problem")
        candidate = registry._payload(row)
        if (row["status"] != "approved" or candidate.verdict != "audit_pending"
                or (candidate.presentation_revision or ref.revision) != entry.item.revision
                or candidate.input_sha256 != digest(entry.item.model_dump(mode="json"))
                or candidate.rules_sha256 != digest(rules)
                or candidate.local_hashes != entry.result["hashes"]):
            raise ValueError(f"item is unapproved or changed: {name}")
        registry._validate_chain(db, ref, date.today(), candidate.legal_context)
        review = db.execute("""SELECT payload FROM events WHERE (id,revision)=(?,?)
                               AND to_status='approved' ORDER BY sequence DESC LIMIT 1""", ref.key()).fetchone()
        if review is None:
            raise ValueError(f"missing independent approval event: {name}")
        approvals.append({"question": name, "ref": ref.model_dump(), "candidate": row["sha256"],
                          "review": digest(review["payload"])})
    teaching = release_teaching.teaching_binding(entries)
    if (teaching_review is None or teaching_review.decision != "pass"
            or teaching_review.subject_sha256 != digest(teaching)):
        raise ValueError("independent specialist review of this teaching edition is required")
    return {"purpose": "theory-fixed-release-v4", "session": SESSION, "paper": PAPER, "answers": ANSWER,
            "rules_sha256": digest(rules), "approvals": approvals,
            "teaching": teaching, "teaching_review": digest(teaching_review.model_dump(mode="json"))}


def _verified_entries(items):
    if any(item.revision != ACTIVE_REVISION for item in items.values()):
        raise ValueError("fixed revision has been superseded; generate or review the current revision")
    rules = RULES_V4.model_dump()
    entries = {name: VerifiedItem(item, verify(item, rules)) for name, item in items.items()}
    check_blueprint(RULES_V4, entries)
    return rules, entries


def signing_statement(registry, items, references, teaching_review=None):
    rules, entries = _verified_entries(items)
    with registry.transaction(write=False) as db:
        return _statement(registry, db, entries, references, rules, teaching_review)


def deliver(registry: Registry, items, release: Release, output):
    rules, entries = _verified_entries(items)
    with registry.transaction(write=False) as db:
        statement = _statement(registry, db, entries, release.references, rules, release.teaching_review)
        _verify_signature(statement, release.signature)
        # Hold the read transaction through the local output write so a concurrent
        # revocation cannot commit between the gate check and this delivery.
        locked, html, _ = _build(rules, entries, purpose="independently-approved-fixed")
        html = release_teaching.apply(html, entries)
        write_atomic(Path(output), html.encode(), immutable=True)
    return {"status": "delivered", "definition_sha256": digest({"definition": locked, "teaching": statement["teaching"]})}
