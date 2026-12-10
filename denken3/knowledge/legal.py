"""Read bounded e-Gov v2 JSON responses without expanding XML or following references."""

from datetime import date
from pathlib import Path
import re
from typing import Literal
from urllib.parse import urlsplit

from ..catalog.adapt import strict_loads
from .models import Citation, Evidence, LegalVersion, Period, Ref

MAX_SOURCE_BYTES = 10_000_000


def source_bytes(path):
    with Path(path).open("rb") as source:
        data = source.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("source exceeds size limit")
    return data


def egov_article(evidence: Evidence, evidence_ref: Ref, data: bytes, article: str,
                 *, provision: Literal["main", "supplementary"] = "main"):
    """Read one unambiguous article. Parsed metadata remains pending independent review."""
    if evidence.origin != "egov-v2" or provision not in ("main", "supplementary"):
        raise ValueError("expected e-Gov v2 evidence and a known provision")
    evidence.check_bytes(data)
    try:
        response = strict_loads(data)
        law = response["law_info"]
        revision = response["revision_info"]
        law_id, version_id = law["law_id"], revision["law_revision_id"]
        requested = urlsplit(evidence.url).path.rsplit("/", 1)[-1]
        if not re.fullmatch(r"[0-9A-Z]{15}", law_id) or not version_id.startswith(law_id + "_"):
            raise ValueError("inconsistent e-Gov law IDs")
        if requested not in (law_id, version_id):
            raise ValueError("e-Gov response does not match the requested law or revision")
        root = response["law_full_text"]
        if root["tag"] != "Law":
            raise ValueError("expected an e-Gov Law tree")
        required = "MainProvision" if provision == "main" else "SupplProvision"
        matches = []
        pending = [(root, False, 1)]
        while pending:
            node, selected, depth = pending.pop()
            if isinstance(node, str):
                continue
            if depth > 64 or not isinstance(node, dict):
                raise ValueError("invalid or oversized e-Gov tree")
            tag = node["tag"]
            if tag in ("MainProvision", "SupplProvision"):
                selected = tag == required
            if selected and tag == "Article" and node["attr"].get("Num") == article:
                matches.append(node)
            pending.extend((child, selected, depth + 1) for child in node.get("children", []))
        if len(matches) != 1:
            raise ValueError("article not found or ambiguous in requested provision")
        original_promulgation = date.fromisoformat(law["promulgation_date"])
        amendment = revision.get("amendment_promulgate_date")
        promulgated = date.fromisoformat(amendment) if amendment else original_promulgation
        enforcement = revision.get("amendment_enforcement_date")
        enforced = date.fromisoformat(enforcement) if enforcement else None
        # Repeal and transitional coverage require a separate review. Store the known
        # enforcement date and leave the period unset until that review supplies it.
        coverage = None
        if enforced and revision.get("current_revision_status") == "CurrentEnforced" and evidence.retrieved_on >= enforced:
            coverage = Period(start=enforced, end=date.fromordinal(evidence.retrieved_on.toordinal() + 1))
        return LegalVersion(
            authority="egov-v2", instrument_id=law_id, official_revision_id=version_id,
            article=article, promulgated_on=promulgated, instrument_promulgated_on=original_promulgation,
            enforced_on=enforced, effective=coverage,
            citation=Citation(evidence=evidence_ref, locator=f"{provision}:{article}"),
            applicability={"op": "truth", "value": "UNKNOWN"},
        )
    except (AttributeError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError("malformed e-Gov v2 response") from exc
