"""joint_next3_v1: Independent pilot package for the 3 selected Denken 3rd Class families.

Target families:
- TH_DC_THV_MAXP_A    (Theory / DC Circuit / Two-source Thevenin & Max Power)
- PW_NUC_LWR_CLOZE_A  (Power / Nuclear LWR / 4-slot 5-choice Cloze Table)
- LW_FAC_DEMAND_TRF_B (Law / Facility Management / Daily Load Curve & Transformer Loss)
"""

from .adapter import (
    UNIFIED_PUBLIC_CONTRACT_KEYS,
    UnifiedCandidateEnvelope,
    generate_unified_candidate,
    verify_view_contract,
)
from .blind_export import build_blind_audit_zip, render_blind_html
from .cloze_lwr import (
    LWR_TEMPLATES,
    ClozeTemplate,
    audit_cloze_resistance,
    generate_pw_nuc_lwr_cloze,
)
from .core import (
    PACKAGE_VERSION,
    CandidateRejection,
    FamilySpec,
    digest_next3_v1,
    display_digits,
    displayed,
    labels_with_margin,
    verify_audit_hash,
)
from .distractors import (
    MisconceptionCandidate,
    generate_dc_thevenin_distractors,
    generate_fac_demand_distractors,
    select_four_distractors,
)
from .families import (
    NEXT3_FAMILY_IDS,
    SPECS,
    CandidateResult,
    assert_no_public_leak,
    candidate,
    indep_dc_thevenin,
    indep_fac_demand_trf,
    solve_dc_thevenin,
    solve_fac_demand_trf,
)
from .topology import (
    Branch,
    CircuitGraph,
    TopologyError,
    build_dc_thevenin_graph,
    render_daily_load_curve_svg,
    render_dc_thevenin_svg,
    validate_load_blocks,
)

__all__ = [
    "Branch",
    "CandidateRejection",
    "CandidateResult",
    "CircuitGraph",
    "ClozeTemplate",
    "FamilySpec",
    "LWR_TEMPLATES",
    "MisconceptionCandidate",
    "NEXT3_FAMILY_IDS",
    "PACKAGE_VERSION",
    "SPECS",
    "TopologyError",
    "UNIFIED_PUBLIC_CONTRACT_KEYS",
    "UnifiedCandidateEnvelope",
    "assert_no_public_leak",
    "audit_cloze_resistance",
    "build_blind_audit_zip",
    "build_dc_thevenin_graph",
    "candidate",
    "digest_next3_v1",
    "display_digits",
    "displayed",
    "generate_dc_thevenin_distractors",
    "generate_fac_demand_distractors",
    "generate_pw_nuc_lwr_cloze",
    "generate_unified_candidate",
    "indep_dc_thevenin",
    "indep_fac_demand_trf",
    "labels_with_margin",
    "render_blind_html",
    "render_daily_load_curve_svg",
    "render_dc_thevenin_svg",
    "select_four_distractors",
    "solve_dc_thevenin",
    "solve_fac_demand_trf",
    "validate_load_blocks",
    "verify_audit_hash",
    "verify_view_contract",
]
