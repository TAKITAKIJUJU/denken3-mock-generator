"""Production-shaped teaching projections for the v2.6 SVG calculation families.

This module receives numbers re-read from the rendered diagram, not unpublished
author parameters. It doesn't promote an assembly candidate or grant publication.
"""
import sympy as sp

from ..explanation2way import VERSION, validate_explanation2way
from .knowledge import normalize
from .numeric import display


def _attach(part, *, result, unit, look, steps, shortcut, conditions, pitfalls,
            intuition, symbols, working, pair_anchor="計算結果"):
    """Bind a worked trace to the actual selected choices before displaying it."""
    choices, index = part["choices"], part["answer_index"]
    if (type(index) is not int or not 0 <= index < 5 or len(choices) != 5
            or len({c["text"] for c in choices}) != 5):
        raise ValueError("invalid teaching choice order")
    pair = isinstance(result, tuple)
    expected = (f"（ア）{display(result[0])}　（イ）{display(result[1])}" if pair else display(result))
    if choices[index]["text"] != expected:
        raise ValueError("worked result does not match printed key")
    view = {
        "schema": VERSION, "kind": "calculation",
        "fast": dict(look=look, steps=list(steps), shortcut=shortcut,
                     conditions=conditions, pitfalls=pitfalls),
        "detailed": dict(intuition=intuition,
                         symbols=[dict(symbol=k, meaning=v) for k, v in symbols],
                         steps=[dict(text=text, math=equation) for text, equation in working]),
    }
    validate_explanation2way(view, expected_kind="calculation", correct_index=index)
    rationales = []
    source = "図" if part.get("svg") else "与条件"
    for i, choice in enumerate(choices):
        label = choice["text"]
        if i == index:
            reason = f"{source}から求めた値を表示桁にそろえると {expected} {unit} になる。"
        elif pair:
            fields = label.removeprefix("（ア）").split("　（イ）")
            if len(fields) != 2:
                raise ValueError("invalid teaching pair")
            wrong = "・".join(name for name, label, value in zip(("（ア）", "（イ）"), fields, result)
                             if label != display(value))
            reason = f"{label} は {wrong} が各条件の{pair_anchor}と合わない。計算値は {expected} {unit}。"
        else:
            relation = "小さい" if sp.Rational(label) < sp.Rational(expected) else "大きい"
            reason = f"{label} {unit} は{source}から求めた {expected} {unit} より{relation}。"
        rationales.append(reason)
    return _projection(part, view, rationales)


def _projection(part, view, rationales):
    choices, index = part["choices"], part["answer_index"]
    lines = [row[key] for row in view["detailed"]["steps"] for key in ("text", "math") if key in row]
    return {**part, "explanation2way": view, "answer_id": choices[index]["id"],
            "rationales": rationales, "lines": lines, "steps": lines,
            "distractor_reasons": {c["id"]: rationales[i] for i, c in enumerate(choices) if i != index}}


