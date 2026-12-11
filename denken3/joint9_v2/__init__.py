"""joint9-v2 compatible modular components for Denken 3rd Class mock generator.

Designed against commit 2728e9a interface excerpts (04_現行実装インターフェース.txt).
Pure-Python + SymPy modules with minimal integration surface for Codex.
Law-focused revision (joint9-v2-law-r1) is isolated in `law_revised.py`.
"""

from .cloze import audit_cloze_heuristics, cloze
from .compat import (
    CandidateRejection,
    Family,
    digest_v2,
    displayed,
    labels,
    settle_law,
    stable_second,
    validate_scope,
)
from .distractors import (
    MisconceptionCandidate,
    generate_misconception_pool,
    select_four_distractors,
)
from .families import (
    ALL_FAMILY_IDS,
    SPECS,
    CandidateResult,
    candidate,
    mag_inductance_exact,
)
from .law_revised import (
    LAW_FAMILY_IDS,
    LAW_REVISED_SPECS,
    LAW_REVISION_VERSION,
    RevisedLawCandidateResult,
    RevisedLawSpec,
    audit_cloze_partial_knowledge,
    candidate_law_revised,
    cloze_revised,
    digest_law_revised,
    render_svg_ground_statutory,
    render_svg_withstand_revised,
)
from .topology import (
    Branch,
    CircuitGraph,
    TopologyError,
    render_figure_with_graph,
)

__all__ = [
    "ALL_FAMILY_IDS",
    "Branch",
    "CandidateRejection",
    "CandidateResult",
    "CircuitGraph",
    "Family",
    "LAW_FAMILY_IDS",
    "LAW_REVISED_SPECS",
    "LAW_REVISION_VERSION",
    "MisconceptionCandidate",
    "RevisedLawCandidateResult",
    "RevisedLawSpec",
    "SPECS",
    "TopologyError",
    "audit_cloze_heuristics",
    "audit_cloze_partial_knowledge",
    "candidate",
    "candidate_law_revised",
    "cloze",
    "cloze_revised",
    "digest_law_revised",
    "digest_v2",
    "displayed",
    "generate_misconception_pool",
    "labels",
    "mag_inductance_exact",
    "render_figure_with_graph",
    "render_svg_ground_statutory",
    "render_svg_withstand_revised",
    "select_four_distractors",
    "settle_law",
    "stable_second",
    "validate_scope",
]
