"""Two-way explanations for five original Power A families.

Only trusted display-unit terms derived from the current card enter these
builders. The common projector checks the exact bridge to the canonical
answer; no source text, legacy explanation, or stored answer is used here.
"""

from .practical_working import T, number

KINDS = frozenset(("cycle", "sub_parallel", "dist_demand", "qbank", "relay_ratio"))
_ARITY = {k: 2 if k == "cycle" else 3 for k in KINDS}


def plan(k, i, v, Lesson):
    """Return the lesson, its exact final display-unit term, and the SI scale."""
    if k not in KINDS or type(i) is not int or i != 0 or len(v) != _ARITY[k]:
        raise ValueError("HOLD:2WAY_FAMILY")
    v = tuple(map(T, v))
    if any(t.value.is_positive is not True for t in v):
        raise ValueError("HOLD:2WAY_PARAMETERS")

    a, b, *tail = v
    c = tail[0] if tail else None
    if k == "cycle":
        if max(a.value, b.value) >= 100:
            raise ValueError("HOLD:2WAY_PARAMETERS")
        l = Lesson(
            "蒸気系効率が「燃料の全投入熱」ではなく「ガスタービン排熱（残りの熱）」に対する割合であり、小数の総合効率 η が問われている点を確認する。",
            "両効率を 100 で割って小数 ηg・ηs に直し、排熱割合 kr ＝ 1 − ηg に ηs を掛けた蒸気系寄与分 ηst を ηg に足す（η ＝ ηg ＋ (1 − ηg)ηs）。",
            "% 表示の効率は先に 100 で割って小数（無次元）にそろえると、足し算と掛け算の基準が燃料投入熱 1 に対して統一される。",
            "ガスタービンで電力にならなかった排熱が全量そのまま蒸気系へ入り、所内補機消費や熱損失を無視する場合。",
            "①基準の異なる二つの効率をそのまま足す誤り（ηg＋ηs）や直列機器として掛ける誤り（ηg×ηs）は ηg＋(1−ηg)ηs に直す。"
            "②蒸気系寄与分 (1−ηg)ηs だけやガス単独 ηg、最終排熱損失割合 1−η を選ばない。",
            "燃料の熱 1 のうち ηg がまずガスタービンで電力になり、残った排熱 kr ＝ 1 − ηg のうちの ηs 倍が蒸気タービンで追加の電力 ηst になるため、合計効率は ηg ＋ ηst となる。",
        )
        eg = l.line("ηg", "小数に換算したガスタービン効率", a/T(100), "", step_text="ガスタービン効率 [%] を 100 で割り、燃料熱基準の小数効率 ηg に換算する。")
        es = l.line("ηs", "小数に換算した蒸気系単体効率", b/T(100), "", step_text="蒸気系の効率 [%] を 100 で割り、排熱基準の小数効率 ηs に換算する。")
        kr = l.line("kr", "ガスタービンから蒸気系へ渡る排熱の割合", T(1)-eg, "", step_text="燃料熱 1 から ηg を引き、蒸気系へ入る排熱の割合 kr ＝ 1 − ηg を求める。")
        est = l.line("ηst", "燃料熱基準に換算した蒸気系の発電割合", kr*es, "", step_text="排熱割合 kr に蒸気系効率 ηs を掛け、燃料熱全体に対する蒸気系の発電割合 ηst を求める。")
        return l, l.line("η", "複合発電全体の総合発電効率（小数）", eg+est, "", step_text="ガスタービン分 ηg と蒸気系分 ηst を合計し、小数の総合発電効率 η を求める。"), 1

    if k == "sub_parallel":
        l = Lesson(
            "T1 と T2 のうち、どちらの百分率インピーダンスが小さいかを見る。",
            "合計電流に、相手側 T2 の値を二台の値の和で割った比を掛ける。",
            "同じ容量基準の百分率を割り比べるので、両方を 100 で割る必要はない。",
            "同容量・同変圧比で位相がそろい、インピーダンス角が等しい場合。",
            "T1 を求めるときの分子は T2 の値。同容量だから半分ずつとは限らない。",
            "両機の電圧降下は同じ。交流の通りにくさが小さい側は、同じ分だけ電圧が下がるまでに、より多くの電流を受け持てる。",
        )
        ratio = l.line("r", "T1 電流に対する T2 電流の割合", a/b, "")
        weight = l.line("w", "T1 電流を一つ分とした合計電流の大きさ", T(1)+ratio, "")
        return l, l.line("I1", "T1 が受け持つ電流", c/weight, "A"), 1

    if k == "dist_demand":
        if c.value < 1 or ((a+b)/c).value < max(a.value, b.value):
            raise ValueError("HOLD:2WAY_PARAMETERS")
        l = Lesson(
            "個別最大の合計と、同時刻に系統が記録する最大を区別する。",
            f"個別最大の合計に、不等率の逆数（今回なら {number(1/c.value)}）を掛ける。",
            "個別最大はどちらも kW。単位のない不等率で割っても kW のまま。",
            "不等率は同じ二需要家・同じ集計期間のものを使う。",
            "個別最大が別の時刻に出る場合、その和は合成最大ではない。不等率を掛けると逆に増えてしまう。",
            "二つの需要の山の頂上が別の時刻だと、両方を重ねたグラフの頂上は、もとの頂上の足し算より低い。不等率にはこの隔たりが含まれている。",
        )
        s = l.line("S", "各需要家の最大を単純に足した値", a+b, "kW")
        return l, l.line("Pm", "二需要家を合わせた最大需要電力", s/c, "kW"), 1000

    if k == "qbank":
        if b.value <= (a*c).value:
            raise ValueError("HOLD:2WAY_PARAMETERS")
        l = Lesson(
            "補償後も遅れを残す指定か、力率を 1 にする指定かを見分ける。",
            "有効電力に目標 tanφ を掛けた分だけ遅れを残し、残りをコンデンサで打ち消す。",
            "有効電力を kW、無効電力を kvar として並べれば、tanφ を掛けた量も kvar で比較できる。",
            "遅れを正とし、補償で電圧と有効電力は変わらない。必要容量は進み分の大きさを答える。",
            "コンデンサを付けても、負荷の有効電力まで小さくなると考えない。目標に残す遅れも打ち消さない。",
            "有効電力を横、遅れの無効電力を縦に描くと、tanφ は縦と横の長さの比。コンデンサは横の長さを変えず、縦の長さだけを短くする。",
        )
        target = l.line("Qr", "補償後に残す無効電力", a*c, "kvar")
        return l, l.line("Qc", "コンデンサが受け持つ進み分の大きさ", b-target, "kvar"), 1000

    l = Lesson(
        "始動値の A が二次側、実電流の A が一次側だと区別する。",
        "二次始動値に変流比を掛けて一次換算の始動値を作り、実際の一次電流をそれで割る。",
        "倍率は A ÷ A なので無次元。変流比も単位を持たない。",
        "公称変流比が一次電流 ÷ 二次電流で、理想変流器として扱える場合。",
        "始動値を超えた分の電流ではなく、始動値に対する全電流の倍率を答える。",
        "変流器は一次の大きな電流を継電器が受ける小さな電流に置き換える。継電器の端子に届く電流と、同じ側の始動目盛を比べる。",
    )
    actual = l.line("I2", "継電器に実際に流れる二次電流", c/b, "A")
    return l, l.line("m", "二次始動値に対する実際の電流の倍率", actual/a, ""), 1
