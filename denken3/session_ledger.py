"""Read-only catalog coverage, independent of approval to publish."""
from collections import defaultdict
from typing import Literal

from pydantic import Field

from .exam_session import SessionProfile
from .models import Model, digest


class Sitting(Model):
    year: int = Field(ge=1900, le=2200)
    term: Literal["first", "second", "annual"]
    profile: SessionProfile

    def matches_profile(self):
        # Japanese fiscal years include January through March of the next year.
        day = self.profile.session
        if day.year - int(day.month < 4) != self.year:
            return False
        if self.profile.id.endswith(("-upper", "-lower")):
            return self.term == ("first" if self.profile.id.endswith("-upper") else "second")
        return True

    def rules(self):
        p = self.profile
        mandatory = len(p.a) + len(p.required_b)
        awards = [(n,) for n in p.a] + list(p.required_b + p.optional_b)
        slots = [{"number": str(i), "section": "A" if i <= len(p.a) else "B",
                  "group": "B" if i > mandatory else None, "points": list(points)}
                 for i, points in enumerate(awards, 1)]
        return {"sitting": f"{p.subject}:{self.year}:{self.term}", "year": self.year,
                "term": self.term, "profile": p.model_dump(mode="json"), "slots": slots}

    def ledger(self, db):
        rules = self.rules()
        by_slot = defaultdict(list)
        for number, section, code, part, item, revision, sha, official, eligible in db.execute("""
                SELECT o.original_number, json_extract(o.data,'$.category'), o.code, json_extract(o.data,'$.part'), c.id,
                       c.revision, c.content_hash, c.official_verified, e.id IS NOT NULL
                FROM occurrences o JOIN current_items c ON c.id=o.item AND c.revision=o.revision
                JOIN documents d ON d.id=c.document LEFT JOIN eligible_items e ON e.id=c.id
                WHERE d.subject=? AND o.year=? AND o.session=? ORDER BY c.id,o.ordinal
                """, (self.profile.subject, self.year, self.term)):
            by_slot[str(number), section].append(dict(code=code, part=part, item=item, revision=revision,
                                                     hash=sha, official=bool(official), eligible=bool(eligible)))
        coverage = []
        for slot in rules["slots"]:
            refs = by_slot.pop((slot["number"], slot["section"]), [])
            # Never infer a complete B block from one subquestion or competing sources.
            status = "missing" if not refs else "unverified"
            if (self.matches_profile() and len(refs) == 1 and refs[0]["official"]
                    and not refs[0]["part"]):
                ref = refs[0]
                count, = db.execute("SELECT count(*) FROM targets WHERE item=? AND revision=?",
                                    (ref["item"], ref["revision"])).fetchone()
                if count == len(slot["points"]):
                    status = "matched"
            coverage.append(dict(number=slot["number"], status=status, candidates=refs))
        return dict(rules=rules, rules_hash=digest(rules), coverage=coverage,
                    unmatched=[r for rows in by_slot.values() for r in rows])


if __name__ == "__main__":
    from .exam_session import THEORY
    from .models import canonical

    # Test input for the isolated runtime. No claim of original question coverage.
    print(canonical(Sitting(year=2025, term="first", profile=THEORY).rules()).decode())
