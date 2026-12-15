"""Offline owner-only practice admission of pinned, previously checked C variants.

The trust pin is delivered independently by the operator, not taken from clients.
No public approval, live deployment, yearly set or replacement of earlier evidence.
"""
import argparse
from collections import Counter
from datetime import date
from pathlib import Path
import os

from . import c_mutation as cm
from .c_producer import _json, _raw, _save, _sha, canonical, digest, projection

POLICY = "personal_study_approved"
RIGHTS = "official-written-educational"
SCOPE = "owner-isolated"
FAIL = (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError, RecursionError, AttributeError)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def engine_pin(route):
    """Reproduce the per-family file fingerprint of c_mutation.run, never its batch hash."""
    def file_pin(module):
        return _raw(Path(module.__file__).read_bytes())
    shared = [cm.engine, cm.c_source, cm.c_workflow, cm.c_producer,
              cm.display_choices, cm.c_mutation_common, cm.c_mutation_families]
    deps = (route.module, *getattr(route.module, "VERSION_DEPS", ()))
    return digest([[file_pin(m) for m in shared], digest([file_pin(m) for m in deps]), file_pin(cm)])


def _asset(root, pin):
    require(_sha(pin), "bad-evidence-pin")
    return root / pin


def _read(root, pin):
    return cm._pin(_asset(root, pin), pin)


def _source(root, job, db):
    job = dict(job)
    require(job.pop("scope", None) == SCOPE and job.pop("rights", None) == RIGHTS
            and job.pop("uses", None) == ["E", "F"], "source-rights")
    for kind in ("ledger", "packet", "source"):
        job[kind] = str(_asset(root, job[kind + "_sha256"]))
    hold, header, slot, _, ledger, packet = cm._source(job, db)
    require(not hold and header["subject"] in {"power", "theory"} and slot["section"] == "A"
            and slot["points"] == [5], "unsupported-frame")
    return header, ledger, packet


def _attribution(draft):
    subject, year, term = draft["sitting"].split(":")
    name = {"theory": "理論", "power": "電力"}[subject]
    period = {"first": "上期", "second": "下期", "annual": ""}[term]
    return ("出典：一般財団法人電気技術者試験センター 第三種電気主任技術者試験 "
            f"{int(year)}年度{period} {name} 問{draft['row']['number']} を改変")


