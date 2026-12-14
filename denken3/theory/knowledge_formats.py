"""Table completion and independent technical statements using the existing SMT gate."""

from itertools import combinations
from random import Random

from pydantic import TypeAdapter

from ..knowledge.logic import Bindings, Expression, Signature
from ..models import Choice, Part
from .concepts import assess, checked_truths

AST = TypeAdapter(Expression)
FORMATS = {
    "symbolic-gap-ratio": ("electrostatics", "symbolic-geometry-and-isolation"),
    "rc-trace-comparison": ("transient", "match-state-response-and-initial-current"),
    "carrier-completion": ("semiconductor", "dopant-charge-balance"),
    "ideal-circuit-statements": ("measurement", "differentiate-instrument-and-idealization"),
}


def conflicting_claims(claims):
    """Detect duplicated or opposing comparisons on the same scoped quantity."""
    converse = {"lt": "gt", "gt": "lt", "le": "ge", "ge": "le", "eq": "eq", "ne": "ne"}
    opposing = {frozenset(pair) for pair in (
        ("lt", "gt"), ("lt", "ge"), ("le", "gt"), ("eq", "ne")
    )}
    normalized = []
    for scope, left, relation, right in claims:
        if left > right:
            left, right, relation = right, left, converse[relation]
        normalized.append(((scope, left, right), relation))
    return any(key == other and (op == other_op or frozenset((op, other_op)) in opposing)
               for (key, op), (other, other_op) in combinations(normalized, 2))


def comparison(left, relation, right):
    def operand(text):
        if text.isdigit():
            return {"kind": "quantity", "value": text, "unit": {"ideal-v-current": "A", "meter-loss": "W"}.get(left, "ohm")}
        return {"kind": "variable", "name": text}

    return AST.validate_python({"op": relation, "left": operand(left), "right": operand(right)})


def make(name, seed, *, revision=3):
    if name == "symbolic-gap-ratio":
        return symbolic_gap(seed, revision=revision)
    if name == "rc-trace-comparison":
        return rc_trace(seed)
    columns = None
    if name == "carrier-completion":
        stem, _, choices, truths, answer = assess("semiconductor-carriers", seed)
        stem += "（ア）に添加不純物の種類、（イ）に多数キャリアの種類、（ウ）にイオン化した不純物の電荷を入れる。"
        columns = ["（ア）不純物", "（イ）多数キャリア", "（ウ）固定イオン"]
        choices = {key: "｜".join(text.removesuffix("。").split("、")) for key, text in choices.items()}
        if revision >= 4:
            abbreviated = {
                "添加不純物はドナー": "ドナー", "添加不純物はアクセプター": "アクセプター",
                "多数キャリアは電子": "電子", "多数キャリアは正孔": "正孔",
                "イオン化した不純物は正電荷をもつ": "正", "イオン化した不純物は負電荷をもつ": "負",
            }
            choices = {key: "｜".join(abbreviated[cell] for cell in text.split("｜"))
                       for key, text in choices.items()}
        prompt = "各空欄を埋める組合せとして正しいものはどれか。"
        explanation = "不純物は固定され、多数キャリアが移動する。添加元素の価電子の過不足を基準に両者を区別する。"
    elif name == "ideal-circuit-statements":
        stem = ("直流の抵抗回路を測定する。電圧計は測定する抵抗の両端に接続し、電流計は測定する枝に挿入する。"
                "電源は理想電圧源とし、計器の内部抵抗による影響だけを考える。")
        prompt = "次の記述のうち誤っているものはどれか。"
        definitions = (
            ("ideal-entry", "理想電流計を枝に挿入しても、枝には余分な直列抵抗が加わらない。", ("ideal-a", "eq", "0")),
            ("series-entry", "有限の正の内部抵抗をもつ電流計を挿入すると、枝の直列抵抗が増える。", ("real-a", "gt", "0")),
            ("voltmeter-path", "有限の正の内部抵抗をもつ電圧計をつなぐと、元の抵抗だけの場合より並列部分の合成抵抗は小さい。", ("parallel", "lt", "load")),
            ("open-entry", "理想電圧計には電流が流れないので、測定対象に新たな電流経路を作らない。", ("ideal-v-current", "eq", "0")),
            ("voltmeter-rise", "有限の正の内部抵抗をもつ電圧計をつなぐと、並列部分の合成抵抗は元の抵抗より大きい。", ("parallel", "gt", "load")),
        )
        signature = Signature(numbers={"ideal-a": "ohm", "real-a": "ohm", "parallel": "ohm",
                                       "load": "ohm", "ideal-v-current": "A"})
        constraints = [comparison(*values) for values in (
            ("real-a", "gt", "0"), ("load", "gt", "0"), ("parallel", "gt", "0"), ("parallel", "lt", "load"))]
        if revision >= 4:
            definitions = (*definitions[:-1], (
                "meter-heating",
                "内部抵抗が正で電流が流れている電流計では、内部で消費される電力はゼロである。",
                ("meter-loss", "eq", "0"),
            ))
            if conflicting_claims([("stated-operating-condition", *predicate) for _, _, predicate in definitions]):
                raise ValueError("duplicated or opposing technical choices")
            signature = Signature(numbers=signature.numbers | {"meter-loss": "W"})
            # A positive resistance with nonzero branch current dissipates
            # positive power by Joule's law, independently of voltmeter loading.
            constraints.append(comparison("meter-loss", "gt", "0"))
        bindings = Bindings(numbers={"ideal-a": "0", "ideal-v-current": "0"})
        truths = checked_truths(signature, constraints, bindings,
                                ((key, comparison(*predicate)) for key, _, predicate in definitions))
        choices = {key: text for key, text, _ in definitions}
        answers = [key for key, truth in truths.items() if truth == "FALSE"]
        if len(answers) != 1 or "UNKNOWN" in truths.values():
            raise ValueError("the selected technical claim is not unique")
        answer = answers[0]
        explanation = "実電圧計を接続すると並列にコンダクタンスが加わる。実電流計は逆に直列抵抗を加える。"
    else:
        raise ValueError("unknown knowledge format")
    options = [Choice(id=key, text=text, rationale="条件に照らして" + ("真" if truths[key] == "TRUE" else "偽") + "。")
               for key, text in choices.items()]
    Random(f"{name}:{seed}").shuffle(options)
    return stem, [Part(id="statement", prompt=prompt, choices=options, answer=answer, points=5,
                       explanation=[explanation], choice_columns=columns)]


