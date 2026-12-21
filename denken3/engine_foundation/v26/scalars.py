"""Small original numeric templates. No external expression parser or question bank."""
from dataclasses import dataclass
import re

import sympy as sp

from .diagrams import _part
from .explanations import _attach
from .knowledge import digest
from .numeric import nearest, display

a, b, c, d, x = sp.symbols("a b c d x", positive=True)
inputs = (a, b, c, d)


@dataclass(frozen=True)
class Recipe:
    family: str
    domain: str
    givens: tuple
    situation: str
    target: str
    unit: str
    formula: sp.Expr
    balance: sp.Expr
    cue: str
    principle: str
    trap: str

    def build(self, seed, position):
        values = dict(zip(inputs, self.givens))
        result = self.formula.subs(values)
        # Independent balance, unique positive solution, no Float approximations.
        roots = sp.solve(self.balance.subs(values), x)
        if (result.has(sp.Float) or result.is_positive is not True or len(roots) != 1
                or sp.simplify(roots[0] - result) != 0):
            raise ValueError("scalar verification")
        stem = self.situation.format(*self.givens) + f"{self.target} [{self.unit}] に最も近いものを選べ。"
        part = _part(stem, "", result, seed, position)
        labels = [v["text"] for v in part["choices"]]
        if nearest(roots[0], labels) != position:
            raise ValueError("display mismatch")
        expression = sp.sstr(self.formula).replace("**", "^").replace("*", " × ").replace("sqrt", "√")
        printed = {str(k): str(v) for k,v in values.items()}
        substitution = re.sub(r"\b[a-d]\b", lambda m: printed[m[0]], expression)
        view = _attach(part, result=result, unit=self.unit,
            look=f"{self.target}を決める量と単位を拾う。", steps=[self.cue],
            shortcut="選択肢の単位に合わせてから共通因子を約分する。",
            conditions=self.situation.format(*self.givens), pitfalls=self.trap,
            intuition=self.principle, symbols=[("X", self.target)] +
            [(str(k), f"条件に示す第{i}の値（{v}）") for i, (k,v) in enumerate(values.items(), 1)],
            working=[("関係式を求める量について整理する。", f"X = {expression}"),
                     ("条件を代入し、最後に表示桁にそろえる。",
                      f"X = {substitution} ≈ {display(result)} {self.unit}")])
        return dict(view, status="candidate", gates_passed=True, kind=self.family, domain=self.domain,
                    id=digest([self.family, self.givens]), target=self.target)


def foundations(seed):
    """Fresh one-operation A families for the opening and late basic slots."""
    n = 5 + seed % 6
    rows = [
        Recipe("dc_work","dc",(n,24),"直流電源が電荷 {0} C を電位差 {1} V の負荷に供給する。","負荷の消費エネルギー","J",
               a*b,x/a-b,"電荷と電圧を掛ける。","電圧は単位電荷当たりの仕事を表す。","電荷を電流と取り違えない。"),
        Recipe("wire_density","dc",(n*4,4),"断面積 {0} mm² の導体を {1} A の電流が一様に流れる。","電流密度","A/mm²",
               b/a,a*x-b,"電流を断面積で割る。","断面全体で電流密度が一定ならその面積倍が全電流になる。","面積の単位を二重に換算しない。"),
        Recipe("scope_period","measurement",(n,4),"同期したオシロスコープで正弦波の一周期が {0} 目盛である。時間軸は一目盛 {1} ms とする。","周期","ms",
               a*b,x/b-a,"横の目盛数に時間軸の感度を掛ける。","同じ位相に戻るまでの水平距離が一周期に対応する。","縦方向の感度を使わない。"),
        Recipe("meter_absolute","measurement",(n*10,2),"最大目盛値 {0} V の電圧計の許容誤差は最大目盛値の ±{1} % である。","許容誤差の絶対値","V",
               a*b/100,100*x/a-b,"最大目盛値の指定百分率を取る。","指示値によらず計器のフルスケールが誤差の基準になる。","読み値に百分率を掛けない。"),
        Recipe("uniform_flux","magnetism",(n,20),"面積 {0} m² の平面を一様な磁束密度 {1} mT の磁界が垂直に貫く。","磁束","mWb",
               a*b,x/a-b,"垂直な面の広さと磁束密度を掛ける。","磁束密度は磁界に直交する単位面積あたりの磁束である。","面に対する角度と法線からの角度を混同しない。"),
        Recipe("field_force","electrostatics",(n,15),"電荷 {0} μC を一様な電界 {1} V/m に置く。","電気力の大きさ","μN",
               a*b,x/a-b,"電界に電荷量を掛ける。","電界の強さは単位正電荷が受ける力で定義される。","接頭語のマイクロを二度掛けない。"),
        Recipe("wave_frequency","ac",(n,100),"交流波形を {0} s 観測すると、ちょうど {1} 周期が含まれた。","周波数","Hz",
               b/a,x*a-b,"周期の個数を秒数で割る。","毎秒の繰返し回数が周波数である。","周期と周波数の逆数関係に注意する。"),
        Recipe("phase_total","three_phase",(n,3),"平衡三相負荷の一相当たりの有効電力が {0} kW である。{1} 相分の","合計有効電力","kW",
               a*b,x-a-a-a,"一相分を三倍する。","三相の各相で消費する有効電力は等しく、その総和が全電力となる。","線間電圧を使う式の係数を持ち込まない。"),
    ]
    for row in rows:
        part = row.build(seed, seed % 5)
        yield dict(id=part["id"], family=row.family, topic=row.family, subject="theory",
                   section="A", source_type="calculation", domain=row.domain, minutes=3,
                   difficulty="basic", parts=[part])
