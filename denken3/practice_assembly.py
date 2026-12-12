"""Replayable assembly of a sealed personal inventory. Formal assembly stays separate."""

from dataclasses import dataclass
from itertools import combinations, islice
from random import Random

from .exam_session import POWER, THEORY
from .models import canonical, digest
from .personal_practice import PATCH_PRACTICE, Course, validate_courses

LABELS = {"theory": "理論", "power": "電力", "law": "法規"}
TOPICS = {
    "TH_MAG_GAP_IND_A": "magnetism", "TH_AC_RLC_RES_B": "single-phase",
    "TH_BJT_BIAS_AMP_B": "electronics", "TH_DC_THV_MAXP_A": "dc-circuits",
    "TH_TRANS_SW_RC_A": "transients", "TH_3PH_DY_LOAD_B": "three-phase",
    "TH_MEAS_BRIDGE_ERR_A": "measurement", "TH_ELEC_HALL_B": "electronics",
    "PW_DIST_VDROP_PF_B": "distribution", "PW_SUB_TRF_PAR_B": "transformers",
    "PW_THERM_EFF_FUEL_A": "thermal", "PW_NUC_LWR_CLOZE_A": "nuclear",
    "PW_TRANS_PZ_SHORT_B": "transmission", "PW_CABLE_SHEATH_ERR_A": "underground",
    "PW_SUB_DIFF_PROT_A": "substations", "PW_DIST_1PH3W_UNBAL_A": "distribution",
    "LW_FAC_DEMAND_TRF_B": "facility-management",
}
# Conservative shared family for independently authored questions with the same
# dominant solution mechanism, even when their question IDs and revisions differ.
RELATED = {
    "TH_MAG_GAP_IND_A": "magnetic-reluctance",
    "TH_DC_THV_MAXP_A": "thevenin-power",
    "PW_THERM_EFF_FUEL_A": "steam-fuel-input",
    "PW_NUC_LWR_CLOZE_A": "nuclear-moderation",
    "PW_CABLE_SHEATH_ERR_A": "underground-screen",
    "LW_FAC_DEMAND_TRF_B": "facility-demand",
}


def describe_joint(family, subject, item):
    return {"id": family, "family": RELATED.get(family, family), "subject": subject,
            "topic": TOPICS[family], "edition": item["version"], "level": "standard-applied",
            "section": item["format"]}


@dataclass(frozen=True)
class Member:
    key: str
    subject: str
    id: str
    family: str
    edition: str
    topic: str
    level: str
    section: str
    question: dict

    @property
    def points(self):
        return tuple(p["points"] for p in self.question["parts"])


