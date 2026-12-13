"""Offline-only Phase 3 generation and inspection. Emits no material to stdout."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
from tempfile import mkdtemp
from typing import Literal

from pydantic import Field

from .models import ID, Model, canonical, digest

SCHEMA = "phase3-local-review-v1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DOMAINS = ("theory-c", "theory-d", "power", "law")
MAX_ARTIFACT = 8_000_000
MAX_FILES = 300
COMPONENTS = ("body", "figures", "explanation", "scoring")


class DraftRequest(Model):
    request: ID
    seed: int = Field(ge=0, le=2**31-1)
    scope: Literal["theory-c", "theory-d", "power", "law"]
    intent: Literal["isolated-review"] = "isolated-review"


def _hash(path):
    with path.open("rb") as fp:
        return file_digest(fp, "sha256").hexdigest()


def snapshot_dependencies():
    """Version the tracked transitive code and renderer inputs, not only the CLI."""
    includes = []
    for namespace in ("denken3", "config", "schemas", "templates", "fixtures"):
        base = ROOT/namespace
        includes += [p for p in base.rglob("*") if p.is_file() and p.suffix in
                     (".py",".json",".sql",".svg",".j2",".toml",".txt") and "__pycache__" not in p.parts]
    includes += [ROOT/"requirements.lock",ROOT/"pyproject.toml"]
    return {p.relative_to(ROOT).as_posix():_hash(p) for p in sorted(set(includes))}


def impact(old, new):
    """Return changed paths. A non-empty result requires revalidation, never approval."""
    return sorted(k for k in set(old)|set(new) if k not in old or k not in new or old[k]!=new[k])


def receipt_binding(*, components, source, rules, recipe, verifier, dependencies):
    """Evidence identity for review; this is not a signing or approval authority."""
    hex_digest = re.compile(r"[0-9a-f]{64}").fullmatch
    if not isinstance(components,dict) or set(components)!=set(COMPONENTS):
        raise ValueError("exactly_four_review_components_required")
    refs={"source": source,"rules":rules,"recipe":recipe,"verifier":verifier}
    if (not isinstance(dependencies,dict)
            or any(not isinstance(k,str) or not k for k in dependencies)
            or any(not isinstance(v,str) or not hex_digest(v)
                   for v in [*components.values(),*refs.values(),*dependencies.values()])):
        raise ValueError("unversioned_review_dependency")
    return digest({"schema":SCHEMA,"components":components,"references":refs,"dependencies":dependencies})


def _store(path, payload):
    with path.open("xb") as f:
        f.write(payload if isinstance(payload, bytes) else canonical(payload))


def _json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_ARTIFACT:
        raise ValueError("invalid_local_artifact")
    return json.loads(path.read_bytes())


def private_files(root):
    found={}
    total=0
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise ValueError("local_review_pack_has_symlink")
        rel=p.relative_to(root).as_posix()
        if p.is_dir():
            if rel.split("/")[0] not in ("blind","expert"):
                raise ValueError("unexpected_pack_path")
            continue
        if not p.is_file() or p.stat().st_nlink!=1:
            raise ValueError("invalid_local_artifact")
        if rel=="manifest.json":
            continue
        if not rel.startswith(("blind/","expert/")):
            raise ValueError("unexpected_pack_path")
        total+=p.stat().st_size
        if len(found)>=MAX_FILES or p.stat().st_size>MAX_ARTIFACT or total>40_000_000:
            raise ValueError("local_review_pack_limit")
        found[rel]=_hash(p)
    if not any(p.startswith("blind/") for p in found) or not any(p.startswith("expert/") for p in found):
        raise ValueError("blind_and_expert_require_separate_artifacts")
    return found


def _destination(request_id):
    # Do not accept POSIX paths from a job message. Review output can only land
    # in the existing repo-ignored workspace. Protect the parent from links.
    base=ROOT/".catalog-data"
    work=base/"phase3-review"
    for p in (base,work):
        if p.is_symlink():
            raise ValueError("local_review_directory_symlink")
        p.mkdir(mode=0o700,exist_ok=True)
    return work/request_id


def inspect_pack(root, request, *, source_sha=None):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid_review_directory")
    m=_json(root/"manifest.json")
    if (m.get("schema")!=SCHEMA or m.get("request")!=request.model_dump()
            or m.get("eligibility")!="HOLD" or m.get("approval")!="pending"
            or m.get("source_sha256")!=source_sha
            or m.get("outputs")!=private_files(root)):
        raise ValueError("review_manifest_or_request_changed")
    if impact(m.get("dependencies",{}),snapshot_dependencies()):
        raise ValueError("stale_review_dependencies")
    if m.get("attempt_binding")!=_manifest_identity(m):
        raise ValueError("manifest_binding_mismatch")
    return {k:m[k] for k in ("schema","eligibility","approval","attempt_binding","counts")}


def _manifest_identity(m):
    return digest({k:m[k] for k in ("schema","request","eligibility","approval",
                                   "source_sha256","dependencies","outputs","counts")})


def summary(scope, seed):
    if scope=="theory-c":
        from .phase3_c import theory_report
        return theory_report()
    if scope=="theory-d":
        from .phase3_d import d_summary
        return d_summary(seed)
    if scope=="power":
        from .phase3_power import power_summary
        return power_summary(seed)
    if scope=="law":
        from .phase3_law import law_summary
        return law_summary(seed)
    raise ValueError("unknown_scope")


def _make_pack(request, stage, catalog=None):
    scope,seed=request.scope,request.seed
    blind,expert=stage/"blind",stage/"expert"
    if scope=="theory-c":
        from .phase3_c import PROFILES, stage_frame, review_pack
        for name in PROFILES:
            paper,review=review_pack(name,stage_frame(name))
            _store(blind/(name+".html"),paper.encode("utf-8"))
            _store(expert/(name+".json"),review)
        return summary(scope,seed)
    if scope=="theory-d":
        from .phase3_d import prepare_d
        # Authoring module writes only to a private, fresh path. Repartition
        # its fixed preview and exam-only projections into separate folders.
        d=expert/"d"
        result=prepare_d(d,seed,catalog=catalog)
        for p in sorted(d.rglob("*")):
            if p.is_file() and p.name in ("blind.html","blind.json"):
                q=blind/(("fixed-" if len(p.relative_to(d).parts)>1 else "")+p.name)
                if q.exists():
                    raise ValueError("ambiguous_blind_projection")
                p.rename(q)
        return result
    if scope=="power":
        from .phase3_power import power_packs
        a,b=power_packs(seed)
    else:
        from .phase3_law import law_packs
        a,b=law_packs(seed)
    _store(blind/"items.json",a)
    _store(expert/"reviews.json",b)
    return summary(scope,seed)


def prepare(request, *, catalog=None, catalog_sha=None):
    """One bounded local attempt. Same request is replayable only at same versions.

    New content waits for separate independent review. This never reads a
    private source path unless the caller explicitly supplies and hashes it.
    """
    request=DraftRequest.model_validate(request)
    if catalog is not None:
        from .phase3_source import open_readonly
        from contextlib import closing
        catalog=Path(catalog)
        if request.scope!="theory-d" or catalog.is_symlink():
            raise ValueError("catalog_not_supported_by_this_scope")
        if not isinstance(catalog_sha,str) or _hash(catalog)!=catalog_sha:
            raise ValueError("private_source_fingerprint_mismatch")
        with closing(open_readonly(catalog)):
            pass
    elif catalog_sha is not None:
        raise ValueError("cannot_bind_unread_source")
    seed=request.seed
    if request.scope=="theory-c" and seed!=0:
        raise ValueError("theory_c_uses_pinned_profile_seeds")
    dest=_destination(request.request)
    if dest.exists() or dest.is_symlink():
        return inspect_pack(dest,request,source_sha=catalog_sha)
    tmp=Path(mkdtemp(prefix=".stage-",dir=dest.parent))
    try:
        for p in (tmp/"blind",tmp/"expert"):
            p.mkdir(mode=0o700)
        before=snapshot_dependencies()
        counts=_make_pack(request,tmp,catalog)
        if impact(before,snapshot_dependencies()):
            raise ValueError("dependencies_changed_during_generation")
        m={"schema":SCHEMA,"request":request.model_dump(),"eligibility":"HOLD","approval":"pending",
           "source_sha256":catalog_sha,"dependencies":before,"outputs":private_files(tmp),"counts":counts}
        m["attempt_binding"]=_manifest_identity(m)
        _store(tmp/"manifest.json",m)
        checked=inspect_pack(tmp,request,source_sha=catalog_sha)
        tmp.rename(dest)
        return checked
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("summary","prepare","inspect"))
    parser.add_argument("scope",choices=DOMAINS)
    parser.add_argument("--seed",type=int,default=0)
    parser.add_argument("--request",default="local-review")
    parser.add_argument("--catalog",type=Path)
    parser.add_argument("--catalog-sha")
    args=parser.parse_args()
    if args.action=="summary" and (args.catalog or args.catalog_sha):
        parser.error("Summary does not read private source files.")
    if args.action=="inspect" and args.catalog:
        parser.error("Inspect verifies the prior binding without opening a catalog.")
    try:
        r=DraftRequest(request=args.request,scope=args.scope,seed=args.seed)
        if r.scope=="theory-c" and r.seed!=0:
            raise ValueError("theory_c_uses_pinned_profile_seeds")
        if args.action=="summary":
            result=summary(r.scope,r.seed)
        elif args.action=="prepare":
            result=prepare(r,catalog=args.catalog,catalog_sha=args.catalog_sha)
        else:
            result=inspect_pack(_destination(r.request),r,source_sha=args.catalog_sha)
    except Exception as exc:
        # No input text, resource paths, database content, or answer data on stderr.
        parser.exit(1,json.dumps({"state":"hold_or_failed","error_type":type(exc).__name__})+"\n")
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))


if __name__=="__main__":
    main()
