"""Offline prepare/check for self-authored fixed-D audit candidates.

The manifest is a commitment, not an independent review or a release receipt.
No network, keys, deployment or writes to the admission database.
"""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
from pathlib import Path
import json
import re
from xml.etree import ElementTree

from .models import canonical
from .display_choices import inspect_choices

ROOT = Path(__file__).resolve().parents[1]
MAX = 2_000_000
KEY_DISPLAY = {"answer", "answers", "answerid", "answerkey", "correct",
               "correctchoice", "correctid", "correctindex", "solution",
               "rationale", "rationales", "proof", "verdict", "scorekey"}

def _need(condition, message):
    if not condition:
        raise ValueError(message)

def _unique(pairs):
    d = {}
    for k, v in pairs:
        _need(k not in d, "duplicate_object_key")
        d[k] = v
    return d

def _read(path):
    _need(path.is_file() and not path.is_symlink(), "document_not_regular")
    with path.open("rb") as f:
        raw = f.read(MAX+1)
    _need(0 < len(raw) <= MAX, "document_size")
    return json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_unique,
                      parse_constant=lambda _: _need(False,"invalid_number")), sha256(raw).hexdigest()

def _no_keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            _need(re.sub("[^a-z]", "", k.lower()) not in KEY_DISPLAY, "blind_key_field")
            _no_keys(v)
    elif isinstance(value, list):
        for v in value:
            _no_keys(v)

def _rules(subject):
    path = ROOT / "online"
    if subject == "theory":
        return _read(path / "theory-shape.json")[0]
    return _read(path / "completion-shapes.json")[0][subject]

def _text(x, maximum=8000):
    return isinstance(x, str) and bool(x.strip()) and len(x) <= maximum

def _svg(s):
    if s is None or s == "":
        return False
    _need(_text(s,120_000) and "<!" not in s, "figure_format")
    root=ElementTree.fromstring(s)
    _need(root.tag.rsplit("}",1)[-1]=="svg", "figure_not_svg")
    for el in root.iter():
        _need(el.tag.rsplit("}",1)[-1] not in
              {"script","foreignObject","image","use","a","style","animate","set","animateMotion","animateTransform"},
              "figure_has_nonstatic_element")
        for k,v in el.attrib.items():
            key=k.rsplit("}",1)[-1].lower()
            _need(not key.startswith("on") and key not in {"href","src","style"}
                  and not re.search(r"url\s*\(",v,re.I), "figure_has_external_or_active_attribute")
    return True

def _lesson(proof, paper):
    """Prepare a closed review, never the timed paper or a permission receipt."""
    from latex2mathml.converter import convert
    from .circuits import MATH, validate_markup

    formulae = proof.get("math")
    _need(isinstance(formulae, list) and len(formulae) <= 32, "teaching_math")
    mathml = []
    for tex in formulae:
        _need(_text(tex, 2048), "teaching_tex")
        markup = convert(tex, display="block")
        _need(len(markup) <= 32768, "teaching_math_size")
        root = validate_markup(markup, MATH, "math")
        rendered = "".join(root.itertext())
        _need(_text(rendered) and "\\" not in rendered, "teaching_unrendered")
        mathml.append(markup)
    _need(sum(len(x) for x in mathml) <= 98304, "teaching_total_size")
    basis = proof.get("basis", "")
    _need(isinstance(basis, str) and (basis == "" or _text(basis)), "teaching_basis")
    day = ""
    if paper["subject"] == "law":
        _need(_text(basis), "teaching_law_basis")
        day = paper.get("as_of")
        _need(isinstance(day, str) and date.fromisoformat(day).isoformat() == day, "teaching_law_date")
    if "idea" in proof:
        _need(_text(proof["idea"]), "teaching_idea")
    steps = proof.get("steps")
    _need(_text(steps) or (isinstance(steps, list) and 0 < len(steps) <= 80
                           and all(_text(line) for line in steps)), "teaching_steps")
    return dict(mathml=mathml, basis=basis, referenceDay=day, afterIdea=bool(proof.get("idea")))


def prepare(paper_path: Path, opened_path: Path, *, teaching=False):
    paper, body = _read(paper_path)
    opened, key_hash = _read(opened_path)
    _no_keys(paper)
    _need(isinstance(paper,dict) and isinstance(opened,dict), "not_a_draft")
    subject=paper.get("subject")
    _need(subject in ("theory","power","law") and paper.get("mode") == "D"
          and _text(paper.get("id"),64) and type(paper.get("version")) is int
          and paper["version"]>0, "draft_identity")
    shape=_rules(subject)
    _need(paper.get("minutes")==shape["profile"]["minutes"] and paper.get("points")==100,"exam_limits")
    questions=paper.get("questions")
    _need(type(questions) is list and len(questions)==len(shape["slots"]), "major_count")
    _need(opened.get("paper_sha256")==body and isinstance(opened.get("units"),dict),"review_binds_exact_paper")
    keyed=opened["units"]
    wanted=set()
    observed=[]
    figures=0
    review_flags={}
    for printed, q in zip(shape["slots"],questions,strict=True):
        n=int(printed["number"])
        _need(isinstance(q,dict) and type(q.get("number")) is int and q["number"]==n and q.get("section")==printed["section"]
              and q.get("group")==printed.get("group") and _text(q.get("stem")), "major_shape")
        figures+=_svg(q.get("figure"))
        pts=printed["points"]
        parts=q.get("parts")
        _need(type(parts) is list and len(parts)==len(pts), "part_count")
        for lane,(points,part) in enumerate(zip(pts,parts,strict=True)):
            suffix="" if len(pts)==1 else "ab"[lane]
            slot=str(n)+suffix
            wanted.add(slot)
            opts=part.get("options")
            _need(part.get("id")== (suffix or "main") and type(part.get("points")) is int and part["points"]==points
                  and _text(part.get("prompt")),"part_shape")
            _need(type(opts) is list and len(opts)==5 and all(_text(v) for v in opts)
                  and len(set(v.strip() for v in opts))==5, "choice_shape")
            r=keyed.get(slot,{})
            why=r.get("rationale")
            _need(type(r.get("choice")) is int and 1<=r["choice"]<=5 and type(why) is list and len(why)==5
                  and all(_text(v) for v in why),"review_shape")
            rendering=inspect_choices(opts,mode="D",correct=r["choice"],figure=q.get("figure") or "")
            _need(not rendering["errors"],"display_quality_gate")
            if rendering["warnings"]:
                review_flags[slot]=rendering["warnings"]
            observed.append({"unit":slot,"optionCount":5,"points":points})
    _need(wanted==set(keyed),"review_coverage")
    report = {"schema":"private-fixed-d-readback-v1","id":paper["id"],"version":paper["version"],
            "subject":subject,"paper_sha256":body,"review_sha256":key_hash,
            "shape_sitting":shape["sitting"],"majors":len(questions),"units":len(observed),"figures":figures,
            "unit_structure":observed,"private_display_warnings":review_flags,"formal_specialist":"not_granted","formal_rights":"not_granted",
            "release":"HOLD","scope":"structure and byte binding only"}

    # Default readback stays blind; only the operator opts in to producing
    # the separate, post-submit representation from the same checked bytes.
    if teaching:
        report["teaching"] = {slot: _lesson(keyed[slot], paper) for slot in keyed}
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("blind",type=Path)
    p.add_argument("review",type=Path)
    p.add_argument("--teaching", action="store_true", help="Private post-submit projection; never include in a blind export")
    args=p.parse_args()
    print(canonical(prepare(args.blind,args.review,teaching=args.teaching)).decode())

if __name__=="__main__":
    main()
