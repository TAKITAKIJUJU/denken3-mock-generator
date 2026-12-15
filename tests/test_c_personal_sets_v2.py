"""C29 intake tests: generated fixture PDFs, no real questions or admission records."""
from copy import deepcopy

import pymupdf
import pytest

from denken3 import c_personal_sets as ps
from denken3.c_producer import assemble, canonical, digest
from denken3.c_source import DATABASE
from test_c_producer import draft
from test_c_workflow import stage


def case(path, year, term, set_id="fixture", revision=1, wording="合成", subject="theory"):
    (path / "bundle").mkdir(parents=True)
    originals = path / "originals"
    originals.mkdir()
    items, ledger, packet = draft(subject)
    rules = ledger["rules"]
    name = f"{subject}:{year}:{term}"
    session = f"{year+1}-03-22" if term == "second" else f"{year}-09-06"
    source_day = f"{year}-04-01" if subject == "law" else None
    day = "2026-04-01" if subject == "law" else None
    rules.update(sitting=name, year=year, term=term)
    rules["profile"].update(id=f"{subject}-fixture", session=session,
                            paper_url="https://www.shiken.or.jp/testing/mock.pdf",
                            answers_url="https://www.shiken.or.jp/testing/mock-key.pdf",
                            legal_reference_day=source_day)
    hashes = []
    for label, count in (("synthetic questions", len(items)), ("synthetic key", 1)):
        with pymupdf.open() as pdf:
            for i in range(count):
                pdf.new_page().insert_text((72,72), f"{label} {year} page {i+1}")
            data = pdf.tobytes(no_new_id=True)
        h = ps._raw(data)
        (originals / h).write_bytes(data)
        hashes.append(h)
    for obj in (packet, ledger):
        obj.update(sitting=name, rules_hash=digest(rules), paper_sha256=hashes[0], answer_sha256=hashes[1])
    packet.update(schema="printed-c-1", method="written", session=session, acquired=session, catalog=DATABASE,
                  source_cutoff=source_day, rule_pages=[1],
                  schedule_url="https://www.shiken.or.jp/testing/schedule.pdf",
                  corrections_url="https://www.shiken.or.jp/testing/corr.pdf")
    ledger.update(packet_hash=digest(packet), db_sha256=DATABASE)
    for item, slot in zip(items, ledger["slots"], strict=True):
        slot["editorial_pin"] = digest([digest(packet), slot["number"], slot["candidates"]])
        item.update(sitting=name, source_paper=hashes[0], day=day)
        item["row"]["stem"] = wording
        item["source"].update(rule=digest(rules), answers=hashes[1], catalog=DATABASE, day=source_day,
                              lawStatus="equipment-only" if day else "n/a")
        if day:
            for part in item["row"]["parts"]:
                part["teaching"]["referenceDay"] = day
    req = stage(path / "bundle", (items, ledger, packet), selected=True)
    pkg = assemble(path / "bundle", req["proofs"], revision, set_id=set_id, transcript=req["transcript"])
    dec = dict(schema="personal-c-use-v2", scope=ps.USE, uses=["C"], state="active",
               difficulty="uncalibrated", terms=ps.TERMS, rights=ps.RIGHTS, assets="own-text-and-diagrams",
               reviewed="2026-12-15", notes="TEST ONLY", revision=revision, set_id=set_id,
               subject=subject, sitting=name, paperSha=hashes[0], answersSha=hashes[1],
               packageSha=digest(pkg), reviewedWarnings=[], errata="checked")
    frame = dict(ledgerSha=digest(ledger), packetSha=digest(packet), source_cutoff=source_day)
    if day:
        folder = path / "law-evidence"
        folder.mkdir()
        h = digest("fixture")
        (folder / h).write_bytes(canonical("fixture"))
        frame["targets"] = {day: dict(policySha=h, guideSha=h)}
        assessment = dict(schema="owner-c-law-reviewed-v2", packageSha=digest(pkg), sourceDay=source_day,
                          targetDay=day, reviewed=dec["reviewed"], author="a", reviewer="b",
                          policySha=h, guideSha=h, use="owner-isolated-C",
                          findings={str(i["row"]["number"]): dict(itemSha=digest(i), basis="fixture",
                          transition="fixture", applicability="fixture", exceptions="fixture",
                          refs=[h], options=[["fixture"]*5 for p in i["row"]["parts"]],
                          verdicts=[[k == p["correct"] for k in range(1,6)] for p in i["row"]["parts"]])
                          for i in pkg["items"]})
        dec["assessmentSha"] = digest(assessment)
        (folder / digest(assessment)).write_bytes(canonical(assessment))
    return dec, frame, pkg


