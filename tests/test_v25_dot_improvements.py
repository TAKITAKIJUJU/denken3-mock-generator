"""Regression tests for Dot v2.5 improvements:
1. Power New B C3 applied-band expansion -> structural_gate == REVIEW.
2. Theory New B Q17 & Q18 workload balance -> both routes structural_gate == REVIEW.
3. Theory New C 5-domain expansion (25 items) -> all gates, blind, SVG, non-overlap PASS.
"""
import re

from denken3.engine_foundation import full_families as ff
from denken3.engine_foundation import power_calc as pc
from denken3.engine_foundation import sector_assembly as sa
from denken3.engine_foundation import theory_full_exam as tfe
from denken3.engine_foundation import workload_calibration as w
from denken3.engine_foundation.full_family_blind import solve_visible
from denken3.engine_foundation.theory_practice_expansion import (
    EXPANDED_DOMAINS,
    assemble_all_expanded_theory_drills,
)

THEORY_MOCK_CORPUS = ("単体試験専用の架空比較文。",) * 579
POWER_MOCK_CORPUS = ("本番原典ではないテスト用プレースホルダー",) * 539


def test_power_new_b_reaches_review_with_c3_families():
    groups = []
    for seed in (20261218, 20261219, 20261220):
        for g in pc.generate_power_groups(seed=seed, corpus=POWER_MOCK_CORPUS):
            g.setdefault("source_type", "calculation")
            groups.append(g)

    power_k = [
        ("transmission", "pwk_ferranti", "無負荷送電線の受電端電圧上昇に関する基礎原理を述べる。"),
        ("transmission", "pwk_corona", "高圧架空電線のコロナ放電と電力損失の抑制対策を選ぶ。"),
        ("thermal", "pwk_hrsg", "コンバインドサイクル発電における排熱回収ボイラの役割。"),
        ("thermal", "pwk_regen", "汽力発電の再生サイクルで抽気給水加熱を行う熱力学的効果。"),
        ("substation", "pwk_buchholz", "油入変圧器のブッフホルツ継電器が検出する内部異常の仕組み。"),
        ("substation", "pwk_oltc", "負荷時タップ切換装置が電圧調整を行う際の限流インピーダンス。"),
        ("distribution", "pwk_feeder_restore", "配電線の事故区間自動検出と健全区間への融通復旧手順。"),
        ("distribution", "split_phase_loss", "単相三線式配電線路の中性線電流と負荷不平衡による損失増加。"),
        ("protection", "shunt_upstream_current", "力率改善用進相コンデンサ投入による電源側無効電流の低減効果。"),
        ("hydro", "bucket_turbine", "高落差水力発電所に適用されるペルトン水車のノズル噴流構造。"),
        ("hydro", "movable_runner", "低落差大流量で効率を維持するカプラン水車の可動羽根機構。"),
    ]
    k_groups = [
        {
            "id": f"mk-{idx}",
            "section": "A",
            "kind": kind,
            "source_type": "knowledge",
            "domain": dom,
            "parts": [
                {
                    "id": f"k-{idx}",
                    "case_fingerprint": f"kfp-{idx}",
                    "answer_index": idx % 5,
                    "stem": stem,
                    "past_score": 0.0,
                    "kind": kind,
                    "target": kind,
                }
            ],
        }
        for idx, (dom, kind, stem) in enumerate(power_k)
    ]

    exam = sa.assemble((groups + k_groups, [], []), "power", "original")
    res = w.compare("power", exam)["fixed"]
    assert res["structural_gate"] == "REVIEW"
    assert res["reasons"] == []
    assert res["estimate"]["applied"] >= 3
    assert res["estimate"]["A_qualitative"] == 11


