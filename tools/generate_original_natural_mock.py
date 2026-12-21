"""CLI entrypoint for Route 1: original-only 3x2 natural mock generation & verification.

Separate from tools/phase2a_dot.py (which remains unchanged for the 3-origin
mixed contract). Writes ONLY outside any .git directory with umask 077 and
prints ONLY privacy-safe aggregate summaries (never stems, answers, or explanations).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from denken3.engine_foundation.original_natural_mock import generate, verify


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Route 1: original-only 3x2 natural mock generator & verifier"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="Generate and verify Theory 3x18 + Power 3x17 original-only mocks")
    g.add_argument("--out", required=True, help="Output JSON path (must be outside any .git repository)")
    g.add_argument("--seed", type=int, default=20261221, help="Deterministic integer seed")
    g.add_argument("--corpus-zip", default=None, help="Optional private corpus replay ZIP (579 Theory / 539 Power)")
    g.add_argument("--variants", type=int, default=4, help="Candidate seed variants per family (default: 4)")
    g.add_argument("--max-seconds", type=int, default=30, help="CP-SAT timeout per subject (default: 30)")
    g.add_argument("--json", action="store_true", help="Print privacy-safe summary as JSON")

    v = sub.add_parser("verify", help="Independently verify an existing Route 1 batch JSON")
    v.add_argument("--batch", required=True, help="Path to generated batch JSON")
    v.add_argument("--json", action="store_true", help="Print privacy-safe summary as JSON")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "generate":
            summary = generate(
                args.out,
                seed=args.seed,
                corpus_zip=args.corpus_zip,
                variants=args.variants,
                max_seconds=args.max_seconds,
            )
        else:
            summary = verify(args.batch)
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        th = summary["subjects"]["theory"]
        pw = summary["subjects"]["power"]
        print(
            f"PASS theory={th['forms_count']} power={pw['forms_count']} "
            f"theory_families={th['unique_families_across_3_forms']} "
            f"power_families={pw['unique_families_across_3_forms']} "
            f"sparse_power={len(set(pw['sparse_lu_families_across_3_forms']))} "
            f"approval={str(summary['approval']).lower()}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
