"""Closed grammar for three source-bound numeric mutation families; receives no key/parameters."""
from itertools import combinations
import re

import sympy as s

from .bank_engineering import format_choice, parse_choice, too_close

_NUM = r"([0-9]+(?:\.[0-9]+)?)"


def solve(stem, labels):
    """Read the visible Japanese and five printed choices only; reject unknowns and ambiguous cells."""
    if not isinstance(stem, str) or len(stem) > 650 or len(labels) != 5:
        raise ValueError("HOLD: malformed display")
    emf, internal, rx, sq, inductance = s.symbols("E r R X2 L", positive=True)
    if m := re.fullmatch(r"漏れ磁束を無視できる線形コイルに直流 "+_NUM+
                         r" A を流すと、各巻に "+_NUM+r" mWb の磁束が鎖交した。巻数は ([1-9][0-9]*)。自己インダクタンスを求めよ。", stem):
        i,phi,n = map(s.Rational,m.groups())
        sols=s.solve(s.Eq(inductance*i/n,phi/1000),inductance)
        target="inductance_h"
    elif m := re.fullmatch(r"内部抵抗一定の電池を負荷抵抗につないだ。負荷が "+_NUM+r" Ω のとき "+_NUM+
                           r" A、"+_NUM+r" Ω のとき "+_NUM+r" A が流れた。電池の起電力 E を求めよ。",stem):
        a,i,b,j = map(s.Rational,m.groups())
        equations=[s.Eq(emf-i*internal,i*a),s.Eq(emf-j*internal,j*b)]
        sols=[z[emf] for z in s.solve(equations,[emf,internal],dict=True)
              if z.get(internal,s.S.Zero).is_positive and emf in z]
        target="vout"
    elif m := re.fullmatch(r"抵抗 R と理想コイルの直列回路に "+_NUM+r" V の正弦波電圧を加えると、電流は "+_NUM+
                           r" A であった。同じ周波数・電圧で "+_NUM+r" Ω の抵抗を直列に加えると "+_NUM+
                           r" A になった。値は実効値とする。抵抗 R を求めよ。",stem):
        v,i,d,j = map(s.Rational,m.groups())
        equations=[s.Eq(i**2*(rx**2+sq),v**2),s.Eq(j**2*((rx+d)**2+sq),v**2)]
        sols=[z[rx] for z in s.solve(equations,[rx,sq],dict=True)
              if z.get(sq,s.S.Zero).is_positive and rx in z]
        target="z_ohm"
    else:
        raise ValueError("HOLD: unrecognized visible conditions")
    if any(s.Rational(v)<=0 for v in m.groups()) or len(sols)!=1 or sols[0].is_positive is not True:
        raise ValueError("HOLD: absent/invalid physical solution")
    if any(too_close(a,b,target) for a,b in combinations(labels,2)):
        raise ValueError("HOLD: choices coincide or are too near")
    certified=parse_choice(format_choice(sols[0],target),target)
    # Reject noncanonical text, non-real choices, or a deliberately altered printed key.
    decoded=[parse_choice(l,target) for l in labels]
    if any(not v.is_real or l!=format_choice(v,target) for l,v in zip(labels,decoded,strict=True)):
        raise ValueError("HOLD: noncanonical display")
    matches=[i for i,val in enumerate(decoded) if val==certified]
    if len(matches)!=1:
        raise ValueError("HOLD: no unique displayed match")
    return sols[0],matches[0]
