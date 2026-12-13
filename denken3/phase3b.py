"""Offline second-pass inspection. No deployment, publication or approval path."""
from __future__ import annotations

import argparse
from contextlib import closing
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from tempfile import mkdtemp
from typing import Literal

from pydantic import Field

from .models import ID, Model, digest, canonical
from . import phase3

SCHEMA = "phase3b-local-review-v1"
SCOPES = ("power", "law", "theory-d")
KEY = re.compile(r"[0-9a-f]{64}\Z")
MODE = re.compile(r"[CD]\Z")
SHAPE = {"power": (17, 20, 90), "law": (13, 16, 65)}


class Request(Model):
    request: ID
    seed: int = Field(ge=0, le=2**31 - 1, strict=True)
    scope: Literal["power", "law", "theory-d"]
    intent: Literal["isolated-review"] = "isolated-review"


class BlindHTML(HTMLParser):
    """Structural no-key/no-network smoke test, not an HTML sanitizer."""
    forbidden = {"script", "input", "iframe", "object", "link", "embed", "base", "form", "image", "foreignobject", "audio", "video"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = {"section": 0, "svg": 0, "ol": 0}

    def handle_starttag(self, tag, attrs):
        if tag in self.forbidden:
            raise ValueError("active_blind_document")
        if tag == "meta" and any(k == "http-equiv" for k, _ in attrs):
            values = dict(attrs)
            if (len(values) != len(attrs) or values.get("http-equiv","").casefold() != "content-security-policy"
                    or values.get("content") not in {"default-src 'none'", "default-src 'none'; style-src 'unsafe-inline'"}):
                raise ValueError("active_blind_document")
        for k, v in attrs:
            if k.startswith("on") or k in {"data-answer", "data-correct", "src", "srcset", "action", "formaction", "poster"}:
                raise ValueError("unsafe_blind_attribute")
            if k.endswith("href") and (not v or not v.startswith("#")):
                raise ValueError("external_blind_reference")
        if tag in self.tags:
            self.tags[tag] += 1


def check_html(html, scope):
    if not isinstance(html, str) or len(html.encode()) > phase3.MAX_ARTIFACT:
        raise ValueError("invalid_blind_document")
    if re.search(r"(?i)@import\b|url\s*\(\s*(?!#)[^#]|\b(?:final_answer|correct_choice|answer_key)\b", html):
        raise ValueError("blind_unexpected_reference_or_key")
    parser = BlindHTML()
    parser.feed(html)
    parser.close()
    if parser.tags["section"] != SHAPE[scope][0] or not parser.tags["svg"]:
        raise ValueError("incomplete_blind_paper")
    return parser.tags


def _destination(key):
    base = phase3.ROOT / ".catalog-data"
    parent = base / "phase3b-review"
    for p in (base, parent):
        if p.is_symlink():
            raise ValueError("review_path_symlink")
        p.mkdir(mode=0o700, exist_ok=True)
    return parent / key


def _catalog(path, expected):
    if path is None:
        if expected is not None:
            raise ValueError("cannot_bind_unread_source")
        return None
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not isinstance(expected, str) or not KEY.fullmatch(expected):
        raise ValueError("source_fingerprint_required")
    if phase3._hash(path) != expected:
        raise ValueError("source_fingerprint_changed")
    from .phase3_source import open_readonly
    with closing(open_readonly(path)):
        pass
    return path


def _payload(request, catalog):
    # Adapters return only genuinely generated synthetic artifacts. A catalog
    # used for Theory similarity cannot be copied into a packet.
    if request.scope == "power":
        # Both packers already run the complete verifier. Project the
        # summary from that exact verified pair, not a second solver run.
        # Nothing is cached across requests or from prepare to inspect.
        from .phase3b_power import power_packs, _power_summary
        blind, expert = power_packs(request.seed)
        reports = {mode: expert[mode]["report"] for mode in ("C", "D")}
        return blind, expert, _power_summary(request.seed, reports)
    if request.scope == "law":
        from .phase3b_law import law_html, law_packs, _law_summary
        blind, expert = law_packs(request.seed, ordered=True)
        summary = _law_summary(request.seed, blind, expert)
        return {key: law_html(blind, key) for key in ("C", "D")}, expert, summary
    from .phase3b_theory import theory_packs
    blind, expert = theory_packs(request.seed, catalog=catalog)
    return blind, expert, expert["summary"]


def _walk(value, prefix=()):
    if isinstance(value, dict):
        for k, v in sorted(value.items(), key=lambda row: str(row[0])):
            yield prefix + (str(k),), v
            yield from _walk(v, prefix + (str(k),))
    elif isinstance(value, list):
        for idx, v in enumerate(value):
            yield prefix + (str(idx),), v
            yield from _walk(v, prefix + (str(idx),))


def _components(blind, expert, scope):
    # Keep independent digest axes for the actual display, the drawing and
    # educational/scoring views. The output file digest separately binds all
    # diagnostic and metadata fields even when not classified as a component.
    if scope in SHAPE:
        if not isinstance(blind, dict) or set(blind) != {"C", "D"}:
            raise ValueError("exactly_two_synthetic_papers_required")
        for plate in blind.values():
            check_html(plate, scope)
    elif not isinstance(blind, list) or len(blind) < 3:
        raise ValueError("insufficient_theory_structure_probes")
    figures = []
    for path, rendered in _walk(blind):
        if not isinstance(rendered, str):
            continue
        for svg in re.findall(r"(?s)<svg\b.*?</svg>", rendered):
            parser = BlindHTML()
            parser.feed(svg)
            parser.close()
            if parser.tags["svg"] != 1:
                raise ValueError("unexpected_figure_structure")
            figures.append((path, svg))
    explanation = []
    scoring = []
    for path, value in _walk(expert):
        field = path[-1]
        if re.search(r"(^|_)(explanation|why|solution|proof|rationale|reason|reasons|derivation|steps|pedagogy)(_|$)", field):
            explanation.append((path, value))
        if re.search(r"(^|_)(key|answer|points|credit|correct|score|scoring|verdict)(_|$)", field):
            scoring.append((path, value))
    return {"body": digest(blind), "figures": digest(figures),
            "explanation": digest(explanation), "scoring": digest(scoring)}


def _assert_no_blind_keys(data):
    if isinstance(data, dict):
        for k, v in data.items():
            if re.fullmatch(r"(?i)(?:final_answer|answer(?:_key|_id)?|correct(?:_choice_id|_index|_choice)?|score_key|solution|explanation|proof|verdict|key)", k):
                raise ValueError("blind_contains_answer_field")
            _assert_no_blind_keys(v)
    if isinstance(data, list):
        for v in data:
            _assert_no_blind_keys(v)


def _truth_key(bind):
    return digest({k: v for k, v in bind.items() if k != "receipt"})


def _public(m):
    return {k: m[k] for k in ("schema", "eligibility", "approval", "receipt", "counts")}


def inspect(path, request, catalog_sha=None):
    request = Request.model_validate(request)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("review_pack_missing")
    m = phase3._json(path / "manifest.json")
    f = phase3.private_files(path)
    if (m.get("schema") != SCHEMA or m.get("request") != request.model_dump()
            or m.get("eligibility") != "HOLD" or m.get("approval") != "pending"
            or m.get("source_sha256") != catalog_sha or m.get("outputs") != f
            or m.get("receipt") != _truth_key(m)):
        raise ValueError("review_identity_changed")
    if phase3.impact(m.get("dependencies", {}), phase3.snapshot_dependencies()):
        raise ValueError("review_dependencies_changed")
    if request.scope in SHAPE:
        blind = {key: (path / "blind" / f"{key}.html").read_text() for key in ("C", "D")}
    else:
        blind = phase3._json(path / "blind/items.json")
        _assert_no_blind_keys(blind)
    expert = phase3._json(path / "expert/review.json")
    if _components(blind, expert, request.scope) != m.get("components"):
        raise ValueError("component_binding_changed")
    return _public(m)


def prepare(request, *, catalog=None, catalog_sha=None):
    request = Request.model_validate(request)
    if catalog is not None and request.scope != "theory-d":
        raise ValueError("catalog_is_for_theory_similarity_only")
    catalog = _catalog(catalog, catalog_sha)
    path = _destination(request.request)
    if path.exists() or path.is_symlink():
        return inspect(path, request, catalog_sha)
    stack = Path(mkdtemp(prefix=".p3b-", dir=path.parent))
    try:
        for folder in ("expert", "blind"):
            (stack / folder).mkdir(mode=0o700)
        before = phase3.snapshot_dependencies()
        blind, expert, counts = _payload(request, catalog)
        if request.scope in SHAPE:
            if not isinstance(blind, dict) or set(blind) != {"C", "D"}:
                raise ValueError("expected_exactly_C_D")
            for key, html in blind.items():
                if not MODE.fullmatch(key):
                    raise ValueError("unsupported_exam_mode")
                check_html(html, request.scope)
                phase3._store(stack / "blind" / f"{key}.html", html.encode())
        else:
            _assert_no_blind_keys(blind)
            phase3._store(stack / "blind/items.json", blind)
        phase3._store(stack / "expert/review.json", expert)
        if phase3.impact(before, phase3.snapshot_dependencies()):
            raise ValueError("review_dependencies_changed")
        m = {"schema": SCHEMA, "request": request.model_dump(), "source_sha256": catalog_sha,
             "approval": "pending", "eligibility": "HOLD", "dependencies": before,
             "outputs": phase3.private_files(stack), "counts": counts,
             "components": _components(blind, expert, request.scope)}
        m["receipt"] = _truth_key(m)
        phase3._store(stack / "manifest.json", m)
        checked = inspect(stack, request, catalog_sha)
        stack.rename(path)
        return checked
    finally:
        if stack.exists():
            shutil.rmtree(stack)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("summary", "prepare", "inspect"))
    parser.add_argument("scope", choices=SCOPES)
    parser.add_argument("--request", default="p3b-local")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--catalog-sha")
    args = parser.parse_args()
    try:
        q = Request(request=args.request, seed=args.seed, scope=args.scope)
        if args.action == "summary":
            if args.catalog is not None or args.catalog_sha is not None:
                raise ValueError("summary_must_not_open_catalog")
            _, _, data = _payload(q, None)
            r = {"approval": "pending", "eligibility": "HOLD", "counts": data}
        elif args.action == "prepare":
            r = prepare(q, catalog=args.catalog, catalog_sha=args.catalog_sha)
        else:
            if args.catalog is not None:
                raise ValueError("inspect_does_not_open_source")
            r = inspect(_destination(q.request), q, args.catalog_sha)
    except (Exception, SystemExit) as exc:
        parser.exit(1, json.dumps({"state": "hold_or_failed", "error_type": type(exc).__name__}) + "\n")
    print(canonical(r).decode())


if __name__ == "__main__":
    main()