def reading_explanation(kind, x, part):
    """Return a fresh part with release-format explanation and five rationales."""
    from .comparisons import TABLES, explain
    if kind in TABLES:
        return explain(kind, x, part)
    if kind == "single":
        p, q, u = (x[k] for k in ("p", "q", "u"))
        return _attach(part, result=sum((1000*p/u, 1000*q/u)), unit="A",
            look="負荷二つの kW と母線の V を図から拾う。",
            steps=["kW を足してから、母線電圧で割る。"],
            shortcut="kW と V を使った割り算では、最後に 1000 を掛けて A にする。",
            conditions="直流で、二つの負荷が同じ母線電圧で動き、問題文どおり線路損失を無視する。",
            pitfalls="並列につながっているので、二つの負荷で母線電圧を分けない。",
            intuition="各負荷に流れ込む電流を合計した分が、電源から母線へ流れる。",
            symbols=[("U", "母線電圧"), ("I", "供給電流"), ("P", "総負荷電力")],
            working=[("まず二つの負荷電力を一つにまとめる。", f"P = {p} + {q} = {p+q} kW"),
                     ("電力を W に直し、同じ母線の電圧で割る。",
                      f"I = P ÷ U = {p+q} × 1000 ÷ {u} ≈ {display(1000*(p+q)/u)} A")])
    if kind == "load":
        h, high, low = (x[k] for k in ("h", "high", "low"))
        result = 24*low+h*(high-low)
        return _attach(part, result=result, unit="kWh",
            look="負荷が切り替わる時刻と、二つの水平部分の高さを見る。",
            steps=["低い負荷が一日中続くと考え、その上に高負荷の増加分を足す。"],
            shortcut="kW に h を掛けるだけで kWh。秒への換算は不要。",
            conditions="図の二段それぞれの高さが、その時間帯の発電電力である。",
            pitfalls="切替時刻は後半の長さではない。後半は 24 時間から切替時刻を引く。",
            intuition="電力量は、負荷曲線と横軸に囲まれた長方形二つの面積の和に当たる。",
            symbols=[("t", "各時間帯の長さ"), ("E高", "高負荷時の電力量"), ("E低", "低負荷時の電力量"), ("E", "一日の電力量")],
            working=[("切替時刻から、低負荷の時間を出す。", f"t = 24 − {h} = {24-h} h"),
                     ("前半と後半で電力と時間を掛ける。",
                      f"E高 = {high} × {h} = {high*h} kWh"),
                     ("後半は切替後の長さを使う。", f"E低 = {low} × {24-h} = {low*(24-h)} kWh"),
                     ("区間ごとの値を加える。", f"E = {high*h} + {low*(24-h)} = {result} kWh")])
    if kind == "relay":
        up, down = x["up"], x["down"]
        result = (up/1000-down/1000)*1000
        return _attach(part, result=result, unit="ms",
            look="同じ事故について、電源側・負荷側の二つの動作時間を見る。",
            steps=["遅いほうの指示値から速いほうを引く。"],
            shortcut="図の時刻は両方 ms なのでそのまま引いてよい。",
            conditions="両方とも同一事故を起点として測った動作時間を比較する。",
            pitfalls="動作時間の差を問うので、二つを足さず、速い側の時間も引き忘れない。",
            intuition="負荷側が動いてから電源側が動くまでの時間の余りを求める。",
            symbols=[("t上", "電源側の動作時間"), ("t下", "負荷側の動作時間"), ("Δt", "二つの時刻の差")],
            working=[("図の左が電源側、右が負荷側に当たる。", f"t上 = {up} ms"),
                     ("右の表示も同じ単位である。", f"t下 = {down} ms"),
                     ("先に動く負荷側の時刻を、電源側の時刻から引く。",
                      f"Δt = t上 − t下 = {up} − {down} = {result} ms")])
    if kind == "transient":
        tau = x["tau"]
        values = (2*tau, 3*tau)
        return _attach(part, result=values, unit="ms",
            look="図で 36.8％に下がる時刻が、元の回路の時定数。",
            steps=["目標の割合には時定数の 2 倍の時間がかかる。",
                   "変更後は、抵抗と容量の倍率を掛けて時定数を調整する。"],
            shortcut="同じ残り割合なら、時間の比は RC の比にそのまま置き換えられる。",
            conditions="初期値に対する割合を比較する理想的な RC 放電を扱う。",
            pitfalls="抵抗が 3 倍でも、容量も変わるので時間まで 3 倍にはならない。",
            intuition="時定数の時間だけ経つたびに残り電圧が同じ割合で減り、同じ割合までの時間も時定数に比例する。",
            symbols=[("τ", "図の元の時定数"), ("τイ", "変更後の時定数"), ("tア", "元の回路の到達時間"),
                     ("tイ", "変更後の到達時間")],
            working=[("目標の約13.5％は、36.8％を約二回分掛け合わせた割合。", "exp(−2) = exp(−1) × exp(−1)"),
                     ("元の回路では図の時定数を二回分待つ。", f"tア = 2 × {tau} = {2*tau} ms"),
                     ("容量が半分なので、変更後の時定数は抵抗だけの倍率より小さい。",
                      f"τイ = {tau} × 3 ÷ 2 = {display(3*tau/2)} ms"),
                     ("同じ残り割合は変更後も、新しい時定数を二回分待つ。", f"tイ = 2 × {display(3*tau/2)} = {3*tau} ms")])
    if kind == "sending":
        a, b = x["x"], x["y"]
        first, second = sp.Abs(a+sp.I*b), sp.Abs(a+sp.I*b/2)
        return _attach(part, result=(first, second), unit="V",
            look="横方向は固定し、（イ）では図の縦方向だけを半分にする。",
            steps=["同相成分の二乗を一度計算し、直交成分の二乗を条件ごとに足して平方根を取る。"],
            shortcut="直交成分が半分なら、その二乗項だけは四分の一になる。",
            conditions="同相と直交の成分が図のように直角である場合の大きさを求める。",
            pitfalls="片側だけを変えるので、合成電圧を直接半分にした値にはならない。",
            intuition="横辺が同じ二つの直角三角形を描くと、縦辺の違いが斜辺にどう効くか見える。",
            symbols=[("a", "図の同相成分"), ("b", "図の直交成分"), ("Vア", "元の合成電圧"),
                     ("Vイ", "直交成分を半分にした合成電圧")],
            working=[("図のままの二つの成分を合成する。",
                      f"Vア = √(a² + b²) = √({a}² + {b}²) ≈ {display(first)} V"),
                     ("次の条件では横成分を保ったまま、縦成分だけを半分にする。",
                      f"Vイ = √(a² + (b ÷ 2)²) = √({a}² + ({b} ÷ 2)²) ≈ {display(second)} V")])
    if kind != "phasor":
        raise ValueError("unknown SVG teaching family")
    a, b = x["x"], x["y"]
    result = sp.Abs(a+sp.I*b)
    context = "直列RL回路の電圧成分"
    return _attach(part, result=result, unit="V",
        look=f"{context}は、図で横方向と縦方向に分かれている。",
        steps=["それぞれを二乗して足し、平方根を取る。"],
        shortcut="同じ V 表記なので、図の二つの値を変換せず使う。",
        conditions="二つの成分は直角に交わり、大きさを合成する。",
        pitfalls="直角の成分は同じ向きではない。表示値をそのまま足すと大きくなりすぎる。",
        intuition="二つの矢印をたどった終点と原点を結べば、直角三角形の斜辺が合成値になる。",
        symbols=[("Vx", "横方向の電圧"), ("Vy", "縦方向の電圧"),
                 ("S", "二乗値の合計"), ("V", "合成電圧の大きさ")],
        working=[("短い二辺の二乗を足す。", f"S = Vx² + Vy² = {a}² + {b}² = {a*a+b*b} V²"),
                 ("長さに戻すため、その平方根を求める。",
                  f"V = √S = √{a*a+b*b} ≈ {display(result)} V")])


