"""Observed catalog structure and reusable editorial skill requirements."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import re

from ..choices import normalized, shown_number
from .compose import PROGRAMS

MARKERS = {
    "state-change": r"切り替|切替|開いた|開く|閉じた|閉じる|接続した後|時刻|過渡|定常",
    "model-choice": r"等価|近似|無視|飽和|理想|ただし|成立する",
    "infer-parameter": r"逆算|抵抗値を求|巻数|静電容量を求|であった.*とき",
    "circuit-transform": r"直列|並列|短絡|開放|結線|分圧|重ね合わせ",
    "visual-read": r"図[ⅠⅡ１２12]?|波形|グラフ|特性曲線|表に",
    "symbolic": r"を表す式|式として|で表せ|比例|関係式",
    "blank-table": r"空欄|空白|穴埋め|組合せ",
    "statement-judge": r"誤っている|正誤|正しい記述|正しいもの",
    "part-link": r"前問|問\s*[（(]a[)）]|[（(]a[)）]で|求めた.*を用",
}
LAWS = {
    "charge-conservation": r"電荷の保存|電荷保存|電荷.*一定",
    "kirchhoff": r"キルヒホッフ|節点|電流収支",
    "constitutive": r"オーム|静電容量|コンデンサ",
    "faraday": r"ファラデー|磁束.*変化|誘導起電力",
    "phasor": r"フェーザ|複素|位相差|ベクトル",
    "energy": r"エネルギー|ジュール|有効電力|消費電力",
    "first-order": r"時定数|指数|微分方程式",
    "feedback": r"仮想短絡|仮想接地|帰還|演算増幅",
}


def observe(body):
    """Classify catalog evidence, with absent evidence left unasserted."""
    targets = body.get("targets") or []
    prompts = [target.get("prompt") or "" for target in targets]
    public = str(body.get("stem") or "") + "\n" + "\n".join(prompts)
    analysis = json.dumps(body.get("ai_analysis") or {}, ensure_ascii=False)
    tags = {key for key, pattern in MARKERS.items()
            if key != "part-link" and re.search(pattern, public)}
    if len(prompts) > 1 and re.search(MARKERS["part-link"], "\n".join(prompts[1:]), re.I):
        tags.add("part-link")
    if body.get("circuits"):
        tags.add("structured-circuit")
    if body.get("conditions"):
        tags.add("explicit-parameters")
    if sum(bool(t.get("formulas")) for t in targets):
        tags.add("equation-evidence")
    tags.update(f"law:{key}" for key, pattern in LAWS.items() if re.search(pattern, public+analysis))
    if len(body.get("conditions") or []) >= 3 and any(t.get("formulas") for t in targets):
        tags.add("intermediate-evidence")
    return frozenset(tags)


def catalog_summary(rows):
    totals = Counter()
    topics = defaultdict(Counter)
    sections = defaultdict(Counter)
    for topic, body in rows:
        section = str(body.get("category", "")).upper()
        tags = observe(body)
        totals.update(tags)
        topics[topic].update({"items": 1, **dict.fromkeys(tags, 1)})
        sections[section or "unclassified"].update({"items": 1, **dict.fromkeys(tags, 1)})
    return {"items": sum(row["items"] for row in topics.values()),
            "signals": dict(totals), "by_topic": {k: dict(v) for k, v in topics.items()},
            "by_section": {k: dict(v) for k, v in sections.items()}}


@dataclass(frozen=True)
class Demand:
    skills: tuple[str, ...]
    stages: int
    interpretation: str
    expected_level: str


EDITORIAL = {
    "charge-sharing-loss": Demand(("law:charge-conservation","law:energy","state-change"), 3, "state", "extended"),
    "symbolic-gap-ratio": Demand(("symbolic","law:constitutive","model-choice"), 2, "relation", "standard"),
    "rlc-frequency-change": Demand(("law:phasor","state-change","visual-read"), 4, "frequency", "extended"),
    "rc-trace-comparison": Demand(("state-change","visual-read","law:first-order","blank-table"), 3, "waveform", "extended"),
    "diode-bias-transfer": Demand(("model-choice","state-change","visual-read"), 3, "regime", "extended"),
    "transistor-load-line": Demand(("model-choice","law:kirchhoff","visual-read"), 3, "operating-point", "extended"),
    "capacitor-energy": Demand(("law:energy",), 1, "direct", "foundation"),
    "plate-gap": Demand(("symbolic", "infer-parameter"), 2, "relation", "standard"),
    "magnetic-force": Demand(("model-choice", "law:phasor"), 2, "direction", "foundation"),
    "coupled-ramp-heat": Demand(("law:faraday", "law:energy", "intermediate-evidence"), 3, "state", "extended"),
    "bridge-rebalanced": Demand(("law:kirchhoff", "circuit-transform", "infer-parameter", "visual-read"), 3, "circuit", "extended"),
    "loaded-divider": Demand(("law:kirchhoff", "circuit-transform", "visual-read"), 2, "circuit", "standard"),
    "pulse-resistor-power": Demand(("visual-read", "law:energy", "state-change"), 3, "waveform", "extended"),
    "asymmetric-delta-line": Demand(("law:phasor", "circuit-transform", "visual-read"), 3, "diagram", "extended"),
    "rc-polarity-switch": Demand(("state-change", "model-choice", "law:first-order"), 3, "state", "extended"),
    "carrier-completion": Demand(("blank-table", "model-choice"), 2, "table", "foundation"),
    "diode-direction": Demand(("model-choice", "statement-judge"), 1, "direct", "foundation"),
    "logic-gate": Demand(("statement-judge", "circuit-transform"), 2, "logic", "standard"),
    "ideal-circuit-statements": Demand(("statement-judge", "model-choice", "circuit-transform"), 2, "statements", "standard"),
    "opamp-saturation-criterion": Demand(("law:feedback", "model-choice", "state-change"), 3, "regime", "extended"),
}
COMPOSED = {
    "delta-identify-reconnect": ("circuit-transform", "infer-parameter", "law:energy"),
    "meter-calibration-load": ("infer-parameter", "law:kirchhoff", "model-choice"),
    "capacitor-reconnection": ("law:charge-conservation", "state-change", "circuit-transform"),
    "summing-amplifier-limit": ("law:feedback", "model-choice", "state-change"),
}


def demand(name):
    if name in PROGRAMS:
        graph = PROGRAMS[name]
        return Demand((*COMPOSED[name], "part-link", "visual-read"), len({s.law for s in graph.stages}),
                      "linked-diagram", "extended")
    return EDITORIAL[name]


def quality_flags(item):
    """Diagnostics over actual displayed options. Domain-specific distractors remain editorial."""
    flags = Counter()
    for part in item.parts:
        if item.kind != "numeric":
            lengths = [len(choice.text) for choice in part.choices]
            correct = next(len(choice.text) for choice in part.choices if choice.id == part.answer)
            if sum(length == correct for length in lengths) == 1 and correct > min(lengths)*3:
                flags["choice-length"] += 1
            continue
        displayed = {c.id: normalized(shown_number(c, part.places, part.significant), c.unit, part.unit)
                     for c in part.choices}
        answer = abs(displayed.pop(part.answer))
        if answer and any(abs(value) > answer*25 for value in displayed.values()):
            flags["far-outlier"] += 1
    return flags


def assembly_profile(items):
    definitions = [demand(item.id) for item in items.values()]
    return {
        "levels": dict(Counter(d.expected_level for d in definitions)),
        "interpretations": dict(Counter(d.interpretation for d in definitions)),
        "skills": dict(Counter(key for d in definitions for key in d.skills)),
        "stages": dict(Counter(d.stages for d in definitions)),
        "quality_flags": dict(sum((quality_flags(item) for item in items.values()), Counter())),
    }


def predictable_positions(rules, items):
    for optional in rules["select_one"]:
        sequence = [next(i for i, c in enumerate(part.choices, 1) if c.id == part.answer)
                    for key in (*rules["mandatory"], optional) for part in items[key].parts]
        if any(seq == seq[:period] * 3 for period in (2, 3)
               for start in range(len(sequence)-period*3+1)
               if (seq := sequence[start:start+period*3])):
            return True
    return False


_OPERATION_ALIASES = {
    "isolated-charge-and-energy": "isolated-capacitor-reconnection",
    "charge-sharing-loss": "isolated-capacitor-reconnection",
    "series-charge-to-parallel-state": "isolated-capacitor-reconnection",
    "capacitor-reconnection": "isolated-capacitor-reconnection",
}


def repeated_operations(rules, items):
    """Inspect actually graded routes. Explicit known families cover missing objective tags."""
    repeated = set()
    for optional in rules["select_one"]:
        seen = set()
        for name in (*rules["mandatory"], optional):
            item = items[name]
            value = _OPERATION_ALIASES.get(item.family) or _OPERATION_ALIASES.get(item.objective)
            if value in seen:
                repeated.add(value)
            if value:
                seen.add(value)
    return repeated
