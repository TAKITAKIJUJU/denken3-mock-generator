"""Phase 3 C: deterministic *synthetic* theory frames, without release authority.

The profile name, not a staged payload, selects the source. Replay is bounded;
only our installed recipes are run, never an expression or reference in a pack.
The CLI prints counts only. The staging, evidence and review APIs are PRIVATE.
"""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import hypot, pi
import json
from pathlib import Path
from types import MappingProxyType
from xml.etree.ElementTree import fromstring

from . import phase2_review as p2
from .audit import audit_key
from .choices import numeric_issue
from .display_choices import projection_checks
from .exam import ROOT, blind_review, check_fixed
from .job import file_digest
from .knowledge.workflow import artifact, recipe_sha256
from .models import FixedRules, canonical, digest
from .schema2_release import project_question, schema2_versions
from .theory.generate import CONCEPTS, LEGACY_B, NUMERIC, generate, signature_for
from .theory.numeric import values
from .theory.similarity import compare
from .theory.skills import Demand, demand, predictable_positions, quality_flags, repeated_operations


@dataclass(frozen=True)
class Blueprint:
    recipes: tuple[str, ...]
    source_seed: int
    reuse_phase2: bool


# Both use the *scoring shape* of THEORY. Alpha preserves the seven Phase 2
# synthetic sources, filling only the previously undefined positions with
# explicitly new source fixtures. Beta tests a different content matrix:
# inverse/symbolic, reactive compensation, faults, and different B chains.
PROFILES = MappingProxyType({
    "theory-c-alpha": Blueprint((
        "capacitor-energy", "plate-gap", "magnetic-force", "coupled-ramp-heat",
        "loaded-divider", "bridge-rebalanced", "pulse-resistor-power", "asymmetric-delta-line",
        "rlc-frequency-change", "rc-polarity-switch", "carrier-completion", "diode-direction",
        "transistor-load-line", "logic-gate", "rl-loop-b", "meter-calibration-load",
        "capacitor-reconnection", "summing-amplifier-limit",
    ), 1, True),
    "theory-c-beta": Blueprint((
        "symbolic-gap-ratio", "charge-sharing-loss", "induction-turns", "magnetic-force",
        "bridge-rebalanced", "ac-branch", "ac-compensation", "delta-open-branch",
        "pulse-resistor-power", "rc-polarity-switch", "voltmeter-loading-error",
        "semiconductor-carriers", "diode-bias-transfer", "logic-gate", "delta-identify-reconnect",
        "series-parallel-b", "meter-calibration-load", "opamp-inverting",
    ), 81, False),
})

# Fill gaps in the historical editorial catalogue without changing its semantics.
_EXTRA = {
    "rl-loop-b": Demand(("law:phasor", "law:energy", "part-link", "visual-read"), 3, "circuit", "extended"),
    "series-parallel-b": Demand(("circuit-transform", "law:energy", "part-link", "visual-read"), 4, "circuit", "extended"),
    "induction-turns": Demand(("law:faraday", "infer-parameter"), 2, "relation", "standard"),
    "ac-branch": Demand(("law:phasor", "circuit-transform"), 2, "branch", "standard"),
    "ac-compensation": Demand(("law:phasor", "state-change"), 3, "power", "extended"),
    "delta-open-branch": Demand(("circuit-transform", "state-change"), 2, "fault", "standard"),
    "voltmeter-loading-error": Demand(("law:kirchhoff", "circuit-transform", "model-choice"), 3, "loading", "extended"),
    "semiconductor-carriers": Demand(("model-choice", "statement-judge"), 2, "carriers", "foundation"),
    "opamp-inverting": Demand(("law:feedback", "part-link", "visual-read"), 3, "circuit", "extended"),
}
# Conservative expert-review exclusions; these are fixture rules, not an
# assertion that the real catalog has no other enemies.
ENEMIES = (
    ("charge-sharing-loss", "capacitor-reconnection"),
    ("semiconductor-carriers", "carrier-completion"),
    ("loaded-divider", "voltmeter-loading-error"),
    ("loaded-source-inference", "meter-calibration-load"),
    ("opamp-inverting", "summing-amplifier-limit"),
)
_MAX_TRIALS = 16
_UINT = 2**32


