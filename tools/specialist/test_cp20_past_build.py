"""Synthetic release-envelope regression; no source, owner account or live R2 bytes."""
import pytest
from tools.production_cbt import build, validate_final_past_frame

PIN = "a" * 64
PRESENTATION = "b" * 64
TRACK = "c" * 64


def frame():
    active, previous = [], []
    law = dict(zip(range(1996, 2008), (2, 2, 2, 2, 2, 2, 1, 1, 3, 3, 2, 3)))
    dates = [(y, "annual") for y in range(1996, 2022)]
    dates += [(y, t) for y in range(2022, 2026) for t in ("first", "second")]
    dates += [(2026, "first")]
    for subject in ("theory", "power", "law"):
        for y, term in dates:
            n = (13 if y < 2003 else 18) if subject == "theory" else (12 if y < 2003 else 17) if subject == "power" else law.get(y, 13)
            complete = not (subject == "law" and y in law)
            i = len(active)
            common = dict(catalog=PIN, index=10000+i, kind="past", subject=subject, year=y, term=term,
                          title=f"synthetic {i}", sourceComplete=complete,
                          nativePresentationRequired=True, nativePresentationCount=n)
            if subject != "law" and (y, term) in {(2025, "second"), (2026, "first")}:
                active.append(dict(common, keys=[f"{i}-{j}" for j in range(n)], hold=False, status="approved",
                                   slots={"1.1": {"correct": 1, "fallback": "official"}}))
            else:
                optional = [n-2, n-1] if subject == "theory" else []
                r = dict(common, archive=f"{i+1:064x}", count=n, numbers=[str(j+1) for j in range(n)],
                         maximum=100 if complete else 30, partCounts=[1]*n, choices=optional,
                         seconds=5400, listed=n, graded=n-(1 if optional else 0), optional=len(optional))
                active.append(r)
                frozen = dict(r, archive=f"{i+500:064x}")
                for k in ("sourceComplete", "nativePresentationRequired", "nativePresentationCount"):
                    frozen.pop(k)
                previous.append(frozen)
    previous += [dict(r, archive=f"{j+1000:064x}") for j, r in enumerate(previous[:27])]
    return active, previous


def test_final_target_build_binds_both_private_pins_and_retains_history():
    a, p = frame()
    module = build(a, p, practice={"catalog": PIN}, track_a_pin=TRACK, past_presentation_pin=PRESENTATION)["entry.mjs"]
    assert 'practice:' in module and 'trackA:' in module and PRESENTATION in module and TRACK in module
    assert '"sourceComplete": true' in module and '"sourceComplete": false' in module
    # Every retained digest stays in the produced manifest; it is not re-keyed.
    assert all(r["archive"] in module for r in p)
    for opts in (dict(practice=None, track_a_pin=TRACK, past_presentation_pin=PRESENTATION),
                 dict(practice={"catalog": PIN}, track_a_pin=None, past_presentation_pin=PRESENTATION),
                 dict(practice={"catalog": PIN}, track_a_pin=TRACK, past_presentation_pin=None)):
        with pytest.raises(ValueError, match="production archive"):
            build(a, p, **opts)


@pytest.mark.parametrize("defect", ["native_count", "coverage", "wrong_coord", "partial", "route", "parts",
                                   "prior_count", "prior_same_hash", "prior_wrong_coord", "no_presentation", "no_track"])
def test_final_target_rejects_incomplete_or_unbound_frames(defect):
    a, p = frame()
    track, pin = TRACK, PRESENTATION
    if defect == "native_count": a[0]["nativePresentationCount"] -= 1
    if defect == "coverage": a[0]["count"] -= 1
    if defect == "wrong_coord": a[0]["year"] -= 1
    if defect == "partial": a[0]["sourceComplete"] = False
    if defect == "route": a[0]["choices"] = [10, 10]
    if defect == "parts": a[0]["partCounts"][0] = 3
    if defect == "prior_count": p.pop()
    if defect == "prior_same_hash": p[0]["archive"] = a[0]["archive"]
    if defect == "prior_wrong_coord": p[0]["year"] -= 1
    if defect == "no_presentation": pin = None
    if defect == "no_track": track = None
    with pytest.raises(ValueError, match="production archive"):
        validate_final_past_frame(a, p, pin, track)


def test_cp23_final_frame_defaults_to_two_modes_with_retired_practice_registry():
    a, p = frame()
    args = dict(practice={"catalog": PIN}, track_a_pin=TRACK, past_presentation_pin=PRESENTATION)
    default = build(a, p, **args)
    explicit = build(a, p, **args, retire_topic=True)
    historical = build(a, p, **args, retire_topic=False)
    assert default == explicit
    assert "retireTopic:true" in default["entry.mjs"]
    assert "const cp23RetireTopic = true;" in default["entry.mjs"]
    assert "retireTopic:true" not in historical["entry.mjs"]
    assert "const cp23RetireTopic = true;" not in historical["entry.mjs"]
    for k in ["practice:", "trackA:", PRESENTATION, TRACK]:
        assert k in default["entry.mjs"] and k in historical["entry.mjs"]
    assert set(default) == set(historical)
    with pytest.raises(ValueError, match="retired topic"):
        build([], retire_topic=True)