def _verify(root, run, src, route, hydro, resolver_pin):
    """Rebind the archived blind pass to its exact display and reopened explanation."""
    family, files = run["family"], run["files"]
    require(run["status"] == "candidate" and set(files) == cm._FILES
            and files["opened.json"] == files["candidate.private.json"]
            and run["metrics"]["verified"] == 1 and run["metrics"]["physical"] >= 1,
            "not-verified")
    opened, blind, plan_data, check_data = (
        _read(root, files[k + ".json"]) for k in ("opened", "blind", "plan", "machine-check"))
    draft, = _json(opened)
    visible, = _json(blind)
    require(projection([draft]) == blind and canonical([draft]) == opened, "display-mismatch")
    plan = _json(plan_data)
    origin = plan["officialSource"]
    job, header, ledger, packet = src[(family, draft["sitting"], draft["row"]["number"])]
    require(all(header[k] == draft[k] for k in header)
            and plan["family"] == family and plan["familyContract"] == route.protocol
            and draft["topic"] in route.topics
            and plan["version"] == run["version"] and plan["seed"] in job["seeds"]
            and plan["mutation"] == run["mutation"] == draft["change"]
            and draft["change"] in route.modes and draft["change"] in job["modes"]
            and digest(plan["reviewedInput"]) == digest(job["spec"])
            and origin == dict(paper=draft["source_paper"], occurrence=draft["occurrence"],
                               sitting=draft["sitting"], number=job["number"], section="A",
                               points=[5], skill=draft["skill"], topic=draft["topic"],
                               ruleHash=draft["source"]["rule"]), "mapping-mismatch")
    part, = draft["row"]["parts"]
    require(not draft["row"]["solution_figure"] and draft["row"]["stem"].strip()
            and draft["row"]["figure"] and draft["plan"]["dependencies"] == [[]]
            and draft["plan"]["difficulty"] == "uncalibrated" and part["points"] == 5
            and len(part["choices"]) == len({digest([c["text"], c["math"], c["cells"]])
                                               for c in part["choices"]}) == 5, "standalone-display")
    # The earlier independently computed observation is reusable only with the
    # identical solver fingerprint AND identical immutable display / opened bytes.
    receipt = _json(check_data)
    check = receipt["check"]
    key = part["correct"]
    require(receipt["schema"] == "c-display-check-v1" and receipt["openedMatch"] is True
            and receipt["opened_sha256"] == _raw(opened) and receipt["blind_sha256"] == _raw(blind)
            and type(key) is int and 1 <= key <= 5 and check["unique"] is True
            and type(check["choice"]) is int and key == check["choice"]
            and digest(check["option_verdicts"]) == digest([key == i for i in range(1, 6)])
            and len(check["judgements"]) == 5 and draft["plan"]["units"] == [check["unit"]],
            "blind-evidence")
    flags = cm.c_workflow._preflight(draft, ledger, packet)
    require(flags == run["editorial_flags"], "editorial-drift")
    extra = {}
    if family == "hydro":
        from . import c_personal_hydro
        require(flags == ["W_NONSINGLE_REVIEW"], "editorial-warning")
        require(resolver_pin == _raw(Path(c_personal_hydro.__file__).read_bytes()),
                "hydro-resolver-changed")
        proof = c_personal_hydro.verify_hydro(visible, part)
        resolution = hydro[run["job"]]
        require(resolution["ok"] is True and resolution["draft_sha256"] == digest(draft)
                and resolution["proof_sha256"] == digest(proof), "hydro-unresolved")
        extra = dict(resolved=flags, proofSha=digest(proof),
                     resolverSha=resolver_pin)
    else:
        require(not flags and run["metrics"]["preflight"] == 1, "editorial-warning")
        route.module.verify_opened(visible, check, part)
    evidence = dict(sourceSha=job["source_sha256"], ruleSha=draft["source"]["rule"],
                    paperSha=draft["source_paper"], packetSha=job["packet_sha256"],
                    ledgerSha=job["ledger_sha256"], mappingSha=digest(job["spec"]),
                    explanationSha=digest([part["lines"], part["rationales"]]),
                    keySha=digest(key), contentId=draft["id"], revision=draft["revision"],
                    artifacts=files, engineSha=run["version"], **extra)
    return draft, evidence, cm.display_identity(blind, "")


def _review(record, route, samples, runs):
    family, key = record["family"], record["job"]
    scope = samples["families"][family]
    require(samples["schema"] == "owner-sample-audit-v1" and scope["state"] == "pass"
            and scope["module_sha256"] == _raw(Path(route.module.__file__).read_bytes())
            and record["mutation"] in scope["modes"] and key not in scope["exclude"]
            and any(i in runs and runs[i]["family"] == family and runs[i]["mutation"] == record["mutation"]
                    and runs[i]["version"] == record["version"] and i not in scope["exclude"]
                    for i in scope["reviewed"]), "family-review")
    return digest(scope)


