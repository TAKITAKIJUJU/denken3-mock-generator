"""One exam convention for all numeric generators and independent checkers."""
import re
from decimal import Decimal as D, ROUND_HALF_UP
from .verify import Hold

PROMPT='として、最も近い値を選べ。'
CARRY='(a) の値は表示用に丸める前の式のまま代入する。'
TIPS={
 'bridge':'平衡なら対辺の積が等しく、AX = BC と直接置ける。',
 'parallel_dc':'二枝の分流は反対側の抵抗を分子に置く。',
 'yd':'平衡時の Δ の一辺は Y の一相の3倍。',
 'resonance':'共振時には電源から見たリアクタンスが消える。',
 'parallel':'同一電圧基準なら定格容量を %Z で割った値の比で分担する。',
 'hydro':'水の密度を1000 kg/m³とすれば、理論水力は 9.8QH kW。',
 'line':'有効電力と無効電力を使うと、線間電圧降下は (RP + XQ)/V とも書ける。'
}

def rounded(value):
    v=D(str(value))
    if not v.is_finite() or not D('1e-10')<=abs(v)<=D('1e10'):raise Hold('range')
    step=D(1).scaleb(v.adjusted()-3)
    n=v.quantize(step,rounding=ROUND_HALF_UP)
    if abs(n-v)>=step*D('.4999999'):raise Hold('boundary')
    return n

def fmt(value):
    s=format(rounded(value),'f')
    return s.rstrip('0').rstrip('.') if '.' in s else s

def explain(kind,steps,label,carry=False):
    steps=re.sub(r'(?<![\w.])(\d+)\.0+(?!\d)',r'\1',steps)
    prefix=CARRY if carry else ''
    tip=' 別解の要点：'+TIPS[kind] if kind in TIPS and not carry else ''
    return prefix+steps+tip+' 計算結果 = '+label+'。'

def check_display(q):
    labels=q['choices']
    vals=[D(x.split()[0]) for x in labels]
    if any(x!=fmt(v)+' '+q['unit'] for x,v in zip(labels,vals)):raise Hold('notation')
    if '小数第' in q['stem'] or not q['explanation'].endswith(' = '+labels[q['answer']-1]+'。'):raise Hold('result')
    if '(a)' in q['stem'] and CARRY not in q['explanation']:raise Hold('carry note')
