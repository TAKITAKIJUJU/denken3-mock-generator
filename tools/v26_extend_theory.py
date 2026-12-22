"""Offline rehearsal only. Preserve the three original first sittings byte-for-row."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

from denken3.engine_foundation.v26 import route, trends


def checked_batch(raw, releases_raw, releases_pin):
    """Use an independently retained hash of OWNER_NATURAL_V26_RELEASES.json."""
    if sha256(releases_raw).hexdigest() != releases_pin:
        raise ValueError("HOLD release pin")
    config = json.loads(releases_raw)
    sizes = {"theory": 18, "power": 17, "law": 13}
    if (config.get("schema") != "denken3-v26-personal-release-v1"
            or config.get("zipSha256") != sha256(raw).hexdigest()
            or set(config["releases"]) != sizes.keys()
            or any(type(r.get("forms")) is not int or r["forms"] != 1
                   for r in config["releases"].values())):
        raise ValueError("HOLD original batch pin")
    batch = json.loads(raw)
    if set(batch) != sizes.keys():
        raise ValueError("HOLD subjects")
    for subject, size in sizes.items():
        forms = batch[subject]
        if not isinstance(forms, list) or len(forms) != 1:
            raise ValueError("HOLD sitting count")
        form = forms[0]
        if (form.get("schema") != "natural-mock/v2.6" or form.get("subject") != subject
                or len(form["majors"]) != size or subject == "law" and form.get("as_of") != "2026-04-01"):
            raise ValueError("HOLD first sitting")
    return batch


def extend(batch, figures, seed):
    if set(batch) != {"theory","power","law"} or any(len(forms) != 1 for forms in batch.values()):
        raise ValueError("expected three first sittings")
    first, = batch["theory"]
    if (set(figures) != {"20260322","20260830"} or
            any(type(v) is not list or len(v) != 18 or any(type(x) is not bool for x in v)
                for v in figures.values())):
        raise ValueError("missing reviewed diagram flags")
    marks = {("theory", stamp, i+1): value for stamp, values in figures.items()
             for i, value in enumerate(values)}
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
        current, ledger, seed, output, releases, pin = sys.argv[1:]
        path = Path(output).resolve()
        if any((p/".git").exists() for p in path.parents):
            raise ValueError()
        batch = checked_batch(Path(current).read_bytes(), Path(releases).read_bytes(), pin)
        data = extend(batch, json.loads(Path(ledger).read_bytes()), int(seed))
        raw = json.dumps(data,ensure_ascii=False)
        with path.open("x") as out:
            out.write(raw)
    except Exception:
        sys.exit("HOLD theory series")
