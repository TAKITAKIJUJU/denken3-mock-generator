"""Integration tests bridging Registry approvals, Ed25519 release trust, and Miniflare Schema 2."""

from datetime import date
from hashlib import sha256
import json
import os
import signal
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap

import pytest

from denken3.audit import BlindResponse, audit_key
from denken3.knowledge.logic import Signature
from denken3.knowledge.models import Atom, Evidence, Period, ProblemReview, Recipe, Ref, Review
from denken3.knowledge.workflow import Registry, artifact, recipe_sha256
from denken3.models import canonical, digest
from denken3.schema2_release import RELEASE_PURPOSE, build_signed_catalog
from denken3.session_ledger import Sitting
from denken3.theory.fixed import ACTIVE_REVISION, RULES_V4, order_for, prepare
from denken3.theory.generate import signature_for
from denken3.theory.release import load_items
from denken3.verify import verify

ROOT = Path(__file__).resolve().parents[1]
DAY = date(2025, 8, 31)
YES = {"op": "truth", "value": "TRUE"}


def _make_ed25519_pair(tmp_path, prefix="test"):
    private = tmp_path / f"{prefix}-private.pem"
    public = tmp_path / f"{prefix}-public.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", private], check=True)
    subprocess.run(["openssl", "pkey", "-in", private, "-pubout", "-out", public], check=True)
    return private, public


def _sign_statement(tmp_path, private_pem, statement, name="sig.bin"):
    stmt_path = tmp_path / f"{name}.json"
    sig_path = tmp_path / name
    stmt_path.write_bytes(canonical(statement))
    subprocess.run(
        ["openssl", "pkeyutl", "-sign", "-inkey", private_pem, "-rawin", "-in", stmt_path, "-out", sig_path],
        check=True,
    )
    return sig_path.read_bytes().hex()


def _build_approved_theory_registry(tmp_path):
    staged = tmp_path / "r4"
    prepare(staged, revision=ACTIVE_REVISION)
    items = load_items(staged)
    order = order_for(RULES_V4)
    rules_dict = RULES_V4.model_dump()

    registry = Registry(tmp_path / "registry.sqlite3")
    raw = b"<!doctype html><html>isolated official source fixture</html>"
    evidence = Ref(id="source", revision=1)
    registry.register_evidence(
        evidence,
        Evidence(
            origin="ministry-html",
            title="Integration source fixture",
            sha256=sha256(raw).hexdigest(),
            retrieved_on=DAY,
            url="https://www.meti.go.jp/isolated-fixture.html",
        ),
        content=raw,
    )
    templates = {key: Ref(id=key, revision=1) for key in ("exam-html", "quality-gates", "logic-verifier")}
    for key, ref in templates.items():
        registry.register_artifact(ref, artifact(key))

    atom_first = Ref(id="atom-first", revision=1)
    atom_rest = Ref(id="atom-rest", revision=1)
    for atom_ref in (atom_first, atom_rest):
        sha = registry.register_atom(
            atom_ref,
            Atom(
                origin="authored",
                author="Fixture author",
                effective=Period(start=DAY),
                citations=[{"evidence": evidence, "locator": f"clause-{atom_ref.id}"}],
                signature=Signature(),
                exception_status="verified_none",
                rule={"type": "numeric_rule", "description": "Fixture proposition", "proposition": YES},
            ),
        )
        registry.review(
            atom_ref,
            Review(
                decision="pass",
                reviewer="Independent reviewer",
                subject_sha256=sha,
                evidence="Independent specialist knowledge check",
            ),
        )

    references = {name: Ref(id=f"candidate-{name}", revision=1) for name in order}
    for idx, name in enumerate(order):
        recipe_ref = Ref(id=f"recipe-{name}", revision=1)
        registry.register_recipe(
            recipe_ref,
            Recipe(
                implementation=name,
                implementation_sha256=recipe_sha256(name),
                author="Fixture author",
                scope="Schema 2 integration fixture",
                signature=Signature(numbers=signature_for(name)),
                input_constraints=[YES],
                knowledge=[atom_first if idx == 0 else atom_rest],
                template=templates["exam-html"],
                verifiers=[templates["quality-gates"], templates["logic-verifier"]],
            ),
        )
        item = items[name]
        report, rebuilt = registry.generate(
            references[name],
            recipe_ref,
            seed=item.seed,
            knowledge_date=DAY,
            rules=RULES_V4,
            presentation_revision=ACTIVE_REVISION,
        )
        assert rebuilt == item
        result = verify(item, rules_dict)
        registry.review(
            references[name],
            ProblemReview(
                reviewer="Independent specialist",
                evidence="Specialist body & figure fixture approval",
                subject_sha256=report["candidate_sha256"],
                decision="pass",
                method="human_specialist",
                explanation_evidence="Specialist explanation fixture approval",
                scoring_evidence="Specialist scoring fixture approval",
                independent_answer=BlindResponse(
                    question=digest(item.model_dump(mode="json")),
                    audit_input_hash=audit_key(result["hashes"]),
                    independent_answer=[
                        next(pos for pos, choice in enumerate(part.choices, 1) if choice.id == part.answer)
                        for part in item.parts
                    ],
                    reasoning="Independent specialist check.",
                    defects=[],
                    confidence="high",
                ),
            ),
        )
    return registry, items, order, references, atom_first


