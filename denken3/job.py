"""Atomic job checkpoints with a bounded revision budget and immutable deliveries."""

from contextlib import contextmanager
from fcntl import flock, LOCK_EX
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .exam import ROOT, VerifiedItem, answer_position_warnings, build
from .models import FixedRules, Item, digest, duplicate_signature
from .recipes import build_numeric
from .verify import verify

MAX_REVISIONS = 3


def file_digest(path):
    return sha256(path.read_bytes()).hexdigest()


def engine_hash():
    paths = [*ROOT.glob("denken3/*.py"), *ROOT.glob("templates/*.j2"),
             ROOT / "requirements.lock", ROOT / "config/laws_registry.json"]
    return digest({path.name: file_digest(path) for path in paths})


def write_atomic(path, data, *, immutable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() == data:
            return
        if immutable:
            raise ValueError(f"Refusing to overwrite fixed artifact {path}; use a new revision")
    with NamedTemporaryFile(dir=path.parent, prefix=".tmp-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


def save_json(path, value, *, immutable=False):
    write_atomic(path, (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode(),
                 immutable=immutable)


@contextmanager
def job_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("a") as stream:
        flock(stream, LOCK_EX)
        yield


def generate(directory):
    """Write the two generated, two authored, and one negative input in staging."""
    staging = directory / "staging"
    ac = build_numeric("rl-loop", 15)
    dc = build_numeric("series-parallel", 15)
    invalid = dc.model_copy(deep=True, update={"id": "negative-control"})
    invalid.parts[0].expected = "0"
    for item in (ac, dc, invalid):
        save_json(staging / f"{item.id}.json", item.model_dump(mode="json"), immutable=True)
    for name in ("charge", "measurement"):
        item = Item.model_validate_json((ROOT / "fixtures" / f"{name}.json").read_bytes())
        save_json(staging / f"{item.id}.json", item.model_dump(mode="json"), immutable=True)


def verify_staged(directory, rules, *, checkpoints=None, max_revisions=MAX_REVISIONS):
    state_path = directory / "state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"items": {}}
    provenance = engine_hash()
    entries = {}
    reused = 0
    verified = 0
    signatures = set()
    for path in sorted((directory / "staging").glob("*.json")):
        staged = path.read_bytes()
        fingerprint = sha256(staged).hexdigest()
        prior = state["items"].get(path.stem, {})
        working = directory / "working" / f"{path.stem}.json"
        revisions = prior.get("revisions", [])
        basis = digest([fingerprint, rules, provenance])
        item = None
        try:
            item = Item.model_validate_json(staged)
            if item.id != path.stem:
                raise ValueError("staging ID does not match filename")
        except ValueError:
            item = None

        if prior.get("basis") == basis and working.exists() and file_digest(working) == prior.get("evidence_hash"):
            result = json.loads(working.read_text())
            reused += 1
        else:
            if fingerprint not in revisions and len(revisions) >= max_revisions:
                result = failure("E_RETRY_LIMIT", "hold")
            elif (item is not None and prior.get("accepted_input") != fingerprint and
                  item.revision <= (prior.get("accepted_revision") or 0)):
                result = failure("E_REVISION_REQUIRED", "hold")
            elif item is None:
                result = failure("E_SCHEMA_INVALID", "rejected")
            else:
                try:
                    result = verify(item, rules)
                except Exception as exc:
                    result = failure("E_INTERNAL_ERROR", "hold", type(exc).__name__)
                verified += 1
            save_json(working, result)
            # Keep historical revision digests even when checker or rules change.
            revisions = list(dict.fromkeys([*revisions, fingerprint]))[:max_revisions]
        if item is not None and result["status"] == "audit_pending":
            signature = duplicate_signature(item)
            if signature in signatures:
                result = failure("E_DUPLICATE", "rejected")
            else:
                entries[item.id] = VerifiedItem(item, result)
                signatures.add(signature)
        accepted_revision = prior.get("accepted_revision")
        if item and (accepted_revision is None or item.revision > accepted_revision) and result.get("hashes"):
            accepted_revision = item.revision
        accepted_input = fingerprint if item and result.get("hashes") else prior.get("accepted_input")
        state["items"][path.stem] = {
            "accepted_revision": accepted_revision, "accepted_input": accepted_input,
            "basis": basis, "input_sha256": fingerprint, "revisions": revisions, "status": result["status"],
            "hashes": result.get("hashes"), "verification": result.get("verification"),
            "diagnostics": result["diagnostics"], "evidence_hash": file_digest(working),
        }
        save_json(state_path, state)
        if checkpoints:
            checkpoints(path.stem)
    return entries, state, verified, reused


def failure(code, status, evidence=None):
    return {"status": status, "diagnostics": [{"code": code, "location": "staging",
                                               "severity": "hold" if status == "hold" else "error",
                                               "evidence": evidence or code}]}


def deliver(destination, entries, rules):
    locked, html, blind = build(rules, entries)
    html_bytes = html.encode()
    blind_bytes = blind.encode()
    manifest = {"definition": locked, "exam_hash": digest(locked),
                "html_sha256": sha256(html_bytes).hexdigest(),
                "blind_sha256": sha256(blind_bytes).hexdigest(), "engine_hash": engine_hash()}
    basename = rules["id"]
    with job_lock(destination):
        outputs = [(destination / f"{basename}.html", html_bytes),
                   (destination / f"{basename}-blind.html", blind_bytes),
                   (destination / f"{basename}.json", (json.dumps(manifest, ensure_ascii=False,
                       sort_keys=True, indent=2) + "\n").encode())]
        for path, data in outputs:
            if path.exists() and path.read_bytes() != data:
                raise ValueError(f"Fixed delivery differs at {path}; choose a new exam revision.")
        for path, data in outputs:
            write_atomic(path, data, immutable=True)
        if any(path.read_bytes() != data for path, data in outputs):
            raise OSError("Delivery failed read-back verification")
    return manifest


def run(directory, destination, *, checkpoints=None, rules=None):
    rules = rules or json.loads((ROOT / "config/exam_rules.json").read_text())["technical_prototype"]
    rules = FixedRules.model_validate(rules).model_dump()
    if directory.resolve() == destination.resolve():
        raise ValueError("Job and delivery directories must be distinct.")
    with job_lock(directory):
        entries, state, verified, reused = verify_staged(directory, rules, checkpoints=checkpoints)
        manifest = deliver(destination, entries, rules)
    return {
        "exam": manifest["definition"]["rules"]["id"],
        "exam_hash": manifest["exam_hash"],
        "html_sha256": manifest["html_sha256"],
        "reverified": verified, "reused": reused,
        "answer_position_warnings": answer_position_warnings(rules, entries),
        "items": {k: {"status": v["status"], "diagnostics": [d["code"] for d in v["diagnostics"]]}
                  for k, v in state["items"].items()},
    }
