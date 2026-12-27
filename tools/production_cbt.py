"""Build the online Worker module map only. No deploy, bindings or HTML files."""
import argparse
import hashlib
import subprocess
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from tools.specialist.japanese import check_svg_text_bounds, lint_figure_bridge, lint, lint_knowledge, normalize_reason
from tools.specialist.review_tabs import validate_all_topics_parity

ROOT = Path(__file__).resolve().parents[1]


def validate_slot(item):
    tabs = item["tabs"]
    easy = tabs["easy"]
    reasons = easy["choice_reason"]
    if not item["formula"] and len(reasons) != 5:
        raise ValueError("five reasons required")
    # Reject duplicate input before any display normalization can conceal it.
    lint_knowledge(item["correct"], easy["conclusion"], reasons)
    validate_all_topics_parity(item, tabs)
    if item.get("figure"):
        check_svg_text_bounds(item["figure"])
    for section in tabs.values():
        lint_figure_bridge(json.dumps(section, ensure_ascii=False), has_figure=bool(item.get("figure")))
    for step in tabs["tactical"]["combat_steps"]:
        for key in ("math", "note"):
            if step.get(key):
                lint(step[key])
    if any(s != normalize_reason(s) for s in reasons):
        raise ValueError("unnormalized verdict")


def validate(records):
    today = datetime.now(timezone(timedelta(hours=9))).date()
    seen = set()
    titles = set()
    for r in records:
        if "sourceComplete" in r and (type(r["sourceComplete"]) is not bool or r.get("kind") != "past"):
            raise ValueError("invalid source completeness declaration")
        native_meta={"nativePresentationRequired","nativePresentationCount"}
        if native_meta.intersection(r):
            limit=r.get("count") if r.get("archive") else len(r.get("keys", []))
            if (not native_meta.issubset(r) or r.get("kind")!="past"
                    or r["nativePresentationRequired"] is not True
                    or type(r["nativePresentationCount"]) is not int
                    or type(limit) is not int or not 0<=r["nativePresentationCount"]<=limit):
                raise ValueError("invalid native presentation declaration")
        identity = r["catalog"], r["index"]
        if "archive" in r:
            counts = r.get("partCounts")
            if counts is not None and (len(counts) != r["count"] or sum(counts) != r["listed"]
                                       or any(n not in (1, 2) for n in counts)):
                raise ValueError("invalid past-paper part counts")
            if (identity in seen or r["index"] < 10000 or r["kind"] != "past"
                    or not re.fullmatch("[a-f0-9]{64}",r["archive"])
                    or not re.fullmatch("[a-f0-9]{64}",r["catalog"])
                    or len(set(r["numbers"])) != r["count"] or not 0 < r["maximum"] <= 100
                    or r["title"] in titles or r["subject"] not in ("law","power","theory")):
                raise ValueError("invalid owner edition")
            seen.add(identity)
            titles.add(r["title"])
            continue
        if (identity in seen or not re.fullmatch("[a-f0-9]{64}", r["catalog"])
                or type(r["index"]) is not int or r["index"] < 0
                or r["status"] != "approved" or r["hold"] is not False
                or r["kind"] not in ("past", "annual", "original", "topic")
                or r["subject"] not in ("theory", "power", "law")
                or not r["keys"] or not r["slots"]):
            raise ValueError("invalid release")
        if (not r["title"].strip() or r["title"] in titles
                or re.search(r"[CDEF]|弱点補強", r["title"])
                or (r["kind"] == "topic" and not r["topic"].strip())
                or (r["kind"] == "past" and type(r["year"]) is not int)):
            raise ValueError("invalid public title or filter")
        titles.add(r["title"])
        seen.add(identity)
        law = r["subject"] == "law"
        staged_unverified = law and r.get("unverified_law") is True and r.get("current") is False
        if law and not staged_unverified and not (
                r["current"] is True and date.fromisoformat(r["referenceDay"])
                <= today <= date.fromisoformat(r["validThrough"])):
            raise ValueError("law review expired")
        for item in r["slots"].values():
            if law and not item["basis"].strip():
                raise ValueError("missing legal basis")
            if staged_unverified and "現行法令未確認（改正注意）" not in item["basis"]:
                raise ValueError("staged unverified_law requires warning label in basis")
            if item.get("fallback") == "official":
                if (law or r["kind"] != "past" or set(item) != {"correct", "fallback"}
                        or type(item["correct"]) is not int or not 1 <= item["correct"] <= 5):
                    raise ValueError("invalid official fallback")
            else:
                validate_slot(item)


