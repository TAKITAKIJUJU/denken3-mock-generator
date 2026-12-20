"""Offline structural cross-checks. Never promote an input or emit item data."""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from zipfile import ZipFile

from tools.audit_colab_proposals import APPROVAL, CORPUS_SHA, FILES, PINNED_SHA


def require(condition, message):
    if not condition:
        raise ValueError(message)


def corpus_index(pack):
    require(sha256(pack.read_bytes()).hexdigest() == CORPUS_SHA, "wrong corpus")
    ids = set()
    counts = Counter()
    gap = Counter()
    with ZipFile(pack) as archive:
        for entry in archive.read("SHA256SUMS.txt").decode().splitlines():
            digest, name = entry.split(maxsplit=1)
            require(sha256(archive.read(name)).hexdigest() == digest, "corrupt member")
        for meta in json.loads(archive.read("CORPUS_MANIFEST.json"))["inputs"]:
            raw = archive.read(meta["path"])
            rows = (json.loads(gzip.decompress(raw)) if meta["path"].endswith(".gz")
                    else json.loads(raw)["questions"])
            require(len(rows) == meta["count"], "sitting size")
            for row in rows:
                key = f'{meta["subject"]}:{meta["year"]}:{meta["term"]}:{row["number"]}'
                require(key not in ids, "duplicate corpus coordinate")
                ids.add(key)
                counts[meta["subject"]] += 1
                for part in row["parts"]:
                    values = [choice.get("text", "").strip() for choice in part.get("choices", [])]
                    if len(values) != 5 or not all(re.fullmatch(r"[+-]?\d+(?:\.\d+)?", v) for v in values):
                        continue
                    gap["numeric_fields"] += 1
                    pairs = list(combinations(map(Decimal, values), 2))
                    if any(50 * abs(a-b) < max(abs(a), abs(b)) for a,b in pairs):
                        gap["below_two_percent"] += 1
    require(counts == {"theory": 579, "power": 539}, "corpus coverage")
    return ids, gap


def review(root, pack):
    ids, gap = corpus_index(pack)
    stats = {"numeric_screen": dict(gap)}
    docs = {}
    for nb in ("NB01", "NB02", "NB03", "NB04"):
        folder = root / nb
        manifest = json.loads((folder / "manifest.json").read_bytes())
        state = json.loads((folder / "checkpoint_state.json").read_bytes())
        require(manifest["observed_head_sha"] == manifest["pinned_commit_sha"] ==
                state["pinned_commit_sha"] == PINNED_SHA, "source mismatch")
        require(manifest["execution_mode"] == state["mode"] == "full" and
                manifest["corpus_pack_sha256"] == CORPUS_SHA and
                manifest["offline_guard_verified"] is True and
                manifest["invariants"]["auto_apply_to_production_prohibited"] is True,
                "run provenance")
        for filename in FILES[nb]:
            doc = json.loads((folder / filename).read_bytes())
            g = doc["governance"]
            require(doc["execution_mode"] == "full" and g["source_commit_sha"] == PINNED_SHA
                    and g["corpus_pack_sha256"] == CORPUS_SHA and g["approval_status"] == APPROVAL
                    and g["auto_apply_prohibited"] is True and g["requires_unseen_seed_retest"] is True,
                    "proposal metadata")
            docs[filename] = doc
        stats[nb] = {key: state[key] for key in ("completed_count", "remaining_count", "failed_count")}
        # Keep the original governance gate strict even when legacy provenance checks pass.
        stats[nb]["strict_governance"] = json.loads((root / f"{nb}.json").read_bytes())["governance_ok"]
    semantic = docs["semantic_audit_summary.json"]
    require(semantic["single_threshold_auto_exclude_prohibited"] is True and
            semantic["private_embeddings_persisted"] is False, "semantic policy")
    for subject, total in (("theory", 17), ("power", 14)):
        source = semantic["corpus_and_candidate_audit"][subject]
        pairs = source["review_flagged_pairs_sample_ids_only"]
        require(len(pairs) == total == source["review_flagged_pairs_count"], "review count")
        families = set()
        for pair in pairs:
            candidate = pair["candidate_id"].split(":")
            require(candidate[:2] == ["gen", subject] and
                    pair["nearest_official_id"].startswith(subject + ":") and
                    pair["nearest_official_id"] in ids and
                    pair["action"] == "HUMAN_OR_STRUCTURAL_REVIEW_ONLY_NOT_AUTO_EXCLUDE",
                    "review pair reference")
            families.add(candidate[3])
        stats[subject] = {"pairs": total, "families": len(families),
                          "official_neighbors": len({p["nearest_official_id"] for p in pairs}),
                          "same_topic": sum(p["same_topic"] for p in pairs)}
    llm = docs["llm_audit_report.json"]
    stats["NB04"]["mismatch"] = sum(x["stage_a"]["blind_solve_matched"] is False for x in llm["items"])
    stats["NB04"]["paused"] = llm["chunk_paused"]
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("pack", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.root, args.pack), sort_keys=True))
