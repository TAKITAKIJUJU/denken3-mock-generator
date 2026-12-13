"""Fictional training codes. No rule or case here is a real legal authority.

Each case definition has a separately authored truth table and predicate.
Bit order: comparison at left (4), first fact (2), second fact (1).
The exercise is to apply/negate rules to a specific case, not to infer law
from a made-up threshold. The public projection includes the whole rule.
"""
from dataclasses import dataclass
from datetime import date
from random import Random
from typing import Literal

from .knowledge.logic import Bindings, Signature, Truth
from .knowledge.models import Atom, Citation, Contract, Period, Ref
from .models import Choice, Item, Part, digest
from .phase3_law import CONTEXT, Hold, PROFILE, _require, _verdict


@dataclass(frozen=True)
class Case:
    slug: str
    topic: str
    subject: str
    measure: str
    limit: int
    unit: str
    comparison: str
    flag: str
    other: str
    clause: str
    method: str
    predicate: str
    table: tuple[int, ...]


# The first inquiry in each paper reuses the original transition engine.
# These extend the other nine A slots, with a separate statutory/technical
# family per question and different variables/operations for D.
STAT = "statutes"
TECH = "standards"
CASES = {
    "C": (
        Case("demand-notice", STAT, "増設届", "増設分", 600, "W", "以上", "連系", "仮設",
             "増設分が基準以上で連系するもの。仮設はすべて除く。",
             "既設分を足さず、仮設を最初に除外。残りは増設分と連系の両方を見る。", "xy!z", (6,)),
        Case("incident", STAT, "速報", "中断時間", 150, "ms", "超", "重要負荷停止", "事前通知済",
             "中断時間が基準を超えるか重要負荷停止のあるもの。ただし事前通知済は除く。",
             "時間が短くても重要負荷停止で該当しうる。ただし書は双方に掛かる。", "(x|y)!z", (2, 4, 6)),
        Case("log", STAT, "記録保存", "出力", 480, "W", "以上", "外部供給", "共同運営",
             "出力が基準以上のもの。また、出力にかかわらず外部供給と共同運営の両方を行うもの。",
             "出力で該当すれば終了。下回ったときだけ、二つの事実がそろうか調べる。", "x|yz", (3, 4, 5, 6, 7)),
        Case("witness", STAT, "立会い", "電圧", 240, "V", "超", "初回検査", "重大変更",
             "電圧が基準を超え、かつ初回検査又は重大変更の少なくとも一方に当たるもの。",
             "初回と重大変更はどちらでもよいが、電圧の条件だけは全例で必要。", "x(y|z)", (5, 6, 7)),
        Case("reserve", TECH, "予備機の推奨", "予備機出力", 900, "W", "未満", "二系統", "手動復帰のみ",
             "予備機出力が基準未満で二系統でないもの、又は手動復帰のみのもの。",
             "手動復帰のみなら系統数を問わない。そうでなければ不足と単一系統を同時に調べる。", "x!y|z", (1, 3, 4, 5, 7)),
        Case("gap", TECH, "離隔再検討", "離隔", 80, "cm", "以下", "防護板", "立入制限",
             "離隔が基準以下のもの。ただし、防護板と立入制限を共に備えるものを除く。",
             "離隔と境界値が等しくても対象。除外するには片方だけでは足りない。", "x!(yz)", (4, 5, 6)),
        Case("monitor", TECH, "常時監視", "電流", 30, "A", "以上", "遠隔", "自動停止",
             "自動停止なしの全設備に加え、自動停止があっても電流が基準以上の遠隔設備。",
             "停止機能がない場合は他条件を見ない。ある場合に限り遠隔と電流を確認。", "xy|!z", (0, 2, 4, 6, 7)),
        Case("dropout", TECH, "瞬断の記録", "継続時間", 45, "ms", "超", "再閉路", "手動試験",
             "継続時間が基準を超えるもの。超えなくても手動試験でない再閉路を含む。",
             "手動試験の例外は短時間の再閉路にだけ掛かる。長時間側は例外なし。", "x|y!z", (2, 4, 5, 6, 7)),
        Case("sheath", TECH, "被覆再確認", "長さ", 200, "cm", "以上", "屋外", "耐候被覆",
             "屋外は全て、屋内は長さが基準以上で耐候被覆のないもの。",
             "まず屋内外を切り分ける。屋外で被覆がある場合にも再確認は必要。", "y|x!z", (2, 3, 4, 6, 7)),
    ),
    "D": (
        Case("joint-return", STAT, "共同報告", "契約電力", 720, "W", "以上", "管理委託", "供給委託",
             "契約電力が基準以上で、管理委託と供給委託の片方だけを行うもの。",
             "委託の両方あり・両方なしを除いた後、電力を比較する。片方だけは排他的な条件。", "x(y^z)", (5, 6)),
        Case("exchange", STAT, "変更審査", "増分", 300, "W", "超", "住所変更", "名義変更",
             "増分が基準を超えた場合は住所変更があるもの。それ以外は名義変更のあるもの。",
             "増分で適用する行を選び、該当行の変更だけを見る。等しいときは後段。", "xy|!xz", (1, 3, 6, 7)),
        Case("appoint", STAT, "配置要件の確認", "機器電圧", 360, "V", "以上", "常駐", "代行契約",
             "機器電圧が基準以上で常駐のないもの。基準に満たない場合も常駐・代行契約の双方がないもの。",
             "常駐があれば対象外。常駐がなく代行契約があるときに電圧で分かれる。", "!y(x|!z)", (0, 4, 5)),
        Case("briefing", STAT, "説明書再発行", "受電電力", 1000, "W", "未満", "小口希望", "代理請求",
             "受電電力が基準未満、小口希望、代理請求の三条件のうち二つ以上に該当するもの。",
             "各条件を一票として数える。三つとも該当するときも二つ以上に含む。", "majority", (3, 5, 6, 7)),
        Case("update", STAT, "更新審査", "停止時間", 20, "ms", "以下", "再開申請", "統合申請",
             "停止時間が基準以下なら再開申請と統合申請の両方があるもの。超えるならどちらか一方以上でよい。",
             "短時間側ほど申請の組合せ条件が厳しい。等号の行を先に固定する。", "xyz|!x(y|z)", (1, 2, 3, 7)),
        Case("route", TECH, "経路再調査", "経路長", 300, "cm", "超", "地中", "接続点",
             "地中では経路長が基準を超えるもの又は接続点のあるもの。地中以外ではその両条件を満たすもの。",
             "地中と地中以外で、同じ二条件を『又は』と『かつ』に切り替える。", "majority", (3, 5, 6, 7)),
        Case("compare", TECH, "比較検査", "試験電圧", 120, "V", "以上", "計器甲", "計器乙",
             "試験電圧が基準以上で計器甲又は乙を備えるもの、及び電圧に関係なく両計器を備えないもの。",
             "計器なしは常に該当。計器を一つ以上備える場合だけ電圧を見直す。", "x|!y!z", (0, 4, 5, 6, 7)),
        Case("imbalance", TECH, "偏りの調査", "電流差", 15, "A", "超", "警報", "自動記録",
             "電流差が基準を超えたことと警報が出たことの真偽が一致せず、かつ自動記録なしのもの。",
             "超過で警報なしだけでなく、非超過で警報ありも不一致。自動記録ありは除外。", "(x^y)!z", (2, 4)),
        Case("backup", TECH, "記録の照合", "記録間隔", 300, "ms", "以上", "現地記録", "中央記録",
             "間隔が基準以上なら現地記録のないもの。短いときは現地記録があり中央記録のないもの。",
             "間隔で分けてから現地記録の必要な向きを判断。短い側では中央記録も調べる。", "x!y|!xy!z", (2, 4, 5)),
    )
}


