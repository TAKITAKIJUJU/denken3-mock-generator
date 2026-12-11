"""LW_BIZ_FACILITY_CLOZE_A (Law Q3) generator with anti-heuristic validation.

Preserves statutory exceptions (never strips Art. 42(1) self-inspection exception),
eliminates the hint leak of '工事の開始前', and validates against:
- Majority-vote exploit (column-wise mode == correct)
- Minority-vote exploit (column-wise least frequent == correct)
- Duplicate rows
- Fixed row position bias (deterministic RNG shuffle per seed)
"""

from __future__ import annotations

from random import Random
from typing import Any, Sequence

from .compat import digest_v2, settle_law


def audit_cloze_heuristics(rows: Sequence[Sequence[str]], correct_idx_1based: int) -> dict[str, Any]:
    """Check column majority, minority, and length heuristics on a 5x4 table."""
    if len(rows) != 5 or len(set(tuple(r) for r in rows)) != 5:
        raise ValueError("Cloze table must contain 5 distinct rows.")
    correct = tuple(rows[correct_idx_1based - 1])
    num_cols = len(correct)

    maj_row: list[str] = []
    min_row: list[str] = []
    longest_row: list[str] = []
    for c in range(num_cols):
        counts: dict[str, int] = {}
        for r in rows:
            counts[r[c]] = counts.get(r[c], 0) + 1
        max_c = max(counts.values())
        min_c = min(counts.values())
        maj = [k for k, v in counts.items() if v == max_c]
        mn = [k for k, v in counts.items() if v == min_c]
        maj_row.append(maj[0] if len(maj) == 1 else "__TIE__")
        min_row.append(mn[0] if len(mn) == 1 else "__TIE__")
        max_len = max(len(k) for k in counts)
        longest = [k for k in counts if len(k) == max_len]
        longest_row.append(longest[0] if len(longest) == 1 else "__TIE__")

    return {
        "majority_exploit": tuple(maj_row) == correct,
        "minority_exploit": tuple(min_row) == correct,
        "longest_exploit": tuple(longest_row) == correct,
        "majority_row": maj_row,
        "minority_row": min_row,
    }


def cloze(
    seed: int,
    *,
    reference_date: str = "2026-04-01",
    evidence_verified: bool = False,
) -> tuple[dict[str, Any], list[int], dict[str, Any]]:
    """Generate LW_BIZ_FACILITY_CLOZE_A matching commit 2728e9a view/answer contract.

    Preserves the statutory exception in Art. 42(1) without leaking '工事' as a hint.
    """
    # Exact statutory framing: keeps exception clause '(第51条第1項又は第52条第1項の自主検査を伴うものを除く。)'
    # so the rule is NOT falsely over-generalized AND '工事' is not leaked right after (イ).
    stem = (
        "次の文章は、「電気事業法」（昭和39年法律第170号）第42条第1項および第43条第4項に基づく"
        "保安規程および主任技術者に関する記述である。"
        "事業用電気工作物（（ア）を除く。）を設置する者は、事業用電気工作物の工事、維持及び運用に関する"
        "保安を確保するため、主務省令で定めるところにより、保安を一体的に確保することが必要な事業用電気工作物の"
        "組織ごとに保安規程を定め、当該組織における事業用電気工作物の（イ）の開始前"
        "（第51条第1項又は第52条第1項の自主検査を伴う場合を除く。）に、主務大臣に（ウ）なければならない。"
        "また、主任技術者は、事業用電気工作物の工事、維持及び運用に関する保安の監督の職務を（エ）に行わなければならない。"
    )

    correct_tuple = ("小規模事業用電気工作物", "使用", "届け出", "誠実")
    # Balanced 5 distinct rows:
    # Col ア: 小規模(3), 一般用(2) -> maj=小規模 (match), min=一般用
    # Col イ: 工事(3), 使用(2)      -> maj=工事 (NO match), min=使用
    # Col ウ: 認可を受け(3), 届け出(2) -> maj=認可を受け (NO match), min=届け出
    # Col エ: 誠実(3), 公平(2)      -> maj=誠実 (match), min=公平
    # Result: neither majority_row nor minority_row matches correct_tuple!
    base_rows = [
        correct_tuple,
        ("一般用電気工作物", "工事", "認可を受け", "誠実"),
        ("小規模事業用電気工作物", "工事", "認可を受け", "公平"),
        ("一般用電気工作物", "使用", "認可を受け", "公平"),
        ("小規模事業用電気工作物", "工事", "届け出", "誠実"),
    ]

    rng = Random(f"LW_BIZ_FACILITY_CLOZE_A:{seed}")
    shuffled = list(base_rows)
    rng.shuffle(shuffled)
    ans_idx_1based = shuffled.index(correct_tuple) + 1

    heur = audit_cloze_heuristics(shuffled, ans_idx_1based)
    if heur["majority_exploit"] or heur["minority_exploit"]:
        raise ValueError(f"Cloze heuristic exploit detected: {heur}")

    view = {
        "stem": stem,
        "figure": None,
        "parts": [
            {
                "number": 1,
                "prompt": "空欄（ア）〜（エ）に当てはまる語句の組合せとして正しいものを選べ。",
                "columns": ["ア", "イ", "ウ", "エ"],
                "choices": [{"cells": list(r)} for r in shuffled],
            }
        ],
    }
    law_gate = settle_law(
        reference_date,
        "電気事業法第42条第1項・第43条第4項",
        evidence_verified=evidence_verified,
    )
    private_record = {
        "family": "LW_BIZ_FACILITY_CLOZE_A",
        "version": "joint9-v2",
        "seed": seed,
        "hash": digest_v2("LW_BIZ_FACILITY_CLOZE_A", seed, view),
        "answer": [ans_idx_1based],
        "status": law_gate,
        "heuristics": heur,
        "note": "HOLD/AUDIT_ONLY gate only; not third-party professional approval.",
    }
    return view, [ans_idx_1based], private_record
