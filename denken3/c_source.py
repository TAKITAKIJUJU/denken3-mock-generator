"""Private C authoring index. Catalog and printed frame evidence never authorize delivery."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import date
import json
from hashlib import sha256
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from .catalog.adapt import strict_loads
from .catalog.checkpoint import extract_archive, sha256_file, verify_tree
from .catalog.schema import AuthoringAnalysis
from .models import canonical, digest
from .phase3_source import inspect_sitting, open_readonly
from .session_ledger import Sitting
from .source_preflight import ARCHIVE, DATABASE


def _require(ok):
    if not ok:
        raise ValueError("private C source revision, layout or evidence mismatch")


def _pin(path, expected):
    _require(not path.is_symlink() and path.is_file() and sha256_file(path) == expected)


def _new_file(path):
    return os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb")


def recover(archive, out=None):
    """Re-use the checkpoint verifier; never install normalized extracts or run source code."""
    _pin(archive, ARCHIVE)
    with TemporaryDirectory(prefix="c-source-") as directory:
        root = Path(directory)
        extract_archive(archive, root)
        report = verify_tree(root, initial=True)
        _require(report["sqlite_sha256"] == DATABASE)
        if out is not None:
            with (root / report["database"]).open("rb") as src, _new_file(out) as target:
                shutil.copyfileobj(src, target)
            _pin(out, DATABASE)
    return report


@contextmanager
def readonly(path):
    """Quiescent, pinned snapshot only. The mutating Catalog constructor is not used."""
    _pin(path, DATABASE)
    _require(not any(os.path.lexists(str(path) + s) for s in ("-wal", "-shm", "-journal")))
    try:
        with closing(open_readonly(path)) as db:
            yield db
    finally:
        _pin(path, DATABASE)


def _metadata(db, item, revision, ordinal):
    # Include pointers to ten existing AI hints, not the untrusted hints themselves.
    # No OCR prose, option strings, conditions, answers, code or explanations flow out.
    row = db.execute("""
        SELECT c.document,d.topic,json_extract(c.body,'$.problem_pages'),
               json_extract(c.body,'$.ai_analysis.original_question_generation'),
               c.structure_verified,c.blockers,c.unconfirmed,
               json_array_length(c.body,'$.circuits'),json_array_length(c.body,'$.conditions'),
               json_array_length(c.body,'$.occurrences')
          FROM current_items c JOIN documents d ON d.id=c.document
         WHERE c.id=? AND c.revision=?""", (item, revision)).fetchone()
    document, topic, pages, analysis, structural, blockers, uncertain, circuits, conditions, n = row
    labels = json.loads(analysis or "{}")
    fields = [k for k in AuthoringAnalysis.model_fields if labels.get(k)]
    findings = sorted({code for code, path in db.execute(
        "SELECT code,path FROM findings WHERE item=? AND revision=?", (item, revision))
        if not path.startswith("occurrences/") or path.split("/")[1] == str(ordinal - 1)})
    units = []
    for target, kind, keys in db.execute("""
            SELECT target,json_extract(data,'$.kind'),json_array_length(data,'$.printed_answer')
              FROM targets WHERE item=? AND revision=? ORDER BY target""", (item, revision)):
        options = [x[0] for x in db.execute(
            "SELECT number FROM choices WHERE item=? AND revision=? AND target=? ORDER BY number",
            (item, revision, target))]
        units.append(dict(target=target, kind=kind, choice_count=len(options),
                          contiguous_five=options == [1, 2, 3, 4, 5], one_printed_key=keys == 1))
    return dict(document=document, topic=topic, catalog_pages=json.loads(pages), analysis_fields=fields,
                structure_verified=bool(structural), blockers=blockers, unconfirmed=uncertain,
                circuits=circuits, conditions=conditions, occurrences=n, findings=findings, units=units,
                independent_check="required", delivery="HOLD")


def candidates(db, subject, year, term, number=None):
    """Flat private projection; unknown-period events are counted, never put in either half."""
    _require(subject in ("theory", "power", "law") and type(year) is int and 1900 <= year <= 2200
             and term in ("first", "second", "annual")
             and (number is None or type(number) is int and number >= 1))
    rows, counts = [], Counter()
    for item, rev, sha, ordinal, code, pos, data, y, session in db.execute("""
        SELECT c.id,c.revision,c.content_hash,o.ordinal,o.code,o.original_number,o.data,o.year,o.session
          FROM occurrences o JOIN current_items c ON (c.id,c.revision)=(o.item,o.revision)
          JOIN documents d ON c.document=d.id
         WHERE d.subject=? AND (o.year IS NULL OR (o.year=? AND o.session IN (?,'unknown')))
         ORDER BY o.original_number,c.id,o.ordinal""", (subject, year, term)):
        if y is None or session == "unknown" or pos is None:
            counts["unlocated_subject_or_term"] += 1
            continue
        if number is not None and pos != number:
            continue
        event = json.loads(data)
        _require((year, term, pos, code) == tuple(event[k] for k in
                                                 ("year", "session", "original_number", "code")))
        ref = _metadata(db, item, rev, ordinal)
        ambiguous = any(f in ref["findings"] for f in (
            "occurrence_year_basis_ambiguous", "occurrence_category_disagrees",
            "occurrence_code_unparsed", "occurrence_field_conflict"))
        rows.append(dict(item=item, revision=rev, ordinal=ordinal, hash=sha, code=code,
                         occurrence_hash=digest(event), number=pos, section=event["category"],
                         part=event["part"], ambiguous=ambiguous, **ref))
    positions = Counter(r["number"] for r in rows)
    for row in rows:
        row["competing"] = positions[row["number"]] > 1
    counts.update(candidates=len(rows), positions=len(positions),
                  conflicts=sum(n > 1 for n in positions.values()),
                  ambiguous=sum(r["ambiguous"] for r in rows))
    return dict(db_sha256=DATABASE, sitting=f"{subject}:{year}:{term}", method="printed-candidate",
                counts=dict(counts), candidates=rows, delivery="HOLD")


def _official(url):
    parsed = urlsplit(url)
    _require(parsed.scheme == "https" and parsed.netloc in ("www.shiken.or.jp", "shiken.or.jp")
             and parsed.path.startswith("/") and not parsed.fragment and not parsed.query)


def _pages(pages, maximum):
    _require(type(pages) is list and pages and
             all(type(i) is int and 1 <= i <= maximum for i in pages) and pages == sorted(set(pages)))


def _frame(packet):
    """A separately pinned, manually transcribed official form; no modern-rule defaults."""
    rules = packet["rules"]
    sitting = Sitting.model_validate_json(canonical({k: rules[k] for k in ("year", "term", "profile")}))
    p = sitting.profile
    _require(packet["schema"] == "printed-c-1" and packet["method"] == "written")
    _require(sitting.matches_profile() and p.maximum == 100 and p.rules_state == "recorded-topic-and-scoring")
    _require(digest(sitting.rules()) == digest(rules) == packet["rules_hash"])
    _require(packet["sitting"] == rules["sitting"] and packet["session"] == p.session.isoformat())
    _require(packet["catalog"] == DATABASE and packet["paper_sha256"] != packet["answer_sha256"])
    _require(date.fromisoformat(packet["acquired"]) >= p.session)
    for url in (p.paper_url, p.answers_url, packet["schedule_url"], packet["corrections_url"]):
        _official(url)
    _require(p.paper_url != p.answers_url and packet["corrections"] == "none-found-in-listing")
    # An amended or multi-answer form needs explicit treatment; never infer a new key.
    if p.subject == "law":
        _require(p.legal_reference_day is not None and p.legal_reference_day <= p.session and
                 packet["source_cutoff"] == p.legal_reference_day.isoformat())
    else:
        _require(packet["source_cutoff"] is None)
    key = {}
    for slot, evidence in zip(rules["slots"], packet["rows"], strict=True):
        expected = {k: evidence[k] for k in slot}
        _require(digest(slot) == digest(expected))
        parts = ("main",) if slot["section"] == "A" else ("a", "b")
        for part, answer, points in zip(parts, evidence["positions"], slot["points"], strict=True):
            _require(type(answer) is int and 1 <= answer <= 5)
            key[int(slot["number"]), part] = (answer, points)
    return sitting, key


def _paper_evidence(packet, paper, answer):
    """Check references and bind any manual gap supplements to actual printed pages.

    Matching a visual review to its source pages is not a second human review.
    A different renderer can need a fresh page fingerprint and review.
    """
    import pymupdf
    _pin(paper, packet["paper_sha256"])
    _pin(answer, packet["answer_sha256"])
    with pymupdf.open(paper) as doc, pymupdf.open(answer) as key:
        _require(doc.is_pdf and key.is_pdf and not doc.needs_pass and not key.needs_pass)
        _pages(packet["key_pages"], len(key))
        _pages(packet["rule_pages"], len(doc))
        last = 1
        for row in packet["rows"]:
            pages = row["paper_pages"]
            _pages(pages, len(doc))
            _require(pages[0] >= last)
            last = pages[0]
            # Optional private human observations. Never fill a gap with the OCR layer.
            visual = row.get("visual")
            if visual is not None:
                _require(set(visual) == {"kind", "page_images", "choices", "checks", "date"})
                _require(visual["kind"] in ("text", "figure", "table", "mixed"))
                _require(visual["checks"] == ["source", "all-options", "figures-or-na", "answer-table"])
                _require(digest(visual["choices"]) == digest([5] * len(row["positions"])))
                _require(date.fromisoformat(visual["date"]) >= date.fromisoformat(packet["acquired"]))
                _require(visual["page_images"] == [
                    sha256(doc[i - 1].get_pixmap().samples).hexdigest() for i in pages])


def _status(refs, row, association):
    if not refs:
        return "official-overlay" if row.get("visual") else "missing"
    if len(refs) != 1:
        return "competing"
    ref = refs[0]
    if ref["ambiguous"]:
        return "ambiguous-period-or-section"
    if (ref["part"] or ref["section"] != row["section"] or
            len(ref["units"]) != len(row["points"]) or not ref["structure_verified"] or
            not all(u["contiguous_five"] for u in ref["units"]) or association["status"] != "associated"):
        return "structure-review"
    if association["key_comparisons"] != ["key_position_matches"] * len(row["points"]):
        return "key-order-review"
    return "position-only"


def reconcile(db, packet, pin, paper, answer):
    """Reconcile only the selected sitting; independent pin covers the whole private transcription."""
    _require(digest(packet) == pin)
    sitting, key = _frame(packet)
    _paper_evidence(packet, paper, answer)
    subject = sitting.profile.subject
    index = candidates(db, subject, sitting.year, sitting.term)
    _, association = inspect_sitting(db, sitting, official_key=key, with_points=True,
                                     source_hashes={"paper": packet["paper_sha256"],
                                                    "key": packet["answer_sha256"]})
    by_slot = defaultdict(list)
    for ref in index["candidates"]:
        by_slot[ref["number"]].append(ref)
    slots = []
    for row, linked in zip(packet["rows"], association["slots"], strict=True):
        number = int(row["number"])
        refs = by_slot.pop(number, [])
        state = _status(refs, row, linked)
        slots.append(dict(number=number, section=row["section"], points=row["points"], group=row["group"],
                          paper_pages=row["paper_pages"], candidates=refs, status=state,
                          key_comparisons=linked["key_comparisons"], visual=row.get("visual"),
                          editorial_pin=digest([pin, number, refs]), delivery="HOLD"))
    counts = {**index["counts"], **Counter(r["status"] for r in slots)}
    counts.update(outside_frame=sum(map(len, by_slot.values())), slots=len(slots),
                  units=sitting.profile.targets, graded_units=sitting.profile.graded_targets)
    return dict(sitting=index["sitting"], method="written", rules=packet["rules"],
                rules_hash=packet["rules_hash"], db_sha256=DATABASE, packet_hash=pin,
                paper_sha256=packet["paper_sha256"], answer_sha256=packet["answer_sha256"],
                source_cutoff=packet["source_cutoff"], target_cutoff=None, slots=slots,
                counts=counts, outside_frame=dict(by_slot), delivery="HOLD")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    restore = sub.add_parser("recover", help="verify archive and optionally restore SQLite only")
    restore.add_argument("archive", type=Path)
    restore.add_argument("--new-db", type=Path)
    lookup = sub.add_parser("lookup", help="find current occurrence references, no scoring rules assumed")
    lookup.add_argument("subject", choices=("theory", "power", "law"))
    lookup.add_argument("year", type=int)
    lookup.add_argument("term", choices=("first", "second", "annual"))
    lookup.add_argument("--number", type=int)
    frame = sub.add_parser("frame", help="match a separately pinned printed form and official PDFs")
    frame.add_argument("packet", type=Path)
    frame.add_argument("packet_hash", help="externally pinned SHA-256 of canonical JSON")
    frame.add_argument("paper", type=Path)
    frame.add_argument("answer", type=Path)
    for task in (lookup, frame):
        task.add_argument("--db", required=True, type=Path)
        task.add_argument("--private-out", type=Path, help="new private path outside source control")
    args = cli.parse_args(argv)
    try:
        if args.action == "recover":
            summary = recover(args.archive, args.new_db)["counts"]
        else:
            with readonly(args.db) as db:
                if args.action == "lookup":
                    result = candidates(db, args.subject, args.year, args.term, args.number)
                else:
                    _require(not args.packet.is_symlink() and args.packet.stat().st_size < 2_000_000)
                    result = reconcile(db, strict_loads(args.packet.read_bytes()), args.packet_hash,
                                       args.paper, args.answer)
            if args.private_out:
                with _new_file(args.private_out) as stream:
                    stream.write(canonical(result))
            summary = result["counts"]
    except (OSError, sqlite3.Error, KeyError, ValueError, TypeError, RuntimeError, OverflowError):
        cli.exit(1, "HOLD: check private snapshot, official evidence, form and output location\n")
    print(json.dumps({"counts": summary, "delivery": "HOLD"}, sort_keys=True))


if __name__ == "__main__":
    main()
