"""Synthetic only: a CP-SAT witness is not difficulty evidence or permission to publish."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json

from hypothesis import example, given, settings, strategies as st
import pytest

from denken3.engine_foundation import mixed_assembly as assembly
from denken3.engine_foundation import unified_item as ui
from denken3.engine_foundation.solution_fingerprint import Trace
# Reuse Stage A's shape-valid synthetic stock and targets; no applied model, receipt
# or solver result is mocked by these builders.
from test_v25_form_guard import _bank, _targets, _force


SCOPE = "mixed-isolated-assembly"
ORIGINS = (ui.PAST, ui.ANNUAL, ui.ORIGINAL)


def _stock(n=3, subject="theory"):
    rows, shape = _bank(n, subject)
    width = len(rows)//n
    for idx, r in enumerate(rows):
        f, i = divmod(idx, width)
        origin = ORIGINS[(f+i) % 3]
        past = origin != ui.ORIGINAL
        rows[idx] = replace(r, mode=origin, native_status=ui.NATIVE_STATUS[origin],
                            source_id=f"{subject}:{2000+f}:first:{i+1}" if past else None,
                            source_version="fixture-edition" if past else None,
                            route=("revised-units",) if origin == ui.ANNUAL else ())
        shape[idx]["binding_sha256"] = rows[idx].binding_sha256
    return rows, shape, _targets(n, subject)


def _stamp(doc):
    raw = json.dumps(doc, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return raw, sha256(raw).hexdigest()


def _evidence(rows, notes, targets, fixed=2):
    # Input independent of production loader: deliberately no approval-minting API.
    ids = [dict(mode=r.mode, subject=r.subject, item_id=r.item_id, version=r.version,
                binding_sha256=r.binding_sha256) for r in rows]
    grants = {"schema":"mixed-use/v1", "scope":SCOPE,
              "rows":[{**rec,"status":"APPROVED"} for rec in ids]}
    revs = {"schema":"mixed-checkpoint-review/v1", "scope":SCOPE,
            "rows":[{**rec, "parts":[dict(ordinal=n, review="reviewed_present" if tr.checkpoints else "reviewed_none",
                trace_sha256=ui.digest_json(asdict(tr)),
                checkpoint_sha256=[ui.digest_json(asdict(cp)) for cp in tr.checkpoints])
                for n,tr in enumerate(r.traces,1)]} for rec,r in zip(ids,rows,strict=True)]}
    subject = rows[0].subject
    width = 18 if subject=="theory" else 17
    forms = []
    for f,t in enumerate(targets):
        group = rows[f*width:(f+1)*width]
        forms.append(dict(sitting=t.sitting, version=f"fixture-form-{f}-v1",
                          target_sha256=assembly.target_digest(t),
                          origins=dict(Counter(r.mode for r in group)),
                          fixed=([dict(key=r.stock.key,binding_sha256=r.binding_sha256)
                                 for r in group] if f < fixed else None)))
    return dict(usage=grants, checkpoint=revs, structure={"schema":"exam-shape/v1","rows":notes},
                plan={"schema":"mixed-assembly-plan/v1","subject":subject,"forms":forms},
                fixed={"schema":"mixed-fixed-portfolio/v1","subject":subject,"forms":[
                    {k:deepcopy(f[k]) for k in ("sitting","version","fixed")} for f in forms[:fixed]]})


def _pack(evidence):
    kwargs = {}
    for name,doc in evidence.items():
        kwargs[name+"_bytes"], kwargs[name+"_pin"] = _stamp(doc)
    return kwargs


def _solve(rows, targets, evidence, **overrides):
    return assembly.solve_mixed(rows, targets, subject=rows[0].subject,
                                **{**_pack(evidence), **overrides})


def _blocked(result):
    assert result["state"] in {"HOLD","INFEASIBLE"} and result["forms"] == [] and result["approval"] is False


@pytest.mark.parametrize("n,subject", [(3,"theory"), (5,"theory"), (3,"power"), (5,"power")])
def test_cp_sat_joint_portfolio_preserves_two_bound_editions_and_mix(n, subject):
    rows, notes, targets = _stock(n, subject)
    evidence = _evidence(rows, notes, targets)
    # Confirm the supplied fixture itself is unchanged. Counts/order checked below
    # come from item identities, not the solver's claim that its checks passed.
    evidence_before = deepcopy(evidence)
    bindings_before = {r.stock.key:r.binding_sha256 for r in rows}
    origins = {r.stock.key:r.mode for r in rows}
    result = _solve(rows, targets, evidence, max_seconds=35)
    assert result["state"]=="FEASIBLE" and not result["approval"]
    assert result["proof"]=="cp_sat" and result["solver_state"] in {"OPTIMAL","FEASIBLE"}
    assert len(result["forms"])==n
    selected = []
    for f, spec in zip(result["forms"],evidence["plan"]["forms"],strict=True):
        assert f["sitting"]==spec["sitting"] and f["version"]==spec["version"]
        assert Counter(origins[k] for k in f["keys"])==spec["origins"]
        if spec["fixed"] is not None:
            assert f["keys"]==[r["key"] for r in spec["fixed"]]
            assert f["bindings"]==spec["fixed"] and f["fixed"] is True
        else:
            assert not f["fixed"]
        assert f["origins"]==spec["origins"]
        selected.extend(f["keys"])
    assert len(set(selected)) == len(selected) == len(rows)
    assert bindings_before == {r.stock.key:r.binding_sha256 for r in rows}
    assert evidence == evidence_before


@pytest.mark.parametrize("kind", ["full", "endpoint-to-checkpoint", "checkpoint-pair", "suffix", "source"])
@pytest.mark.parametrize("frozen", [0,2])
def test_distinct_families_cannot_hide_B_parts_or_provenance_conflicts(kind,frozen):
    rows, notes, targets = _stock()
    x,y = 14, 2*18+14
    left,right=rows[x],rows[y]
    a,b=left.traces[1],right.traces[1]
    assert left.stock.family != right.stock.family and left.content_sha256 != right.content_sha256
    if kind=="full":
        b=replace(b,principles=a.principles,operations=a.operations,target=a.target)
    elif kind=="endpoint-to-checkpoint":
        b=replace(b,checkpoints=(replace(a,dependencies=()),))
    elif kind=="checkpoint-pair":
        cp=Trace(("shared-principle",),("shared-step",),"intermediate-quantity")
        a,b=replace(a,checkpoints=(cp,)), replace(b,checkpoints=(cp,))
    elif kind=="suffix":
        b=replace(b,principles=a.principles,operations=("change-reference", *a.operations),target=a.target)
    else:
        # Declared past and annual editions of same sitting/question, even though
        # both traces, bytes and keys differ. Evaluation of aliases is not fuzzy text.
        source="theory:2000:first:15"
        left=replace(left,mode=ui.PAST,source_id=source,source_version="edition-one",route=(),
                     native_status=ui.NATIVE_STATUS[ui.PAST])
        right=replace(right,mode=ui.ANNUAL,source_id=source,source_version="edition-two",
                      route=("revised-units",),native_status=ui.NATIVE_STATUS[ui.ANNUAL])
    for i,r,t in [(x,left,a),(y,right,b)]:
        rows[i]=replace(r,traces=(r.traces[0],t))
        notes[i]["binding_sha256"]=rows[i].binding_sha256
    ev=_evidence(rows,notes,targets,frozen)
    _blocked(_solve(rows,targets,ev))


@example(f=0,b_slot=14,part=0,error="missing")
@example(f=1,b_slot=17,part=1,error="unknown")
@example(f=2,b_slot=16,part=1,error="dishonest_present")
@example(f=0,b_slot=15,part=1,error="tampered_hash")
@settings(max_examples=8, deadline=None, derandomize=True)
@given(f=st.integers(0,2), b_slot=st.integers(14,17), part=st.integers(0,1),
       error=st.sampled_from(["missing","unknown","dishonest_present","tampered_hash"]))
def test_checkpoint_review_is_explicit_for_every_physical_B_part(f,b_slot,part,error):
    rows, notes, targets = _stock()
    ev = _evidence(rows,notes,targets)
    entry=ev["checkpoint"]["rows"][18*f+b_slot]["parts"]
    assert entry[part]["review"]=="reviewed_none"
    if error=="missing": entry.pop(part)
    elif error=="unknown": entry[part]["review"]="unreviewed"
    elif error=="dishonest_present": entry[part]["review"]="reviewed_present"
    else: entry[part]["trace_sha256"]="0"*64
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)


@pytest.mark.parametrize("mode", ORIGINS)
def test_legacy_single_mode_authority_cannot_grant_new_purpose(mode):
    rows, notes, targets = _stock()
    ev=_evidence(rows,notes,targets)
    revoked=next(r for r in ev["usage"]["rows"] if r["mode"]==mode)
    revoked["status"]="HOLD"
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)
    revoked["status"]="APPROVED"
    ev["usage"]["scope"]="isolated-assembly"
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)


@pytest.mark.parametrize("part", ["usage","checkpoint","structure","plan","fixed"])
def test_no_fallback_when_a_receipt_is_not_the_pinned_one(part):
    rows, notes, targets=_stock()
    ev=_evidence(rows,notes,targets)
    with pytest.raises(ValueError):
        _solve(rows,targets,ev, **{part+"_pin":"0"*64})


@pytest.mark.parametrize("where",["edition","content","target","order","not_prefix","resealed_order","resealed_form_edition","drop_prefix"])
def test_commitments_are_independent_of_solver_stock(where):
    rows,notes,targets=_stock()
    ev=_evidence(rows,notes,targets)
    if where in ("edition","content"):
        old=deepcopy(ev["plan"])
        r=rows[0]
        rows[0]=(replace(r,version="rebound-v2") if where=="edition" else
                 replace(r,content_sha256="0"*64))
        notes[0]["binding_sha256"]=rows[0].binding_sha256
        ev=_evidence(rows,notes,targets)
        ev["plan"]=old # usage/shape/checkpoints updated; fixed form was NOT re-certified
    elif where=="target":
        targets=(replace(targets[0],a={"C":8,"M":2,"K":4}),*targets[1:])
    elif where=="order":
        # Unapproved manifest edit, same members and counts, different order.
        old=_pack(ev)["plan_pin"]
        ev["plan"]["forms"][0]["fixed"].reverse()
        with pytest.raises(ValueError):
            _solve(rows,targets,ev,plan_pin=old)
        return
    elif where=="resealed_order":
        ev["plan"]["forms"][0]["fixed"][:2]=ev["plan"]["forms"][0]["fixed"][:2][::-1]
    elif where=="resealed_form_edition":
        ev["plan"]["forms"][0]["version"]="changed-version"
    elif where=="drop_prefix":
        ev["plan"]["forms"][1]["fixed"]=None
    else:
        ev["plan"]["forms"][0]["fixed"]=None
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)


@pytest.mark.parametrize("subject,distortion", [("theory","numeric_combo"),("theory","calc_combo"),
                         ("theory","dc"),("theory","transient"),("power","numeric_combo")])
def test_unsuitable_structure_does_not_release_a_frozen_edition(subject,distortion):
    rows,notes,targets=_stock(subject=subject)
    _force(notes[:18 if subject=="theory" else 17],distortion)
    ev=_evidence(rows,notes,targets)
    _blocked(_solve(rows,targets,ev))


def test_stock_shortfall_never_copies_from_frozen():
    rows,notes,targets=_stock()
    sealed_plan=_evidence(rows,notes,targets)["plan"]
    rows.pop(); notes.pop()
    ev=_evidence(rows,notes,targets)
    ev["plan"]=sealed_plan
    _blocked(_solve(rows,targets,ev))


def test_unavailable_mix_does_not_substitute_another_origin():
    rows,notes,targets=_stock()
    ev=_evidence(rows,notes,targets)
    last=ev["plan"]["forms"][-1]["origins"]
    # First two consume exactly their own quota, leaving only six originals.
    last["past"]-=1
    last["original"]+=1
    _blocked(_solve(rows,targets,ev))


def test_zero_time_limit_does_not_return_pinned_prefix_as_complete():
    rows,notes,targets=_stock()
    ev=_evidence(rows,notes,targets)
    outcome=_solve(rows,targets,ev,max_seconds=0)
    assert outcome["state"]=="UNKNOWN" and not outcome["forms"] and not outcome["approval"]


@settings(max_examples=6, deadline=None, derandomize=True)
@given(bad_count=st.one_of(st.booleans(),st.integers(-17,-1), st.integers(19,1000)))
def test_provenance_quota_requires_physical_nonnegative_integers(bad_count):
    rows,notes,targets=_stock()
    ev=_evidence(rows,notes,targets)
    ev["plan"]["forms"][2]["origins"]["annual"]=bad_count
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)

@pytest.mark.parametrize("n", [2,6])
def test_outside_supported_number_of_forms_stops_without_a_witness(n):
    rows,notes,targets=_stock(n)
    ev=_evidence(rows,notes,targets)
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)


def test_both_fixed_forms_checked_against_each_other_before_free_fill():
    rows,notes,targets=_stock()
    left,right = rows[14],rows[18+15]
    # Subpart (b) duplicate in the two already sealed editions with a new name.
    right=replace(right,traces=(right.traces[0],left.traces[1]))
    rows[18+15]=right
    notes[18+15]["binding_sha256"]=right.binding_sha256
    ev=_evidence(rows,notes,targets)
    out=_solve(rows,targets,ev)
    _blocked(out)
    assert out["reason"]=="fixed_fingerprint_or_source_conflict"


def test_shifted_budget_is_enforced_rejecting_missing_origin_not_filling_with_surplus():
    rows,notes,targets=_stock()
    ev=_evidence(rows,notes,targets)
    # Valid input total, but erasing an entire origin from the plan is not a mixed run.
    ev["fixed"]["forms"].clear()
    for f in ev["plan"]["forms"]:
        f["fixed"]=None
        f["origins"]["original"]+=f["origins"]["past"]
        f["origins"]["past"]=0
    with pytest.raises(ValueError):
        _solve(rows,targets,ev)


def test_conflict_excludes_only_bad_alternative_not_the_entire_mixed_pool():
    rows,notes,targets=_stock()
    fixed_part=rows[14].traces[1]
    idx=2*18+14
    before=rows[idx]
    alt_key="independent-final-B"
    alt=replace(before,item_id=alt_key,content_sha256=sha256(alt_key.encode()).hexdigest(),
                stock=replace(before.stock,key=alt_key))
    # Same family, origin, position profile, and allowed category as its rival.
    # Only the rival's part (b) conflicts with the sealed first exam.
    rows[idx]=replace(before,traces=(before.traces[0],fixed_part))
    rows.append(alt)
    notes[idx]["binding_sha256"]=rows[idx].binding_sha256
    notes.append({**notes[idx],"key":alt_key,"binding_sha256":alt.binding_sha256})
    ev=_evidence(rows,notes,targets)
    out=_solve(rows,targets,ev)
    assert out["state"]=="FEASIBLE" and out["proof"]=="cp_sat" and not out["approval"]
    selected={k for form in out["forms"] for k in form["keys"]}
    assert alt_key in selected and before.stock.key not in selected
    for f,sealed in zip(out["forms"][:2],ev["fixed"]["forms"],strict=True):
        assert f["bindings"]==sealed["fixed"] and f["version"]==sealed["version"]