def prepare_compatibility(records, previous):
    """Keep offer indexes stable and retired, hash-pinned papers readable."""
    previous = list(previous)
    records = list(records)
    validate(records)
    if any(r.get("scoringRetired") is not None for r in records):
        raise ValueError("retired scoring cannot be activated")
    if not previous:
        return records, []
    if any(not r.get("archive") or r.get("kind") != "past" for r in previous):
        raise ValueError("previous manifest must contain only owner past archives")
    for row in previous:
        # Historic editions of the same sitting share a shelf slot; validate
        # each immutable body, then validate the coordinate/index bijection.
        validate([row])
        if "scoringRetired" in row and row["scoringRetired"] is not True:
            raise ValueError("invalid retired scoring marker")
    pins = {r["catalog"] for r in records if r.get("archive")}
    if not pins or not {r["catalog"] for r in previous} <= pins:
        raise ValueError("previous archive catalog mismatch")

    def by_key(rows, key):
        result = {}
        for r in rows:
            k = key(r)
            if k in result:
                raise ValueError("ambiguous past edition")
            result[k] = r
        return result

    def coordinate(r):
        return r["catalog"], r["subject"], r["year"], r["term"]

    def digest(r):
        return r["catalog"], r["archive"]

    old_coords = {}
    old_positions = {}
    for r in previous:
        k, slot = coordinate(r), (r["catalog"], r["index"])
        if (old_positions.setdefault(slot, k) != k
                or old_coords.setdefault(k, r)["index"] != r["index"]):
            raise ValueError("ambiguous past edition")

    old_archives = by_key(previous, digest)
    active_archives = [r for r in records if r.get("archive")]
    by_key(active_archives, coordinate)
    new_archives = by_key(active_archives, digest)
    for k in new_archives.keys() & old_archives.keys():
        old, new = old_archives[k], new_archives[k]
        if old.get("scoringRetired") is True:
            raise ValueError("retired scoring cannot be reactivated")
        # A body digest alone does not pin supplemental MathML or selection rules.
        # Differences in the current list title/index are presentation-only.
        def part_counts(r):
            # Match owner-past.planPaper's fallback for oldest frozen editions.
            return r.get("partCounts", [2 if int(n) > (10 if r["subject"] == "law" else 14)
                                        else 1 for n in r["numbers"]])
        if part_counts(old) != part_counts(new):
            raise ValueError("shared archive part counts changed")
        for field in ("subject", "year", "term", "kind", "choices", "numbers",
                      "renderedMath", "count", "listed", "graded",
                      "maximum", "seconds", "optional"):
            if old.get(field) != new.get(field):
                raise ValueError("shared archive metadata changed")

    next_index = max(r["index"] for r in [*records, *previous]) + 1
    active = []
    for r in records:
        if r.get("archive"):
            old = old_coords.get(coordinate(r))
            r = dict(r, index=old["index"] if old else next_index)
            next_index += old is None
        active.append(r)
    validate(active)
    return active, [r for r in previous if digest(r) not in new_archives]


def major_count(record):
    return record["count"] if record.get("archive") else len(record["keys"])


