"""P3-08: privately reproducible power exercises, never bank or release entries.

C starts from a versioned *synthetic* A slot, not a reconstruction of an exam.
D is a new recipe, not evidence of novelty against the private source corpus.
No caller-supplied code, predicates, authorities or approval state are accepted.
"""
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction as F
from pathlib import Path
from random import Random
import re
from typing import Literal
from xml.etree import ElementTree

from . import paper_two_power, power, power_revision2
from .choices import UNITS, normalized, numeric_issue, shown_number
from .circuits import SVG, validate_markup
from .exam import VerifiedItem, public_item
from .exam_session import POWER, SessionProfile
from .job import file_digest
from .knowledge.logic import Bindings, Boolean, Junction, Not, ProofUnavailable, Signature, prove
from .models import Choice, Item, Model, Part, canonical, digest, hashes
from .session_ledger import Sitting
from .subject_candidates import NumericFamily, generate
from .theory.similarity import compare, lexical_similarity

_VERSION = "p3-power-1"
_PROFILE = SessionProfile(
    id="synthetic-power-upper", revision=1, subject="power", session=date(2099, 8, 31),
    minutes=POWER.minutes, a=POWER.a, required_b=POWER.required_b, optional_b=POWER.optional_b,
    rules_state="provisional", paper_url="urn:synthetic:power:paper",
    answers_url="urn:synthetic:power:key").model_dump_json()
_HYDRO = "hydro-net-head"
_LINE = "transmission-phase-loss"
_STORE = "p3-hydro-duty"
_UPRATE = "p3-line-uprate"


def _period_balance(low, high, head, eta):
    # Independent of the weighted-mean-flow expression: use volumes, gravity
    # work and conversion losses over a complete four-hour operating cycle.
    mass = 1000 * (3600 * low + 10800 * high)
    energy = F(mass * 98 * head, 10)
    return ((energy - energy * F(100 - eta, 100)) / 14400,)


def _line_balance(i, r):
    # At unchanged delivered power and power factor the new line current halves.
    return (sum(i * (r * i) - F(i, 2) * F(r*i, 2) for _ in range(3)),)


_NEW_NUMERIC = {
    _STORE: NumericFamily(
        "hydro", "流量の時間変動と水力設備の平均出力",
        "水力設備の水車使用流量は最初の1時間が {low} m³/s、続く3時間が {high} m³/s。"
        "有効落差 {head} m、水車と発電機の合成効率 {eta} %、水の密度 1000 kg/m³、"
        "重力加速度 9.8 m/s²は一定とし、切替時間を無視する。",
        {"low": (2, 3), "high": (6, 8), "head": (20, 40, 80), "eta": (75, 80, 85)},
        (power.target("average", "W", "4時間の発電端平均出力",
                      "落差と効率が一定なので出力は流量に比例する。各区間の流量を時間で重み付けする。", (
            ("運転時間を等しいとした値。", lambda p, x: 49*p["head"]*p["eta"]*(p["low"]+p["high"])),
            ("1時間と3時間を逆にした値。", lambda p, x: F(98*p["head"]*p["eta"]*(3*p["low"]+p["high"]), 4)),
            ("最大流量で4時間運転した値。", lambda p, x: 98*p["head"]*p["eta"]*p["high"]),
            ("初めの流量が続くとした値。", lambda p, x: 98*p["head"]*p["eta"]*p["low"]),
        )),),
        lambda low, high, head, eta: (F(98*head*eta*(low+3*high), 4),), _period_balance),
    _UPRATE: NumericFamily(
        "transmission", "受電電力を保った昇圧と抵抗損の削減",
        "平衡三相3線式送電線で受電端の線間電圧を2倍にする。変更前の線電流は実効値 {i} A、"
        "送電端から受電端までの各線の片道抵抗は {r} Ω。受電端の有効電力と力率は一定かつ正で、"
        "充電電流と抵抗損以外の損失は無視する。",
        {"i": (40, 60, 80), "r": (2, 3, 4)},
        (power.target("saving", "W", "送電線全体の抵抗損の減少量",
                      "同じ受電電力を高い電圧で送れば電流が減る。求めるのは変更前後の損失の差である。", (
            ("昇圧後に残る損失を求めた値。", lambda p, x: x/3),
            ("電流と損失が比例するとした値。", lambda p, x: x*2/3),
            ("変更前の損失が全てなくなるとした値。", lambda p, x: x*4/3),
            ("減少する向きを逆にし、電流が2倍のときの損失の増加量を求めた値。", lambda p, x: x*4),
        )),), lambda i, r: (F(9*i*i*r, 4),), _line_balance),
}
_NUMERIC = {key: power.NUMERIC_FAMILIES[key] for key in (_HYDRO, _LINE)} | _NEW_NUMERIC


