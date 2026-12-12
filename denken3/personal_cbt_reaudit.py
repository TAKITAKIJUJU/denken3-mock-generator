"""Build the private CBT teaching revision from the previously sealed material."""

import argparse
from decimal import Decimal
import os
from math import isclose
from pathlib import Path
import re

from .job import write_atomic
from .joint_next12_v1 import FROZEN_PILOT_THEORY_ID, generate_any_24
from .joint_next3_v1.families import indep_dc_thevenin, solve_dc_thevenin
from .models import canonical, digest
from .personal_build import _part, _question
from .personal_intake import read_json
from .personal_web import offline_page
from .practice_cli import open_bank
from .practice_teaching import TeachingEdition, question_patch
from .theory.explanation_review import review_questions
from .theory.personal_worked import worked_parts
from .theory.release import load_items


JOINT_REASONS = {
    "TH_TRANS_SW_RC_A": ("切替直前の電圧を初期値として保存し、切替後の等価抵抗と定常電圧を使って指数応答を評価する。",),
    "TH_3PH_DY_LOAD_B": (
        "YとΔで相電圧が異なる。それぞれの複素電力を加えてから線電流の大きさに換算する。",
        "コンデンサは負荷の無効電力だけを相殺する。Δの枝には線間電圧が加わり、3枝分を合計する。",
    ),
    "TH_MEAS_BRIDGE_ERR_A": ("腕の抵抗を変化後の値で計算し、励磁電源を共通にした二つの分圧の差を出力端子の向きに合わせて取る。",),
    "TH_ELEC_HALL_B": (
        "キャリアの電荷と移動方向を同時に考えてローレンツ力の向きを決める。偏った電荷の符号から高電位側が決まる。",
        "ホール電圧の大きさは電流と磁束密度に比例する。厚さをSI単位に換えてからキャリア密度と電気素量を用いる。",
    ),
    "PW_TRANS_PZ_SHORT_B": (
        "各機器を同じ基準容量に換算し、短絡点までのリアクタンスを合成してから短絡電流を評価する。",
        "許容電流から必要な全リアクタンスを求め、既設分を差し引く。追加分を指定された基準と単位で表す。",
    ),
    "PW_DIST_1PH3W_UNBAL_A": ("中性線には両負荷電流の差が流れる。負荷側中性点の電位変化と外線の電圧降下を、それぞれの向きを保って合成する。",),
    "LW_FAC_DEMAND_TRF_B": (
        "区間ごとの電力と継続時間を掛けて合計し、対象時間で割って平均電力を得る。負荷率の分母は期間中の最大需要電力。",
        "一定の鉄損は24時間分。銅損は区間ごとの負荷電流比の二乗に全負荷銅損と時間を掛け、鉄損電力量と合計する。",
    ),
}

