"""Private magnetic-circuit concept probes. Not admission or fresh AI generation.

No source paper required. Parameters use mm throughout; compare ratios to
avoid choosing an arbitrary value of mu0 or cross-sectional area. The two
methods share geometry, not the solution path.
"""
from fractions import Fraction as F
from random import Random

from ..display_choices import inspect_choices
from ..models import digest
from .figures import Canvas

REVISION = "series-gap-1"
WORDS = {1: "増加", -1: "減少"}


def _model(length, mu, first, last):
    # NI fixed. Phi = NI / (Rc + Rg); W = L I² / 2.
    core = F(length, mu)
    flux = (core + first) / (core + last)
    return flux, flux * last / first, flux


def _fields(length, mu, first, last):
    # Normalize NI=1, area=mu0=1. Solve Hc*l+Hg*g=1 and Bc=Bg.
    # Integrate local energy densities instead of using inductance.
    def state(g):
        hc = F(1, length + mu * g)
        hg = mu * hc
        b = hg
        return b, hg * g, (b * hc * length + b * hg * g) / 2

    return tuple(y/x for x, y in zip(state(first), state(last), strict=True))


def _sketch(length, mu, first, last):
    c = Canvas(300, 174)
    c.path((252, 62), (252, 19), (50, 19), (50, 142), (252, 142),
           (252, 88), (220, 88), (220, 110), (82, 110), (82, 50),
           (220, 50), (220, 62), (252, 62))
    for y in (63, 74, 85, 96):
        c.path((42, y), (90, y-3), color="#994616")
    c.text(8, 83, "巻線")
    c.text(100, 39, f"鉄心 {length} mm")
    c.text(109, 84, f"比透磁率 {mu}")
    c.text(225, 79, "空隙")
    c.text(84, 162, f"空隙長　{first} → {last} mm")
    return c.svg()


def generate_gap(seed):
    """Return a student-only display plus separately bound HOLD evidence."""
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("invalid seed")
    rng = Random(f"{REVISION}:{seed}")
    length = rng.choice((350, 480, 600, 720))
    mu = rng.choice((400, 600, 800, 1200))
    first, last = rng.sample((1, 2, 3, 4), 2)
    values = _model(length, mu, first, last)
    if values != _fields(length, mu, first, last) or any(v == 1 for v in values):
        raise ValueError("field verification failed")
    signs = tuple(1 if v > 1 else -1 for v in values)
    # Each error toggles one or more physical claims. Labels and reasons move
    # together; no permutation is made to force a particular answer position.
    claims = [(1, 1, 1), (1, -1, 1), (1, 1, -1), (-1, -1, 1), (-1, -1, -1)]
    rng.shuffle(claims)
    statements = []
    reasons = []
    steps = [
        "鉄心の長さを比透磁率で割ったものを a とすると、空隙長 g との和 a＋g が磁気抵抗に比例する。",
        "電流一定だから磁束密度は 1/(a＋g) に比例する。",
        "空隙にかかる起磁力は磁界の強さと長さの積。全起磁力のうち g/(a＋g) を占める。",
        "磁気エネルギーの全量は巻数と電流が一定なら磁束に比例する。空隙だけの値ではない。"]
    for mask in claims:
        asserted = tuple(s*t for s, t in zip(signs, mask, strict=True))
        statements.append("・".join(WORDS[x] for x in asserted))
        why = [step for toggle, step in zip(mask, steps[1:], strict=True) if toggle < 0]
        reasons.append("".join(why) or "全磁束と総エネルギーは同方向、空隙の起磁力分担は逆方向に変化する。")
    choice = claims.index((1, 1, 1))+1
    blind = {
        "stem": ("同じ巻数の巻線に同じ大きさの正の直流電流を流した二つの磁気回路を比べる。"
                 f"鉄心部分の平均磁路長はともに {length} mm、比透磁率は {mu} で一定とする。"
                 "磁路の断面積は鉄心・空隙とも共通で、漏れ磁束、空隙端の広がりとヒステリシスは無視する。"
                 f"空隙の透磁率は真空と等しく、違いは空隙長が {first} mm と {last} mm であることだけである。"),
        "figure": _sketch(length, mu, first, last),
        "prompt": (f"{first} mm の場合から {last} mm の場合に変えると、空隙の磁束密度の大きさ、"
                   "空隙部の起磁力降下、磁気回路全体に蓄えるエネルギーはそれぞれどう変化するか。この順に選べ。"),
        "options": statements,
    }
    if inspect_choices(statements, correct=choice, figure=blind["figure"])["errors"]:
        raise ValueError("visible labels failed review")
    return blind, {
        "input": digest(blind), "seed": seed, "revision": REVISION, "choice": choice,
        "ratios": list(map(str, values)), "steps": steps, "rationales": reasons,
        "release": "HOLD", "method": "seeded concept recipe, not autonomous AI",
    }