def _displayed_inputs(key, stem):
    """Read exactly the displayed literals and units; don't trust candidate metadata."""
    numbers = re.findall(r"\{([a-z]+)\}", _NUMERIC[key].stem)
    pattern = re.escape(_NUMERIC[key].stem)
    for name in numbers:
        pattern = pattern.replace(re.escape("{" + name + "}"), rf"(?P<{name}>[1-9][0-9]{{0,4}})")
    match = re.fullmatch(pattern, stem)
    if match is None:
        raise ValueError("power quantity, unit or operating conditions changed")
    return {k: int(v) for k, v in match.groupdict().items()}


def _solve_display(key, stem, figure):
    """Independent SI balance from printed data (including the labelled line)."""
    p = _displayed_inputs(key, stem)
    if key != _LINE and figure:
        raise ValueError("unexpected power schematic")
    if key in (_HYDRO, _STORE):
        if not 0 < p["eta"] <= 100 or (key == _HYDRO and p["loss"] >= p["h"]):
            raise ValueError("nonphysical head or efficiency")
        if key == _STORE and p["low"] >= p["high"]:
            raise ValueError("flow regimes reversed")
        if "q" in p:
            volume, duration, height = p["q"], 1, p["h"] - p["loss"]
        else:
            volume, duration, height = 3600*p["low"] + 10800*p["high"], 14400, p["head"]
        # 10 × potential energy, retaining g = 98/10 exactly before cancellation.
        ten_energy = 1000*UNITS.kg/UNITS.m**3 * (volume*UNITS.m**3) * (98*UNITS.m/UNITS.s**2) * (height*UNITS.m)
        exact = F((ten_energy / UNITS.s).to("W").magnitude) * F(p["eta"], 1000*duration)
        if key == _HYDRO:
            steps = (f"水車で使える落差は {p['h']}−{p['loss']}＝{height} m。"
                     f"流量 {p['q']} m³/s に水の密度を掛けると毎秒 {1000*p['q']} kg。")
        else:
            steps = (f"1時間は3600秒。通過する水は {p['low']}×3600＋{p['high']}×10800＝{volume} m³。"
                     f"平均流量は {volume}÷14400＝{F(volume, duration)} m³/s。")
        detail = (steps, f"水の位置エネルギーを時間で割り、電気になる割合を掛ける。"
                         f"1000×9.8×{height}×({volume}÷{duration})×{p['eta']}/100＝{exact} W。")
    else:
        i, r = p["i"], p["r"]
        if key == _LINE:
            validate_markup(figure, SVG, "svg")
            labels = [node.text for node in ElementTree.fromstring(figure).iter(f"{{{SVG}}}text")]
            if labels != [f"各線 {r} Ω", "送電端", "受電端", "平衡三相の1線分を表示"]:
                raise ValueError("printed resistance or terminal labels differ")
        loss = (3 * (i*UNITS.A)**2 * (r*UNITS.ohm)).to("W")
        initial = F(loss.magnitude)
        if key == _LINE:
            exact = initial
            detail = (f"往復分ではなく1線分。実効値なので1線当たり {i}²×{r}＝{i*i*r} W。",
                      f"平衡三相では等しい損失が3本分あり、3×{i*i*r}＝{exact} W。")
        else:
            exact = initial - initial/4
            detail = (f"受電端では P＝√3 VI cosφ。P と力率を保って線間電圧を2倍にすると、"
                      f"線電流は {i}÷2＝{F(i, 2)} A。",
                      f"変更前の抵抗損は 3×{i}²×{r}＝{initial} W。電流が半分なら損失はその二乗の1/4。"
                      f"減る分は {initial}−{initial/4}＝{exact} W。")
    if any(p[name] not in values for name, values in _NUMERIC[key].pools.items()):
        raise ValueError("quantity outside reviewed synthetic domain")
    return exact, detail, p