def _contract(name, seed, budget):
    if type(name) is not str or name not in PROFILES:
        raise ValueError("inapplicable_profile")
    if (type(seed) is not int or not 0 <= seed < _UINT or
            type(budget) is not int or not 0 <= budget <= _MAX_TRIALS):
        raise ValueError("invalid_search_limits")
    shape = p2.SITTING.rules()
    blueprint = PROFILES[name]
    ids = [{"rl-loop-b": "ac-loop", "series-parallel-b": "dc-network"}.get(r, r)
           for r in blueprint.recipes]
    order = list(zip(ids, shape["slots"], strict=True))
    fixed = FixedRules(id=name, title="理論 合成監査専用",
                       mandatory=[i for i, slot in order if slot["group"] is None],
                       select_one=[i for i, slot in order if slot["group"] == "B"],
                       total_points=p2.THEORY.maximum).model_dump()
    dependencies = {n: artifact(n).sha256 for n in ("quality-gates", "logic-verifier", "exam-html")}
    dependencies["adapter"] = file_digest(Path(__file__))
    for module in ("phase2_review", "session_ledger", "exam_session", "schema2_release", "theory/similarity"):
        dependencies[module] = file_digest(ROOT / "denken3" / (module + ".py"))
    return {"sitting": "synthetic:" + name, "revision": 1, "kind": "synthetic-only",
            "shape": shape, "fixed": fixed, "dependencies": dependencies,
            "seed": seed, "budget": budget}


def _waveform(svg, parameters):
    """Read the plotted levels and durations back, not just the SVG hash."""
    root = fromstring(svg)
    labels = [node.text for node in root.findall("{*}text") if (node.text or "").endswith(" V")]
    levels = [int(parameters["a"]), -int(parameters["b"]), 0]
    segments = []
    for node in root.findall("{*}polyline"):
        if node.get("stroke") == "#075985":
            points = [tuple(Fraction(v) for v in pair.split(",")) for pair in node.get("points").split()]
            segments.append(points)
    target = []
    for n, level in enumerate(levels):
        x, y = 40 + 87*n, 82 - 5*level
        target.append([(x, y), (x+87, y)])
        if n:
            target.append([(x, 82-5*levels[n-1]), (x, y)])
    if labels != [f"{v} V" for v in levels] or target != segments:
        raise ValueError("waveform_mismatch")


def _knowledge_readback(recipe, item):
    """Check what the learner sees without trusting generated truth-table IDs."""
    part, = item.parts
    if recipe == "symbolic-gap-ratio":
        # Exponents of (area factor, spacing factor, dielectric factor).
        # Positive factors are independent. With fixed charge, voltage scales
        # inversely with capacitance. Compare every printed rational monomial.
        voltage = "端子電圧" in part.prompt
        if voltage == ("静電容量" in part.prompt):
            raise ValueError("ambiguous_target")
        basis = (1, -1, 1)
        target = tuple(-e for e in basis) if voltage else basis
        def valid(text):
            top, _, bottom = text.replace("(", "").replace(")", "").partition("/")
            if set((top + " " + bottom).split()) - set("abk"):
                raise ValueError("unknown_geometry_term")
            return tuple(top.split().count(k)-bottom.split().count(k) for k in "abk") == target
        outcomes = [valid(c.text) for c in part.choices]
        reason = "面積と誘電率は容量を増やし、間隔は逆に効く。切離し後は電荷が一定なので電圧の倍率だけは逆数にする。"
    else:
        carrier = recipe in ("semiconductor-carriers", "carrier-completion")
        if carrier:
            if ("リン" in item.stem) == ("ホウ素" in item.stem):
                raise ValueError("dopant_not_unique")
            donor = "リン" in item.stem
            actual = (donor, donor, donor)
            reason = "四価の母体と比べて、五価なら電子を渡し、三価なら受け取る。動くキャリアと残るイオンは逆符号。"
        elif recipe == "diode-direction":
            if ("アノード" in item.stem) == ("カソード" in item.stem):
                raise ValueError("terminal_not_unique")
            forward = "アノード" in item.stem
            actual = (forward, forward, forward)
            reason = "順方向なら抵抗に電圧降下が生じる。遮断なら電流はゼロで、電源電圧はダイオードだけが受け持つ。"
        elif recipe == "logic-gate":
            a, b = ("入力" + key + "は1" in item.stem for key in "AB")
            actual = (a and b, not b, (a and b) or not b)
            reason = "入力Bを反転する枝と、二入力をANDに渡す枝を分けてからORへ進む。「少なくとも一つ」と「すべて」は違う。"
        else:
            raise ValueError("knowledge_unmapped")
        lang = ((("ドナー", "アクセプター"), ("電子", "正孔"), ("正", "負"))
                if recipe == "carrier-completion" else
                CONCEPTS["semiconductor-carriers" if carrier else recipe].language)
        negative = "誤っている" in part.prompt
        outcomes = []
        for choice in part.choices:
            text = choice.text
            if ("少なくとも一つ" in text) != negative:
                raise ValueError("polarity_mismatch")
            fields = text.split("｜") if recipe == "carrier-completion" else [text]*3
            pairs = list(zip(lang, actual, fields, strict=True))
            if any((yes in field) == (no in field) for (yes, no), _, field in pairs):
                raise ValueError("ambiguous_statement")
            matches = [(yes in field) == truth for (yes, _), truth, field in pairs]
            outcomes.append(not any(matches) if negative else all(matches))
    if outcomes != [c.id == part.answer for c in part.choices]:
        raise ValueError("knowledge_readback_mismatch")
    return {"method": "printed-condition-check", "selectionPredicate": outcomes, "focus": reason}


