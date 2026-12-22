"""Real offline generators with dummy corpora. No production services or content."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import pytest

from denken3.engine_foundation import law_facility, power_calc, sector_assembly, theory_bank, theory_practice_expansion
from tools.production_cbt import build


def test_coexistence_requires_production_frame():
    with pytest.raises(ValueError, match="production archive"):
        build([], practice={"catalog": "a"*64})


def test_practice_accepts_preserved_mixed_past_frame():
    catalog = "a" * 64
    practice = {"catalog": catalog}
    records = []
    for i, size in enumerate([14] * 45 + [13] * 56 + [18, 18, 17, 17]):
        common = dict(catalog=catalog, index=10001+i, kind="past",
                      title=f"合成過去問{i}", subject="theory" if i < 103 else "power",
                      year=1900+i, term="annual")
        if i < 101:
            records.append(dict(common, archive=f"{i+1:064x}", count=size, maximum=100,
                                numbers=[str(j+1) for j in range(size)]))
        else:
            records.append(dict(common, keys=[f"{i}-{j}" for j in range(size)],
                hold=False, status="approved", slots={"1.1": {"correct": 1, "fallback": "official"}}))
    assert len(records) == 105
    assert "practice:" in build(records, practice=practice)["entry.mjs"]
    assert "trackA:" not in build(records, practice=practice)["entry.mjs"]
    pinned = build(records, practice=practice, track_a_pin="b"*64)
    assert '"'+("b"*64)+'"' in pinned["entry.mjs"] and "trackA:" in pinned["entry.mjs"]
    for bad in ("not-a-hash", "B"*64, {"pin": "b"*64}):
        with pytest.raises(ValueError, match="Track A"):
            build(records, practice=practice, track_a_pin=bad)
    with pytest.raises(ValueError, match="Track A"):
        build(records, track_a_pin="b"*64)
    records[-1]["keys"].pop()
    with pytest.raises(ValueError, match="production archive"):
        build(records, practice=practice)


def test_existing_calculation_inputs(tmp_path):
    theory = theory_practice_expansion.assemble_theory_domain_drill(
        "measurement", ("fixture",)*579, require_2way=True)
    bank = theory_bank.generate_bank(20261218, ("fixture",)*579, presentation="learner")
    docs = [bank, theory]
    for subject, domain, engine, size in [
            ("power", "distribution", power_calc, 539), ("law", "facility_management", law_facility, 310)]:
        corpus = ("fixture",)*size
        groups = []
        for seed in range(3):
            rows = (engine.generate_power_groups(seed, corpus) if subject == "power"
                    else engine.candidates(seed, corpus, meti_pdf=tmp_path/"missing")[0])
            groups.extend(dict(g, source_type="calculation") for g in rows
                          if g["domain"] == domain and g["section"] == "A")
        groups = list({g["id"]: g for g in groups}.values())
        ready = sector_assembly.prepare(groups, corpus, subject, lambda typ, view: engine.solve_blind(view))
        docs.append(sector_assembly.assemble(ready, subject, "practice", domain))
    owner, source, grant, pack = [tmp_path/name for name in ("owner", "source", "grant", "pack")]
    owner.write_text(json.dumps({"schema": 2, "personal": {"purpose": "denken3-owner-only-v1"}}))
    source.write_text(json.dumps(docs, ensure_ascii=False))
    def pin(path):
        return sha256(path.read_bytes()).hexdigest()
    grant.write_text(json.dumps(dict(catalog=pin(owner), sourceSha256=pin(source),
                                     scope="owner-personal-only", until=4102444800)))
    def invoke(*args):
        return subprocess.run(["node", "online/calculation-owner-build.mjs", *args],
                              capture_output=True, check=False).returncode
    assert invoke("build", owner, source, grant, pack) == 0
    config = pack/"practice.json"
    assert invoke("verify", pack, pin(config)) == 0
    objects = list((pack/"cbt/calculation-owner/v1").iterdir())
    assert len(objects) == 5
    objects[0].write_bytes(b"{}")
    assert invoke("verify", pack, pin(config)) != 0


def test_extension_math_and_2way():
    from dataclasses import replace
    from tools.calculation_extension import recipes, extension
    from denken3.engine_foundation.explanation2way import validate_explanation2way
    docs = extension()
    assert [len(d["items"]) for d in docs] == [5]*4
    for doc in docs:
        parts = [g["parts"][0] for g in doc["items"]]
        assert sorted(p["answer_index"] for p in parts) == list(range(5))
        for p in parts:
            validate_explanation2way(p["explanation2way"], expected_kind="calculation",
                                     correct_index=p["answer_index"])
            assert len(p["distractor_reasons"]) == 4
    for row in recipes():
        with pytest.raises(ValueError, match="verification"):
            replace(row, formula=row.formula+1).build(1, 1)


def test_remaining_interval_limit_energy_balance_and_positions():
    from fractions import Fraction
    from tools.calculation_extension import extension, recipes

    by_family = {row.family: row for row in recipes()}
    assert "diversity" not in by_family
    recipe = by_family["remaining_interval_limit"]
    assert (recipe.domain, recipe.unit) == ("demand_control", "kW")
    [demand] = [doc for doc in extension() if doc["field"] == recipe.domain]
    assert demand["subject"] == "law"
    assert sum(item["kind"] == recipe.family for item in demand["items"]) == 1

    limit_kw, elapsed_minutes, used_kwh = recipe.givens
    assert 0 < elapsed_minutes < 30
    assert 0 < used_kwh < Fraction(limit_kw, 2)
    remaining_hours = Fraction(30 - elapsed_minutes, 60)
    for position in range(5):
        part = recipe.build(111, position)
        assert part["answer_index"] == position
        displayed_kw = Fraction(part["choices"][position]["text"])
        assert used_kwh + displayed_kw * remaining_hours == Fraction(limit_kw, 2)
