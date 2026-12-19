"""Synthetic metadata only. A structure pass is neither an approval nor an empirical difficulty result."""
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from denken3.engine_foundation import form_guard as guard
from denken3.engine_foundation import unified_item as unified
from denken3.engine_foundation.natural_multiform import Stock, Target
from denken3.engine_foundation.solution_fingerprint import Trace


def _encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def _pin(raw):
    return sha256(raw).hexdigest()


THEORY = ("electrostatics", "magnetism", "dc", "ac", "three_phase", "electronics", "measurement")
POWER = ("hydro", "thermal", "substation", "transmission", "distribution", "protection")


def _bank(nforms=1, subject="theory"):
    domains = THEORY if subject == "theory" else POWER
    width = 18 if subject == "theory" else 17
    result, notes = [], []
    for f in range(nforms):
        for i in range(width):
            a = i < 14
            key = f"fixture-{f}-{i}"
            domain = domains[i % len(domains)]
            k = ("C" if i < 9 else ("M" if i == 9 else "K")) if a else "C"
            first = i if a else 14 + 2*(i-14)
            pos = tuple((first+j) % 5 + 1 for j in range(1 if a else 2))
            stock = Stock(key, f"family-{key}", "A" if a else "B", k, domain, pos)
            traces = tuple(Trace(("principle",), (f"step-{key}-{j}",),
                                 f"target-{key}-{j}", (1,) if j else ()) for j in range(len(pos)))
            item = unified.UnifiedItem(unified.ORIGINAL, subject, key, "fixture-v1", _pin(key.encode()),
                                       None, None, (), stock, traces, "isolated-candidate")
            choice = ("not_applicable" if not a else "numeric_combo" if i == 0 and f%3 != 2 else
                      "other_combo" if i == 1 or (i == 0 and f%3 == 2) else
                      "symbolic" if i in (3, 4) else "other_single")
            if subject == "power" and a:
                choice = ("numeric_combo" if i == 0 and f%2 == 0 else "other_combo" if i in (0,1,10,11)
                          else "symbolic" if i == 3 and f%2 == 0 else "other_single")
            fine = "transient" if subject == "theory" and i == 3 else domain
            notes.append(dict(key=key, status="REVIEWED", binding_sha256=item.binding_sha256,
                              domain=fine, kind=k, choice_form=choice))
            result.append(item)
    return result, notes


def _note_raw(notes):
    return _encode({"schema":"exam-shape/v1","rows":notes})


def _profiles(bank, notes):
    raw = _note_raw(notes)
    return guard.load_profiles(bank, raw=raw, pin=_pin(raw))


def _receipts(bank, notes):
    usage = _encode({"schema":"unified-item-use/v1","scope":"isolated-assembly",
                     "rows":[dict(mode=r.mode,subject=r.subject,item_id=r.item_id,version=r.version,
                                  binding_sha256=r.binding_sha256,status="APPROVED") for r in bank]})
    shape = _note_raw(notes)
    return dict(receipt_bytes=usage, receipt_sha256=_pin(usage),
                structure_receipt_bytes=shape, structure_receipt_sha256=_pin(shape))


def _targets(n, subject):
    return tuple(Target(f"fixture-{f}",{"C":9, "M":1,"K":4},{"C":4 if subject == "theory" else 3},
                        ("C",)*4 if subject == "theory" else None) for f in range(n))


def _forms(n, width):
    return tuple(tuple(f"fixture-{f}-{i}" for i in range(width)) for f in range(n))


def _solve(bank, notes, targets, fixed=()):
    return unified.solve_guarded_items(bank,targets,mode=unified.ORIGINAL,subject=bank[0].subject,
                                      **_receipts(bank,notes),fixed_forms=fixed,max_seconds=15)


def test_annotations_cannot_replay_after_projection_changes():
    bank, notes = _bank()
    revised = [replace(bank[0], content_sha256=_pin(b"revised figure")), *bank[1:]]
    with pytest.raises(ValueError):
        _profiles(revised, notes)


@pytest.mark.parametrize("fault", [
    "held", "extra-item", "missing-item", "ambiguous-item", "wrong-shape",
    "wrong-form-on-B", "mismatched-kind", "missing-domain", "stranger-field", "wrong-subject-domain",
])
def test_false_or_ambiguous_classification_is_not_zero(fault):
    bank, notes = _bank()
    if fault == "held": notes[0]["status"] = "HOLD"
    elif fault == "extra-item": notes.append({**notes[0],"key":"ghost"})
    elif fault == "missing-item": notes.pop()
    elif fault == "ambiguous-item": notes.append(notes[0])
    elif fault == "wrong-shape": notes[0]["choice_form"] = "probably-single"
    elif fault == "wrong-form-on-B": notes[14]["choice_form"] = "numeric_combo"
    elif fault == "mismatched-kind": notes[0]["kind"] = "M"
    elif fault == "missing-domain": notes[0]["domain"] = ""
    elif fault == "stranger-field": notes[0]["domain_hint"] = "dc"
    elif fault == "wrong-subject-domain": notes[0]["domain"] = "transmission"
    with pytest.raises(ValueError):
        _profiles(bank, notes)