def symbolic_gap(seed, *, revision=3):
    import sympy as sp

    a, b, k, baseline = sp.symbols("a b k baseline", positive=True)
    fixed_charge = bool(seed % 2)
    capacitance, = sp.linsolve([b*sp.Symbol("result")-a*k*baseline], sp.Symbol("result")).args[0]
    target = sp.simplify(baseline/capacitance if fixed_charge else capacitance/baseline)
    expressions = (a*k/b, b/(a*k), k/(a*b), a/(b*k), a*b*k)
    texts = ("a k / b", "b / (a k)", "k / (a b)", "a / (b k)", "a b k")
    matches = [index for index, value in enumerate(expressions) if sp.cancel(value-target) == 0]
    if len(matches) != 1:
        raise ValueError("symbolic answer is not unique")
    stem = ("平行板コンデンサを充電して電源を切り離す。極板の面積を a 倍、間隔を b 倍とし、"
            "極板間を当初の k 倍の誘電率の誘電体で満たす。a、b、k は任意の正の実数。電荷の漏れと端効果は無視する。")
    prompt = "変更前の値に対する変更後の" + ("端子電圧" if fixed_charge else "静電容量") + "の比を表す式はどれか。"
    return symbolic_part("symbolic-gap-ratio",seed,stem,prompt,texts,matches[0],
                         "面積・間隔・誘電率から容量の変化を整理する。切離し後は自由電荷が保存される。",
                         formulas=tuple(sp.latex(value) for value in expressions) if revision >= 4 else None)


def rc_trace(seed):
    import sympy as sp

    fast, slow = ("ア","イ") if seed % 2 else ("イ","ア")
    t = sp.Symbol("t", real=True)
    state = sp.Function("v")
    slopes = []
    for tau in (1, 2):
        solution = sp.dsolve(sp.diff(state(t),t)+state(t)/tau, ics={state(0):1}).rhs
        slopes.append(abs(solution.diff(t).subs(t, 0)))
    if len(set(slopes)) != 2:
        raise ValueError("waveform slopes are indistinguishable")
    options = (("ア","イ",1),("イ","ア",1),("ア","イ",2),("イ","ア",2),("ウ","ア",1))
    expected = (fast,slow,1 if slopes[0] > slopes[1] else 2)
    matches = [i for i, option in enumerate(options) if option == expected]
    if len(matches) != 1:
        raise ValueError("trace comparison is not unique")
    texts = tuple(f"{first}｜{second}｜回路{greater}" for first,second,greater in options)
    stem = ("回路1と回路2に同じ容量のコンデンサがあり、ともに同じ正の電圧に充電されている。"
            "時刻0から回路1は抵抗 R だけで、回路2は抵抗 2R だけで放電する。図の曲線は端子電圧の候補であり、"
            "横軸の尺度はすべて同じである。")
    return symbolic_part("rc-trace-comparison",seed,stem,
                         "各回路の電圧波形と、放電開始直後に抵抗電流の大きさが大きい回路の組合せとして正しいものはどれか。",
                         texts,matches[0],"初期電圧は等しい。抵抗が変わると時定数が変化し、初期電流も変わる。",
                         columns=["回路1の波形","回路2の波形","初期電流が大きい回路"])


def symbolic_part(name, seed, stem, prompt, texts, answer, explanation, *, columns=None, formulas=None):
    choices = [Choice(id=f"choice-{i+1}", text=text, math_latex=formulas[i] if formulas else None,
                      rationale="成立条件を満たす。" if i == answer else "成立条件と整合しない。")
               for i,text in enumerate(texts)]
    Random(f"{name}:{seed}").shuffle(choices)
    return stem, [Part(id="statement", prompt=prompt, choices=choices, answer=f"choice-{answer+1}",
                       points=5, explanation=[explanation], choice_columns=columns)]