def _full_rights(order):
    comps = ("body", "figures", "explanation", "scoring")
    return {
        name: {
            comp: {"decision": "approved", "evidence": f"test-only isolated rights clearance ({comp})"}
            for comp in comps
        }
        for name in order
    }


def _run_node(script, payload):
    assert shutil.which("node"), "node is required"
    assert (ROOT / "online/node_modules/miniflare").is_dir(), "online/node_modules/miniflare is required"
    # Miniflare's D1/R2 proxy client stalls when the entry point is `node -e`
    # (an inline script); run the script as a real module file instead.
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", prefix="schema2-", dir=ROOT / "online",
                                     delete=False, encoding="utf-8") as handle:
        handle.write(textwrap.dedent(script))
        entry = Path(handle.name)
    try:
        proc = subprocess.Popen(
            ["node", str(entry)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            cwd=ROOT / "online",
        )
        try:
            stdout, stderr = proc.communicate(json.dumps(payload), timeout=240)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.communicate()
            raise
        res = subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)
    finally:
        entry.unlink(missing_ok=True)
    assert res.returncode == 0, f"node failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    return json.loads(res.stdout)


def test_python_and_node_canonical_bytes_match():
    payload = {
        "schema": 2,
        "z": [1, 2, {"b": "日本語テスト", "a": True, "n": None}],
        "a": {"inner": 0, "empty": [], "10": -1, "2": 9007199254740991,
              "𐀀": "e\u0301", "Ａ": "改行\n\x00\t\\\""},
    }
    py_bytes = canonical(payload)
    py_hash = digest(payload)
    out = _run_node(
        """
        import fs from "node:fs";
        import {canonicalBytes, fingerprint} from "./contracts.mjs";
        const data = JSON.parse(fs.readFileSync(0, "utf8"));
        const bytes = canonicalBytes(data);
        const hash = await fingerprint(data);
        console.log(JSON.stringify({hex: Buffer.from(bytes).toString("hex"), hash}));
        """,
        payload,
    )
    assert out["hex"] == py_bytes.hex()
    assert out["hash"] == py_hash


