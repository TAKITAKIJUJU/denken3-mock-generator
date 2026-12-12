"""Personal practice projections and scoring. No formal approval or bank writes."""

from dataclasses import dataclass
from hashlib import sha256
from random import SystemRandom
import re

from .attempt_state import Attempt, ResponseSlot
from .circuits import MATH, validate_markup
from .joint_next12_v1.presentation import joint_svg
from .models import canonical

PATCH_PRACTICE = {"patch-normal": "supplemental", "patch-basic": "basics"}


@dataclass(frozen=True)
class Course:
    label: str
    note: str
    seconds: int
    questions: tuple
    optional: tuple = ()
    shuffled: bool = False

    @property
    def maximum(self):
        totals = [sum(p["points"] for p in q["parts"]) for q in self.questions]
        return sum(n for i, n in enumerate(totals) if i not in self.optional) + (
            totals[self.optional[0]] if self.optional else 0)

    def view(self, *, shuffle=True):
        order = list(range(len(self.questions)))
        if self.shuffled and shuffle:
            SystemRandom().shuffle(order)
        public, keys = [], {}
        for displayed, index in enumerate(order, 1):
            source = self.questions[index]
            question = {"number": source["number"] or str(displayed), "stem": source["stem"],
                        "figure": source["figure"], "parts": [], "optional": index in self.optional}
            for part_number, part in enumerate(source["parts"], 1):
                slot = f"{displayed}.{part_number}"
                question["parts"].append({k: part[k] for k in ("number", "prompt", "columns", "choices", "points")} |
                                         {"slot": slot})
                keys[slot] = {k: part[k] for k in ("correct", "lines", "rationales", "formula")} | {
                    "figure": source["solution_figure"]}
            public.append(question)
        return {"questions": public, "maximum": self.maximum, "label": self.label, "seconds": self.seconds}, keys


def validate_courses(document, expected_hash):
    """Load a sealed personal allowlist. The trust hash is kept outside the JSON."""
    if sha256(canonical(document)).hexdigest() != expected_hash:
        raise ValueError("personal practice seal differs")
    if (set(document) != {"schema", "courses", "revoked"} or document["schema"] != "personal-mvp-v1"
            or not isinstance(document["revoked"], list) or not isinstance(document["courses"], list)
            or not document["courses"]):
        raise ValueError("invalid personal practice allowlist")
    revoked = set(document["revoked"])
    courses, all_hashes = [], set()
    for section in document["courses"]:
        if (set(section) != {"label", "note", "seconds", "questions", "optional", "shuffled"}
                or not 0 < section["seconds"] <= 7200 or not section["questions"]
                or len(section["questions"]) > 24):
            raise ValueError("invalid personal course")
        course = Course(**section)
        optional = course.optional
        if ((optional and course.shuffled) or len(optional) != len(set(optional))
                or any(type(i) is not int or not 0 <= i < len(course.questions) for i in optional)):
            raise ValueError("invalid optional route")
        sources = {q["proof"]["source"] for q in course.questions}
        if sources & PATCH_PRACTICE.keys() and (len(sources) != 1 or course.shuffled or course.optional):
            raise ValueError("patch tiers must use separate partial courses")
        for q in course.questions:
            if (set(q) != {"number", "stem", "figure", "solution_figure", "parts", "proof"}
                    or not q["stem"].strip() or not 1 <= len(q["parts"]) <= 2):
                raise ValueError("invalid personal practice question")
            proof = q["proof"]
            if (set(proof) != {"digest", "status", "source"}
                    or proof["status"] != "ai-pass-personal"
                    or proof["source"] not in {"frozen-first", "joint9-v2", "pilot-frozen", "next14", *PATCH_PRACTICE}
                    or not re.fullmatch("[0-9a-f]{64}", proof["digest"])
                    or proof["digest"] in revoked or proof["digest"] in all_hashes):
                raise ValueError("question lacks a valid personal audit binding")
            all_hashes.add(proof["digest"])
            joint_svg(q["figure"])
            joint_svg(q["solution_figure"])
            for part in q["parts"]:
                if (set(part) != {"number", "prompt", "columns", "choices", "points",
                                  "correct", "lines", "rationales", "formula"}
                        or not 1 <= part["correct"] <= 5 or len(part["choices"]) != 5
                        or len(part["rationales"]) not in {0, 5} or part["points"] < 1):
                    raise ValueError("invalid personal scoring target")
                if part["formula"]:
                    validate_markup(part["formula"], MATH, "math")
                for choice in part["choices"]:
                    if (set(choice) != {"text", "cells", "math"}
                            or len(choice["cells"]) != len(part["columns"])):
                        raise ValueError("invalid personal choice")
                    if choice["math"]:
                        validate_markup(choice["math"], MATH, "math")
        public, keys = course.view()
        make_attempt(public, keys, deadline=course.seconds)
        courses.append(course)
    return courses


def make_attempt(public, keys, *, deadline):
    mandatory, optional = [], {}
    for q in public["questions"]:
        group = [ResponseSlot(p["slot"], p["points"], frozenset("12345"),
                              str(keys[p["slot"]]["correct"])) for p in q["parts"]]
        if q["optional"]:
            optional[q["number"]] = group
        else:
            mandatory.extend(group)
    return Attempt(mandatory, optional, maximum=public["maximum"], deadline=deadline)


def marked(public, keys, answers, selected):
    returned = {}
    for q in public["questions"]:
        if q["optional"] and selected != q["number"]:
            continue
        for p in q["parts"]:
            key = p["slot"]
            returned[key] = keys[key] | {"chosen": answers.get(key)}
    return returned