def _linked_trace(recipe, item):
    """Numerical substitution checkpoints for specialist review, in displayed units.

    Use the unrounded intermediate here. The inherited verifier separately checks
    reuse of the actual displayed first option, including its rounding.
    """
    p = {k: Fraction(v) for k, v in item.parameters.items()}
    if min(p.values()) <= 0:
        raise ValueError("invalid_link_domain")
    match recipe:
        case "rl-loop-b":
            x = 2 * pi * p["f"] * p["l"]
            mid = hypot(p["r"], x)
            a = p["v"]/mid
            b = a*a*p["r"]
            focus = "抵抗の電圧とコイルの電圧は直交する。斜辺に当たるインピーダンスの大きさで割り、電力には抵抗分だけを使う。"
            unit = "ohm"
        case "series-parallel-b":
            mid = 1/(1/p["p"] + 1/(p["q"]+p["s"]))
            a = p["v"]/(mid + p["r"])
            b = a*(p["v"]-a*mid)
            focus = "枝分かれの前の電流を使う。並列部分の電圧を全体から引けば、対象の抵抗だけにかかる電圧になる。"
            unit = "ohm"
        case "meter-calibration-load":
            mid = p["u"]/p["m"]
            a = (p["v"]-p["u"])/mid
            b = p["v"]/(a+p["r"])
            focus = "電圧計も電流を引き込む負荷。計器の電流で内部の電圧降下を割り、負荷交換後も同じ内部抵抗を残す。"
            unit = "A"
        case "capacitor-reconnection":
            mid = p["u"]*p["b"]/(p["a"]+p["b"])
            a = p["a"]*mid
            b = (a+a)/(p["a"]+p["b"])
            focus = "直列は電荷が等しく、電圧は容量と逆の比。並列に直したら正極板二枚の電荷を合計し、合成容量で割る。"
            unit = "V"
        case "summing-amplifier-limit":
            mid = p["u"]/p["a"]
            a = -p["f"]*mid
            b = (p["l"]/p["f"]-mid)*p["b"]
            if not -p["l"] < a < 0 or b <= 0:
                raise ValueError("saturation_boundary")
            focus = "反転入力がほぼ0 Vと置けるのは線形範囲。限界で帰還抵抗に流せる電流から入力1の分を引く。"
            unit = "mA"
        case "delta-identify-reconnect":
            mid = p["p"]/3
            a = p["v"]**2/mid
            b = mid  # each of three Y branches now dissipates one third of its previous power
            focus = "最初の総電力を三等分して1枝を見る。Yに変えると枝電圧は1/√3倍、電力はその二乗の1/3倍。"
            unit = "W"
        case "opamp-inverting":
            mid = p["v"]/p["g"]
            a = -mid*p["f"]
            b = abs(a)/p["r"]
            focus = "理想入力には電流が入らないので帰還抵抗へ同じ電流が流れる。出力は負、負荷電流は大きさを聞かれている。"
            unit = "mA"
        case _:
            raise ValueError("link_unmapped")
    if any(abs(float(part.expected)-result) > 5.1e-9
           for part, result in zip(item.parts, (a, b), strict=True)):
        raise ValueError("b_trace_mismatch")
    return {"method": "linked-substitution", "intermediate": str(mid), "unit": unit,
            "resultsBeforeRounding": [str(a), str(b)], "focus": focus}