def facility_explanations(kind, x, first, second):
    """Use exact (a) for equations; the separate chain gate also tests rounded (a)."""
    if kind == "transformer":
        high, low, h = (x[k] for k in ("high", "low", "h"))
        e = high*h + low*(24-h)
        a = e/24
        b = 100*a/high
        first = _attach(first, result=a, unit="kW",
            look="一日の前半と後半について、負荷の高さと続く時間を拾う。",
            steps=["電力の時間加重平均を取る。"],
            shortcut="負荷の高さを kW、時間を h で読めば、平均値は kW のままになる。",
            conditions="図の二段の電力が合計24時間続き、他の区間はない。",
            pitfalls="二つの高さを単純平均すると、長さの異なる時間帯を正しく扱えない。",
            intuition="変動する電力を、同じ電力量になる一日中一定の電力に置き換える。",
            symbols=[("E", "一日の有効電力量"), ("P平均", "一日を通じた平均電力")],
            working=[("二つの時間帯で高さと長さを掛けたものを合算する。",
                      f"E = {high} × {h} + {low} × {24-h} = {e} kWh"),
                     ("一日の電力量を24時間で均等に分ける。", f"P平均 = E ÷ 24 = {e} ÷ 24 ≈ {display(a)} kW")])
        second = _attach(second, result=b, unit="%",
            look="(a) で得た平均と、負荷曲線の最大値を使う。",
            steps=["平均を最大で割り、100 を掛ける。"],
            shortcut="分子・分母の kW は打ち消し合うので、換算を入れずに百分率にできる。",
            conditions="最大電力も平均電力も、図で指定された同じ一日の値を用いる。",
            pitfalls="平均電力の分母は時間だが、負荷率の分母は最大電力。",
            intuition="一日中ピークの電力だった場合に比べ、実際にどれだけ電力を利用したかを割合で表す。",
            symbols=[("P最大", "図で一番高い電力"), ("P平均", "一日の平均電力"), ("LF", "日負荷率")],
            working=[("最大値は高いほうの区間の電力。", f"P最大 = {high} kW"),
                     ("(a) の平均は、表示のために丸める前なら次の割り算のまま使える。",
                      f"P平均 = {e} ÷ 24 ≈ {display(a)} kW"),
                     ("二つの電力の比を百分率に換える。",
                      f"LF = 100 × P平均 ÷ P最大 = 100 × ({e} ÷ 24) ÷ {high} ≈ {display(b)} %")])
    elif kind == "network":
        p, q, u = (x[k] for k in ("p", "q", "u"))
        a, b = p+q, 1000*p/u+1000*q/u
        first = _attach(first, result=a, unit="kW",
            look="母線の先にある二つの負荷の電力表示を確認する。",
            steps=["両負荷の kW を合計する。"],
            shortcut="聞かれている量も kW なので単位はそのまま。",
            conditions="図に示された二つの負荷が同時に動作するとして、負荷側の合計を扱う。",
            pitfalls="母線の電圧表示を電力の足し算に混ぜない。",
            intuition="総負荷電力は、枝ごとの機器が消費する電力を一か所に集めて数えたもの。",
            symbols=[("P上", "図の上側の負荷電力"), ("P下", "図の下側の負荷電力"), ("P合計", "二負荷の合計")],
            working=[("先に図の二つの枝を区別して読む。", f"P上 = {p} kW"),
                     ("もう一つの枝も同じ単位で読む。", f"P下 = {q} kW"),
                     ("二つは別の機器なので、それぞれの消費電力を加える。",
                      f"P合計 = P上 + P下 = {p} + {q} = {a} kW")])
        second = _attach(second, result=b, unit="A",
            look="(a) の総負荷電力と、母線の電圧値を使う。",
            steps=["合計 kW を W に直して、母線の V で割る。"],
            shortcut="kW のまま割った場合、結果を 1000 倍すると A になる。",
            conditions="直流かつ線路損失を無視するので、母線からの供給電力が負荷合計に等しい。",
            pitfalls="二つの枝は同じ母線に並列につながる。電圧は二倍にしない。",
            intuition="一定電圧で送るため、母線からの電力が増える分だけ電流も比例して増える。",
            symbols=[("P", "母線から供給する電力"), ("U", "母線電圧"), ("I", "母線の供給電流")],
            working=[("W と V を組み合わせられるように電力の単位をそろえる。",
                      f"P = {a} × 1000 = {1000*a} W"),
                     ("直流電力は電圧と電流の積。電圧で割ると供給電流が出る。",
                      f"I = P ÷ U = {1000*a} ÷ {u} ≈ {display(b)} A")])
    elif kind == "loss":
        i, r, h = (x[k] for k in ("i", "r", "hours"))
        a = i**2*r/1000
        b = (i*r/1000)*(i*h)
        first = _attach(first, result=a, unit="W",
            look="電流の A と抵抗の mΩ を図から読む。",
            steps=["電流を二乗し、mΩ を Ω に直して掛ける。"],
            shortcut="A²×mΩ なら結果は mW。そのあと 1000 で割れば W。",
            conditions="図の一つの抵抗に表示された一定の直流電流が流れる。",
            pitfalls="発熱は電流に比例ではなく、電流の二乗に比例する。mΩ も Ω と取り違えない。",
            intuition="線路抵抗で落ちた電圧に流れる電流を掛けると、熱として失われる電力になる。",
            symbols=[("I", "線路電流"), ("R", "線路抵抗"), ("P損", "線路で熱になる電力")],
            working=[("抵抗は表示値の千分の一を Ω で表したもの。",
                      f"R = {r} ÷ 1000 = {sp.Rational(r, 1000)} Ω"),
                     ("抵抗での電力損失は、電流の二乗と抵抗の積。",
                      f"P損 = I² × R = {i}² × ({r} ÷ 1000) ≈ {display(a)} W")])
        second = _attach(second, result=b, unit="Wh",
            look="(a) の損失電力と、図に示された運転時間を結び付ける。",
            steps=["(a) の W に、図の h を掛ける。"],
            shortcut="Wh を求めるとき、h を秒に換算する必要はない。",
            conditions="指定の時間中、途中で電流も線路抵抗も変わらない。",
            pitfalls="W は電力、Wh は累積した電力量。時間を割らない。",
            intuition="一定のペースで生じる熱を、運転を続けた時間ぶん積み上げる。",
            symbols=[("P損", "一時点の線路損失電力"), ("t", "電流を流した時間"), ("E損", "累積損失電力量")],
            working=[("丸める前の損失は、(a) の式をそのまま使って求められる。",
                      f"P損 = {i}² × ({r} ÷ 1000) ≈ {display(a)} W"),
                     ("一定の損失に、運転時間を掛ける。",
                      f"E損 = P損 × t = {i}² × ({r} ÷ 1000) × {h} ≈ {display(b)} Wh")])
    else:
        raise ValueError("unknown law SVG teaching family")
    return first, second