def test_theory_new_b_both_q17_and_q18_reach_review():
    a_groups = []
    for seed in (20261218, 20261219):
        for row in ff.generate_extensions(seed, THEORY_MOCK_CORPUS):
            if row["status"] == "candidate":
                a_groups.append(tfe._group("A", [row]))

    for idx, (dom, kind, stem) in enumerate([
        ("electrostatics", "shield_cavity", "接地された導体球殻の内部空洞における静電遮蔽と電位分布の性質。"),
        ("magnetism", "coil_open_induction", "開放端コイルを貫く磁束の時間変化に対する起電力の向きと電流。"),
        ("measurement", "voltmeter_loading_judgment", "内部抵抗の異なる二つの電圧計を直列抵抗回路に接続したときの指示比較。"),
    ]):
        p = {
            "id": f"tk-{idx}", "kind": kind, "domain": dom, "target": kind, "stem": stem,
            "case_fingerprint": f"tkfp-{idx}", "answer_index": idx % 5, "status": "candidate", "gates_passed": True,
        }
        a_groups.append({"id": f"major-tk-{idx}", "section": "A", "domain": dom, "kind": kind, "source_type": "knowledge", "parts": [p]})

    for idx, (dom, kind, tgt, stem) in enumerate([
        ("electronics", "zener", "iz", "定電圧ダイオードを用いた安定化回路で負荷電流が変化したときのツェナー電流。"),
        ("electronics", "npn_fixed", "ib", "エミッタ接地固定バイアス増幅回路のベース電流。"),
        ("ac", "parallel_rlc", "z_ohm", "並列RLC交流回路の合成インピーダンス。"),
        ("ac", "series_rl_parallel_c", "i_rms_a", "RL直列枝とC並列枝からなる交流回路の全電流実効値。"),
    ]):
        p = {
            "id": f"ta-{idx}", "kind": kind, "domain": dom, "target": tgt, "stem": stem,
            "case_fingerprint": f"tafp-{idx}", "answer_index": (idx + 1) % 5, "status": "candidate", "gates_passed": True,
        }
        a_groups.append({"id": f"major-ta-{idx}", "section": "A", "domain": dom, "kind": kind, "parts": [p]})

    b_groups = [
        {
            "id": f"major-tb-{idx}", "section": "B", "domain": dom, "kind": kind,
            "parts": [
                {"id": f"tb-{idx}-{j}", "kind": kind, "domain": dom, "target": t, "answer_index": pos, "points": 5}
                for j, (t, pos) in enumerate(zip(tgts, positions))
            ],
        }
        for idx, (dom, kind, tgts, positions) in enumerate([
            ("ac", "parallel_rlc", ("z_ohm", "i_rms_a"), [0, 1]),
            ("ac", "series_rl_parallel_c", ("z_ohm", "i_rms_a"), [2, 3]),
            ("ac", "series_rc_parallel_l", ("z_ohm", "i_rms_a"), [4, 0]),
        ])
    ]

    chosen, _ = tfe._select(a_groups + b_groups, [])
    items = [
        {
            "number": idx, "section": g["section"], "domain": g["domain"], "kind": g["kind"],
            "parts": [{"kind": p["kind"], "target": p["target"], "points": 5} for p in g["parts"]],
        }
        for idx, g in enumerate(chosen, 1)
    ]
    items.append({
        "number": 18, "section": "B", "domain": "electronics", "kind": "npn_fixed",
        "parts": [{"kind": "npn_fixed", "target": "ib", "points": 5}, {"kind": "npn_fixed", "target": "vce", "points": 5}],
    })
    packet = {"subject": "theory", "mode": "original", "duration_minutes": 90, "max_points": 100, "items": items}
    res = w.compare("theory", packet)
    assert res["17"]["structural_gate"] == "REVIEW" and res["17"]["reasons"] == []
    assert res["18"]["structural_gate"] == "REVIEW" and res["18"]["reasons"] == []


def test_theory_new_c_five_domain_expansion():
    import pytest
    from denken3.engine_foundation.theory_practice_expansion import assemble_theory_domain_drill

    # Synthetic cross-mode evidence must include a real comparison, never an empty list.
    excluded = ({"id": "fixture-mock", "case_fingerprint": "fixture-cross",
                 "stem": "単体試験で比較対象の存在を検証するための模擬文章のみ。"},)
    bundle = assemble_all_expanded_theory_drills(THEORY_MOCK_CORPUS, exclude_parts=excluded)
    assert bundle["total_items"] == 25
    assert tuple(bundle["domains"]) == EXPANDED_DOMAINS
    for domain in EXPANDED_DOMAINS:
        drill = bundle["sets"][domain]
        assert drill["max_points"] == 25
        assert drill["evidence"]["set_size"] == 5
        assert drill["evidence"]["distinct_families"] == 5
        assert drill["evidence"]["cross_mode_guard"]["status"] == "PASS"
        assert drill["evidence"]["cross_mode_guard"]["pairs"] == 5
        pos = drill["evidence"]["position_counts"]
        assert len(pos) >= 3 and max(pos.values()) <= 2
        for item in drill["items"]:
            assert re.search(r"<svg\b", item["svg"])
            assert len(item["steps"]) >= 3
            assert len(item["distractor_reasons"]) == 4
            assert solve_visible({"stem": item["stem"], "choices": item["choices"]}) == item["answer_id"]

    # Cross-mode guard with 7 electrostatics families: 1 excluded still assembles 5 distinct non-overlapping families,
    # while excluding 3 families (leaving only 4 < 5) triggers fail-closed HOLD.
    used_items = tuple(
        ff.make_extension(k, 20261218, THEORY_MOCK_CORPUS)
        for k in ("cap_series_voltage", "cap_share_voltage", "cap_dielectric_voltage")
    )
    ok_drill = assemble_theory_domain_drill("electrostatics", THEORY_MOCK_CORPUS, exclude_parts=(used_items[0],))
    assert "cap_series_voltage" not in {item["kind"] for item in ok_drill["items"]}
    with pytest.raises(ValueError, match="HOLD"):
        assemble_theory_domain_drill("electrostatics", THEORY_MOCK_CORPUS, exclude_parts=used_items)