def test_attacker_supplied_classification_cannot_change_a_pinned_annotation():
    bank, notes = _bank()
    original = _note_raw(notes)
    notes[0]["choice_form"] = "other_single"
    with pytest.raises(ValueError):
        guard.load_profiles(bank, raw=_note_raw(notes), pin=_pin(original))


def test_duplicate_json_member_is_ambiguous_even_when_last_value_is_valid():
    bank, notes = _bank()
    raw = _note_raw(notes).replace(b'"schema":',b'"schema":"another","schema":',1)
    with pytest.raises(ValueError):
        guard.load_profiles(bank, raw=raw, pin=_pin(raw))


def test_structure_receipt_does_not_grant_usage():
    bank, notes = _bank()
    pins = _receipts(bank,notes)
    denied = json.loads(pins["receipt_bytes"])
    denied["rows"][0]["status"] = "HOLD"
    pins["receipt_bytes"] = _encode(denied)
    pins["receipt_sha256"] = _pin(pins["receipt_bytes"])
    with pytest.raises(ValueError):
        unified.solve_guarded_items(bank,_targets(1,"theory"),mode=unified.ORIGINAL,
                                    subject="theory",**pins)


def test_numeric_count_is_not_calc_combo_count_and_B_fields_do_not_inflate_A_counts():
    bank, notes = _bank()
    # A calculation tuple + a mixed non-numeric tuple + a knowledge tuple have
    # two counted structural intersections, not three separate exclusive groups.
    for r in notes[:14]: r["choice_form"] = "other_single"
    for i in (0,9,13): notes[i]["choice_form"] = "other_combo" if i == 9 else "numeric_combo"
    notes[1]["choice_form"] = "symbolic"
    rows = list(_profiles(bank,notes).values())
    assert sum(guard.contribution(r,"numeric_combo") for r in rows) == 2
    assert sum(guard.contribution(r,"calc_combo") for r in rows) == 2
    assert sum(guard.contribution(r,"symbolic") for r in rows) == 1
    assert len(rows) == 18
    assert sum(guard.contribution(r,"dc") for r in rows) == 3
    assert sum(guard.contribution(r,"transient") for r in rows) == 1


def _force(notes, case):
    # Change only review notes (no edit to the immutable stock). Numeric pairs
    # also count as calculation-combinations when the question is calculational.
    for i, row in enumerate(notes):
        if case == "numeric_combo" and i in (10,11,12,13):
            row["choice_form"] = "numeric_combo"
        if case == "calc_combo" and i in (1,2,5,6,7,8,9):
            row["choice_form"] = "other_combo"
        if case == "dc" and row["domain"] == "dc":
            row["domain"] = "magnetism"
        if case == "transient" and i in (0,1,3,5,7,10,14):
            row["domain"] = "transient"
        if case == "symbolic" and row["choice_form"] == "symbolic":
            row["choice_form"] = "other_single"


@pytest.mark.parametrize("case", ["numeric_combo","calc_combo","dc","transient"])
def test_per_form_distortion_rejected_even_if_all_items_are_approved(case):
    bank, notes = _bank()
    _force(notes,case)
    result = _solve(bank, notes,_targets(1,"theory"))
    assert result["state"] in {"HOLD", "INFEASIBLE"}
    assert result["forms"] == []
    assert result["approval"] is False


def test_missing_symbolic_in_every_form_is_not_cured_by_the_numeric_columns():
    # Aggregation matters: no single paper has to hit an exact average,
    # but a whole portfolio with zero symbolic A items must not be released.
    bank, notes = _bank(5)
    for f in range(5):
        _force(notes[f*18:(f+1)*18],"symbolic")
    result = _solve(bank,notes,_targets(5,"theory"),fixed=_forms(5,18))
    assert result["state"] in {"HOLD", "INFEASIBLE"}
    assert not result["forms"] and not result["approval"]


def test_frozen_violating_frame_is_not_rewritten_even_with_sufficient_alternates():
    bank, notes = _bank(2)
    _force(notes[:18],"numeric_combo")
    before = tuple((b.binding_sha256, b.stock.key) for b in bank)
    result = _solve(bank,notes,_targets(1,"theory"),fixed=_forms(1,18))
    assert result["state"] == "HOLD"
    assert not result["forms"] and not result["approval"]
    assert tuple((b.binding_sha256, b.stock.key) for b in bank) == before


@pytest.mark.parametrize("n", [3,5])
def test_real_cp_sat_witness_includes_fixed_prefix_and_each_free_form(n):
    bank, notes = _bank(n)
    # Pin the first n-1 sittings; remaining choices, slot order and conflicts
    # are still solved by CP-SAT, not mocked or filled by the fixture.
    fixed = _forms(n-1,18)
    result = _solve(bank, notes, _targets(n,"theory"), fixed=fixed)
    assert result["state"] == "FEASIBLE"
    assert result["approval"] is False
    assert tuple(tuple(f["keys"]) for f in result["forms"][:len(fixed)]) == fixed
    assert len({k for f in result["forms"] for k in f["keys"]}) == n*18
    assert result["structure_audit"]["state"] == "REVIEW"