def test_new_sittings_and_set_revisions(tmp_path):
    layouts = [(1998,"annual","one",1,"初版"),(2024,"first","one",1,"初版"),
               (2024,"first","two",1,"別セット"),(2024,"first","one",2,"訂正"),
               (2024,"first","three",1,"初版"),(2024,"first","one",1,"初版")]
    entries = [case(tmp_path / str(i), *t) for i,t in enumerate(layouts)]
    frames = {d["sitting"]: f for d,f,_ in entries}
    records, status = ps.select_generic([tmp_path / str(i) for i in range(len(entries))],
                                        dict(revoked=[], decisions=[e[0] for e in entries]),
                                        dict(frames=frames, editions=[]))
    assert len(records) == 4, status
    assert status["4"]["reason"] == "DUPLICATE_CONTENT"
    assert status["5"]["reason"] == "STALE_OR_SOURCE_CHANGED"
    for rec in records:
        assert rec["approval"]["version"] == 2


def test_law_dates_and_missing_proof(tmp_path):
    d, f, p = case(tmp_path / "legal", 2024, "second", subject="law")
    entry = ps.admit_generic(tmp_path / "legal", d, f)
    assert entry["approval"]["law"]["sourceDay"] == "2024-04-01"
    assert entry["approval"]["law"]["targetDay"] == "2026-04-01"
    for bad in ({**f, "targets": {}}, {**f, "source_cutoff": "2025-04-01"}):
        with pytest.raises(ps.Hold):
            ps.admit_generic(tmp_path / "legal", d, bad)
    with pytest.raises(ps.Hold, match="REVOKED"):
        ps.admit_generic(tmp_path / "legal", d, f, [d["assessmentSha"]])


def test_pin_withdrawal_and_permutation(tmp_path):
    root = tmp_path / "base"
    d, f, p = case(root, 2025, "first")
    m = deepcopy(p)
    m["set_id"] = "changed"
    m["items"][0]["id"] = "changed"
    m["items"][0]["row"]["parts"][0]["choices"].reverse()
    assert ps._content(p) == ps._content(m)
    with pytest.raises(ps.Hold):
        ps.admit_generic(root, {**d, "answersSha": digest("wrong")}, f)
    with pytest.raises(ps.Hold):
        ps.admit_generic(root, d, {**f, "ledgerSha": digest("wrong")})
    e = dict(sitting=d["sitting"], set_id=d["set_id"], revision=1, withdrawn=True,
             contentSha=ps._content(p), paperSha=d["paperSha"])
    records, status = ps.select_generic([root], dict(revoked=[], decisions=[d]),
                                        dict(frames={d["sitting"]: f}, editions=[e]))
    assert not records and status["0"]["reason"] == "REVOKED"


def test_invalid_iso_is_held_with_specific_reasons(tmp_path):
    root = tmp_path / "law"
    d, f, p = case(root, 2024, "second", subject="law")
    assert ps._iso("2024-02-29")
    assert not any(ps._iso(x) for x in ("2026-02-29", "2025-04-31", "2026-13-01", "", "20260401", None, 2026))

    def statuses(decision, frame):
        got, status = ps.select_generic([root], dict(revoked=[], decisions=[decision]),
                                        dict(frames={d["sitting"]: frame}, editions=[]))
        assert not got
        return status["0"]

    assert statuses({**d, "reviewed": "2026-02-29"}, f) == {"state": "HOLD", "reason": "REVIEW_DATE"}
    assert statuses(d, {**f, "source_cutoff": "2026-04-31"}) == {"state": "HOLD", "reason": "LAW_CUTOFF"}
    p["rules"]["profile"]["legal_reference_day"] = "2026-04-31"
    ident = digest([d["sitting"], d["set_id"], d["revision"]])
    (root / "bundle" / "pending" / ident).write_bytes(canonical(p))
    assert statuses({**d, "packageSha": digest(p)}, f) == {"state": "HOLD", "reason": "LAW_CUTOFF"}
    p["rules"]["profile"]["legal_reference_day"] = "2026-04-01"
    p["sourceDay"] = "2024-02-30"
    (root / "bundle" / "pending" / ident).write_bytes(canonical(p))
    assert statuses({**d, "packageSha": digest(p)}, f) == {"state": "HOLD", "reason": "LAW_CUTOFF"}