FIXED_NOTES = {
    "hydro-net-head": "総落差をそのまま使うと管路損失を無視することになる。ここでは流量が指定されているため、そのときの管路損失を引く。",
    "steam-fuel-input": "効率は発電端の出力を分子として定義する。送電端の出力とは所内消費の分だけ異なる。",
    "steam-reheat": "再熱の比較ではタービン出口での蒸気の状態を見る。途中の蒸気を加熱し直すと、膨張終端の湿りを抑えられる。",
    "nuclear-moderation": "減速材は中性子のエネルギーを下げる。反応度を調整するために中性子を吸収する制御材とは作用が異なる。",
    "renewable-wind-pitch": "翼の取付角を変えると風に対する迎角が変わる。定格を超える風では受け取るエネルギーを抑え、出力と荷重を制御する。",
    "substation-breaker": "事故電流を遮断するときはアークへの対処が要る。開放点を確保する断路器の機能と区別する。",
    "renewable-share": "割合の基準は変化前の各出力。増減率をそのまま足しても全体の出力変化にはならない。",
    "transmission-phase-loss": "各線で発生した熱は位相にかかわらず加算される。電力損失を比較するときは電流の符号や瞬時値ではなく実効値を二乗する。",
    "transmission-corona": "コロナの発生を支配するのは導体表面の電界。外径を増すなどして表面電界を下げると発生しにくくなる。",
    "underground-screen": "電界を整える遮へい・半導電層と、水分や機械的損傷から守る外装は役割が異なる。",
    "distribution-peak": "設備にかかる負荷は同じ時刻の値を合成する。個別の最大値をそれぞれ別時刻から取ると余力を誤る。",
    "underground-charging": "受電端を開放しても対地静電容量への充電電流は流れる。ここでは商用周波数の集中定数近似で考える。電気長が無視できなければ、分布定数回路として受電端条件から評価する。",
    "distribution-sectionalize": "故障区間を切り離してから健全区間の復旧経路を検討する。別経路へ移せる負荷は、その経路の容量にも制約される。",
    "materials-core-lamination": "薄い絶縁鋼板に分けると、板厚方向にまたがる渦電流ループが抑えられる。鉄心の損失低減と導体の銅損低減を区別する。",
    "hydro-pumped-cycle": "効率は各段の入力と出力を結ぶ。蓄えたエネルギーを発電電力に戻すときは、蓄電量と運転時間を別々に扱う。",
    "substation-transformer-resistance": "この換算は与えられた抵抗モデルの範囲で使う。実設備の許容電流には定格や温度上昇の制約もある。",
    "substation-export-limit": "送出上限と送出量を同じ時点・同じ境界で比べる。すでに上限内なら抑制量はゼロ。",
    "facility-feeder-limit": "問題の電圧が負荷端か電源端かを確認する。往復抵抗と片道抵抗の取り違えは損失の計算結果に直接影響する。",
    "facility-load-shutdown": "電力量の単位はWh、平均電力はW。停止中の電力量だけを減らしても、1日当たりで比較する分母は同じ。",
    "coincident-demand": "施設の同時最大は、複数の個別最大の和と一般には一致しない。一定負荷の追加だけなら合成曲線が一様に上へ移動する。",
}

CORRECTIONS = (
    (6, 5, r"残りの (?P<voltage>[\d.]+ V) が内部抵抗 r で消費（電圧降下）しています", r"内部抵抗 r では残りの \g<voltage> の電圧降下が生じます", 1),
    (7, 4, r"は下限の (.+?) V を大きく超えている", r"は下限の \1 V を下回っている", 1),
    (7, 4, r"が下限 (.+?) V を超えて飽和する", r"が下限 \1 V を下回るため飽和する", 1),
    (10, 1, r"(P = 9\.8 × Q × H × η) において", r"\1 [kW]（Q は m³/s、H は m、η は無次元）において", 1),
)


def paragraphs(lines):
    result = []
    for line in lines:
        # Break long prose at actual sentence boundaries, keeping terminal punctuation.
        sentences = re.split(r"(?<=。)\s*(?=\S)", line) if len(line) >= 65 else [line]
        result.extend(sentence.strip() for sentence in sentences if sentence.strip())
    return result


def approx_value(match):
    value = Decimal(match["value"].replace("−", "-"))
    return ("≈ " if match["equals"] else "約 ") + format(value, ".4g").replace("-", "−")


def teaching(part, *, joint=False):
    lines = paragraphs(part["lines"])
    if joint:
        pattern = r"(?:(?P<equals>=\s*)|約\s*)?(?P<value>(?<![\d.])[−-]?\d+\.\d{6,})(?![\d.])"
        lines = [re.sub(pattern, approx_value, line) for line in lines]
    return {"lines": lines, "rationales": list(part["rationales"])}


def pilot_patch(q):
    item = generate_any_24(FROZEN_PILOT_THEORY_ID, 20261)
    if item["audit_input_hash"] != q["proof"]["digest"]:
        raise ValueError("pilot proof differs from frozen seed")
    first, second = solve_dc_thevenin(**item["inputs"]), indep_dc_thevenin(**item["inputs"])
    if not all(isclose(float(a), b, rel_tol=1e-10) for a, b in zip(first, second, strict=True)):
        raise ValueError("pilot derivation differs from independent computation")
    part, = q["parts"]
    source, = item["private_meta"]["diagnostics"]
    rows = source["distractors"]
    if (item["answer"] != [part["correct"]] or len(rows) != len(part["choices"])
            or any(choice["text"].split()[0] != row["displayed"]
                   for choice, row in zip(part["choices"], rows, strict=True))):
        raise ValueError("pilot reasons do not match the displayed choices")
    reasons = [r["rationale"] for r in rows]
    reasons[part["correct"] - 1] = (
        "負荷から見た等価抵抗に負荷抵抗をそろえると、負荷電力が最大になる。"
        "このとき負荷電圧は開放電圧の半分なので、電圧の二乗を負荷抵抗で割る。")
    return teaching(part, joint=True) | {"rationales": reasons}


