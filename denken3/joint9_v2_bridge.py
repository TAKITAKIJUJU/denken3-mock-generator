"""Read-only joint9-v2 audit integration. These results have no release authority."""

import re
from xml.etree import ElementTree as ET

from markupsafe import Markup

from .audit import BlindResponse
from .circuits import SVG, validate_markup
from .exam import ENV
from .joint9_v2 import ALL_FAMILY_IDS, LAW_FAMILY_IDS, candidate, candidate_law_revised
from .joint9_v2.compat import digest_v2
from .joint9_v2.law_revised import digest_law_revised

SUBJECTS = {"theory": "TH_", "power": "PW_", "law": "LW_"}


def held_candidate(family, seed):
    if family in LAW_FAMILY_IDS:
        return candidate_law_revised(family, seed, reference_date="2026-04-01", evidence_verified=False)
    if family not in ALL_FAMILY_IDS or family.startswith("LW_"):
        raise ValueError("unknown joint9-v2 family")
    return candidate(family, seed)


def checked_svg(value):
    if not value:
        return ""
    if "<!" in value or "<?" in value:
        raise ValueError("XML declarations are not allowed")
    root = ET.fromstring(value)
    # Narrow exception for the vendor's rounded rectangle frames. Every other
    # element and attribute still goes through the existing SVG trust boundary.
    for element in root.iter(f"{{{SVG}}}rect"):
        if "rx" in element.attrib:
            radius = element.attrib.pop("rx")
            if not re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,3})?", radius):
                raise ValueError("invalid corner radius")
    validate_markup(ET.tostring(root,encoding="unicode"), SVG, "svg")
    return Markup(value)


def public_projection(result, number):
    parts = []
    for index, part in enumerate(result.view["parts"], 1):
        columns = part["columns"]
        choices = []
        for option in part["choices"]:
            if columns:
                if len(option["cells"]) != len(columns):
                    raise ValueError("incomplete combination-table row")
                choices.append({"cells": [str(value) for value in option["cells"]]})
            else:
                if option.get("math") is not None:
                    raise ValueError("unsupported math payload")
                choices.append({"text": str(option["text"]), "math": None})
        if len(choices) != 5:
            raise ValueError("five displayed alternatives required")
        parts.append({"number": f"({chr(96+index)})" if len(result.view["parts"]) > 1 else "",
                      "prompt": str(part["prompt"]), "columns": columns, "choices": choices})
    return {"stem": str(result.view["stem"]), "figure": checked_svg(result.view["figure"]),
            "parts": parts, "number": number, "hash": result.private_record["hash"]}


def audit_html(subject, seed, families=None):
    allowed = tuple(name for name in ALL_FAMILY_IDS if name.startswith(SUBJECTS[subject]))
    families = allowed if families is None else tuple(families)
    if not families or len(set(families)) != len(families) or any(name not in allowed for name in families):
        raise ValueError("families do not match the subject")
    return ENV.get_template("blind.html.j2").render(questions=[
        public_projection(held_candidate(name, seed), f"Q{index}")
        for index,name in enumerate(families,1)
    ])


def accept_response(family, subject, seed, expected_hash, targets, response, verdict):
    if seed != 10001 or not isinstance(response, BlindResponse):
        raise ValueError("expected the audited fixed sample and a typed response")
    if not family.startswith(SUBJECTS[subject]):
        raise ValueError("subject and family differ")
    result = held_candidate(family, seed)
    hashing = digest_law_revised if subject == "law" else digest_v2
    if (hashing(family, seed, result.view) != expected_hash
            or result.private_record["hash"] != expected_hash
            or result.private_record["family"] != family
            or result.private_record["seed"] != seed
            or response.audit_input_hash != expected_hash):
        raise ValueError("stale or mismatched audit input")
    if len(result.answers) != targets or len(result.view["parts"]) != targets:
        raise ValueError("audit target count differs")
    if response.independent_answer != result.answers:
        raise ValueError("independent response differs")
    expected_status = "HOLD" if subject == "law" else "CANDIDATE_READY"
    if result.private_record["status"] != expected_status or verdict != ("hold" if subject == "law" else "pass"):
        raise ValueError("unexpected audit disposition")
    return {"family": family, "subject": subject, "seed": seed, "audit_input_hash": expected_hash,
            "targets": targets, "ai_verdict": verdict, "professional_approval": "pending_not_approved"}
