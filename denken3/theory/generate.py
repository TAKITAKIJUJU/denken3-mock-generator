"""Original theory recipes and presentation verification."""

from random import Random
from xml.etree.ElementTree import ParseError

import sympy as sp

from ..choices import numeric_issue, shown_number
from ..circuits import SVG, validate_markup
from ..models import Choice, Item, Part
from ..knowledge.logic import ProofUnavailable
from ..recipes import build_numeric, decimal_string
from .concepts import CONCEPTS, assess
from . import compose, knowledge_formats
from .figures import composed_figure, rc_curves
from .advanced import ADVANCED, UNITS, diagram as advanced_diagram, solve as solve_advanced
from .numeric import NUMERIC as BASE_NUMERIC, figure, independent as solve_base, parameters, values

NUMERIC = BASE_NUMERIC | ADVANCED | compose.RECIPES

VERSION = "theory-1"
HISTORICAL_ONLY = {"meter-dual-range", "dielectric-insertion"}
KNOWLEDGE_B = "logic-gate-b"
LEGACY_B = {"rl-loop-b": "rl-loop", "series-parallel-b": "series-parallel"}
IMPLEMENTATIONS = (*NUMERIC, *CONCEPTS, *knowledge_formats.FORMATS, KNOWLEDGE_B, *LEGACY_B)


def topic_for(name):
    if name in knowledge_formats.FORMATS:
        return knowledge_formats.FORMATS[name][0]
    if name in LEGACY_B:
        return "ac" if name == "rl-loop-b" else "dc"
    return (NUMERIC.get(name) or CONCEPTS["logic-gate" if name == KNOWLEDGE_B else name]).topic


def method_for(name):
    if name in knowledge_formats.FORMATS:
        return knowledge_formats.FORMATS[name][1]
    if name in LEGACY_B:
        return "series-impedance" if name == "rl-loop-b" else "reduce-series-parallel"
    return (NUMERIC.get(name) or CONCEPTS["logic-gate" if name == KNOWLEDGE_B else name]).method


def registered_question(name, seed, *, revision=1):
    if name in IMPLEMENTATIONS:
        return generate(name, seed, revision=revision)
    return build_numeric(name, seed)


DISTRACTOR_REVISION_3 = {
    ("magnetic-force", "omit-centimeter"): (
        "角度を半分にして垂直成分を求めた値。", lambda p, x: x*sp.sqrt(2-sp.sqrt(3))),
    ("coupled-ramp-heat", "rate-period"): (
        "電流の増加が期間の前半だけに集中したと仮定した値。", lambda p, x: 2*x),
}


def _numeric(name, seed, params, revision):
    recipe = NUMERIC[name]
    params = values(recipe, params)
    parts = []
    for spec, exact in zip(recipe.parts, recipe.forward(**params), strict=True):
        rendered = decimal_string(sp.sympify(exact))
        options = [Choice(id="correct", value=rendered, unit=spec.unit, rationale="提示条件をすべて満たす計算結果。")]
        for key, reason, mutate in spec.mutations:
            if revision >= 3:
                reason, mutate = DISTRACTOR_REVISION_3.get((name, key), (reason, mutate))
            wrong = mutate(params, exact)
            options.append(Choice(id=key, value=decimal_string(sp.sympify(wrong)), unit=spec.unit,
                                  model_id=key, rationale=reason))
        Random(f"{name}:{seed}:{spec.target}").shuffle(options)
        depends = ("output" if spec.target == "load-current" else
                   "final-voltage" if spec.target == "final-energy" else None)
        program = compose.PROGRAMS.get(name)
        if program and spec.target != program.targets[0] and program.requires(spec.target, program.targets[0]):
            depends = program.targets[0]
        mode = "nearest" if "最も近い" in spec.prompt else "exact"
        integer_options = all(sp.Rational(c.value).q == 1 for c in options)
        significant = 3 if revision >= 3 and mode == "nearest" and not integer_options and spec.unit != "turn" else None
        places = 0 if spec.unit == "turn" or (revision >= 3 and integer_options) else 2
        parts.append(Part(id=spec.target, prompt=spec.prompt, answer="correct", choices=options,
                          points=5, expected=rendered, unit=spec.unit, depends_on=depends,
                          mode=mode, places=places, significant=significant,
                          explanation=[spec.walkthrough, f"指定の単位で計算すると約 {rendered} となる。"]))
    stem = recipe.stem.format(**{key: str(value) for key, value in params.items()})
    if revision >= 3:
        if name == "charge-sharing-loss":
            stem = stem.replace("同極性で並列に", "極板の一対ずつを結んで並列に")
        if name == "coupled-ramp-heat":
            stem = stem.replace("二次側の時定数", "二次コイルの自己インダクタンスと負荷抵抗で決まる時定数")
        if name == "asymmetric-delta-line":
            stem = stem.replace("平衡三相電源に", "相順A→B→Cの平衡三相電源に")
    if revision >= 4 and name == "capacitor-energy":
        stem = f"静電容量 {params['c']} μF のコンデンサを {params['v']} V まで充電した。"
        parts[0].prompt = "充電完了時に蓄えられているエネルギーはどれか。"
    if revision >= 4 and name in compose.PROGRAMS:
        first, second = parts
        second.explanation.insert(1, f"中間量は {first.expected} {first.unit}。図と変更後の条件に対応させて代入する。")
    return stem, parts


