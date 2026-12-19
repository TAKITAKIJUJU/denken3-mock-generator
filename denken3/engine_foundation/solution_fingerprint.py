"""Read-only, fail-closed solution-trace comparison for separately reviewed parts.

Inputs are canonical vocabulary IDs assigned from visible evidence, not family
names, prose, solver output, or an admission grant. Audit one snapshot at a time.
An unfamiliar or partially annotated inventory is not evidence of novelty.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from itertools import combinations
import re

SCHEMA = "solution-fingerprint/v1"
TOKEN = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
UNREVIEWED = frozenset({
    "unknown", "unreviewed", "hold", "tbd", "missing", "unspecified",
    "unverified", "unmeasured", "pending", "none", "na",
})


def _token(x):
    return (isinstance(x, str) and len(x) <= 80 and x not in UNREVIEWED
            and TOKEN.fullmatch(x) is not None)


@dataclass(frozen=True)
class Trace:
    principles: tuple[str, ...]
    operations: tuple[str, ...]
    target: str
    dependencies: tuple[int, ...] = ()
    checkpoints: tuple[Trace, ...] = ()

    def __post_init__(self):
        if (type(self.principles) is not tuple or not self.principles
                or not all(map(_token, self.principles))
                or tuple(sorted(set(self.principles))) != self.principles
                or type(self.operations) is not tuple or not self.operations
                or not all(map(_token, self.operations)) or not _token(self.target)
                or type(self.dependencies) is not tuple
                or not all(type(i) is int and i >= 1 for i in self.dependencies)
                or tuple(sorted(set(self.dependencies))) != self.dependencies
                or type(self.checkpoints) is not tuple
                or any(not isinstance(c, Trace) or c.dependencies or c.checkpoints
                       or c.local_key == self.local_key for c in self.checkpoints)
                or len(set(self.checkpoints)) != len(self.checkpoints)):
            raise ValueError("invalid canonical solution trace")

    @property
    def local_key(self):
        # The same task presented as standalone or as B(b) does not become new
        # just because B(a) formerly supplied the initial intermediate.
        return self.principles, self.operations, self.target


@dataclass(frozen=True)
class Part:
    lane: str
    major: str
    subpart: int
    trace: Trace | None

    def __post_init__(self):
        if (not _token(self.lane) or not isinstance(self.major, str) or not self.major
                or len(self.major) > 120 or any(not ch.isprintable() for ch in self.major)
                or type(self.subpart) is not int or self.subpart < 1
                or (self.trace is not None and not isinstance(self.trace, Trace))
                or (self.trace and any(n >= self.subpart for n in self.trace.dependencies))):
            raise ValueError("invalid position or subpart dependency")

    @property
    def coordinate(self):
        return self.lane, self.major, self.subpart


def audit(parts, *, candidates=None):
    """Scan part coordinates; passing only happens with complete annotations.

    If candidates are supplied, compare candidate/candidate and candidate/active
    while leaving pre-existing active/active conflicts out of that decision.
    Do not pass an empty candidate set or treat unidentified inventory as empty.
    """
    parts = tuple(parts)
    if not parts or not all(isinstance(p, Part) for p in parts):
        raise ValueError("nonempty part inventory required")
    by_id = {p.coordinate: p for p in parts}
    if len(by_id) != len(parts):
        raise ValueError("duplicate part coordinate")
    for p in parts:
        for n in range(1, p.subpart):
            if (p.lane, p.major, n) not in by_id:
                raise ValueError("incomplete major inventory")
    chosen = None if candidates is None else set(candidates)
    if chosen is not None and (not chosen or not chosen <= by_id.keys()):
        raise ValueError("unknown or empty candidate scope")

    @cache
    def known(p):
        return p.trace is not None and all(
            known(by_id[(p.lane, p.major, n)]) for n in p.trace.dependencies)

    known_parts = [p for p in parts if known(p)]
    unknown = sorted(by_id.keys() - {p.coordinate for p in known_parts})
    exact, review = [], []
    for p, q in combinations(known_parts, 2):
        if (p.lane, p.major) == (q.lane, q.major):
            continue  # Internal B dependency is expected, not a different problem.
        if chosen is not None and not (p.coordinate in chosen or q.coordinate in chosen):
            continue
        a, b = p.trace, q.trace
        pair = tuple(sorted((p.coordinate, q.coordinate)))
        if a.local_key == b.local_key:
            exact.append(pair)
        elif ({a.local_key, *(c.local_key for c in a.checkpoints)}
              & {b.local_key, *(c.local_key for c in b.checkpoints)}):
            # Matching reviewed steps (whole or intermediate) must not be
            # reported as equivalent complete problems.
            review.append(pair)
        elif a.target == b.target and set(a.principles) & set(b.principles):
            # Ordered suffix admits only a review, not algebraic equivalence.
            x, y = sorted((a.operations, b.operations), key=len)
            if y[-len(x):] == x:
                review.append(pair)
    return {
        "schema": SCHEMA,
        "status": "HOLD" if unknown or exact or review else "PASS",
        "scanned": len(parts),
        "reviewed": len(known_parts),
        "unknown": unknown,
        "duplicates": sorted(exact),
        "overlap_review": sorted(review),
    }