def validate_final_past_frame(records, previous, past_presentation_pin, track_a_pin):
    """CP20 release envelope only; independent byte/source admission precedes build.

    This is NOT evidence that an input digest exists or its content is correct.
    Such checks are performed against the pinned objects by the release assembler.
    """
    def coord(r):
        return (r["subject"], r["year"], r["term"])

    expected = {(s, y, "annual") for s in ("theory", "power", "law") for y in range(1996, 2022)}
    expected |= {(s, y, t) for s in ("theory", "power", "law") for y in range(2022, 2026) for t in ("first", "second")}
    expected |= {(s, 2026, "first") for s in ("theory", "power", "law")}
    expected_partial = {("law", y, "annual") for y in range(1996, 2008)}
    expected_legacy = {(s, y, t) for s in ("theory", "power") for y, t in ((2025, "second"), (2026, "first"))}
    expected_totals = {"theory": 595, "power": 560, "law": 324}
    legacy_law = dict(zip(range(1996, 2008), (2, 2, 2, 2, 2, 2, 1, 1, 3, 3, 2, 3)))
    def expected_count(r):
        if r["subject"] == "theory":
            return 13 if r["year"] < 2003 else 18
        if r["subject"] == "power":
            return 12 if r["year"] < 2003 else 17
        return legacy_law.get(r["year"], 13)
    current_archives = [r for r in records if r.get("archive")]
    previous_hashes = {r["archive"] for r in previous}
    def fail():
        raise ValueError("invalid final 1479 owner production archive")
    if (len(records) != 105 or len({coord(r) for r in records}) != 105
            or {coord(r) for r in records} != expected
            or any(r.get("kind") != "past" for r in records)
            or {coord(r) for r in records if not r.get("archive")} != expected_legacy
            or any(sum(major_count(r) for r in records if r["subject"] == s) != n for s, n in expected_totals.items())
            or any(major_count(r) != expected_count(r) for r in records)
            or any(r.get("sourceComplete") is not (coord(r) not in expected_partial) for r in records)
            or any(r.get("nativePresentationRequired") is not True
                   or r.get("nativePresentationCount") != major_count(r) for r in records)
            or sum(r["nativePresentationCount"] for r in records) != 1479
            or len(current_archives) != 101 or len({r["archive"] for r in current_archives}) != 101
            or len(previous) != 128 or len(previous_hashes) != 128
            or {coord(r) for r in previous} != {coord(r) for r in current_archives}
            or previous_hashes.intersection(r["archive"] for r in current_archives)
            or not isinstance(past_presentation_pin, str) or not re.fullmatch("[a-f0-9]{64}", past_presentation_pin)
            or not isinstance(track_a_pin, str) or not re.fullmatch("[a-f0-9]{64}", track_a_pin)):
        fail()
    for r in current_archives:
        counts, choices = r.get("partCounts"), r.get("choices")
        if (type(counts) is not list or len(counts) != r["count"]
                or any(type(n) is not int or n not in (1, 2) for n in counts)
                or type(choices) is not list or len(choices) not in (0, 2)
                or any(type(i) is not int or i < 0 or i >= len(counts) for i in choices)
                or len(set(choices)) != len(choices)
                or (choices and counts[choices[0]] != counts[choices[1]])
                or r.get("optional") != len(choices) or r.get("listed") != sum(counts)
                or r.get("graded") != sum(counts) - (counts[choices[1]] if choices else 0)
                or (r["maximum"] == 100) != r["sourceComplete"]):
            fail()