def test_masks_must_bind_whole_frozen_forms_in_their_own_subject():
    bank, notes = _bank()
    with pytest.raises(ValueError):
        _solve(bank,notes,_targets(1,"theory"),fixed=(("missing",)*18,))
    with pytest.raises(ValueError):
        _solve(bank,notes,_targets(1,"theory"),fixed=(_forms(1,18)[0][:-1],))


def test_held_inventory_remains_usable_by_legacy_single_origin_solver():
    # The opt-in new structure gate does not silently change existing modes.
    bank, notes = _bank()
    pins = _receipts(bank, notes)
    legacy = unified.solve_items(bank,_targets(1,"theory"),mode=unified.ORIGINAL,subject="theory",
                                 receipt_bytes=pins["receipt_bytes"],receipt_sha256=pins["receipt_sha256"])
    assert legacy["state"] == "FEASIBLE"
    _force(notes,"calc_combo")
    assert _solve(bank,notes,_targets(1,"theory"))["state"] in {"INFEASIBLE","HOLD"}


def test_guard_search_can_pick_real_alternate_instead_of_discarding_entire_bank():
    # Relative to the valid 18-item metadata form, four wrong-shaped stock
    # items have alternate, otherwise identical structural positions. All 22
    # are legitimate and separately use-approved. A globally enforceable
    # format band must leave a usable witness, not reject the entire receipt.
    bank, notes = _bank()
    for i in (5,6,7,8):
        src, key = bank[i], f"alternate-{i}"
        clone = replace(src, item_id=key, content_sha256=_pin(key.encode()),
                        stock=replace(src.stock,key=key,family=key),
                        traces=(Trace(("other-principle",),(f"alternate-op-{i}",),key,()),))
        bank.append(clone)
        notes.append({**notes[i],"key":key,"binding_sha256":clone.binding_sha256})
        notes[i]["choice_form"] = "other_combo"
    result = _solve(bank,notes,_targets(1,"theory"))
    assert result["state"] == "FEASIBLE"
    assert result["approval"] is False
    selected = result["forms"][0]["keys"]
    rows = _profiles(bank,notes)
    assert len(set(selected)) == 18
    assert sum(guard.contribution(rows[k],"calc_combo") for k in selected) <= guard.limits("theory",1)["calc_combo"][1]


def test_power_has_its_own_structural_band_not_theory_question_type_counts():
    bank, notes = _bank(subject="power")
    tgt = _targets(1,"power")
    witness = _solve(bank, notes, tgt, fixed=_forms(1,17))
    assert witness["state"] == "FEASIBLE" and not witness["approval"]
    # Change three nonnumeric combination annotations to numeric ones;
    # every answer position, type, family, and total combination count stays put.
    for i in (1,10,11):
        notes[i]["choice_form"] = "numeric_combo"
    bad = _solve(bank,notes,tgt,fixed=_forms(1,17))
    assert bad["state"] == "HOLD" and not bad["forms"]


def test_power_all_combo_alone_can_block_even_when_numeric_pairs_are_in_band():
    bank, notes = _bank(subject="power")
    for i in (5,6,7,8,9,12,13):
        notes[i]["choice_form"] = "other_combo"
    bad = _solve(bank,notes,_targets(1,"power"))
    assert bad["state"] in {"HOLD", "INFEASIBLE"} and not bad["forms"]


def test_portfolio_rejects_repeated_edge_even_when_every_form_passes_its_local_band():
    bank, notes = _bank(5)
    for f in range(5):
        for i in (0,1):
            notes[18*f+i]["choice_form"] = "numeric_combo"
    shapes = _profiles(bank,notes)
    keys = _forms(5,18)
    for frame in keys:
        assert guard.assess([[shapes[k] for k in frame]],subject="theory")["state"] == "REVIEW"
    result = _solve(bank,notes,_targets(5,"theory"),fixed=keys)
    assert result["state"] in {"HOLD","INFEASIBLE"} and not result["forms"]


def test_reported_six_paper_totals_in_band_and_observed_commercial_distortions_outside():
    # A: 84 offered in six papers; topic counts: 108 majors. These are the
    # observed structural aggregates specified for this change, not individual
    # exams, answer data, official extrema, a score, or a psychometric calibration.
    bands = guard.limits("theory",6)
    for metric, observed in (("numeric_combo",4),("calc_combo",12),("symbolic",12),
                             ("dc",20),("transient",5)):
        lo, hi = bands[metric]
        assert lo <= observed <= hi
    assert 15 > bands["numeric_combo"][1]
    assert 24 > bands["calc_combo"][1]
    assert 11 < bands["dc"][0]
    assert 9 > bands["transient"][1]


@pytest.mark.parametrize(("subject","nforms"), [("law",1),("theory",True),("power",0),("theory",7)])
def test_unmeasured_subject_or_out_of_scope_portfolio_is_not_extrapolated(subject,nforms):
    with pytest.raises(ValueError):
        guard.limits(subject,nforms)