def _numeric_item(key, seed, points, original=False):
    family = _NUMERIC[key]
    if key not in _NEW_NUMERIC:
        # Source and derivative use disjoint domains, not just different shuffle seeds.
        family = replace(family, pools={n: pool[:1] if original else pool[1:] for n, pool in family.pools.items()})
    item = generate("power", key, family, seed, points)
    svg = family.figure(item.parameters) if family.figure else ""
    _, detail, _ = _solve_display(key, item.stem, svg)
    item.parts[0].explanation.extend(detail)
    item.recipe_version = _VERSION
    return item, svg


def _numeric_check(key, item, figure):
    exact, steps, p = _solve_display(key, item.stem, figure)
    part = item.parts[0]
    if item.parameters != {k: str(v) for k, v in p.items()} or part.unit != "W" or part.mode != "nearest":
        raise ValueError("displayed conditions or requested quantity changed")
    if part.expected is None or F(part.expected) != exact or tuple(part.explanation[1:]) != steps:
        raise ValueError("balance or worked steps disagree")
    # Work in display units, without using answer or the unrounded choice as a key.
    values = [normalized(shown_number(c, part.places, part.significant), c.unit, "W") for c in part.choices]
    errors = [abs(v - exact) for v in values]
    if (errors.count(min(errors)) != 1 or part.choices[errors.index(min(errors))].id != part.answer
            or numeric_issue(part)):
        raise ValueError("power display does not select one independently solved choice")
    return {"numeric": "pass", "knowledge": "not_applicable", "method": "displayed-si-balance",
            "exact_W": str(exact), "displayed_W": list(map(str, values)), "units": "SI"}


@dataclass(frozen=True)
class _Equipment:
    topic: str
    objective: str
    conditions: str
    output: str
    reasoning: str
    # Each row set is a small, explicit, hypothetical operating envelope.
    samples: tuple[tuple[str, str, str], ...]


_RELAY = "p3-substation-interlock"
_RESTORE = "p3-feeder-permit"
_FAN = "p3-transformer-hysteresis"
_PATH = "p3-feeder-path"
_KNOWLEDGE = {
    _RELAY: _Equipment("substation", "保護継電器の動作と抑制信号",
        "変電所の遮断器への引外し指令を判定する。独立の入力試験ごとに保護要素A・Bと"
        "抑制信号の順に1（有）又は0（無）を記す。A・Bの一方でも動作なら指令し、"
        "ただし抑制信号があれば両方とも無効とする。他の指令回路はない。",
        "引外し指令", "最後の桁が1なら指令なし。0なら前の2桁の少なくとも一方が1かを見る。"
        "要素の検出と実際の指令を区別する。",
        (("100", "101", "000"), ("111", "010", "110"), ("000", "110", "011"))),
    _RESTORE: _Equipment("distribution", "故障区間両端の隔離と健全部への融通条件",
        "放射状配電系統の健全下流部に対する融通許可信号を判定する。故障区間の上流端開放確認・"
        "下流端開放確認・隣接系統の供給条件成立の順に、1（確認済）又は0（不成立）を記す。"
        "独立の各状態で、これら全てがそろう場合に限り許可する。",
        "融通許可信号", "上流側の開放だけでは隣接系統から故障区間へ逆に給電し得る。"
        "両端の隔離と供給側の条件成立が同時に必要。",
        (("111", "100", "110"), ("101", "111", "011"), ("110", "001", "111"))),
    _FAN: _Equipment("substation", "変圧器冷却装置の始動・停止と状態保持",
        "変圧器の冷却ファンは初め停止中。各時点で油温が70 ℃以上なら運転、60 ℃以下なら停止、"
        "その間なら直前の状態を保つ。記録のある時点だけ判定する。甲から丙へ時系列順に油温（℃）を記す。",
        "判定直後の運転", "中間温度は新しい始動・停止の条件ではない。"
        "直前の運転状態を記録して次の時点に引き継ぐ。",
        (("70", "65", "60"), ("68", "74", "61"), ("71", "60", "66"))),
    _PATH: _Equipment("distribution", "放射状配電の連系点と導通経路",
        "負荷に至る経路は常用電源から直列の開閉器A・Bを通る経路と、別電源から連系開閉器Cだけを"
        "通る経路に限る。両電源は健全で同時並列はしない。各独立状態でA・B・Cの順に"
        "1（閉）又は0（開）を記す。故障や他の電源はない。",
        "負荷への給電", "直列のA・Bは片方でも開くと常用側の道が切れる。"
        "そのときも連系側は別の道なので、Cが閉じていれば届く。",
        (("110", "010", "001"), ("101", "100", "000"), ("010", "011", "110"))),
}
_STAGES = "甲乙丙"


