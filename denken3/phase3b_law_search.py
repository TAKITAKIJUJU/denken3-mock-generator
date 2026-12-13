"""Bounded seed proposals for synthetic review; never mutate a paper or suppress warnings."""
from .models import digest
from .phase3b_law import MODES, check_frame, stage


def propose(*, start=0, limit=8, mode=None):
    """Look for a replayable, warning-free paper (or pair) within a strict budget.

    Changing the seed can change the facts, not just the choice order. A proposal
    is a new version for blind review, not a repair or approval of an old one.
    Hard verification errors propagate; they are not ordinary warning retries.
    """
    if (type(start) is not int or type(limit) is not int or
            not 1 <= limit <= 16 or start < 0 or start + limit > 2**31 or
            mode is not None and mode not in MODES):
        raise ValueError("invalid search budget or mode")
    attempts = []
    for seed in range(start, start + limit):
        row = {}
        for key in MODES if mode is None else (mode,):
            review = check_frame(key, stage(key, seed), seed)
            row[key] = {"review_sha256": digest(review), "warnings": review["warnings"]}
        attempts.append({"seed": seed, "papers": row})
        if not any(entry["warnings"] for entry in row.values()):
            break
    found = not any(entry["warnings"] for entry in attempts[-1]["papers"].values())
    return {"synthetic": True, "release": "HOLD", "approvals": 0,
            "status": "needs-fresh-review" if found else "budget-exhausted",
            "proposed_seed": attempts[-1]["seed"] if found else None, "attempts": attempts}
