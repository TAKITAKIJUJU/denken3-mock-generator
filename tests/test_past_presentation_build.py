"""Synthetic owner build pin gates only; no real R2, releases, or exam assets."""
import subprocess
import sys
from pathlib import Path

import pytest

from tools.production_cbt import build

ROOT = Path(__file__).resolve().parents[1]


def records():
    # Fixed-size test frame satisfying the historic 105 / 1428 invariant.
    return [dict(catalog="a"*64, index=10000+i, archive=f"{i+1:064x}",
                 kind="past", subject="power", year=2000+i, term="annual", title=f"test {i}",
                 numbers=[str(j+1) for j in range(14 if i<63 else 13)], count=14 if i<63 else 13,
                 maximum=100) for i in range(105)]


def test_owner_pin_is_static_private_and_off_by_default():
    frame, practice, pin, other = records(), {"catalog": "a"*64}, "e"*64, "f"*64
    active=build(frame, practice=practice, track_a_pin=other, past_presentation_pin=pin)
    disabled=build(frame, practice=practice, track_a_pin=other)
    assert set(active)==set(disabled)
    a,d=active["entry.mjs"],disabled["entry.mjs"]
    assert 'publication(records,undefined,resumeOnly,' + '"'+pin+'")' in a
    assert pin not in d
    assert d==a.replace(',"'+pin+'"','')
    assert set(k for k in active if active[k]!=disabled[k])=={"entry.mjs"}
    for opts in (dict(),dict(practice=practice,integrated=True)):
        with pytest.raises(ValueError):
            build(frame, past_presentation_pin=pin, **opts)
    for bad in ("bad", pin+"\n", pin.upper(), False):
        with pytest.raises(ValueError):
            build(frame, practice=practice, past_presentation_pin=bad)


def test_cli_pin_requires_all_owner_inputs(tmp_path):
    dest = tmp_path / "candidate.json"
    args = [sys.executable,"-m","tools.production_cbt","--past-presentation-pin","a"*64,
            "--output",str(dest)]
    run = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    assert run.returncode == 2 and "requires a valid digest" in run.stderr
    assert not dest.exists()