def _domain(recipe, item, question):
    if item.kind == "numeric":
        if recipe not in LEGACY_B:
            values(NUMERIC[recipe], item.parameters)  # closed domains only
        if any(numeric_issue(part) for part in item.parts):
            raise ValueError("displayed_numeric_contract")
    readback = None
    if item.section == "B":
        a, b = item.parts
        if b.depends_on != a.id or len(item.parts) != 2:
            raise ValueError("missing_b_link")
        readback = _linked_trace(recipe, item)
    if item.kind == "knowledge":
        readback = _knowledge_readback(recipe, item)
    if recipe == "pulse-resistor-power":
        _waveform(question["figure"], item.parameters)
    if recipe == "rc-polarity-switch":
        # Include exact ln(3) and the rounded constant supplied in the fixture.
        part, = item.parts
        factor = int(item.parameters["r"]) * int(item.parameters["c"])
        interval = [str(Fraction(factor*n, 1000000)) for n in (1098612, 1099000)]
        if numeric_issue(part.model_copy(update={"interval": interval})):
            raise ValueError("approximation_boundary")
    for p in question["parts"]:
        if (len({c["text"].strip() for c in p["choices"]}) != 5
                or not all(s.strip() for s in p["lines"]) or not p["lines"]
                or len(p["rationales"]) != 5 or not all(s.strip() for s in p["rationales"])
                or (item.kind == "numeric" and not p["formula"])):
            raise ValueError("incomplete_projection")
    return readback


def _local(recipe, seed, contract, slot):
    item = generate(recipe, seed, revision=4)
    if recipe in LEGACY_B:
        # Phase 2's MNA adapter implied the link in its method but omitted
        # depends_on. Annotate *both* sides to activate displayed-a propagation.
        item.parts[1].depends_on = item.parts[0].id
    entry = p2._verify(item, contract["fixed"], slot)
    question = project_question(entry, slot)
    return entry, question, _domain(recipe, item, question)


def _changes(recipe, source, before, item, after):
    # The sole target switch uses a closed pair of reciprocal symbolic ratios.
    # The verifier solves for capacity with SymPy, checks all expressions as
    # identities, then applies conservation of charge for the voltage target.
    if recipe == "symbolic-gap-ratio":
        if (before["stem"] != after["stem"] or source.parts[0].prompt == item.parts[0].prompt
                or source.seed % 2 == item.seed % 2):
            raise ValueError("missing_unknown_change")
        axes = ["unknown"]
    else:
        method, fields = p2._changes(source, item)
        if p2._shape(source) != p2._shape(item):
            raise ValueError("different_demand")
        if not fields or (before["stem"], before["figure"]) == (after["stem"], after["figure"]):
            raise ValueError("unchanged_condition")
        axes = [method + ":" + field for field in fields]
    if compare(source, item)["class"] != "variant":
        raise ValueError("not_same_method_variant")
    if before["figure"] != after["figure"]:
        axes.append("waveform" if recipe == "pulse-resistor-power" else "figure")
    if recipe == "pulse-resistor-power" and "waveform" not in axes:
        raise ValueError("unchanged_waveform")
    for a, b in zip(before["parts"], after["parts"], strict=True):
        if a["choices"][a["correct"]-1]["text"] == b["choices"][b["correct"]-1]["text"]:
            raise ValueError("unchanged_displayed_value")
        if item.kind == "numeric" and a["lines"] == b["lines"]:
            raise ValueError("unchanged_calculation")
    if quality_flags(item)["far-outlier"]:
        raise ValueError("distractor_outlier")
    return axes


def _demand(recipe, item):
    demand_info = _EXTRA.get(recipe) or demand(recipe)
    return {"objective": item.objective, "skills": list(demand_info.skills),
            "stages": demand_info.stages, "interpretation": demand_info.interpretation,
            "levelProxy": demand_info.expected_level,
            "parameterCount": len(item.parameters), "units": signature_for(recipe),
            "conditionsHash": digest([item.stem, item.parameters]),
            "exceptions": "only-encoded-idealizations; specialist-review-pending",
            "reciprocalStep": int(recipe == "symbolic-gap-ratio" and item.seed % 2 == 1),
            "dependencies": [[p.id, p.depends_on] for p in item.parts],
            "calculationTargets": sum(p.expected is not None for p in item.parts)}


