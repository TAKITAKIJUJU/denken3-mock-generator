"""Private linked Power B prototype. Never a signed or admissible exam.

Discrete compensation: the first acceptable stage is found algebraically
during drafting, independently by enumerating the printed constraints on
readback. The second question tests the cost of confusing current with loss.
"""
from fractions import Fraction
import math
import re

from .display_choices import ordered_choices
from .models import digest

VERSION = "power-discrete-1"
_CASES = ((490, 320, 540, 25), (395, 425, 510, 25), (415, 485, 525, 25))
_STEM = (
    "平衡三相の受電端で、有効電力 {p} kW、遅れ無効電力 {q} kvar の一定負荷に、"
    "三相合計で1段 {c} kvar の進相コンデンサを最大20段まで並列に接続する。"
    "受電端の線間電圧は一定で、受電端の合成皮相電力の上限は {s} kVA。"
    "線路は各相同じ一定の抵抗をもち、線路の静電容量とコンデンサの損失を無視する。"
)
_RX = re.compile(_STEM.format(**{k: rf"(?P<{k}>[1-9][0-9]{{0,3}})" for k in "pqcs"}))
_PROMPTS = ("上限を守るのに必要な最小の段数はどれか。",
            "その段数を接続すると、接続前に比べ線路抵抗損は何％減少するか。最も近いものを選べ。")


def _rows(p, q, s, c):
    qmax = math.sqrt(s*s-p*p)
    n = math.ceil((q-qmax)/c)
    t = q-n*c
    ratio = (p*p+t*t)/(p*p+q*q)
    return (
        [(n, f"残せる無効電力は √({s}²−{p}²) ≈ {qmax:.2f} kvar。不足分を1段の容量で割り、端数を切り上げる。"),
         (n-1, "段数を切り捨てると必要な補償量に足りない。"),
         (math.ceil((math.hypot(p,q)-s)/c), "皮相電力の超過量をそのまま無効電力の不足とした。"),
         (math.ceil(q/c), "力率1に達するまで補償する必要はない。"),
         (math.ceil((q-(s-p))/c), "有効電力と無効電力を直角でなく一直線に足した。")],
        [(1-ratio, f"電圧一定なので抵抗損は有効・無効電力の二乗和に比例。無効分は {q}−{n}×{c}＝{t} kvar、損失比 {ratio:.5f} を1から引く。"),
         (ratio, "残る損失の割合で、減少率ではない。"),
         (1-math.sqrt(ratio), "電流そのものの減少率。抵抗損は二乗に比例する。"),
         (1-t/q, "無効電力の減少率を使っている。"),
         (1-(t/q)**2, "有効電流による発熱分を分母に含めなかった。")],
    )


def draft(seed: int) -> tuple[dict, dict]:
    """Return disjoint display/review packets for three bounded variants."""
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed")
    p, q, s, c = _CASES[seed % len(_CASES)]
    paper = {"stem": _STEM.format(p=p, q=q, s=s, c=c), "parts": []}
    proofs = []
    for lane, rows in enumerate(_rows(p,q,s,c)):
        labels = [f"{value*100:.1f}" if lane else str(value) for value, _ in rows]
        ids = [f"{lane}/{i}" for i in range(5)]
        out = ordered_choices(labels, ids, ids[0], [why for _,why in rows])
        paper["parts"].append({"prompt": _PROMPTS[lane], "points": 5, "options": out["options"]})
        proofs.append({k:out[k] for k in ("choice","ids","rationale")})
    proof = {"seed":seed,"recipe":VERSION,"state":"HOLD","units":proofs,"paper":digest(paper)}
    return paper, proof


def check(paper: dict, proof: dict) -> dict:
    """No replay shortcut: solve before comparing content and keyed provenance."""
    match = _RX.fullmatch(paper["stem"])
    if not match or len(paper["parts"]) != 2:
        raise ValueError("condition")
    p,q,s,c = (int(match[k]) for k in "pqsc")
    feasible = [i for i in range(21) if p*p+(q-i*c)**2 <= s*s]
    if not feasible:
        raise ValueError("infeasible")
    n = min(feasible)
    saved = Fraction(n*c*(2*q-n*c)*100, p*p+q*q)
    for i, (row, x) in enumerate(zip(paper["parts"], (n,saved), strict=True)):
        values = [Fraction(v) for v in row["options"]]
        gaps = [abs(v-x) for v in values]
        if (values != sorted(set(values)) or len(values) != 5 or
                min(gaps) > (Fraction(1,20) if i else 0) or
                sorted(gaps)[1]-min(gaps) <= Fraction(1,10) or
                proof["units"][i]["choice"] != 1+gaps.index(min(gaps))):
            raise ValueError("displayed_answer")
    if digest(draft(proof["seed"])) != digest((paper,proof)):
        raise ValueError("revision")
    return {"release":"HOLD","checks":"stage enumeration and exact loss difference",
            "candidate":digest((paper,proof)),"recipe":VERSION}
