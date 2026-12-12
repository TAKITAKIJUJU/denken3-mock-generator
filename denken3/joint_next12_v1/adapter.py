"""Minimal-diff unified adapter across all 24 families without mutating joint9_v2 or frozen pilot theory."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Dict, List

from ..joint9_v2_bridge import SUBJECTS, held_candidate

from .batch1 import (
    generate_lw_tech_ins_res_table_a,
    generate_pw_trans_pz_short_b,
    generate_th_trans_sw_rc_a,
)
from .batch2 import (
    generate_lw_tech_ground_abcd_a,
    generate_pw_cable_sheath_err_a,
    generate_th_3ph_dy_load_b,
)
from .batch3 import (
    generate_lw_sublaw_constr_pse_a,
    generate_pw_sub_diff_prot_a,
    generate_th_meas_bridge_err_a,
)
from .batch4 import (
    generate_lw_tech_overhead_clear_a,
    generate_pw_dist_1ph3w_unbal_a,
    generate_th_elec_hall_b,
)
from .core import (
    FROZEN_PILOT_THEORY_HASH,
    FROZEN_PILOT_THEORY_ID,
    project_blind_audit,
    project_examinee,
)
from .pilot_revised import (
    generate_lw_fac_demand_trf_b_r2,
    generate_pw_nuc_lwr_cloze_a_r2,
)

JOINT9_FROZEN_IDS = (
    "TH_MAG_GAP_IND_A",
    "TH_AC_RLC_RES_B",
    "TH_BJT_BIAS_AMP_B",
    "PW_DIST_VDROP_PF_B",
    "PW_SUB_TRF_PAR_B",
    "PW_THERM_EFF_FUEL_A",
    "LW_TECH_BGROUND_B",
    "LW_TECH_WITHSTAND_B",
    "LW_BIZ_FACILITY_CLOZE_A",
)

JOINT9_LAW_IDS = frozenset({
    "LW_TECH_BGROUND_B",
    "LW_TECH_WITHSTAND_B",
    "LW_BIZ_FACILITY_CLOZE_A",
})

PILOT_REVISED_REGISTRY: Dict[str, Callable[[int], Dict[str, Any]]] = {
    "PW_NUC_LWR_CLOZE_A": generate_pw_nuc_lwr_cloze_a_r2,
    "LW_FAC_DEMAND_TRF_B": generate_lw_fac_demand_trf_b_r2,
}

NEXT12_REGISTRY: Dict[str, Callable[[int], Dict[str, Any]]] = {
    # Batch 1
    "TH_TRANS_SW_RC_A": generate_th_trans_sw_rc_a,
    "PW_TRANS_PZ_SHORT_B": generate_pw_trans_pz_short_b,
    "LW_TECH_INS_RES_TABLE_A": generate_lw_tech_ins_res_table_a,
    # Batch 2
    "TH_3PH_DY_LOAD_B": generate_th_3ph_dy_load_b,
    "PW_CABLE_SHEATH_ERR_A": generate_pw_cable_sheath_err_a,
    "LW_TECH_GROUND_ABCD_A": generate_lw_tech_ground_abcd_a,
    # Batch 3
    "TH_MEAS_BRIDGE_ERR_A": generate_th_meas_bridge_err_a,
    "PW_SUB_DIFF_PROT_A": generate_pw_sub_diff_prot_a,
    "LW_SUBLAW_CONSTR_PSE_A": generate_lw_sublaw_constr_pse_a,
    # Batch 4
    "TH_ELEC_HALL_B": generate_th_elec_hall_b,
    "PW_DIST_1PH3W_UNBAL_A": generate_pw_dist_1ph3w_unbal_a,
    "LW_TECH_OVERHEAD_CLEAR_A": generate_lw_tech_overhead_clear_a,
}

CHANGED_AND_NEW_14_IDS: List[str] = list(PILOT_REVISED_REGISTRY.keys()) + list(NEXT12_REGISTRY.keys())


def _wrap_legacy_candidate(family_id: str, seed: int, res: Any) -> Dict[str, Any]:
    """Convert frozen joint_next3_v1 / joint9_v2 CandidateResult to unified dict without mutating source."""
    pr = dict(res.private_record)
    view = deepcopy(res.view)
    audit_hash = pr.get("hash") or pr.get("audit_input_hash")
    parts = view["parts"]
    subjects = {"theory": "理論", "power": "電力", "law": "法規"}
    subject = next(subjects[key] for key, prefix in SUBJECTS.items() if family_id.startswith(prefix))
    if pr["family"] != family_id or pr["seed"] != seed or pr.get("subject", subject) != subject:
        raise ValueError("legacy candidate metadata differs")
    if len(parts) == 1:
        choices: Any = parts[0].get("choices", [])
        fmt = "A"
    else:
        choices = {
            chr(ord("a") + i): p.get("choices", [])
            for i, p in enumerate(parts)
        }
        fmt = "B"
    return {
        "version": pr.get("version"),
        "family_id": family_id,
        "subject": subject,
        "topic": pr.get("topic", ""),
        "format": fmt,
        "subquestion_count": max(1, len(parts)),
        "seed": seed,
        "law_dependency": pr.get("law_dependency", "STATUTORY" if family_id in JOINT9_LAW_IDS else "NONE"),
        "law_status": "HOLD" if family_id in JOINT9_LAW_IDS else pr.get("status", "NOT_APPLICABLE"),
        "inputs": pr.get("inputs", {}),
        "prompt": view.get("stem", ""),
        "figure_svg": view.get("figure"),
        "choices_table": None,
        "parts": parts,
        "choices": choices,
        "choice_order": [],
        "audit_input_hash": audit_hash,
        "answer": list(res.answers) if hasattr(res, "answers") else pr.get("answer"),
        "explanation": pr.get("explanation", ""),
        "private_meta": pr,
    }


def _generate_frozen_pilot_theory(seed: int) -> Dict[str, Any]:
    """Delegate read-only to frozen joint_next3_v1 for TH_DC_THV_MAXP_A."""
    from denken3 import joint_next3_v1

    res = joint_next3_v1.candidate(FROZEN_PILOT_THEORY_ID, seed)
    item = _wrap_legacy_candidate(FROZEN_PILOT_THEORY_ID, seed, res)
    if seed == 20261 and item.get("audit_input_hash") != FROZEN_PILOT_THEORY_HASH:
        raise RuntimeError(
            f"Frozen TH_DC_THV_MAXP_A hash drift detected: {item.get('audit_input_hash')}"
        )
    return item


def _generate_joint9_readonly(family_id: str, seed: int) -> Dict[str, Any]:
    """Use the same law HOLD boundary as the existing receipt intake."""
    return _wrap_legacy_candidate(family_id, seed, held_candidate(family_id, seed))


def generate_any_24(
    family_id: str,
    seed: int,
    *,
    projection: str = "private",
) -> Dict[str, Any]:
    """Unified non-destructive dispatcher for all 24 families.

    projection: 'private' | 'blind_audit' | 'examinee'
    """
    if family_id in NEXT12_REGISTRY:
        item = NEXT12_REGISTRY[family_id](seed)
    elif family_id in PILOT_REVISED_REGISTRY:
        item = PILOT_REVISED_REGISTRY[family_id](seed)
    elif family_id == FROZEN_PILOT_THEORY_ID:
        item = _generate_frozen_pilot_theory(seed)
    elif family_id in JOINT9_FROZEN_IDS:
        item = _generate_joint9_readonly(family_id, seed)
    else:
        raise KeyError(f"Unknown family_id: {family_id}")

    if projection == "private":
        return item
    if projection == "blind_audit":
        return project_blind_audit(item)
    if projection == "examinee":
        return project_examinee(item)
    raise ValueError(f"Unsupported projection mode: {projection}")


def list_all_24_families() -> Dict[str, List[str]]:
    return {
        "joint9_frozen": list(JOINT9_FROZEN_IDS),
        "pilot_frozen": [FROZEN_PILOT_THEORY_ID],
        "pilot_revised_r2": list(PILOT_REVISED_REGISTRY.keys()),
        "next12_v1": list(NEXT12_REGISTRY.keys()),
    }
