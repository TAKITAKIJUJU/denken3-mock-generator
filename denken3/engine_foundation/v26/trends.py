"""Aggregate reviewed major-level annotations without carrying any past content."""
from collections import defaultdict
from dataclasses import dataclass

SIZES = {"law": (10, 13), "power": (14, 17), "theory": (14, 18)}


def band(subject, number):
    a, end = SIZES[subject]
    if type(number) is not int or not 1 <= number <= end:
        raise ValueError("invalid major number")
    if number > a:
        return "B"
    return "opening" if number <= 3 else "middle" if number <= a - 3 else "late"


@dataclass(frozen=True)
class Rate:
    count: int
    calculations: int
    knowledge: int
    mixed: int
    figures: int

    def ratios(self):
        return {k: v / self.count for k, v in vars(self).items() if k != "count"}


@dataclass(frozen=True)
class Split:
    calibration: dict[tuple[str, str], Rate]
    holdout: dict[tuple[str, str], Rate]


def summarize(rows, holdout_years=()):
    """Use build_past_exam_dataset coordinates plus reviewed C/K/M labels.

    Unknown labels, conflicting coordinates and image-only placeholders are
    not observations. Reject them instead of guessing or double counting.
    """
    held = set(holdout_years)
    seen, years = set(), set()
    buckets = [defaultdict(list), defaultdict(list)]
    for r in rows:
        subject, year, period = r["subject"], r["year"], r["period"]
        number, kind, figure = r["question_no"], r["kind"], r["has_figure"]
        if (subject not in SIZES or type(year) is not int or not 1900 <= year <= 2200
                or period not in ("first", "second", "annual")
                or kind not in ("C", "K", "M") or type(figure) is not bool
                or not (r.get("official") is True or
                        isinstance(r.get("official"), dict) and r["official"])
                or set(r.get("quality_flags", ())) & {"official_unverified", "official_image_only",
                                                       "official_difference", "duplicate", "coordinate"}):
            raise ValueError("unverified or incomplete ledger annotation")
        zone = band(subject, number)
        key = subject, year, period, number
        section = "B" if zone == "B" else "A"
        if key in seen or r["section"] != section:
            raise ValueError("duplicate or inconsistent coordinate")
        years.add(year)
        seen.add(key)
        for group in {zone, section, "all"}:
            buckets[year in held][subject, group].append((kind, figure))
    if not held <= years or not buckets[0]:
        raise ValueError("missing holdout or calibration sample")

    def aggregate(bucket):
        result = {}
        for key, observations in bucket.items():
            kinds, figures = zip(*observations)
            result[key] = Rate(len(kinds), kinds.count("C"), kinds.count("K"),
                               kinds.count("M"), sum(figures))
        return result

    return Split(*map(aggregate, buckets))


def written_rows(figures):
    """Join reviewed figure annotations to the pinned written workload ledger.

    Keys are (subject, YYYYMMDD, major). Do not infer absence of a figure from
    the lack of a private PDF. Fiscal years include the following March.
    """
    from datetime import datetime
    from ..workload_calibration import REFERENCES

    for (subject, stamp, number), present in figures.items():
        day = datetime.strptime(stamp, "%Y%m%d").date()
        zone = band(subject, number)
        codes = REFERENCES[subject][stamp][1].split()[number-1].split("/")
        kinds = {c[0] for c in codes}
        if not kinds <= {"C", "K"}:
            raise ValueError("unreviewed kind")
        yield dict(subject=subject, year=day.year - int(day.month < 4),
                   period="first" if 4 <= day.month <= 9 else "second",
                   question_no=number, section="B" if zone == "B" else "A",
                   kind="M" if len(kinds) == 2 else next(iter(kinds)),
                   has_figure=present, official=True)


def evaluate_holdout(form, split):
    """Compare the frozen displayed majors (including both theory electives)."""
    subject = form["subject"]
    rows = form["majors"]
    if [r["question_number"] for r in rows] != list(range(1, SIZES[subject][1]+1)):
        raise ValueError("incomplete form")
    result = {}
    for (key, zone), reference in split.holdout.items():
        if key != subject:
            continue
        observed = [r for r in rows if zone in
                    {"all", r["section"], band(subject, r["question_number"])}]
        actual = Rate(len(observed),
                      sum(r["source_type"] == "calculation" for r in observed),
                      sum(r["source_type"] == "knowledge" for r in observed), 0,
                      sum(any(p.get("svg") for p in r["parts"]) for r in observed))
        result[zone] = dict(reference_count=reference.count, displayed_count=actual.count,
                            delta={k: v-reference.ratios()[k] for k, v in actual.ratios().items()})
    if not result:
        raise ValueError("no holdout for subject")
    return result