class Authority(Contract):
    origin: Literal["synthetic"]
    mode: Literal["C", "D"]
    locator: str
    revision: int
    publication: date
    enforced: date
    period: Period
    basis: date
    provision: str
    status: Literal["no-other-exception", "unknown"]
    transition: Literal["none", "unknown"]


def authority(mode, number):
    case = CASES[mode][number-2]
    role = "架空規定" if case.topic == STAT else "架空解釈例（義務ではない）"
    return Authority(origin="synthetic", mode=mode, locator=f"{mode}編{number}条・判定表",
                     revision=1, publication=date(2098, 9, 1), enforced=date(2099, 1, 1),
                     period=Period(start=date(2099, 1, 1), end=date(2100, 1, 1)),
                     basis=PROFILE.legal_reference_day, status="no-other-exception", transition="none",
                     provision=f"【架空・実法令ではない】{role}。{case.subject}の対象：{case.clause}"
                               f"基準：{case.measure} {case.limit} {case.unit}。"
                               "他の例外・経過措置はない。基準日は2099年4月1日。")


def _atom(case, ref):
    x = {"op": {"以上": "ge", "超": "gt", "未満": "lt", "以下": "le"}[case.comparison],
         "left": {"kind": "variable", "name": "reading"},
         "right": {"kind": "quantity", "value": str(case.limit), "unit": case.unit}}
    y, z = ({"op": "bool", "name": n} for n in ("first", "second"))

    def neg(expr):
        return {"op": "not", "argument": expr}

    def both(*expr):
        return {"op": "and", "arguments": list(expr)}

    def either(*expr):
        return {"op": "or", "arguments": list(expr)}

    def xor(left, right):
        return both(either(left, right), neg(both(left, right)))

    predicates = {
        "xy!z": both(x, y, neg(z)), "(x|y)!z": both(either(x, y), neg(z)),
        "x|yz": either(x, both(y, z)), "x(y|z)": both(x, either(y, z)),
        "x!y|z": either(both(x, neg(y)), z), "x!(yz)": both(x, neg(both(y, z))),
        "xy|!z": either(both(x, y), neg(z)), "x|y!z": either(x, both(y, neg(z))),
        "y|x!z": either(y, both(x, neg(z))), "x(y^z)": both(x, xor(y, z)),
        "xy|!xz": either(both(x, y), both(neg(x), z)), "!y(x|!z)": both(neg(y), either(x, neg(z))),
        "majority": either(both(x, y), both(x, z), both(y, z)),
        "xyz|!x(y|z)": either(both(x, y, z), both(neg(x), either(y, z))),
        "x|!y!z": either(x, both(neg(y), neg(z))), "(x^y)!z": both(xor(x, y), neg(z)),
        "x!y|!xy!z": either(both(x, neg(y)), both(neg(x), y, neg(z))),
    }
    return Atom(origin="synthetic", author="phase3b-training", effective=ref.period,
                citations=[Citation(evidence=Ref(id=case.slug, revision=ref.revision), locator=ref.locator)],
                signature=Signature(numbers={"reading": case.unit}, booleans=["first", "second"]),
                conditions=[{"op": "gt", "left": {"kind": "variable", "name": "reading"},
                             "right": {"kind": "quantity", "unit": case.unit, "value": "0"}}],
                rule={"type": "numeric_rule", "description": case.subject,
                      "proposition": predicates[case.predicate]}, exception_status="verified_none")


