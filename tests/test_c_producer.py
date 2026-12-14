"""Synthetic C contract fixtures only. No material or authority credentials."""
from pathlib import Path
import json

import pytest

from denken3.c_producer import (CHECKS, _json, _raw, assemble, canonical, digest,
                                 projection, reconcile)


def draft(subject="theory", lower=False):
    online = Path(__file__).resolve().parents[1] / "online"
    rules = (json.loads((online / "theory-shape.json").read_bytes()) if subject == "theory"
             else json.loads((online / "completion-shapes.json").read_bytes())[subject])
    if lower:
        rules.update(year=2024, term="second", sitting=f"{subject}:2024:second")
        rules["profile"].update(id=subject+"-fixture-lower", session="2025-03-23")
    name, profile = rules["sitting"], rules["profile"]
    day = profile["legal_reference_day"]
    topic = {"theory": "静電気", "power": "水力発電", "law": "電気施設管理"}[subject]
    ledger = dict(rules=rules, sitting=name, delivery="HOLD", method="written",
                  rules_hash=digest(rules), db_sha256=digest("db"), paper_sha256=digest(["paper", name]),
                  answer_sha256=digest(["answers", name]), slots=[])
    transcript = dict(sitting=name, rules=rules, rules_hash=digest(rules), key_pages=[1],
                      paper_sha256=ledger["paper_sha256"], answer_sha256=ledger["answer_sha256"],
                      catalog=ledger["db_sha256"], corrections="none-found-in-listing", rows=[])
    opened = []
    for slot in rules["slots"]:
        n, pts = int(slot["number"]), slot["points"]
        ident = f"fixture-{name}-{n}"
        indexes = [(n+i) % 5+1 for i in range(len(pts))]
        ref = dict(item=digest(ident), revision=1, ordinal=1, hash=digest([ident, "body"]))
        entry = dict(**ref, occurrence_hash=digest([ident, 1]), topic=topic, section=slot["section"], number=n)
        ledger["slots"].append(dict(slot, number=n, paper_pages=[n], delivery="HOLD",
                                    status="position-only", candidates=[entry]))
        transcript["rows"].append(dict(slot, positions=indexes, paper_pages=[n]))
        src = dict(rule=digest(rules), catalog=ledger["db_sha256"], answers=ledger["answer_sha256"],
                   pages=[n], day=day, answerPage=1, official=indexes, printed=indexes,
                   permutation=[list(range(1, 6)) for _ in pts], comparison="all-options-reviewed",
                   paperRender=digest([ident, "view"]), keyRender=digest("key-view"), ref=ref,
                   lawStatus="equipment-only" if day else "n/a")
        plan = dict(reason="synthetic", method="fixture", conditions="synthetic",
                    diagram="none", difficulty="uncalibrated", secondary=[], units=["test"]*len(pts),
                    rounding=["test"]*len(pts), dependencies=[list(range(1, i+1)) for i in range(len(pts))])
        parts = []
        for i, points in enumerate(pts):
            p = dict(number="" if slot["section"] == "A" else ("(a)", "(b)")[i],
                     columns=[], points=points, prompt="操作確認用", formula="",
                     choices=[dict(id=f"c{k}", text=text, math="", cells=[])
                              for k, text in enumerate("甲乙丙丁戊", 1)],
                     correct=(n+i+2) % 5+1, lines=["合成表示の確認"], rationales=["表示テスト"]*5)
            if day:
                p["teaching"] = dict(basis="合成", referenceDay=day, afterIdea=False, mathml=[])
            parts.append(p)
        row = dict(number=n, stem="合成・配信不可", figure="", solution_figure="", parts=parts)
        opened.append(dict(id=ident, subject=subject, sitting=name, day=day, row=row,
                           source_paper=ledger["paper_sha256"], occurrence=entry["occurrence_hash"],
                           change="condition", topic=f"{subject}:{topic}", skill="合成", revision=1,
                           author="fixture-author", plan=plan, source=src))
    ledger["packet_hash"] = digest(transcript)
    for slot in ledger["slots"]:
        slot["editorial_pin"] = digest([ledger["packet_hash"], slot["number"], slot["candidates"]])
    return opened, ledger, transcript


def fixture(opened, ledger, transcript):
    # Simulated receipts for shape/negative tests only. Never an independent review.
    blind, full = projection(opened), canonical(opened)
    pre = dict(reviewer="synthetic", blindSha256=_raw(blind), indexOrigin=1, byId={})
    post = dict(reviewer="synthetic", openedSha256=_raw(full), byId={})
    name, profile = ledger["sitting"], ledger["rules"]["profile"]
    for q, seen in zip(opened, _json(blind), strict=True):
        parts = []
        for p, visible in zip(q["row"]["parts"], seen["row"]["parts"], strict=True):
            key = p["correct"]
            parts.append(dict(unique=True, visiblePartSha256=digest(visible), choice=key, method="fixture",
                              judgements=["synthetic"]*5, option_verdicts=[key == j for j in range(1, 6)]))
        pre["byId"][q["id"]] = dict(blindHash=digest(seen), figHash=_raw(q["row"]["figure"].encode()),
                                     parts=parts, indices=[p["choice"] for p in parts], holds=[])
        post["byId"][q["id"]] = dict(openedHash=digest(q), visibleHash=digest(seen),
                                      sourcePages=q["source"]["pages"], checks=sorted(CHECKS),
                                      originalOptionsMapping=q["source"]["permutation"],
                                      sourceQuestionURL=profile["paper_url"], sourceAnswerURL=profile["answers_url"],
                                      optionsChecked=5*len(parts), holds=[], verdict="MATCH")
    post["blindReceiptSha256"] = digest(pre)
    return ({name: canonical(ledger), name+".packet": canonical(transcript)},
            dict(opened=full, blind=blind, preopen=canonical(pre), postopen=canonical(post)))


