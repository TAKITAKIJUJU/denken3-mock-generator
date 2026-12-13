"""Offline editorial inventory and second-source candidate preflight.

Never installs a catalogue item. Treat both inventory outputs as private assets:
a grouped occurrence is neither a confirmed paper nor a completed subject-year.
The primary-PDF overlay is versioned separately from the publisher extraction.
"""
from collections import Counter, defaultdict
from contextlib import closing
from copy import deepcopy
from hashlib import file_digest
import json
from pathlib import Path

from .models import digest
from .phase3_source import DIGEST, SITTINGS, open_readonly

GOALS = {"theory": 31, "power": 31, "law": 15}


def _check(ok):
    if not ok:
        raise ValueError("invalid private source revision or comparison")


def _items(db):
    # Read all current child rows once. Compare content, not just counts.
    children = {}
    for table, order in (("targets", "target"), ("choices", "target,number"), ("occurrences", "ordinal")):
        cols = order + (",code,year,session,original_number" if table == "occurrences" else "")
        grouped = defaultdict(list)
        for item, rev, raw, *key in db.execute(
                f"SELECT item,t.revision,t.data,{cols} FROM {table} t JOIN current_items i "
                f"ON i.id=t.item AND i.revision=t.revision ORDER BY item,{order}"):
            grouped[item, rev].append([*key, json.loads(raw)])
        children[table] = grouped

    for subject, ident, rev, fingerprint, raw, official, expert, eligible in db.execute("""
            SELECT d.subject,i.id,i.revision,i.content_hash,i.body,i.official_verified,
                   i.specialist_verified,e.id IS NOT NULL FROM current_items i
            JOIN documents d ON d.id=i.document LEFT JOIN eligible_items e ON e.id=i.id
            ORDER BY d.subject,i.id"""):
        body = json.loads(raw)
        targets = sorted(body["targets"], key=lambda t: t["id"])
        events = body["occurrences"]
        _check(subject in GOALS and DIGEST.fullmatch(fingerprint) and targets)
        _check(all([c["number"] for c in t["choices"]] == [1, 2, 3, 4, 5] for t in targets))
        expected = {"targets": [[t["id"], t] for t in targets],
                    "choices": [[t["id"], c["number"], c] for t in targets for c in t["choices"]],
                    "occurrences": [[n, h["code"], h["year"], h["session"], h["original_number"], h]
                                    for n, h in enumerate(events, 1)]}
        for name, rows in expected.items():
            _check(digest(rows) == digest(children[name].pop((ident, rev), [])))
        yield subject, dict(item=ident, revision=rev, fingerprint=fingerprint,
                            units=len(targets), choices=len(targets)*5,
                            order_pin=digest([t["choices"] for t in targets]),
                            single_printed_keys=sum(len(t["printed_answer"]) == 1 for t in targets),
                            official=bool(official), expert=bool(expert), eligible=bool(eligible)), events
    _check(not any(children.values()))


def inventory(path, expected_sha):
    """Return (non-spoiling totals, PRIVATE per-sitting and manual review queue).

    Only the four pinned profiles supply expected positions. Unknown periods
    quarantine separately, even when a single neighbouring sitting has gaps.
    """
    path = Path(path)
    _check(path.is_file() and not path.is_symlink())
    with path.open("rb") as stream:
        _check(file_digest(stream, "sha256").hexdigest() == expected_sha)
    groups, unlocated = defaultdict(list), []
    stats = {subject: Counter() for subject in GOALS}
    with closing(open_readonly(path)) as db:
        _check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        _check(not db.execute("PRAGMA foreign_key_check").fetchall())
        for subject, ref, events in _items(db):
            stats[subject].update(items=1, units=ref["units"], choices=ref["choices"],
                                  occurrences=len(events), official_items=int(ref["official"]),
                                  eligible_items=int(ref["eligible"]), expert_items=int(ref["expert"]),
                                  single_printed_keys=ref["single_printed_keys"])
            if not events:
                unlocated.append(dict(subject=subject, ref=ref, reason="no_history"))
            for ordinal, h in enumerate(events, 1):
                year, term = h["year"], h["session"]
                row = dict(ref=ref, ordinal=ordinal, number=h["original_number"], section=h["category"],
                           part=h["part"], evidence=digest(h), state="needs_primary_review")
                if type(year) is not int or term not in ("annual", "first", "second"):
                    unlocated.append(dict(subject=subject, year=year, session=term, **row))
                    stats[subject]["unlocated_events"] += 1
                else:
                    groups[subject, year, term].append(row)
    known = {(s.profile.subject, s.year, s.term): s.rules() for s in SITTINGS}
    queue = []
    for key in sorted(groups.keys() | known.keys()):
        subject, year, term = key
        rows, rules = groups.get(key, []), known.get(key)
        positions = Counter((r["number"], r["section"]) for r in rows)
        for r in rows:
            if r["part"] or not r["number"] or not r["section"]:
                r["state"] = "unresolved_position"
            elif positions[r["number"], r["section"]] > 1:
                r["state"] = "competing_sources"
            stats[subject][r["state"]] += 1
        missing = None if not rules else [
            s["number"] for s in rules["slots"] if not positions[int(s["number"]), s["section"]]]
        queue.append(dict(subject=subject, year=year, term=term, rows=rows, rules=rules,
                          missing_positions=missing, official_body=None, figures=None, choice_order=None,
                          answer_key=None, rights=None, expert=None, real_c=None, delivery="HOLD"))
    totals = {s: dict(c, target_years=GOALS[s], target_interval=None,
                      observed_years=sorted({y for sub,y,t in groups if sub==s}),
                      observed_term_groups=sum(sub==s for sub,y,t in groups))
              for s, c in stats.items()}
    return totals, dict(catalog=expected_sha, queue=queue, unlocated=unlocated)