def test_signed_schema2_release_end_to_end_and_refusals(tmp_path, monkeypatch):
    from denken3.exam_session import THEORY

    registry, items, order, references, atom_first = _build_approved_theory_registry(tmp_path)
    priv_pem, pub_pem = _make_ed25519_pair(tmp_path, "release")
    _, wrong_pub = _make_ed25519_pair(tmp_path, "wrong")
    pub_text = pub_pem.read_text()
    wrong_pub_text = wrong_pub.read_text()

    sitting = Sitting(year=2025, term="first", profile=THEORY)
    items_with_refs = [(items[name], references[name]) for name in order]
    rights = _full_rights(order)
    rules_dict = RULES_V4.model_dump()

    # A clearance must address a specific preview, never the next revision by default.
    _, preview, _, _ = build_signed_catalog(
        registry, sitting, items_with_refs, rules_dict, {}, label="preview", note="", require_all_approved=False)
    for name, key in zip(order, preview["courses"][0]["keys"], strict=True):
        m = preview["members"][key]
        assert m["state"] == "HOLD"
        for component, record in rights[name].items():
            record.update(target=key, version=m["versions"][component], sourceHash=m["audit"]["localHashes"][component])
    from copy import deepcopy
    for invalid in ({"evidence": None}, {"evidence": "  "}, {"evidence": "publication rights unconfirmed"},
                    {"target": "a"*64}, {"version": "b"*64}, {"sourceHash": "c"*64}):
        broken = deepcopy(rights)
        broken[order[0]]["body"].update(invalid)
        with pytest.raises(ValueError, match="HOLD"):
            build_signed_catalog(registry, sitting, items_with_refs, rules_dict, broken, label="test", note="")
    with pytest.raises(ValueError, match="routes"):
        build_signed_catalog(registry, sitting, items_with_refs[::-1], rules_dict, rights, label="test", note="")
    with pytest.raises(ValueError, match="extra members"):
        build_signed_catalog(registry, sitting, items_with_refs, rules_dict, rights, label="test", note="",
                             extra_members=preview["members"])
    # 1. Missing or wrong DENKEN3_RELEASE_TRUST must refuse signing verification.
    _, unsigned_cat, statement, _ = build_signed_catalog(
        registry, sitting, items_with_refs, rules_dict, rights,
        label="理論 署名模試", note="隔離署名検証用",
    )
    sig = _sign_statement(tmp_path, priv_pem, statement, "good.sig")
    monkeypatch.delenv("DENKEN3_RELEASE_TRUST", raising=False)
    with pytest.raises(ValueError, match="trust key"):
        build_signed_catalog(
            registry, sitting, items_with_refs, rules_dict, rights,
            label="理論 署名模試", note="隔離署名検証用", signature=sig,
        )
    monkeypatch.setenv("DENKEN3_RELEASE_TRUST", str(wrong_pub))
    with pytest.raises(ValueError, match="signature"):
        build_signed_catalog(
            registry, sitting, items_with_refs, rules_dict, rights,
            label="理論 署名模試", note="隔離署名検証用", signature=sig,
        )

    # 2. Missing publication rights on any single component must fail closed.
    bad_rights = deepcopy(rights)
    bad_rights[order[0]]["explanation"] = {"decision": "unknown", "evidence": "unconfirmed"}
    with pytest.raises(ValueError, match="HOLD"):
        build_signed_catalog(
            registry, sitting, items_with_refs, rules_dict, bad_rights,
            label="理論 署名模試", note="隔離署名検証用",
        )

    # 3. Law-dependent sitting without legal_reference_day must be placed on HOLD.
    from denken3.law_fixed import PROFILE as LAW_PROFILE
    law_sitting = Sitting(year=2025, term="first", profile=LAW_PROFILE)
    with pytest.raises(ValueError, match="HOLD"):
        build_signed_catalog(
            registry, law_sitting, items_with_refs[:13], rules_dict, rights,
            label="法規 基準日欠落", note="HOLD検証",
        )

    # 4. Build valid signed Schema 2 package and test in real Miniflare (workerd + D1 + R2).
    monkeypatch.setenv("DENKEN3_RELEASE_TRUST", str(pub_pem))
    r2_dir = tmp_path / "r2-good"
    cat_hash, signed_cat, _, _ = build_signed_catalog(
        registry, sitting, items_with_refs, rules_dict, rights,
        label="理論 署名模試", note="隔離署名検証用", signature=sig, out_dir=r2_dir,
    )
    assert signed_cat["release"] == {"purpose": RELEASE_PURPOSE, "signature": sig}

    # A structurally incomplete or cross-candidate event cannot stand in for a review.
    from denken3.schema2_release import build_member
    with registry.transaction() as db:
        ref = references[order[0]]
        where = "WHERE id=? AND revision=? AND to_status='approved'"
        original, = db.execute("SELECT payload FROM events " + where, ref.key()).fetchone()
        unrelated, = db.execute("SELECT payload FROM events " + where, references[order[1]].key()).fetchone()
        broken = json.loads(original)
        del broken["scoring_evidence"]
        for payload in (json.dumps(broken), unrelated):
            db.execute("UPDATE events SET payload=? " + where, (payload, *ref.key()))
            _, m, _, _ = build_member(registry, db, items[order[0]], rules_dict, ref,
                                      sitting.rules()["slots"][0], sitting.rules(), rights[order[0]])
            assert m["state"] == "HOLD"
        db.execute("UPDATE events SET payload=? " + where, (original, *ref.key()))

    # Build a post-revocation re-signed catalog where atom_first is revoked (slot 0 becomes stale).
    registry.revoke(atom_first, "Test fixture evidence superseded")
    assert registry.approval_status(references[order[0]]) == "stale"
    assert registry.approval_status(references[order[1]]) == "approved"
    _, unsigned_revoked, revoked_stmt, _ = build_signed_catalog(
        registry, sitting, items_with_refs, rules_dict, rights,
        label="理論 署名模試", note="隔離署名検証用", require_all_approved=False,
    )
    assert unsigned_revoked["members"][unsigned_revoked["courses"][0]["keys"][0]]["state"] == "stale"
    revoked_sig = _sign_statement(tmp_path, priv_pem, revoked_stmt, "revoked.sig")
    r2_revoked = tmp_path / "r2-revoked"
    revoked_hash, _, _, _ = build_signed_catalog(
        registry, sitting, items_with_refs, rules_dict, rights,
        label="理論 署名模試", note="隔離署名検証用",
        signature=revoked_sig, out_dir=r2_revoked, require_all_approved=False,
    )

    # Build a tampered signature catalog (same objects, flipped signature byte).
    tampered_cat = json.loads(json.dumps(signed_cat))
    tampered_cat["release"]["signature"] = ("0" if sig[0] != "0" else "1") + sig[1:]
    tampered_hash = digest(tampered_cat)
    (r2_dir / "objects" / tampered_hash).write_bytes(canonical(tampered_cat))

    # Build answers for both optional B routes (question 17 & question 18 -> both 100/100).
    answers_17 = {}
    answers_18 = {}
    for pos, name in enumerate(order, 1):
        for j, part in enumerate(items[name].parts, 1):
            ans = str(next(i for i, c in enumerate(part.choices, 1) if c.id == part.answer))
            if pos != 18:
                answers_17[f"{pos}.{j}"] = ans
            if pos != 17:
                answers_18[f"{pos}.{j}"] = ans

    result = _run_node(
        """
        import assert from "node:assert/strict";
        import fs from "node:fs";
        import {runtime} from "./test-runtime.mjs";

        const cfg = JSON.parse(fs.readFileSync(0, "utf8"));
        const r = await runtime("", "", false, {releaseTrust: cfg.pubPem});
        try {
          // Synthetic Schema 2 catalog must be rejected when RELEASE_TRUST is configured.
          const synth = await r.paper(1);
          await r.replace(synth);
          const synthCookie = (await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
          const synthCourses = await (await r.request("/api/courses", undefined, {cookie: synthCookie})).json();
          assert.equal(synthCourses.courses.length, 0);
          assert.equal((await r.request("/api/plans", {index: 0, request: "synth-blocked-0001"}, {cookie: synthCookie})).status, 409);

          // Tampered signature must be rejected.
          await r.replace(cfg.tamperedHash, {objectDir: cfg.r2Objects});
          assert.equal((await r.request("/api/plans", {index: 0, request: "tamper-blocked-0001"}, {cookie: synthCookie})).status, 409);

          // Missing RELEASE_TRUST on a signed catalog must also be rejected.
          await r.replace(cfg.catHash, {releaseTrust: undefined, objectDir: cfg.r2Objects});
          assert.equal((await r.request("/api/plans", {index: 0, request: "no-trust-blocked-0001"}, {cookie: synthCookie})).status, 409);

          // Valid signed catalog + matching RELEASE_TRUST succeeds end-to-end on both B routes.
          await r.replace(cfg.catHash, {releaseTrust: cfg.pubPem, objectDir: cfg.r2Objects});
          const cookie = (await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
          const listing = await (await r.request("/api/courses", undefined, {cookie})).json();
          assert.equal(listing.courses.length, 1);

          const call = async (path, doc, expected = 200) => {
            const res = await r.request("/api/" + path, doc, {cookie});
            const body = await res.json();
            assert.equal(res.status, expected, path + " -> " + (body.error || res.status));
            return body;
          };

          const plan17 = await call("plans", {index: 0, request: "signed-plan-route-17-01"});
          const start17 = await call("start", {planId: plan17.planId, request: "signed-start-route-17-01"});
          await call("viewed", {id: start17.id, position: 1});
          await call("save", {id: start17.id, selected: "17", answers: cfg.answers17, flags: [], write_version: 0});
          const sub17 = await call("submit", {id: start17.id, selected: "17", answers: cfg.answers17, flags: [], write_version: 1});
          assert.equal(sub17.result.score, 100);

          const plan18 = await call("plans", {index: 0, request: "signed-plan-route-18-01"});
          const start18 = await call("start", {planId: plan18.planId, request: "signed-start-route-18-01"});
          const sub18 = await call("submit", {id: start18.id, selected: "18", answers: cfg.answers18, flags: [], write_version: 0});
          assert.equal(sub18.result.score, 100);

          // Wrong RELEASE_TRUST invalidates delivery while preserving past scores in history.
          await r.replace(cfg.catHash, {releaseTrust: cfg.wrongPubPem});
          const wrongHist = await call("history");
          assert.equal(wrongHist.history.length, 2);
          assert.equal(wrongHist.history[0].result.score, 100);
          assert.equal(wrongHist.history[0].available, false);
          assert.equal((await call("courses")).courses.length, 0);

          // Restore valid trust, create a pending plan, then revoke via Registry-signed catalog.
          await r.replace(cfg.catHash, {releaseTrust: cfg.pubPem});
          const pendingPlan = await call("plans", {index: 0, request: "pending-before-revoke-01"});
          await r.replace(cfg.revokedHash, {objectDir: cfg.revokedObjects});

          const expBefore = (await (await r.db()).prepare("SELECT count(*) n FROM question_exposures").first()).n;
          await call("start", {planId: pendingPlan.planId, request: "start-after-revoke-01"}, 409);
          const expAfter = (await (await r.db()).prepare("SELECT count(*) n FROM question_exposures").first()).n;
          assert.equal(expAfter, expBefore);

          await call("session", {id: start17.id}, 409);
          const afterRevokeHist = await call("history");
          assert.equal(afterRevokeHist.history.length, 2);
          assert(afterRevokeHist.history.every(h => h.result.score === 100 && h.available === false));

          const snap = JSON.parse((await (await r.db()).prepare("SELECT snapshot FROM attempts WHERE id=?").bind(start17.id).first()).snapshot);
          assert.equal(snap.parts.filter(p => p.status === "correct").length, 20);
          assert.equal(snap.parts.filter(p => p.status === "excluded").length, 2);

          console.log(JSON.stringify({score17: sub17.result.score, score18: sub18.result.score, exposures: expAfter}));
        } finally {
          await r.dispose();
        }
        """,
        {
            "pubPem": pub_text,
            "wrongPubPem": wrong_pub_text,
            "catHash": cat_hash,
            "tamperedHash": tampered_hash,
            "revokedHash": revoked_hash,
            "r2Objects": str(r2_dir / "objects"),
            "revokedObjects": str(r2_revoked / "objects"),
            "answers17": answers_17,
            "answers18": answers_18,
        },
    )
    assert result == {"score17": 100, "score18": 100, "exposures": 36}