def build(records=(), previous=(), *, integrated=False, practice=None, track_a_pin=None, past_presentation_pin=None, retire_topic=None, past_explanation_pin=None, official_figure_pin=None, recreated_vector_pin=None):
    from denken3.personal_web import _page
    previous = tuple(previous)
    records, resume_only = prepare_compatibility(records, previous)
    final_target = (any("sourceComplete" in r for r in records) or
                    (len(records) == 105 and all(r["kind"] == "past" for r in records)
                     and sum(map(major_count, records)) == 1479))
    # CP23 is the default for the verified final frame. The old 1428
    # fixture stays historical; explicit False is only for a controlled local
    # predecessor reproduction (the CLI offers no reactivation switch).
    if retire_topic is None:
        retire_topic = final_target
    if final_target:
        if practice is None or integrated:
            raise ValueError("final 1479 owner production archive requires the private practice frame")
        validate_final_past_frame(records, resume_only, past_presentation_pin, track_a_pin)
    if any(r.get("nativePresentationRequired") for r in [*records,*resume_only]) and not past_presentation_pin:
        raise ValueError("native presentation requires an owner pin")
    if retire_topic and (not final_target or integrated or practice is None):
        raise ValueError("retired topic requires the verified owner production frame")
    page, policy = _page(public_online=True, unified_entry=True, production=True, retire_topic=retire_topic)
    release = "publication(records,undefined,resumeOnly)"
    if past_presentation_pin is not None:
        # Only the explicitly verified owner practice frame below receives this
        # optional R2 presentation pin. No new bindings and no presentation bytes.
        if (integrated or practice is None or type(past_presentation_pin) is not str
                or not re.fullmatch("[a-f0-9]{64}", past_presentation_pin)):
            raise ValueError("invalid past presentation owner pin or production frame")
        release = "publication(records,undefined,resumeOnly," + json.dumps(past_presentation_pin) + ")"
    if past_explanation_pin is not None:
        # Independent-approved private index pin, never raw source data.
        if (integrated or practice is None or not final_target or not retire_topic or not past_presentation_pin
                or type(past_explanation_pin) is not str or not re.fullmatch("[a-f0-9]{64}", past_explanation_pin)):
            raise ValueError("invalid past explanation owner pin or production frame")
        release = "publication(records,undefined,resumeOnly," + json.dumps(past_presentation_pin) + "," + json.dumps(past_explanation_pin) + ")"
    if official_figure_pin is not None:
        # Optional private supplemental high-resolution diagram index. Native
        # presentation and the existing explanation pin remain independently fixed.
        if (integrated or practice is None or not final_target or not retire_topic or not past_presentation_pin
                or not past_explanation_pin or type(official_figure_pin) is not str
                or not re.fullmatch("[a-f0-9]{64}", official_figure_pin)):
            raise ValueError("invalid official figure owner pin or production frame")
        release = "publication(records,undefined,resumeOnly," + json.dumps(past_presentation_pin) + "," + json.dumps(past_explanation_pin) + "," + json.dumps(official_figure_pin) + ")"
    if recreated_vector_pin is not None:
        if (integrated or practice is None or not final_target or not retire_topic
                or not past_presentation_pin or not past_explanation_pin or not official_figure_pin
                or type(recreated_vector_pin) is not str or not re.fullmatch("[a-f0-9]{64}", recreated_vector_pin)):
            raise ValueError("invalid recreated vector owner pin or production frame")
        release = release[:-1] + "," + json.dumps(recreated_vector_pin) + ")"
    if practice is not None:
        # The preserved live shelf has both CAS archives and older catalog-backed
        # past courses; both are validated before counting their major questions.
        total_majors = sum(map(major_count, records))
        if (integrated or len(records) != 105 or any(r["kind"] != "past" for r in records)
                or total_majors not in (1428, 1479)
                or {r["catalog"] for r in records} != {practice["catalog"]}
                or any(1200000 < r["index"] <= 1200048 for r in records)):
            raise ValueError("owner practice requires the preserved production archive")
        release = "{..." + release + ",practice:" + json.dumps(practice) + "}"
    if track_a_pin is not None:
        # Only the explicit production owner shelf may receive this private
        # content-addressed admission pin. Never bundle explanation content.
        if (integrated or practice is None or type(track_a_pin) is not str
                or not re.fullmatch("[a-f0-9]{64}", track_a_pin)):
            raise ValueError("invalid Track A owner release pin or production frame")
        release = "{..." + release + ",trackA:" + json.dumps(track_a_pin) + "}"
    if retire_topic:
        release = "{..." + release + ",retireTopic:true}"
    if integrated:
        if not any(record.get("archive") for record in records) or not previous:
            raise ValueError("integrated owner build requires current and previous owner archive inputs")
        owner_page, owner_policy = _page(public_online=True, unified_entry=True, formal_modes=True)
        entry = '''import {integratedHandler} from "./integrated-entry.mjs";
import {publication} from "./publication.mjs";
const [page,csp,ownerPage,ownerCsp,records,resumeOnly]=''' + json.dumps(
            [page.decode(), policy, owner_page.decode(), owner_policy, records, resume_only], ensure_ascii=False) + ''';
export default integratedHandler({page,csp,ownerPage,ownerCsp,release:publication(records,undefined,resumeOnly)});
'''
    else:
        entry = '''import {guestHandler} from "./guest-entry.mjs";
import {hasPrivateSession} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";
import {publication} from "./publication.mjs";
const [page,csp,records,resumeOnly]=''' + json.dumps([page.decode(), policy, records, resume_only], ensure_ascii=False) + ''';
export default unifiedHandler(guestHandler(page,csp,{
    retireSource:false,retireAuthored:false,release:''' + release + '''
}),hasPrivateSession''' + (",{retireTopic:true}" if retire_topic else "") + ''');
'''
    modules = {"entry.mjs": entry}
    pending = [entry]
    while pending:
        for name in re.findall(r'from\s+["\']\./([a-z0-9-]+\.mjs)["\']', pending.pop()):
            if name not in modules:
                modules[name] = (ROOT / "online" / name).read_text()
                pending.append(modules[name])
    return modules


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--resume-manifest", type=Path, help="previous owner archive records only; private input")
    parser.add_argument("--integrated-owner", action="store_true",
                        help="build the explicit formal owner shell plus unchanged guest shell, offline only")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--practice-pack", type=Path)
    parser.add_argument("--practice-sha256")
    parser.add_argument("--track-a-pin", help="SHA-256 of independently validated owner-only Track A admission; not data")
    parser.add_argument("--past-explanation-pin", help="SHA-256 of independent-approved private past review index; no data")
    parser.add_argument("--past-presentation-pin", help="SHA-256 of independently reviewed owner past presentation index; no data")
    parser.add_argument("--official-figure-pin", help="SHA-256 of independently verified owner-only original figure supplement; no data")
    parser.add_argument("--recreated-vector-pin", help="SHA-256 of approved private recreated vector figure index; no data")
    parser.add_argument("--retire-topic", action="store_true", default=None, help="retire new topic starts; retain private data, history and registry")
    args = parser.parse_args()
    if args.past_presentation_pin is not None and not (args.manifest and args.practice_pack and args.practice_sha256 and not args.integrated_owner
            and re.fullmatch("[a-f0-9]{64}", args.past_presentation_pin)):
        parser.error("--past-presentation-pin requires a valid digest and a private production manifest and practice pack")
    if args.integrated_owner and not (args.manifest and args.resume_manifest):
        parser.error("--integrated-owner requires --manifest and --resume-manifest")
    practice = None
    if args.practice_pack or args.practice_sha256:
        if not (args.practice_pack and args.practice_sha256 and args.manifest and not args.integrated_owner):
            parser.error("expected production manifest, practice pack and pin")
        raw = (args.practice_pack / "practice.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != args.practice_sha256:
            parser.error("practice pin mismatch")
        subprocess.run(["node", str(ROOT / "online/calculation-owner-build.mjs"), "verify",
                        str(args.practice_pack), args.practice_sha256], check=True)
        practice = json.loads(raw)
    bundle = build(json.loads(args.manifest.read_text()) if args.manifest else [],
                   json.loads(args.resume_manifest.read_text()) if args.resume_manifest else [],
                   integrated=args.integrated_owner, practice=practice, track_a_pin=args.track_a_pin,
                   past_presentation_pin=args.past_presentation_pin, retire_topic=args.retire_topic,
                   past_explanation_pin=args.past_explanation_pin, official_figure_pin=args.official_figure_pin, recreated_vector_pin=args.recreated_vector_pin)
    if args.output:
        if args.output.resolve().is_relative_to(ROOT) or args.output.suffix != ".json":
            parser.error("choose a fresh .json outside the repository")
        with args.output.open("x") as stream:
            json.dump(bundle, stream, ensure_ascii=False)
    print(f"CBT Worker verified: {len(bundle)} modules")