def _matches(case, n):
    # Authored case-card resolver. Never used by the verification solver.
    return {"以上": n >= case.limit, "超": n > case.limit,
            "以下": n <= case.limit, "未満": n < case.limit}[case.comparison]


def _cards(case, index):
    # Rotate which side of the boundary the concrete readings actually use.
    readings = [case.limit, case.limit-index-1, case.limit+index+1,
                case.limit-2*index-2, case.limit+2*index+2]
    for i, n in enumerate(readings):
        flags = (i + index) % 4
        is_member = (4 * int(_matches(case, n)) + flags) in case.table
        yield n, bool(flags & 2), bool(flags & 1), is_member


def _prompt(negative):
    return "判定が" + ("誤っている" if negative else "正しい") + "ものを一つ選べ。"


def generate_case(mode, number, seed, *, source=False):
    _require(mode in CASES and type(number) is int and 2 <= number <= 10
             and type(seed) is int and 0 <= seed < 2**31 and type(source) is bool
             and (mode == "C" or not source), "invalid fictional case")
    case = CASES[mode][number-2]
    rule = authority(mode, number)
    index = 0 if source else 1 + seed % 4
    rng = Random(f"case:{mode}:{number}:{seed}:{source}")
    negative = (number % 2 == 0) == (mode == "C")
    ident = f"law-training-{case.slug}" + ("-source" if source else "")
    options = []
    selected = rng.randrange(5)
    for i, (reading, first, second, member) in enumerate(_cards(case, index)):
        claim = member if (i == selected) != negative else not member
        fr = case.flag + ("あり" if first else "なし")
        sr = case.other + ("あり" if second else "なし")
        verdict = "対象" if claim else "対象外"
        label = "合う" if member == claim else "合わない"
        fact = f"{case.measure}{reading} {case.unit}は{case.limit} {case.unit}{case.comparison}の条件を"
        fact += "満たす" if _matches(case, reading) else "満たさない"
        reason = fact + f"。{fr}・{sr}では{'対象' if member else '対象外'}なので判定は{label}。"
        options.append(Choice(id="c-"+digest([ident, seed, i])[:16],
                              text=f"{reading} {case.unit}｜{fr}｜{sr}｜{verdict}", rationale=reason))
    answer = options[selected].id
    rng.shuffle(options)
    part = Part(id="a", prompt=_prompt(negative), choices=options, answer=answer, points=6,
                explanation=[case.method, f"{case.comparison}は基準値そのものを"
                              + ("含む。" if case.comparison in ("以上", "以下") else "含まない。"),
                              "実際の該当性と表の判定を比べ、" + ("不一致" if negative else "一致") + "の行を取る。"],
                choice_columns=[case.measure, "条件甲", "条件乙", "判定"])
    return Item(id=ident, subject="law", kind="law", section="A", topic=case.topic,
                family=case.slug, objective=case.subject, stem=rule.provision, parts=[part],
                seed=seed, recipe=case.slug, recipe_version="training-law-2",
                source_refs=["isolated-synthetic"], law_refs=[case.slug])


