"""Offline rehearsal only. Preserve the three original first sittings byte-for-row."""
import json
import os
from pathlib import Path
import sys

from denken3.engine_foundation.v26 import route, trends


def extend(batch, figures, seed):
    if set(batch) != {"theory","power","law"} or any(len(forms) != 1 for forms in batch.values()):
        raise ValueError("expected three first sittings")
    first, = batch["theory"]
    marks = {("theory", stamp, i+1): value for stamp, values in figures.items()
             for i, value in enumerate(values)}
    if set(figures) != {"20260322","20260830"} or len(marks) != 36:
        raise ValueError("missing reviewed diagram flags")
    split = trends.summarize(trends.written_rows(marks), {2026})
    previous = first["majors"]
    excluded = {m["family"] for m in previous}
    if len(excluded) != 18 or "transient" not in excluded:
        raise ValueError("unexpected first sitting")
    added = route.generate_series("theory", count=2, registry={}, as_of=first["as_of"], seed=seed,
                                  previous=excluded, trends=split)
    all_rows = previous + [m for form in added for m in form["majors"]]
    if len({m["family"] for m in all_rows}) != 54 or route.legacy._candidate_conflicts(all_rows):
        raise ValueError("HOLD repeated material")
    for form in added:
        form["holdout_2026"] = trends.evaluate_holdout(form,split)
    return {**batch, "theory":[first,*added]}


if __name__ == "__main__":
    try:
        os.umask(0o077)
        current, ledger, seed, output = sys.argv[1:]
        path = Path(output).resolve()
        if any((p/".git").exists() for p in path.parents):
            raise ValueError()
        data = extend(json.loads(Path(current).read_bytes()), json.loads(Path(ledger).read_bytes()), int(seed))
        raw = json.dumps(data,ensure_ascii=False)
        with path.open("x") as out:
            out.write(raw)
    except Exception:
        sys.exit("HOLD theory series")