def build(inputs, pin, database, dest):
    """Only the offline owner's invocation supplies root of trust and output directory."""
    cm._private_dir(inputs)
    trust = _json(cm._pin(inputs / "trust.json", pin))
    require(trust["schema"] == "c-bank-authority-v1" and trust["scope"] == SCOPE
            and trust["rights"] == RIGHTS and trust["uses"] == ["E", "F"]
            and date.fromisoformat(trust["reviewed"]).isoformat() == trust["reviewed"]
            and isinstance(trust["revoked"], list) and all(_sha(h) for h in trust["revoked"]),
            "authority")
    policy_pin = _raw(Path(__file__).read_bytes())
    require(trust["policySha"] == policy_pin, "policy-changed")
    runs, src, versions, checks, holds = {}, {}, {}, {}, []
    with cm.c_source.readonly(database) as db:
        for job in trust["sources"]:
            k = job["family"], job["sitting"], job["number"]
            require(k not in src, "source-collision")
            try:
                src[k] = (job, *_source(inputs, job, db))
            except FAIL:
                src[k] = None
    for run in trust["candidates"]:
        require(_sha(run["job"]) and run["job"] not in runs, "duplicate-job")
        runs[run["job"]] = run
    samples = _json(_read(inputs, trust["sampleSha"]))
    try:
        hydro = _json(_read(inputs, trust["hydroSha"]))
    except FAIL:
        hydro = {}
    approved, decisions, seen, active, counters = [], [], {}, {}, Counter()
    for key, r in sorted(runs.items()):
        name = r["family"]
        try:
            reason = "engine-mismatch"
            route = cm.family(name)
            if name not in versions:
                versions[name] = engine_pin(route)
            require(versions[name] == r["version"], reason)
            reason = "source-display-or-check"
            draft, bindings, identity = _verify(inputs, r, src, route, hydro, trust.get("resolverSha"))
            checks[key] = identity
            counters[name, "machine"] += 1
            reason = "revoked"
            require(digest(draft) not in trust["revoked"] and key not in trust["revoked"], reason)
            reason = "family-review"
            sample_pin = _review(r, route, samples, runs)
            if identity in seen:
                holds.append(dict(job=key, family=name, reason="duplicate-display", duplicateOf=seen[identity]))
                continue
            # Different distractors can yield different displays for the same
            # variant. Never grant two active payloads to one logical item.
            if draft["id"] in active:
                holds.append(dict(job=key, family=name, reason="same-variant-id",
                                  duplicateOf=active[draft["id"]]))
                continue
            approval = dict(policy=POLICY, version=1, scope=SCOPE, state="active", family=name,
                            uses=["E", "F"], subject=draft["subject"], sitting=draft["sitting"],
                            reviewed=trust["reviewed"], rights=RIGHTS, difficulty="uncalibrated",
                            practiceApproved=True, attribution=_attribution(draft), packageSha=digest(draft))
            evidence = dict(job=key, admission=approval, sampleSha=sample_pin, authoritySha=pin,
                            policySha=policy_pin,
                            reason="verified-display+teaching+owner-rights+independent-practice",
                            displayIdentity=identity, **bindings)
            approved.append(dict(draft=draft, approval=dict(approval, evidenceSha=digest(evidence))))
            decisions.append(evidence)
            seen[identity] = active[draft["id"]] = key
            counters[name, "approved"] += 1
        except FAIL:
            holds.append(dict(job=key, family=name, reason=reason))
    # New immutable output directory per decision epoch; never edit previous admissions.
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    cm._private_dir(dest)
    counts = dict(candidates=len(runs), mechanical=len(checks), distinct=len(set(checks.values())),
                  approved=len(approved), byFamily={f: dict(machine=counters[f, "machine"],
                              approved=counters[f, "approved"]) for f in sorted(versions)},
                  holds=dict(Counter(h["reason"] for h in holds)))
    for stem, value in (("evidence", decisions), ("holds", holds), ("summary", counts),
                        ("approved", approved)):
        _save(dest / (stem + ".json"), canonical(value))
    _save(dest / "approved.sha256", (digest(approved)+"  approved.json\n").encode())
    return counts


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "database", "destination"):
        p.add_argument(name, type=Path)
    p.add_argument("--authority-pin", required=True)
    args = p.parse_args()
    print(canonical(build(args.inputs, args.authority_pin, args.database, args.destination)).decode())