def check_case(item, mode, number, ref, *, timeout_ms=250, resource_limit=100000):
    _require(mode in CASES and type(number) is int and 2 <= number <= 10,
             "case slot")
    case = CASES[mode][number-2]
    _require(isinstance(ref, Authority) and ref == authority(mode, number)
             and ref.publication <= ref.enforced <= ref.basis == CONTEXT.legal_basis_date
             and ref.period.includes(ref.basis) and ref.status == "no-other-exception"
             and ref.transition == "none", "unknown or stale authority")
    part, = item.parts
    _require(item.stem == ref.provision and item.law_refs == [case.slug]
             and part.choice_columns == [case.measure, "条件甲", "条件乙", "判定"]
             and part.prompt in (_prompt(True), _prompt(False)), "authority or question")
    atom = _atom(case, ref)
    negative = part.prompt == _prompt(True)
    rows = []
    for c in part.choices:
        try:
            quantity, fr, sr, verdict = c.text.split("｜")
            value, unit = quantity.split(" ")
            first = {case.flag+"あり": True, case.flag+"なし": False}[fr]
            second = {case.other+"あり": True, case.other+"なし": False}[sr]
            claimed = {"対象": True, "対象外": False}[verdict]
            _require(unit == case.unit, "unit")
        except (ValueError, KeyError, AttributeError) as exc:
            raise Hold("unknown field, unit or assertion") from exc
        truth = _verdict(atom, Bindings(numbers={"reading": value},
                         booleans={"first": first, "second": second}),
                         timeout_ms=timeout_ms, resource_limit=resource_limit)
        actual = truth == Truth.TRUE
        matches = claimed == actual
        rows.append({"id": c.id, "membership": truth.value, "statement": matches,
                     "answers_prompt": matches != negative})
    _require(len({c.text for c in part.choices}) == 5 and
             [r["id"] for r in rows if r["answers_prompt"]] == [part.answer], "unique verdict")
    return {"basis": ref.model_dump(mode="json"), "logic": atom.model_dump(mode="json"),
            "negative": negative, "choices": rows}