def _simulate(key, rows):
    """Generator: step equipment state forward (no solver or answer lookup)."""
    state = False
    states = []
    for row in rows:
        if key == _FAN:
            if int(row) >= 70:
                state = True
            elif int(row) <= 60:
                state = False
        elif key == _RELAY:
            state = row[2] == "0" and "1" in row[:2]
        elif key == _RESTORE:
            state = row.count("1") == 3
        elif key == _PATH:
            state = row[:2] == "11" or row[-1] == "1"
        else:
            raise ValueError("unknown equipment")
        states.append(state)
    return tuple(states)


def _equipment_item(key, seed, points, original=False):
    spec = _KNOWLEDGE[key]
    rows = spec.samples[0 if original else (1 + seed % 2 if key in (_RELAY, _RESTORE) else seed % 3)]
    stem = spec.conditions + "　" + "、".join(f"{s}：{r}" for s, r in zip(_STAGES, rows, strict=True)) + "。"
    results = _simulate(key, rows)
    choices = []
    # Vary the pattern too; a fixed mask set would leak an answer by majority vote.
    rng = Random(f"{key}:{seed}")
    masks = [(), *rng.sample([(0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)], 4)]
    for index, differences in enumerate(masks):
        text = "｜".join("有" if value != (i in differences) else "無" for i, value in enumerate(results))
        why = ("三つの判定が全て一致する。" if not differences else
               "・".join(_STAGES[i] for i in differences) + "で条件と合わない。" + spec.reasoning)
        choices.append(Choice(id=f"case-{index}", text=text, rationale=why))
    rng.shuffle(choices)
    trace = "、".join(f"{s}（{r}）：{'有' if y else '無'}" for s, r, y in zip(_STAGES, rows, results, strict=True))
    part = Part(id="trace", prompt=f"{spec.output}の有無を正しく並べたものはどれか。",
                points=points[0], choices=choices, answer="case-0", choice_columns=list(_STAGES),
                explanation=[spec.reasoning, trace + "。"])
    return Item(id=key, subject="power", topic=spec.topic, section="A", objective=spec.objective,
                kind="knowledge", recipe=key, recipe_version=_VERSION, family=key, seed=seed, stem=stem,
                parts=[part], source_refs=["仮想設備の明示条件。実機の操作基準ではない。"]), ""


def _not(expr):
    return Not(op="not", argument=expr)


def _join(op, *args):
    return Junction(op=op, arguments=list(args))


def _equipment_check(key, item):
    """Independently prove each displayed combination, not an ordinal 'expected' code."""
    spec, part = _KNOWLEDGE[key], item.parts[0]
    prefix = spec.conditions + "　"
    if (not item.stem.startswith(prefix) or part.choice_columns != list(_STAGES)
            or part.prompt != f"{spec.output}の有無を正しく並べたものはどれか。"):
        raise ValueError("equipment premise, polarity or column changed")
    cell = r"([1-9][0-9])" if key == _FAN else r"([01]{3})"
    table = re.fullmatch("、".join(s + "：" + cell for s in _STAGES) + "。", item.stem[len(prefix):])
    if not table:
        raise ValueError("equipment conditions unavailable")
    facts, states = {}, []
    for index, row in enumerate(table.groups()):
        if key == _FAN:
            # At the boundary, the start signal is inclusive and holding is strict.
            values = (int(row) >= 70, int(row) > 60)
        else:
            values = tuple(bit == "1" for bit in row)
        symbols = []
        for pos, value in enumerate(values):
            name = f"input-{index}-{pos}"
            facts[name] = value
            symbols.append(Boolean(op="bool", name=name))
        if key == _FAN:
            start, above_stop = symbols
            out = _join("or", start, _join("and", above_stop, states[-1])) if states else start
        else:
            x, y, z = symbols
            if key == _RELAY:
                out = _not(_join("or", z, _join("and", _not(x), _not(y))))
            elif key == _RESTORE:
                out = _not(_join("or", _not(x), _not(y), _not(z)))
            else:
                if all(values):
                    raise ValueError("simultaneous feeders outside model")
                out = _join("and", _join("or", x, z), _join("or", y, z))
        states.append(out)

    claims = {}
    for option in part.choices:
        if not option.text or not re.fullmatch("[有無]｜[有無]｜[有無]", option.text):
            raise ValueError("unsupported equipment answer")
        claim = _join("and", *(v if token == "有" else _not(v)
                               for v, token in zip(states, option.text.split("｜"), strict=True)))
        decision = prove(Signature(booleans=list(facts)), [], claim, Bindings(booleans=facts))
        if decision.truth == "UNKNOWN":
            raise ProofUnavailable(decision.diagnostic, "equipment HOLD: ")
        claims[option.id] = decision.truth
    if (len({c.text for c in part.choices}) != 5
            or [k for k, value in claims.items() if value == "TRUE"] != [part.answer]):
        raise ValueError("non-unique or inconsistent equipment result")
    return {"knowledge": "synthetic_conditions_only", "numeric": "not_applicable",
            "method": "K3/QF_LRA", "facts": facts, "claims": claims, "premise_hash": digest(spec.conditions)}