class PracticeBank:
    def __init__(self, document, allowlist_seal, inventory, inventory_seal):
        self.courses = validate_courses(document, allowlist_seal)
        if (digest(inventory) != inventory_seal or inventory.get("schema") != "practice-inventory-v1"
                or inventory.get("allowlist") != allowlist_seal
                or set(inventory) != {"schema", "allowlist", "members", "enemies"}):
            raise ValueError("inventory does not match the sealed allowlist")
        self.revision = inventory_seal
        self.members = {}
        self.fixed = {}
        self.supplemental = {}
        self.drills = {s: [] for s in LABELS}
        identities = set()
        for index, course in enumerate(self.courses):
            refs = []
            sources = {q["proof"]["source"] for q in course.questions}
            supplements = sources & PATCH_PRACTICE.keys()
            if supplements:
                self.supplemental[index] = PATCH_PRACTICE[next(iter(supplements))]
            for q in course.questions:
                key = q["proof"]["digest"]
                record = inventory["members"][key]
                member = Member(key=key, question=q, **record)
                fields = (member.family, member.id, member.edition, member.topic)
                if (member.subject not in LABELS or member.level not in {"foundation-standard", "standard-applied"}
                        or not all(isinstance(f, str) and f for f in fields)
                        or member.section != ("A" if len(q["parts"]) == 1 else "B")
                        or (member.subject, member.id, member.edition) in identities
                        or (not supplements and course.shuffled == (q["proof"]["source"] == "frozen-first"))):
                    raise ValueError("invalid assembly inventory entry")
                identities.add((member.subject, member.id, member.edition))
                self.members[key] = member
                refs.append(key)
                if course.shuffled:
                    self.drills[member.subject].append(key)
            if len({self.members[key].subject for key in refs}) != 1:
                raise ValueError("courses may not mix subjects")
            self.fixed[index] = tuple(refs)
        if set(self.members) != set(inventory["members"]):
            raise ValueError("inventory has unknown or held members")
        self.enemies = {frozenset(pair) for pair in inventory["enemies"]}
        if any(len(pair) != 2 or not pair <= self.members.keys() for pair in self.enemies):
            raise ValueError("invalid enemy-item relation")
        if any(not self._compatible(self.fixed[i]) for i in self.supplemental):
            raise ValueError("partial course contains related questions")

    def _compatible(self, keys):
        return (len({self.members[k].family for k in keys}) == len(keys)
                and not any(pair <= set(keys) for pair in self.enemies))

    def course_index(self, subject, *, shuffled=False):
        return next((i for i, keys in self.fixed.items() if i not in self.supplemental and self.members[keys[0]].subject == subject
                     and self.courses[i].shuffled == shuffled), None)

    def fixed_plan(self, index, seed):
        if type(index) is not int or not 0 <= index < len(self.courses):
            raise ValueError("unknown fixed course")
        source = self.courses[index]
        keys = list(self.fixed[index])
        if source.shuffled:
            Random(seed).shuffle(keys)
        subject = self.members[keys[0]].subject
        return self._plan(self.supplemental.get(index, "shuffle" if source.shuffled else "fixed"),
                          subject, seed, keys, index, len(keys))

    def _plan(self, mode, subject, seed, keys, index, size):
        return {"revision": self.revision, "mode": mode, "subject": subject, "seed": seed, "keys": list(keys),
                "index": index, "requested": size}

    def assemble(self, subject, mode, *, seed, size=4, seen_ids=(), seen_families=(), topic=None, level=None):
        if (subject not in LABELS or mode not in {"random", "unseen"} or type(size) is not int
                or not 1 <= size <= 8 or type(seed) is not int or not 0 <= seed < 2**64):
            raise ValueError("invalid personal assembly request")
        pool = sorted(self.drills[subject])
        filtered = [k for k in pool if (topic is None or self.members[k].topic == topic)
                    and (level is None or self.members[k].level == level)]
        eligible = [k for k in filtered if mode != "unseen" or (
            self.members[k].id not in seen_ids and self.members[k].family not in seen_families)]
        random = Random(seed)
        random.shuffle(eligible)
        budget = 5000
        for count in range(min(size, len(eligible)), 0, -1):
            for keys in islice(combinations(eligible, count), budget):
                budget -= 1
                if self._compatible(keys):
                    self._verify_subset(subject, keys)
                    return self._plan(mode, subject, seed, keys, None, size)
            if not budget:
                break
        return self._plan(mode, subject, seed, [], None, size)

    def _verify_subset(self, subject, keys):
        seen_families = set()
        for pos, key in enumerate(keys):
            if (key not in self.drills[subject] or self.members[key].family in seen_families
                    or any(frozenset((key, other)) in self.enemies for other in keys[:pos])):
                raise ValueError("unsafe or incompatible assembled subset")
            seen_families.add(self.members[key].family)

    def course(self, plan):
        if plan["revision"] != self.revision:
            raise ValueError("session belongs to a different frozen inventory")
        keys, mode, subject = plan["keys"], plan["mode"], plan["subject"]
        if mode in {"fixed", "shuffle", *PATCH_PRACTICE.values()}:
            if self.fixed_plan(plan["index"], plan["seed"]) != plan:
                raise ValueError("fixed or shuffled snapshot differs")
            template = self.courses[plan["index"]]
            return Course(template.label, template.note, template.seconds,
                          tuple(self.members[key].question for key in keys), template.optional)
        if (mode not in {"random", "unseen"} or not keys or len(keys) > plan["requested"]
                or type(plan["seed"]) is not int or len(set(keys)) != len(keys)):
            raise ValueError("invalid assembled snapshot")
        self._verify_subset(subject, keys)
        label = ("初見優先" if mode == "unseen" else "ランダム") + "部分演習"
        note = f"監査済み共同作問から{len(keys)}問を編成しました。"
        if len(keys) < plan["requested"]:
            note += f"希望より{plan['requested'] - len(keys)}問不足。"
        if mode == "random":
            note += "既に見た問題を含む場合があります。"
        return Course(f"{LABELS[subject]} {label}", note, max(10, 4 * len(keys)) * 60,
                      tuple(self.members[k].question for k in keys))

    def offline_index(self):
        courses = [[{"id": self.members[k].id, "family": self.members[k].family}
                    for k in self.fixed[i]] for i in range(len(self.courses))]
        subjects = {}
        for subject in LABELS:
            index = self.course_index(subject, shuffled=True)
            if index is None:
                continue
            keys = self.fixed[index]
            # The personal offline inventory is deliberately small. Further growth
            # uses bounded on-demand assembly in the authenticated service.
            if len(keys) > 12:
                continue
            sets = {}
            for size in range(1, min(8, len(keys)) + 1):
                sets[size] = [list(order) for order in combinations(range(len(keys)), size)
                              if self._compatible(tuple(keys[i] for i in order))]
            subjects[subject] = {"index": index, "sets": sets, "label": LABELS[subject]}
        return {"revision": self.revision, "courses": courses, "subjects": subjects}

    def full_pattern_status(self, subject):
        """Count valid alternate full-paper sets to a bounded depth; exclude the original fixed set."""
        profile = {"theory": THEORY, "power": POWER}.get(subject)
        fixed = self.course_index(subject)
        if profile is None or fixed is None or profile.rules_state == "provisional":
            return {"sets": 0, "complete": False, "why": "no-confirmed-scoring-profile"}
        original = self.fixed[fixed]
        slots = (*(((p,), "A") for p in profile.a),
                 *((p, "B") for p in (*profile.required_b, *profile.optional_b)))
        if len(original) != len(slots) or any(
                (self.members[k].points, self.members[k].section) != slot for k, slot in zip(original, slots)):
            return {"sets": 0, "complete": False, "why": "insufficient-scoring-slots"}
        # This intentionally reserves the independently audited fixed sequence,
        # with its slot-by-slot topic, difficulty band and point requirements.
        pools = []
        for key in original:
            current = self.members[key]
            pools.append([k for k, member in self.members.items()
                          if member.question["proof"]["source"] not in PATCH_PRACTICE
                          and (member.subject, member.section, member.points, member.topic, member.level)
                          == (subject, current.section, current.points, current.topic, current.level)])
        if set().union(*map(set, pools)) == set(original):
            return {"sets": 0, "complete": True, "why": "no-additional-matching-families",
                    "distinct_matching_families": len({self.members[k].family for k in original})}
        patterns, truncated = _alternate_sets(pools, original, self._compatible)
        return {"sets": len(patterns), "complete": not truncated,
                "maximum_jaccard": max((len(x & y) / len(x | y) for x, y in combinations(patterns, 2)), default=None),
                "why": "bounded-search" if truncated else "checked"}


def _alternate_sets(pools, original, compatible, *, budget=5000, limit=30):
    order = sorted(range(len(pools)), key=lambda i: len(pools[i]))
    found = []
    fingerprints = {frozenset(original)}
    inspected = 0

    def visit(chosen, at):
        nonlocal inspected
        if at == len(order):
            keyset = frozenset(chosen)
            if keyset not in fingerprints:
                fingerprints.add(keyset)
                if all(len(keyset & old) / len(keyset | old) <= .7 for old in found):
                    found.append(keyset)
            return
        for key in pools[order[at]]:
            inspected += 1
            if inspected > budget or len(found) >= limit:
                return
            if key not in chosen and compatible((*chosen, key)):
                visit((*chosen, key), at + 1)

    visit((), 0)
    return found, inspected > budget or len(found) >= limit
