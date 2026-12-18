"""Verify Theory New C 5-domain expansion unblocks cleanly even when New B uses 2 families per domain."""
import pytest

from denken3.engine_foundation import full_families as ff
from denken3.engine_foundation import theory_practice_expansion as tpe
from denken3.engine_foundation.full_family_blind import solve_visible
from denken3.engine_foundation.theory_full_exam import CORPUS_DIGEST

THEORY_MOCK_CORPUS = ("単体試験専用の架空比較文。",) * 579


def test_audit_against_active_passes_all_five_domains_with_ten_new_b_families():
    """Even if New B uses 2 full_families in every one of the 5 domains (10 colliding families),
    all 5 domains still assemble 5 non-overlapping New C items (25 total, PASS)."""
    # Pick 2 families from each of the 5 expanded domains to put into the active New B mock.
    used_per_domain = {
        "electrostatics": ("cap_series_voltage", "cap_share_voltage"),
        "magnetism": ("flux_ramp_emf", "motional_emf"),
        "dc": ("loaded_divider", "match_power"),
        "three_phase": ("delta_active_power", "star_line_current"),
        "measurement": ("ammeter_shunt", "voltmeter_multiplier"),
    }
    majors = []
    num = 1
    for dom, kinds in used_per_domain.items():
        for k in kinds:
            row = ff.make_extension(k, 20261218, THEORY_MOCK_CORPUS)
            assert row["status"] == "candidate"
            majors.append({"number": num, "section": "A", "domain": dom, "kind": k, "parts": [row]})
            num += 1
    # Fill remaining 4 A-slots (electronics/ac) and 4 B-slots (18 offered majors = 22 parts).
    for idx in range(4):
        dom = "electronics" if idx < 2 else "ac"
        majors.append({
            "number": num, "section": "A", "domain": dom, "kind": f"syn_a_{idx}",
            "parts": [{"id": f"mock-a-{idx}", "case_fingerprint": f"mock-a-fp-{idx}",
                       "stem": f"合成電子交流A問題番号{idx}の独立検証用設問。", "domain": dom}],
        })
        num += 1
    for idx in range(4):
        dom = "ac" if idx < 3 else "electronics"
        majors.append({
            "number": num, "section": "B", "domain": dom, "kind": f"syn_b_{idx}",
            "parts": [
                {"id": f"mock-b-{idx}-a", "case_fingerprint": f"mock-b-fp-{idx}-a",
                 "stem": f"合成B問題{idx}の前半設問（独立検証用）。", "domain": dom},
                {"id": f"mock-b-{idx}-b", "case_fingerprint": f"mock-b-fp-{idx}-b",
                 "stem": f"合成B問題{idx}の後半設問（独立検証用）。", "domain": dom},
            ],
        })
        num += 1

    active_exam = {
        "schema": "v25-theory-elective-exam/1",
        "mode": "original",
        "presentation": "learner",
        "evidence": {"corpus_sha256": CORPUS_DIGEST},
        "items": majors,
    }
    active_practice = {
        "schema_version": "denken3-theory-bank-review/1",
        "mode": "practice",
        "subject": "theory",
        "presentation": "learner",
        "corpus_sha256": CORPUS_DIGEST,
        "items": [
            {"id": f"prac-{i}", "case_fingerprint": f"prac-fp-{i}",
             "stem": f"既存理論新C演習項目{i}の電子回路および交流回路専用文面。",
             "domain": "electronics" if i < 5 else "ac"}
            for i in range(10)
        ],
    }

    report = tpe.audit_against_active(THEORY_MOCK_CORPUS, active_exam, active_practice)
    assert report["status"] == "PASS", report
    assert report["eligible"] == 25
    for dom in tpe.EXPANDED_DOMAINS:
        dr = report["domains"][dom]
        assert dr["status"] == "PASS"
        assert dr["count"] == 5
        assert dr["against_mock"]["status"] == "PASS"
        assert dr["against_existing_practice"]["status"] == "PASS"


def test_new_ten_families_enforce_explicit_premises_and_physical_bounds():
    with pytest.raises(ValueError, match="coupling coefficient above unity"):
        solve_visible({"stem": ff._stem("mutual_inductance_emf", (4, 16, 101, 6, 4)), "choices": [{}] * 5})
    with pytest.raises(ValueError, match="nonphysical ammeter resistance"):
        solve_visible({"stem": ff._stem("ammeter_true_res", (2000, 10, 10)), "choices": [{}] * 5})
    for kind, phrase in (
        ("coulomb_equilibrium_dist", "他に電荷が存在しないとき、"),
        ("plate_cap_voltage_pull", "端効果と漏れ電流を無視し、"),
        ("rl_transient_current", "初期電流 0 の理想インダクタ"),
        ("ammeter_true_res", "内部抵抗が十分大きく消費電流を無視できる"),
    ):
        stem = ff._stem(kind, tuple(g[0] for g in ff.SPEC[kind][2]))
        assert phrase in stem
        with pytest.raises(ValueError, match="missing or ambiguous physical premise"):
            solve_visible({"stem": stem.replace(phrase, ""), "choices": [{}] * 5})
