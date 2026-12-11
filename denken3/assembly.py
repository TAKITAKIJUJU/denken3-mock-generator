"""Bounded assembly proposals from live approvals, separate from signed release."""

from dataclasses import dataclass
from datetime import date
from random import Random

from .models import digest
from .theory.similarity import compare
from .verify import require_current_result, verify


@dataclass(frozen=True)
class Slot:
    section: str
    points: tuple[int, ...]
    topic: str | None = None


class AssemblyUnavailable(ValueError):
    """An explicit bank, compatibility or search limit."""


def _match(slot, item):
    return (item.section == slot.section and (slot.topic is None or item.topic == slot.topic)
            and tuple(part.points for part in item.parts) == slot.points)


def select_pattern(entries, slots, *, seed, used=(), enemies=(), budget=5000):
    """Select a deterministic pattern and validate it on a separate pass."""
    if not slots or budget < 1:
        raise ValueError("assembly requires slots and a positive search budget")
    forbidden_pairs = {frozenset(pair) for pair in enemies}
    pool = {key: item for key, item in entries.items() if item.family not in used}
    if len({item.family for item in pool.values()}) < len(slots):
        raise AssemblyUnavailable("approved bank has insufficient unused families")
    choices = [[key for key, item in pool.items() if _match(slot, item)] for slot in slots]
    if any(not keys for keys in choices):
        raise AssemblyUnavailable("approved bank has an empty topic or scoring slot")
    rng = Random(seed)
    for keys in choices:
        keys.sort()
        rng.shuffle(keys)
    order = sorted(range(len(slots)), key=lambda slot: len(choices[slot]))
    selected = {}
    visited = 0

    def compatible(key, others):
        return all(frozenset((key, other)) not in forbidden_pairs and
                   compare(pool[key], pool[other])["class"] not in {"exact", "variant"} for other in others)

    def search(depth):
        nonlocal visited
        if depth == len(order):
            return True
        slot = order[depth]
        for key in choices[slot]:
            visited += 1
            if visited > budget:
                raise AssemblyUnavailable("approved assembly search budget exhausted")
            if key in selected.values() or not compatible(key, selected.values()):
                continue
            selected[slot] = key
            if search(depth + 1):
                return True
            del selected[slot]
        return False

    if not search(0):
        raise AssemblyUnavailable("approved bank cannot satisfy combined constraints")
    sequence = tuple(selected[index] for index in range(len(slots)))
    if (len(set(sequence)) != len(slots) or len({pool[key].family for key in sequence}) != len(slots)
            or any(not _match(slot, pool[key]) for slot, key in zip(slots, sequence, strict=True))
            or any(not compatible(key, sequence[:index]) for index, key in enumerate(sequence))):
        raise ValueError("assembly result failed independent constraint readback")
    return sequence


def _eligible(registry, db, item, ref, rules):
    row = registry._active(db, ref, kind="problem")
    if row["status"] != "approved":
        raise ValueError("problem has no current approval")
    candidate = registry._payload(row)
    if (candidate.input_sha256 != digest(item.model_dump(mode="json"))
            or candidate.rules_sha256 != digest(rules)
            or candidate.presentation_revision not in (None, item.revision)):
        raise ValueError("approval applies to different contents or scoring rules")
    registry._validate_chain(db, ref, date.today(), candidate.legal_context)
    event = db.execute("""SELECT 1 FROM events WHERE (id,revision)=(?,?)
                        AND to_status='approved' LIMIT 1""", ref.key()).fetchone()
    if event is None:
        raise ValueError("problem has no independent approval event")
    result = verify(item, rules)
    if require_current_result(item, rules, result) != candidate.local_hashes:
        raise ValueError("current verification differs from approved hashes")
    return result


def propose(registry, bank, profile, slots, *, seed, used=(), enemies=(), budget=5000):
    """Return metadata for an assembly proposal. This cannot deliver an exam."""
    mandatory = len(profile.a) + len(profile.required_b)
    optional = len(profile.optional_b)
    expected = [*(Slot("A", (award,)) for award in profile.a),
                *(Slot("B", award) for award in (*profile.required_b, *profile.optional_b))]
    if (profile.rules_state == "provisional" or len(expected) != len(slots) or
            any((a.section, a.points) != (b.section, b.points) for a, b in zip(expected, slots, strict=True))):
        raise AssemblyUnavailable("assembly has no confirmed and matching scoring profile")
    with registry.transaction(write=False) as db:
        eligible = {}
        proofs = {}
        for key, (item, ref, approved_rules) in bank.items():
            if key != item.id or item.subject != profile.subject:
                continue
            try:
                _eligible(registry, db, item, ref, approved_rules)
            except ValueError:
                continue
            eligible[key] = item
            proofs[key] = ref
        chosen = select_pattern(eligible, slots, seed=seed, used=used, enemies=enemies, budget=budget)
        routes = [(*chosen[:mandatory], key) for key in chosen[mandatory:]] if optional else [chosen]
        if any(sum(part.points for key in route for part in eligible[key].parts) != profile.maximum
               for route in routes):
            raise ValueError("assembly maximum differs from the scoring profile")
        return {"status": "proposal-only", "seed": seed, "profile": profile.model_dump(mode="json"),
                "mandatory": [proofs[key].model_dump() for key in chosen[:mandatory]],
                "optional": [proofs[key].model_dump() for key in chosen[mandatory:]], "maximum": profile.maximum}


def propose_distinct(registry, bank, profile, slots, *, seeds, count=30, used=(), enemies=(),
                     budget=5000, max_overlap=0.7):
    """Bound a multi-seed search and keep only distinct, sufficiently separated proposals."""
    from itertools import islice

    if not 1 <= count <= 30 or not 0 <= max_overlap <= 1:
        raise ValueError("invalid diversity limits")
    accepted = []
    fingerprints = []
    attempted = 0
    for seed in islice(seeds, 256):
        attempted += 1
        proposal = propose(registry,bank,profile,slots,seed=seed,used=used,enemies=enemies,budget=budget)
        keys = frozenset((r["id"],r["revision"]) for r in proposal["mandatory"]+proposal["optional"])
        if any(keys == old or len(keys & old)/len(keys | old) > max_overlap for old in fingerprints):
            continue
        accepted.append(proposal)
        fingerprints.append(keys)
        if len(accepted) == count:
            break
    return {"status":"proposal-only","attempted":attempted,"patterns":accepted,
            "requested":count,"complete":len(accepted)==count}