def knowledge_explanation(card, part, corrections):
    """Explain a validated draft without guessing how to fix a false statement.

    Corrections are a separate, caller-reviewed input keyed by displayed false
    fact ID. The structural gate cannot certify fact truth or correction quality.
    """
    facts = {f.id: f for f in card.facts}
    index = part["answer_index"]
    shown = part["choices"]
    displayed = [facts.get(opt["fact"]) for opt in shown]
    if (type(index) is not int or not 0 <= index < 5 or len(displayed) != 5
            or None in displayed or len({f.id for f in displayed}) != 5
            or any((f.text, f.truth) != (o["text"], o["truth"]) for f, o in zip(displayed, shown))
            or set(corrections) != {f.id for f in displayed if not f.truth}
            or any(type(corrections[f.id]) is not str or normalize(corrections[f.id]) == normalize(f.text)
                   for f in displayed if not f.truth)):
        raise ValueError("wrong teaching facts or missing reviewed corrections")
    polarity = "false" if card.mode == "incorrect" else "true"
    rule = "誤りを一つ" if polarity == "false" else "正しいものを一つ"
    judgments = [dict(index=i, correct=f.truth, reason=f.reason, correction=None if f.truth else corrections[f.id])
                 for i, f in enumerate(displayed)]
    view = {
        "schema": VERSION, "kind": "knowledge", "select": polarity, "choices": judgments,
        "fast": dict(
            look=f"設問は{rule}選ぶ。まず指定された条件を確認する。",
            steps=["各肢の主語・条件・結論を分け、結論だけが資料に似ている肢を落とす。"],
            shortcut="対象外の条件まで一般化している肢は、数字や名称を比べる前に除く。",
            conditions=f"確認範囲：{card.source.scope}",
            pitfalls="肢そのものの真偽と、設問が選ばせる真偽を取り違えない。"),
        "detailed": dict(
            intuition="資料の適用範囲を決めてから、述べられた内容がその範囲で成り立つか照合する。",
            symbols=[],
            steps=[dict(text=f"照合先：{card.source.publication}・{card.source.locator}。"),
                   dict(text=f"選ぶ肢の判断：{displayed[index].reason}"),
                   dict(text="各肢の根拠と、誤りを直した文は下の肢別解説で確認する。")]),
    }
    validate_explanation2way(view, expected_kind="knowledge", correct_index=index)
    return _projection({**part, "choices": [{**opt, "id": f.id} for opt, f in zip(shown, displayed)]},
                       view, [f.reason for f in displayed])
