"""Private learner projections for the owner calculation pack. No storage clients."""
from tools.v25_theory_cbt_svg import project


def facility_explanation(p):
    from denken3.engine_foundation import law_facility as lf
    k, j, target, x = lf._read(p["stem"])
    if (j or k in lf.SCOPED and not p.get("legal_evidence")
            or p["kind"] != "facility_" + k
            or lf.solve_blind({key: p[key] for key in ("stem", "choices")}) != p["answer_id"]):
        raise ValueError("facility verification")
    equations = {
        "demand": "最大需要電力 / 設備容量|{1} / {0}",
        "diversity": "個別最大の和 / 合成最大|({0} + {1}) / {2}",
        "load": "日平均電力 / 最大電力|{0} / (24 × {1})",
        "meter": "電力量 / 時間|60000 × {2} / ({0} × {1})",
        "bank_voltage": "定格無効電力 × 電圧比²|1000 × {2} × ({1} / {0})²",
        "sag": "単位長重量 × 径間² / (8 × 水平張力)|{2} × {0}² / (8000 × {1})",
        "capacity": "出力 / (効率 × 力率)|100000 × {2} / ({0} × {1})",
        "peak_shift": "最大負荷 − 平均供給電力|1000 × ({1} − {2} × {3} / (100 × {0}))",
        "bank_size": "√(皮相電力² − 有効電力²)|1000 × √(({0} / {1})² − {0}²)",
        "dielectric": "最大使用電圧 × 倍率|{0} × 1.5",
        "b_ground": "遮断時間に応じた係数 / 地絡電流|" + str(600 if x[0] <= 1 else 300 if x[0] <= 2 else 150) + " / {1}",
    }
    formula, numbers = equations[k].split("|")
    answer, _, why = lf._alternative(k, j, x)
    if k == "sag":
        why = "支持点が同じ高さで、たるみが径間に比べて小さい場合の近似式を使う。"
    label = lf.format_choice(answer, target)
    return dict(schema="explanation-2way/v1", kind="calculation",
                fast=dict(look="求める量と基準量を区別する", steps=[formula],
                          shortcut="比と単位換算を一つの式にまとめる", conditions=why,
                          pitfalls="途中の数値を丸めず、最後に選択肢の単位に換算する"),
                detailed=dict(intuition=lf._working(k, j, x), symbols=[dict(symbol="X", meaning="求める量")],
                              steps=[dict(text="与条件の単位をそろえて代入する", math="X = " + numbers.format(*map(lf._num, x))),
                                     dict(text="表示精度に合わせる", math="X ≈ " + label)]))


def prepare(docs):
    from denken3.engine_foundation.twoway_calculation import project_calculation_2way
    for doc in docs:
        for i in doc["items"]:
            for p in i.get("parts", [i]):
                if not p.get("explanation2way"):
                    if doc.get("subject") == "law":
                        p["explanation2way"] = facility_explanation(p)
                    else:
                        p.update(project_calculation_2way(p))
                if p.get("svg"):
                    p["svg"] = project(p["svg"])
    return docs


if __name__ == "__main__":
    import json
    import sys
    try:
        json.dump(prepare(json.load(sys.stdin)), sys.stdout, ensure_ascii=False)
    except Exception:
        sys.exit("HOLD calculation projection")