def test_phase2_pool_registry_clearance_is_component_and_rule_bound(tmp_path, monkeypatch):
    from denken3.exam_session import THEORY
    from denken3.schema2_release import build_signed_pool_catalog

    registry, items, order, refs, _ = _build_approved_theory_registry(tmp_path)
    rules = RULES_V4.model_dump()
    sitting = Sitting(year=2025, term="first", profile=THEORY)
    pool = {"id":"fixture-signed-D","label":"隔離試験","note":"fixture",
            "constraints":{"maxTotalStages":100}}
    drill = {"id":"fixture-signed-E","label":"隔離部分演習","note":"fixture",
             "topics":[{"id":items[order[0]].topic,"label":"科目別"}]}
    records = [(items[n],refs[n],rules,{"level":"standard","skills":["isolated"],"stages":2}) for n in order]
    opts = dict(sitting=sitting,variable_pool=pool,drill_pool=drill)
    _, preview, _, _ = build_signed_pool_catalog(registry,pool_candidates=iter(records),
          pool_rights={},require_all_approved=False,**opts)
    assert all(m["state"] == "HOLD" for m in preview["members"].values())
    assert all(len(p["keys"]) == len(order) for p in preview["pools"])
    rights = _full_rights(order)
    for key, m in preview["members"].items():
        for c, r in rights[m["binding"]["meta"]["id"]].items():
            r.update(target=key,version=m["versions"][c],sourceHash=m["audit"]["localHashes"][c])
    _, _, stmt, _ = build_signed_pool_catalog(registry,pool_candidates=records,pool_rights=rights,**opts)
    priv, pub = _make_ed25519_pair(tmp_path,"phase2")
    monkeypatch.setenv("DENKEN3_RELEASE_TRUST",str(pub))
    sig = _sign_statement(tmp_path,priv,stmt,"phase2.sig")
    out = tmp_path / "pool"
    sha, _, _, _ = build_signed_pool_catalog(registry,pool_candidates=records,pool_rights=rights,
          signature=sig,out_dir=out,**opts)
    assert sha and (out/"objects"/sha).is_file()
    wrong = {**pool,"constraints":{"maxTotalStages":200}}
    with pytest.raises(ValueError,match="signature"):
        build_signed_pool_catalog(registry,pool_candidates=records,pool_rights=rights,
             signature=sig,**(opts|{"variable_pool":wrong}))
    with pytest.raises(ValueError,match="HOLD"):
        build_signed_pool_catalog(registry,pool_candidates=records,pool_rights=rights,
             **(opts|{"variable_pool":{**pool,"mode":"B"}}))
    # Real workerd, ephemeral D1/R2, test-only key. No exported exam material.
    payload = {"hash":sha,"out":str(out),"trust":pub.read_text()}
    result = _run_node("""
        import fs from "node:fs";
        import {runtime} from "./test-runtime.mjs";
        const input=JSON.parse(fs.readFileSync(0,"utf8"));
        const r=await runtime("","",false,{releaseTrust:input.trust});
        try {
          await r.replace(input.hash,{objectDir:input.out+"/objects"});
          const courses=await r.request("/api/courses");
          const cookie=courses.headers.get("set-cookie").split(";")[0];
          const doc=await courses.json();
          const p=await r.request("/api/plans",{poolId:"fixture-signed-D",seed:4,request:crypto.randomUUID()},{cookie});
          const pv=await p.json();
          const e=await r.request("/api/plans",{poolId:"fixture-signed-E",topic:"all",size:2,seed:4,request:crypto.randomUUID()},{cookie});
          const ev=await e.json();
          console.log(JSON.stringify({catalog:doc.variableMocks.length, d:p.status, max:pv.maximum,
            e:e.status, count:ev.count, hold:doc.hold}));
        } finally {await r.dispose();}
        """, payload)
    assert result == {"catalog":1,"d":200,"max":100,"e":200,"count":2,"hold":False}