def inspect_overlay(sitting, *, comparison, original, cards, pins, solve):
    """Check a complete private fixed variant against a *different*, primary edition.

    Caller must first replay phase3b_source.reconcile and independently pin the
    bytes of the official PDFs, page renders, editorial observations and recipes.
    A digest is not proof of visual equivalence. Inputs and solver are private,
    local and trusted; this function is not a web admission/approval API.
    solve takes a slot index and its unkeyed question, returning one boolean
    per option after independent calculation or knowledge-case analysis.
    """
    _check(sitting in SITTINGS and sitting.matches_profile())
    rules = sitting.rules()
    _check(comparison["sitting"] == rules["sitting"] and comparison["rule"] == digest(rules))
    _check(pins["comparison"] == digest(comparison) and pins["edition"] == digest(original))
    _check(original["edition"] == "paper-image-v1" and original["rule"] == digest(rules))
    for k in ("paper", "key", "policy", "db"):
        _check(DIGEST.fullmatch(pins[k]) and comparison[k] == original[k] == pins[k])
    _check(len(cards) == len(pins["cards"]) == len(original["rows"]) ==
           len(comparison["rows"]) == len(rules["slots"]))
    families, probes, pages, keys = set(), set(), set(), []
    for idx, (rule, base, source, card, mark) in enumerate(zip(
            rules["slots"], comparison["rows"], original["rows"], cards, pins["cards"], strict=True), 1):
        _check(type(card["slot"]) is type(source["slot"]) is type(base["number"]) is int)
        _check(idx == card["slot"] == source["slot"] == base["number"] == int(rule["number"]))
        _check(source["crosswalk"] == digest(base) and source["basis"] == "official-image")
        _check(source["pages"] and source["pages"] == base["pages"] and source["images"] == base["rendered"])
        _check(not pages.intersection(source["pages"]))
        pages.update(source["pages"])
        _check(source["observations"] and digest(source["print_key"]) == digest(base["paper_key"]))
        _check(len(source["choice_pins"]) == len(rule["points"]))
        _check(all(DIGEST.fullmatch(k) for k in source["choice_pins"]))
        _check(len(source["order"]) == len(rule["points"]) == len(source["print_key"]))
        _check(all(digest(o) == digest([1,2,3,4,5]) for o in source["order"]))
        _check(card["basis"] == "C-primary" and card["source"] == digest(source))
        _check(card["edition"] == pins["edition"] and mark == digest(card))
        _check(card["state"] == "HOLD" and card["rights"] is False and card["approved"] is False)
        _check(card["group"] == rule["group"] and card["change"] and card["skills"] and card["lesson"])
        _check(card["linkage"] in (("single",) if rule["section"]=="A" else ("linked","independent")))
        _check(card["family"] and card["family"] not in families)
        families.add(card["family"])
        blind = card["blind"]
        _check(set(blind) == {"common","data","figure","subquestions"} and blind["common"] and blind["data"])
        _check(digest(blind) not in probes and digest(blind["common"]) != source["stem_pin"])
        probes.add(digest(blind))
        votes = solve(idx, deepcopy(blind))
        answers = []
        for orig, points, part, answer, reasons, checks in zip(source["choice_pins"], rule["points"], blind["subquestions"],
                card["answers"], card["reasons"], votes, strict=True):
            _check(set(part) == {"unit","prompt","points","options"} and part["prompt"] and part["unit"])
            _check(type(part["points"]) is int and part["points"] == points and digest(part["options"]) != orig)
            _check(len(part["options"]) == len(set(map(digest, part["options"]))) == len(reasons) == len(checks) == 5)
            _check(all(isinstance(r, str) and r.strip() for r in reasons))
            _check(all(type(c) is bool for c in checks) and sum(checks)==1)
            _check(type(answer) is int and answer == checks.index(True)+1)
            answers.append(answer)
        keys.append(answers)
    routes = []
    for chosen in [i for i,s in enumerate(rules["slots"]) if s["group"]] or [None]:
        use = [i for i,s in enumerate(rules["slots"]) if not s["group"] or i == chosen]
        seq = [a for i in use for a in keys[i]]
        total = sum(sum(rules["slots"][i]["points"]) for i in use)
        _check(total == sitting.profile.maximum and len(seq)==sitting.profile.graded_targets)
        warn = any(a == b == c for a,b,c in zip(seq,seq[1:],seq[2:]))
        warn |= any(n >= 4 and n*5 > len(seq)*2 for n in Counter(seq).values())
        routes.append(dict(majors=len(use), units=len(seq), maximum=total,
                           minutes=sitting.profile.minutes, position_warning=warn))
    return dict(slots=len(cards), units=sum(map(len,keys)), routes=routes,
                delivery="HOLD", expert_approvals=0, rights=0)