# Position identifiers are hypothetical, independent by mode, and never mapped to actual questions.
_SLOTS = {"C": (_HYDRO, _LINE, _RELAY, _RESTORE), "D": (_STORE, _UPRATE, _FAN, _PATH)}
_LIMITS = {
    "hydro": "定常・時間平均のみ。流量制約を含む複合Bは未接続。",
    "transmission": "平衡三相の抵抗損のみ。電圧降下・充電電流は未接続。",
    "substation": "条件付き設備動作のみ。実設備仕様と変圧器計算は未接続。",
    "distribution": "許可条件・導通だけ。実保護協調と配電計算は未接続。",
    "steam": "既存の熱収支・再熱器等。今回の変形検算は未接続。",
    "nuclear": "既存の定性問題。実資料の命題化と今回の検算は未接続。",
    "renewables": "既存の運転・変換問題。今回の変形検算は未接続。",
    "underground": "既存の遮へい・充電等。今回の条件検証は未接続。",
    "materials": "既存の損失・材料問題。今回の変形検算は未接続。",
}


class PowerCase(Model):
    """Private staging DTO. Its status cannot represent independent approval."""
    mode: Literal["C", "D"]
    status: Literal["HOLD"] = "HOLD"
    profile: SessionProfile
    position: str
    recipe: str
    seed: int
    item: Item
    figure: str
    origin: dict
    evidence: dict
    hashes: dict[str, str]


def _dependencies():
    base = Path(__file__).parent
    return digest({name: file_digest(base / name) for name in (
        "phase3_power.py", "power.py", "power_revision2.py", "paper_two_power.py",
        "subject_candidates.py", "models.py", "choices.py", "exam_session.py",
        "session_ledger.py", "knowledge/logic.py", "theory/figures.py", "theory/similarity.py",
        "exam.py", "circuits.py", "recipes.py")})


def _solve(key, item, figure):
    if key in _NUMERIC:
        return _numeric_check(key, item, figure)
    if figure:
        raise ValueError("unreviewed equipment figure")
    return _equipment_check(key, item)