def run(root, ledgers, files):
    pins = {k: _raw(v) for k, v in (ledgers | files).items()}
    return reconcile(ledgers, files, pins, root)


@pytest.mark.parametrize("subject,lower", [("theory", False), ("theory", True), ("power", False), ("law", False)])
def test_candidate_only(tmp_path, subject, lower):
    data = draft(subject, lower)
    ledgers, files = fixture(*data)
    assert not any(k in files["blind"] for k in (b"solution", b"correct", b"lines", b"source_paper"))
    keys = run(tmp_path, ledgers, files)
    assert run(tmp_path, ledgers, files) == keys
    pkg = assemble(tmp_path, keys, 1)
    assert pkg == assemble(tmp_path, list(reversed(keys)), 1)
    assert "receipt" not in pkg and "rights" not in pkg and "approval" not in pkg
    for invalid in [keys[:-1], keys + [keys[0]]]:
        with pytest.raises(ValueError):
            assemble(tmp_path, invalid, 2)
    (tmp_path / "evidence" / _raw(files["preopen"])).write_bytes(b"{}")
    with pytest.raises(ValueError):
        assemble(tmp_path, keys, 2)


@pytest.mark.parametrize("case", ["duplicate-label", "equivalent-label", "missing-label", "points", "self",
                                  "unproved-law", "source-revision", "phase", "change", "incomplete-B",
                                  "absent-rounding", "forward-reference", "wrong-day", "mapping", "unmatched-key",
                                  "missing-figure", "answer-bool", "competing", "blank-rationale"])
def test_reject_even_if_receipts_recomputed(tmp_path, case):
    opened, ledger, paper = draft("law")
    a, b = opened[0], opened[-1]
    p = a["row"]["parts"][0]
    if case == "duplicate-label":
        p["choices"][0]["text"] = p["choices"][1]["text"]
    elif case == "equivalent-label":
        for c, label in zip(p["choices"], ("1", "2", "2.0", "3", "4"), strict=True):
            c["text"] = label
    elif case == "missing-label":
        p["choices"].pop()
    elif case == "points":
        p["points"] += 1
    elif case == "self":
        a["author"] = "synthetic"
    elif case == "unproved-law":
        a["change"] = "law"
    elif case == "source-revision":
        a["source"]["ref"]["revision"] = 8
    elif case == "phase":
        a["sitting"] = "theory:2000:second"
    elif case == "change":
        a["change"] = "order-only"
    elif case == "incomplete-B":
        b["row"]["parts"].pop()
    elif case == "absent-rounding":
        b["plan"]["rounding"].pop()
    elif case == "forward-reference":
        b["plan"]["dependencies"] = [[2], []]
    elif case == "wrong-day":
        p["teaching"]["referenceDay"] = "2021-04-01"
    elif case == "mapping":
        a["source"]["permutation"] = [[2, 1, 3, 4, 5]]
    elif case == "unmatched-key":
        a["source"].update(official=[5], printed=[5])
    elif case == "missing-figure":
        a["plan"]["diagram"] = "reviewed"
    elif case == "answer-bool":
        p["correct"] = True
    elif case == "competing":
        ledger["slots"][0]["status"] = "competing"
    elif case == "blank-rationale":
        p["rationales"][-1] = ""
    with pytest.raises((ValueError, KeyError)):
        run(tmp_path, *fixture(opened, ledger, paper))
    assert not list(tmp_path.iterdir())


def test_stale_proof_and_version_conflict(tmp_path):
    data = draft()
    ledgers, files = fixture(*data)
    first = run(tmp_path, ledgers, files)
    data[0][0]["row"]["parts"][0]["lines"] = ["更新"]
    _, revised = fixture(*data)
    with pytest.raises(ValueError):
        run(tmp_path, ledgers, dict(files, opened=revised["opened"]))
    with pytest.raises(ValueError):
        run(tmp_path, ledgers, revised)
    assert first == run(tmp_path, ledgers, files)


def test_official_gap_not_fabricated_catalog_entry(tmp_path):
    opened, ledger, paper = draft()
    q, slot = opened[0], ledger["slots"][0]
    slot.update(candidates=[], status="official-overlay", visual={"kind": "text"},
                editorial_pin=digest([ledger["packet_hash"], 1, []]))
    q["occurrence"] = slot["editorial_pin"]
    q["source"].update(ref=None, topicReason="synthetic", printed=[], permutation=[])
    assert len(run(tmp_path, *fixture([q], ledger, paper))) == 1
    slot["visual"] = None
    with pytest.raises(ValueError):
        run(tmp_path, *fixture([q], ledger, paper))