def build_edition(bank, frozen):
    frozen = Path(frozen)
    candidate, freeze = frozen / "candidate", frozen / "freeze.json"
    reviewed = review_questions(candidate, frozen / "audit-receipt.json", freeze, revised=True)
    items = load_items(candidate)
    questions = {}

    def save(q, parts):
        questions[q["proof"]["digest"]] = question_patch(q, parts)

    frozen_inputs = read_json(freeze)["inputs"]
    for q, view, binding in zip(bank.courses[0].questions, reviewed, frozen_inputs, strict=True):
        item = items[view["id"]]
        parts = [_part(p, spec.points, p["answer"], p["lines"], p["rationales"], p["formula"])
                 for p, spec in zip(view["parts"], item.parts, strict=True)]
        if q != _question(view, binding["audit_sha256"], "frozen-first", parts):
            raise ValueError("theory receipt differs from the personal bank")
        if item.kind == "numeric":
            save(q, worked_parts(item, q["parts"]))

    for course in bank.courses[1:6]:
        for q in course.questions:
            source = q["proof"]["source"]
            family = bank.members[q["proof"]["digest"]].id
            if source == "pilot-frozen":
                save(q, [pilot_patch(q)])
                continue
            parts = [teaching(p, joint=source != "frozen-first") for p in q["parts"]]
            if family == "PW_SUB_DIFF_PROT_A":
                parts[0]["lines"].append(
                    "結線で位相を補償する説明は従来形CTを想定する。"
                    "デジタル継電器では、継電器内部で位相差を補償できる機種もある。")
            if source == "frozen-first":
                note = FIXED_NOTES[family]
                parts[0]["lines"].append(note)
                for original, patch in zip(q["parts"], parts, strict=True):
                    at = original["correct"] - 1
                    # The existing answer rationale retains its audited displayed precision.
                    patch["rationales"][at] = note + " " + patch["rationales"][at]
            elif any(not p["rationales"][old["correct"] - 1]
                     for p, old in zip(parts, q["parts"], strict=True)):
                reasons = JOINT_REASONS.get(family) or tuple(" ".join(p["lines"]) for p in parts)
                for reason, p, old in zip(reasons, parts, q["parts"], strict=True):
                    at = old["correct"] - 1
                    if not p["rationales"][at]:
                        p["rationales"][at] = reason
            if any(new != {k: old[k] for k in new} for new, old in zip(parts, q["parts"], strict=True)):
                save(q, parts)

    for course, position, find, replace_with, count in CORRECTIONS:
        q = bank.courses[course].questions[position - 1]
        previous = questions.get(q["proof"]["digest"])
        parts = previous["parts"] if previous else [teaching(p) for p in q["parts"]]
        changed = 0
        for values in parts[0].values():
            for i, text in enumerate(values):
                values[i], n = re.subn(find, replace_with, text)
                changed += n
        if changed != count:
            raise ValueError("technical wording no longer matches the audited input")
        save(q, parts)
    return {"schema": "personal-teaching-v1", "questions": questions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bank", "frozen", "history_seal", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    args.output.mkdir(parents=True, exist_ok=True)
    bank = open_bank(args.bank, args.bank / "seal.json")
    document = build_edition(bank, args.frozen)
    seal = digest(document)
    edition = TeachingEdition(document, seal, bank.courses)
    history_key = args.history_seal.read_text().strip()
    page = offline_page(bank.courses, "", history_key=history_key, assembly=bank.offline_index(), edition=edition)
    write_atomic(args.output / "teaching.json", canonical(document), immutable=True)
    write_atomic(args.output / "teaching.sha256", (seal + "\n").encode(), immutable=True)
    write_atomic(args.output / "personal-cbt.html", page, immutable=True)
    print(f"Updated teaching for {len(document['questions'])} questions.")


if __name__ == "__main__":
    main()