def _slot(contract, blueprint, recipe, slot):
    key = p2._position(slot)
    p2_case = p2.CASES.get(key) if blueprint.reuse_phase2 else None
    if p2_case and p2_case[:2] != (recipe, blueprint.source_seed):
        raise ValueError("phase2_binding")
    ref, before, _ = _local(recipe, blueprint.source_seed, contract, slot)
    source = ref.item
    position = int(slot["number"])
    version = digest([recipe, source.recipe_version, source.revision, recipe_sha256(recipe)])
    origin = {"position": key, "sitting": contract["sitting"], "slot": slot,
              "sourceVersion": contract["revision"], "sourceSeed": source.seed,
              "sourceHash": digest([contract["sitting"], contract["shape"], slot,
                                    source.model_dump(mode="json"), before]),
              "recipe": recipe, "recipeVersion": version, "sourceDemand": _demand(recipe, source),
              "phase2Source": bool(p2_case)}
    # A repeatable finite search. No substitutions, even after exhaustion.
    start = p2_case[2] if p2_case else source.seed + position*17 + 1 + int(blueprint.reuse_phase2)
    counts = Counter()
    for trial in range(contract["budget"]):
        seed = (start + contract["seed"] + trial) % _UINT
        try:
            entry, after, readback = _local(recipe, seed, contract, slot)
            changes = _changes(recipe, source, before, entry.item, after)
        except (ArithmeticError, ValueError) as error:
            code = str(error)
            counts[code if code in {"unchanged_condition", "unchanged_displayed_value", "different_demand",
                                   "missing_unknown_change", "unchanged_waveform", "distractor_outlier",
                                   "approximation_boundary", "not_same_method_variant"} else "local_verification"] += 1
            continue
        item = entry.item
        row = {"origin": origin, "item": item.model_dump(mode="json"), "question": after,
               "attempts": trial+1, "rejected": dict(counts), "changes": changes}
        checks = {"source": "synthetic-match", "recipeDomain": "restricted-replay",
                  "solver": ("MNA" if item.circuit else "physical-model" if item.kind == "numeric"
                             else "symbolic" if recipe == "symbolic-gap-ratio" else "SMT"),
                  "rounding": "checked" if item.kind == "numeric" else "n/a",
                  "uniqueOptions": True, "linkedRounding": item.section == "B",
                  "diagram": ("waveform-readback" if recipe == "pulse-resistor-power"
                              else "pinned-render" if after["figure"] else "n/a"),
                  "explanation": "pinned-not-expert-approved", "ruleVersion": digest(contract["shape"]),
                  "demand": _demand(recipe, item), "components": schema2_versions(after, contract["shape"]),
                  "auditInput": audit_key(entry.result["hashes"]), "localHashes": entry.result["hashes"]}
        checks["display"] = projection_checks(item, after, "C")
        if readback:
            checks["readback"] = readback
        return row, entry, {"sourceQuestion": before, "checks": checks}
    return ({"origin": origin, "attempts": contract["budget"], "rejected": dict(counts),
             "failure": "search_limit"}, None, {})


def _replay(name, seed, budget):
    contract = _contract(name, seed, budget)
    profile = PROFILES[name]
    rows, entries, evidence = [], {}, []
    for recipe, slot in zip(profile.recipes, contract["shape"]["slots"], strict=True):
        try:
            row, entry, details = _slot(contract, profile, recipe, slot)
        except (ValueError, ArithmeticError, KeyError):
            row, entry, details = {"failure": "source_or_recipe_unverified"}, None, {}
        rows.append(row)
        evidence.append(details)
        if entry is not None:
            entries[p2._position(slot)] = entry
    return {"contract": contract, "rows": rows}, entries, evidence


def stage_frame(name, *, seed=0, budget=12):
    """Private JSON-safe proposed frame. No registry or admission side effects."""
    return _replay(name, seed, budget)[0]


def _routes(rules, entries):
    by_id = {e.item.id: e for e in entries.values()}
    if list(by_id) != rules["mandatory"] + rules["select_one"]:
        raise ValueError("duplicate_or_wrong_order")
    check_fixed(rules, by_id)
    items = {key: e.item for key, e in by_id.items()}
    families = {i.family for i in items.values()}
    if any({a, b} <= families for a, b in ENEMIES) or repeated_operations(rules, items):
        raise ValueError("enemy_pair")
    if any(compare(a, b)["class"] in ("exact", "variant") for a, b in combinations(items.values(), 2)):
        raise ValueError("duplicate")
    routes = p2._routes(rules, by_id)
    if any(route["warnings"] for route in routes) or predictable_positions(rules, items):
        raise ValueError("position_review_required")
    return routes