def _stage(mode, key, seed):
    if (type(seed) is not int or not 0 <= seed < 2**32
            or mode not in _SLOTS or key not in _SLOTS[mode]):
        raise ValueError("invalid power recipe, mode or seed")
    profile = SessionProfile.model_validate_json(_PROFILE)
    rules = Sitting(year=2099, term="first", profile=profile).rules()
    slot = rules["slots"][_SLOTS[mode].index(key)]
    points = tuple(slot["points"])
    make = _numeric_item if key in _NUMERIC else _equipment_item
    item, figure = make(key, seed, points)
    if (item.section != slot["section"] or item.subject != profile.subject
            or tuple(p.points for p in item.parts) != points):
        raise ValueError("power slot does not match scoring profile")
    evidence = _solve(key, item, figure)
    position = slot["section"] + slot["number"]
    origin = {"kind": "synthetic", "sitting": rules["sitting"], "slot": position,
              "recipe_version": _VERSION, "dependencies": _dependencies()}
    if mode == "C":
        base, svg = make(key, 0, points, original=True)
        proof = _solve(key, base, svg)
        relation = compare(base, item)
        if (relation["class"] != "variant" or not relation["thinking_path"]
                or not relation["same_targets"] or base.stem == item.stem
                or base.parts[0].explanation == item.parts[0].explanation
                or (svg and figure == svg)):
            raise ValueError("empty power derivative or different skill")
        changes = [k for k, v in base.parameters.items() if item.parameters[k] != v]
        if item.kind == "numeric" and not changes:
            raise ValueError("numeric change missing")
        origin.update(source_hash=digest([rules, slot, base.model_dump(mode="json"), svg, proof]),
                      source_seed=0, changes=changes or ["conditions"], relation=relation)
    else:
        bank = (*power.FAMILIES.values(), *power_revision2.FAMILIES.values(), *paper_two_power.FAMILIES.values())
        score = max(lexical_similarity(item.stem, f.stem, mask=True) for f in bank)
        # A wording comparison is for triage only, not proof of structural novelty.
        origin.update(masked_template_overlap=round(score, 4), novelty="unverified")
    item.source_refs = [f"synthetic-power-{mode.lower()}:{position}:{digest(origin)}"]
    evidence.update(rule_status=profile.rules_state, specialist="HOLD", rights="HOLD", real_source="HOLD",
                    difficulty="proxy_only", attempts=1)
    contract = {"rules": rules, "origin": origin, "evidence": evidence}
    return PowerCase(mode=mode, position=position, recipe=key, seed=seed, item=item, profile=profile,
                     figure=figure, origin=origin, evidence=evidence, hashes=hashes(item, [figure, ""], contract))


def verify_power(case: PowerCase) -> VerifiedItem:
    """Recheck the supplied instance, then bind it to the recipe, source and profile."""
    case = PowerCase.model_validate(case.model_dump())
    if case.recipe not in _SLOTS[case.mode] or len(case.item.parts) != 1:
        raise ValueError("power fragment route mismatch")
    _solve(case.recipe, case.item, case.figure)
    expected = _stage(case.mode, case.recipe, case.seed)
    if canonical(expected.model_dump(mode="json")) != canonical(case.model_dump(mode="json")):
        raise ValueError("power fragment is stale or does not match its source")
    return VerifiedItem(case.item, {"status": "hold", "figure": case.figure, "solution_figure": "",
                                    "hashes": case.hashes})


def power_candidates(seed=0) -> tuple[PowerCase, ...]:
    return tuple(_stage(mode, key, seed) for mode, family in _SLOTS.items() for key in family)


def power_packs(seed=0):
    """Private projections only. No HTML, signing, bank insertion, or network operations."""
    cases = power_candidates(seed)
    blind, reviewer = [], []
    for number, case in enumerate(cases, 1):
        view = public_item(verify_power(case))
        # Public item IDs and hashes of predictable option IDs are not needed
        # by a blind solver. Align by ordinal + the sealed review hash only.
        identity = {"number": number, "review_hash": digest(case.hashes)}
        view.pop("id")
        for part in view["parts"]:
            part.pop("id")
            for choice in part["choices"]:
                choice.pop("id")
        blind.append(identity | view)
        reviewer.append(identity | case.model_dump(mode="json"))
    return blind, reviewer


def power_summary(seed=0):
    """Non-spoiler totals for the common job. Fragments are not complete papers."""
    cases = power_candidates(seed)
    coverage = {}
    legacy = power.FAMILIES | power_revision2.FAMILIES | paper_two_power.FAMILIES
    for topic, label in power.TOPICS.items():
        prior = Counter("numeric" if isinstance(f, NumericFamily) else "knowledge"
                        for f in legacy.values() if f.topic == topic)
        routes = [f"{c.mode}:{c.item.kind}" for c in cases if c.item.topic == topic]
        coverage[label] = {"legacy_family_ids": dict(prior), "synthetic_routes": routes, "limits": _LIMITS[topic]}
    profile = cases[0].profile
    return {"subject": "power", "status": "HOLD", "seed": seed, "profile": profile.id,
            "rules_state": profile.rules_state, "minutes": profile.minutes, "targets": profile.targets,
            "representative_slots_per_mode": {m: len(keys) for m, keys in _SLOTS.items()},
            "slots_per_profile": len(profile.a) + len(profile.required_b) + len(profile.optional_b),
            "checked_fragments": len(cases), "checked_choices": sum(len(c.item.parts[0].choices) for c in cases),
            "review_hash": digest([c.hashes for c in cases]), "coverage": coverage,
            "complete_papers": 0, "real_source_matches": 0, "approved": 0, "released": 0}