def _knowledge(name, seed):
    stem, negative, statements, findings, answer = assess(name, seed)
    choices = [Choice(id=key, text=text,
                      rationale=f"この条件では命題は{'真' if findings[key] == 'TRUE' else '偽'}である。")
               for key, text in statements.items()]
    Random(f"{name}:{seed}").shuffle(choices)
    prompt = "誤っている記述はどれか。" if negative else "正しい組合せはどれか。"
    return stem, [Part(id="statement", prompt=prompt, answer=answer, choices=choices, points=5,
                       explanation=[CONCEPTS[name].explanation])]


def _knowledge_b(seed):
    first, a = _knowledge("logic-gate", seed)
    for offset in range(1, 32):
        second, b = _knowledge("logic-gate", (seed + offset) % 2**32)
        if first != second:
            break
    else:
        raise ValueError("second truth-table scenario not found")
    stem = "同じ論理回路について、異なる二つの入力条件でそれぞれの出力を調べる。"
    return stem, [part.model_copy(update={"id": f"condition-{index}", "prompt": given + part.prompt})
                  for index, (given, part) in enumerate(((first, a[0]), (second, b[0])), 1)]


def generate(name, seed, *, revision=1):
    if name in LEGACY_B:
        original = build_numeric(LEGACY_B[name], seed)
        return original.model_copy(update={"parts": [part.model_copy(update={"points": 5})
                                                    for part in original.parts]})
    if name not in IMPLEMENTATIONS:
        raise ValueError("unknown theory recipe")
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed out of range")
    if name in knowledge_formats.FORMATS:
        params = {}
        stem, parts = knowledge_formats.make(name, seed, revision=revision)
        kind = "knowledge"
    elif name in CONCEPTS or name == KNOWLEDGE_B:
        params = {}
        stem, parts = _knowledge_b(seed) if name == KNOWLEDGE_B else _knowledge(name, seed)
        kind = "knowledge"
    else:
        kind = "numeric"
        recipe = NUMERIC[name]
        for attempt in range(64):
            params = parameters(recipe, seed, attempt)
            try:
                stem, parts = _numeric(name, seed, params, revision)
            except (ArithmeticError, ValueError):
                continue
            if not any(numeric_issue(part) for part in parts):
                break
        else:
            raise ValueError("parameter and distractor budget exhausted")
    return Item(id=name, revision=revision, topic=topic_for(name), family="logic-gate" if name == KNOWLEDGE_B else name,
                objective=method_for(name),
                section="A" if len(parts) == 1 else "B", kind=kind, stem=stem, recipe=name,
                recipe_version=VERSION, seed=seed, parameters=params, parts=parts)