def _mismatch(expected, staged):
    if not isinstance(staged, dict):
        return "candidate_missing"
    if canonical(expected) == canonical(staged):
        return expected.get("failure")
    if canonical(expected.get("origin")) != canonical(staged.get("origin")):
        return "source_or_position_mismatch"
    if canonical(expected.get("item")) != canonical(staged.get("item")):
        return "candidate_mismatch"
    if canonical(expected.get("question")) != canonical(staged.get("question")):
        return "projection_mismatch"
    return "diagnostic_mismatch"


def _inspect(name, staged):
    if type(name) is not str or name not in PROFILES:
        raise ValueError("inapplicable_profile")
    total = len(PROFILES[name].recipes)
    report = {"type": "synthetic", "profile": name, "total": total, "validated": 0,
              "missingOrInvalid": total, "fullSyntheticSitting": False, "routes": 0,
              "expert": "pending", "realDelivery": "HOLD", "status": "HOLD"}
    try:
        if (type(staged) is not dict or staged.keys() != {"contract", "rows"}
                or type(staged["contract"]) is not dict or type(staged["rows"]) is not list
                or len(staged["rows"]) > total):
            raise ValueError("invalid_envelope")
        supplied = staged["contract"]
        seed, budget = supplied["seed"], supplied["budget"]
        contract = _contract(name, seed, budget)
        if canonical(contract) != canonical(supplied):
            raise ValueError("profile_version_or_rule_mismatch")
        # Replaying the trusted source and *entire* recipe search rather than
        # trusting hashes, pass bits, formula or SVG supplied by the caller.
        expected, entries, details = _replay(name, seed, budget)
        if canonical(expected["contract"]) != canonical(contract):
            raise ValueError("version_changed_during_replay")
        matrix, failures = [], Counter()
        for index, slot in enumerate(contract["shape"]["slots"]):
            row = staged["rows"][index] if index < len(staged["rows"]) else None
            reason = _mismatch(expected["rows"][index], row)
            if reason:
                failures[reason] += 1
            matrix.append({"slot": p2._position(slot), "status": reason or "local-match",
                           **({} if reason else details[index])})
        report.update(validated=total-failures.total(), missingOrInvalid=failures.total())
        evidence = {"matrix": matrix, "failures": dict(failures), "routes": []}
        if failures:
            return report, evidence, {}
        rules = contract["fixed"]
        try:
            evidence["routes"] = _routes(rules, entries)
        except (ValueError, KeyError) as exc:
            evidence["frameFailure"] = str(exc)
            return report, evidence, {}
        report.update(status="synthetic-only", fullSyntheticSitting=True, routes=len(evidence["routes"]),
                      targets=p2.THEORY.targets, gradedPerRoute=p2.THEORY.graded_targets,
                      maximum=p2.THEORY.maximum, minutes=p2.THEORY.minutes,
                      topics=len({e.item.topic for e in entries.values()}))
        return report, evidence, {e.item.id: e for e in entries.values()}
    except (ValueError, KeyError, TypeError, RecursionError, ArithmeticError):
        return report, {"frameFailure": "invalid_contract_or_payload", "matrix": []}, {}


def check_frame(name, staged):
    """Return (spoiler-free counts, PRIVATE evidence). A single mismatch holds the frame."""
    report, evidence, _ = _inspect(name, staged)
    return report, evidence


def review_pack(name, staged):
    """Generate separate blind HTML and specialist JSON; never signs or publishes."""
    report, evidence, entries = _inspect(name, staged)
    if not report["fullSyntheticSitting"]:
        raise ValueError("frame_on_hold")
    blind = blind_review(staged["contract"]["fixed"], entries)
    return blind, {"report": report, "evidence": evidence, "frame": staged,
                   "fingerprint": digest([staged, evidence, blind])}


def theory_report(seed=0):
    reports = [check_frame(name, stage_frame(name, seed=seed))[0] for name in PROFILES]
    return {"profiles": reports, "syntheticFull": sum(r["fullSyntheticSitting"] for r in reports),
            "real": {"matchedHere": 0, "completeHere": 0, "delivery": "HOLD"},
            "specialistApprovals": 0}


if __name__ == "__main__":
    print(json.dumps(theory_report(), sort_keys=True))
