"""Read the single audited law review ZIP, without extracting private rows."""
from dataclasses import dataclass
import hashlib
import io
import json
import re
import zipfile

# Digest of the independently checked private staging artifact, not its contents.
REVIEW_SHA256 = "e1d309ddcce8f2be1c212f09dfa91ac511592283f8432cb69e2042b011937e26"
MAX_REVIEW_BYTES = 128 * 1024
SCOPE = "isolated_review_delta_not_canonical_or_deployable"
HEX = re.compile(r"[0-9a-f]{64}")


def _read_json(z, filename):
    info = z.getinfo(filename)
    if info.file_size > MAX_REVIEW_BYTES:
        raise ValueError("oversized law review entry")
    value = json.loads(z.read(info))
    if not isinstance(value, dict):
        raise ValueError("invalid law review entry")
    return value


@dataclass(frozen=True)
class LawReview:
    released: frozenset[str]
    explanation_holds: frozenset[str]


def load_review(path, registry):
    """Return exceptions to the METI hold only; reject any pin or registry drift."""
    with path.open("rb") as source:
        raw = source.read(MAX_REVIEW_BYTES + 1)
    if len(raw) > MAX_REVIEW_BYTES or hashlib.sha256(raw).hexdigest() != REVIEW_SHA256:
        raise ValueError("law review archive digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("duplicate law review entry")
        approvals = _read_json(z, "approval-manifest.delta.json")
        ledger = _read_json(z, "hold-ledger.delta.json")
    for d in (approvals, ledger):
        if (d.get("scope") != SCOPE or d.get("ready_for_production") is not False
                or type(d.get("production_writes")) is not int or d["production_writes"] != 0
                or d.get("exam_cutoff_equivalence") != "not_asserted"):
            raise ValueError("unexpected law review scope")
    released = set()
    for row in approvals["release"]:
        key = row["source_id"]
        expected = registry.get(key)
        if (row["review_verdict"] != "RELEASE" or key in released or not expected
                or not HEX.fullmatch(row["source_hash"])
                or row["source_hash"] != expected["source_hash"]
                or type(row["source_version"]) is not int
                or row["source_version"] != expected["source_version"]):
            raise ValueError("invalid release or law source changed")
        released.add(key)
    excluded = approvals["excluded"]
    kept = ledger["hold"]
    if (len(excluded) != 1 or excluded != ledger["excluded"]
            or excluded[0]["review_verdict"] != "EXCLUDE_REVISED"
            or len(kept) != 6 or len({row["id"] for row in kept}) != 6
            or any(row["review_verdict"] != "KEEP_HOLD" for row in kept)
            or ledger["unreviewed"] != []):
        raise ValueError("invalid law review exclusions or holds")
    law_holds = {row["id"] for row in kept if row["scope"] == "law_original"}
    if (len(law_holds) != 1 or any(row["scope"] not in {"law_original", "explanation"} for row in kept)
            or any(row["id"] in registry for row in kept if row["scope"] == "explanation")):
        raise ValueError("invalid law review hold scope")
    denied = law_holds | {excluded[0]["source_id"]}
    if len(released) != 117 or len(denied) != 2 or released & denied or released | denied != registry.keys():
        raise ValueError("law review partition does not match the METI registry")
    return LawReview(frozenset(released), frozenset(row["id"] for row in kept if row["scope"] == "explanation"))