def verify_presentation(item, issue, supplied_svg=None):
    """Check input/text/figures, then independently recompute the staged answers."""
    svg = ""
    name = item.recipe
    if name not in IMPLEMENTATIONS or name in LEGACY_B:
        issue("E_THEORY_UNSUPPORTED", "recipe", "Theory recipe is not installed.", "hold")
        return svg, "hold"
    try:
        regenerated = generate(name, item.seed, revision=item.revision)
        submitted = item.model_dump(exclude={"revision", "source_refs"})
        reference = regenerated.model_dump(exclude={"revision", "source_refs"})
        # The physics stage below verifies the staged numerical answer independently
        # of the generated part, including errors introduced in the forward model.
        if submitted != reference:
            issue("E_THEORY_PRESENTATION", "item", "The staged presentation differs from the pinned recipe.")
        if item.kind == "numeric" and name in NUMERIC:
            model = NUMERIC[name]
            p = values(model, item.parameters)
            if name in compose.RECIPES:
                svg, solutions = composed_figure(name, item.parameters, revision=item.revision), compose.independent(name, p)
            elif name in ADVANCED:
                svg = (composed_figure(name, item.parameters, revision=item.revision) if item.revision >= 3 else "") or advanced_diagram(name, item.parameters)
                solutions = solve_advanced(name, p)
            else:
                svg = (composed_figure(name, item.parameters, revision=item.revision) if item.revision >= 3 else "") or figure(model, item.parameters)
                solutions = solve_base(name, p)
            for part, exact in zip(item.parts, solutions, strict=True):
                if decimal_string(exact) != part.expected:
                    issue("E_IND_SOLVER_MISMATCH", part.id, "Independent physical model disagrees with the answer.")
                defect = numeric_issue(part)
                if defect:
                    issue(defect, part.id, "Displayed options fail the numeric contract.")
                if part.depends_on:
                    previous = next(prior for prior in item.parts if prior.id == part.depends_on)
                    correct = next(choice for choice in previous.choices if choice.id == previous.answer)
                    displayed = sp.Rational(shown_number(correct, previous.places, previous.significant))
                    if name in compose.PROGRAMS:
                        linked = compose.propagated(name, displayed, p)
                    else:
                        linked = (abs(displayed)/p["r"] if part.id == "load-current"
                                  else displayed*p["c"]*p["v"]/2)
                    propagated = part.model_copy(update={"expected": decimal_string(linked)})
                    if numeric_issue(propagated):
                        issue("E_B_ROUNDING", part.id, "The earlier displayed answer changes the accepted result.")
        elif name in CONCEPTS:
            _, _, _, truths, answer = assess(name, item.seed)
            part = item.parts[0]
            if part.answer != answer or set(truths) != {choice.id for choice in part.choices}:
                issue("E_KNOWLEDGE_EVIDENCE", part.id, "Full-option SMT check disagrees with the response key.")
        elif name in knowledge_formats.FORMATS:
            _, options = knowledge_formats.make(name, item.seed, revision=item.revision)
            if name == "rc-trace-comparison":
                svg = rc_curves(*(("ア","イ") if item.seed % 2 else ("イ","ア")), revision=item.revision)
            if item.parts[0].answer != options[0].answer:
                issue("E_KNOWLEDGE_EVIDENCE", "parts", "The statement model disagrees with the staged response.")
        elif name == KNOWLEDGE_B:
            _, verified_parts = _knowledge_b(item.seed)
            if [part.answer for part in item.parts] != [part.answer for part in verified_parts]:
                issue("E_KNOWLEDGE_EVIDENCE", "parts", "One of the two condition checks disagrees with the response key.")
        else:
            issue("E_THEORY_KIND", "kind", "Recipe and question format differ.")
        if svg:
            validate_markup(svg, SVG, "svg")
        if supplied_svg is not None and supplied_svg != svg:
            issue("E_FIGURE_MISMATCH", "figure", "Rendered figure differs from the staged figure.")
    except ProofUnavailable as exc:
        issue("E_THEORY_PROOF_UNAVAILABLE", "item", exc.diagnostic, "hold")
        return svg, "hold"
    except (ValueError, ArithmeticError, TypeError, ParseError, StopIteration) as exc:
        issue("E_THEORY_INVALID", "item", str(exc))
        return svg, "fail"
    return svg, "pass"


def formula(item, part):
    if item.recipe in NUMERIC:
        return next(spec.formula for spec in NUMERIC[item.recipe].parts if spec.target == part.id)
    return None


def signature_for(name):
    """Units of recipe inputs as presented to the learner."""
    if name in CONCEPTS or name in knowledge_formats.FORMATS or name == KNOWLEDGE_B:
        return {}
    if name in compose.UNITS:
        return compose.UNITS[name]
    if name in UNITS:
        return UNITS[name]
    if name in LEGACY_B:
        return ({"v": "V", "r": "ohm", "l": "H", "f": "Hz"} if name == "rl-loop-b"
                else {"v": "V", "r": "ohm", "p": "ohm", "q": "ohm", "s": "ohm"})
    unit_overrides = {
        "capacitor-energy": {"c": "uF"},
        "plate-gap": {"s": "m2", "e": "pF-per-m", "c": "pF"},
        "induction-turns": {"f": "mWb", "t": "ms"},
        "magnetic-force": {"b": "T", "i": "A", "l": "cm"},
        "rc-half-time": {"r": "kOhm", "c": "uF"},
        "meter-shunt": {"m": "mA"},
        "meter-dual-range": {"m": "mA"},
        "opamp-gain": {"g": "kOhm", "f": "kOhm"},
        "opamp-inverting": {"g": "kOhm", "f": "kOhm", "r": "kOhm"},
        "dielectric-insertion": {"c": "uF", "k": "1"},
    }
    defaults = {"v": "V", "i": "mA"}
    return {key: unit_overrides.get(name, {}).get(key, defaults.get(key, "ohm")) for key in NUMERIC[name].pool}
