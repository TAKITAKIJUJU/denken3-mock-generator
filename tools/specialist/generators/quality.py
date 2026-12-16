"""Numeric item contract. Only visible inputs enter the second calculation."""
import re
from decimal import Decimal as D, ROUND_HALF_UP
from .verify import Hold

def rounded(v):
    d=D(str(v))
    if not d.is_finite() or abs(d)>D('1e10'): raise Hold('range')
    z=d.quantize(D('.01'),rounding=ROUND_HALF_UP)
    if abs(d-z)>=D('.00499999') or not z:raise Hold('boundary')
    return z

def order(values):
    if len(values)!=5 or any(y-x<max(D('.04'),abs(x)*D('.0005')) for x,y in zip(values,values[1:])):
        raise Hold('order or separation')

def numeric(d,kind,target,unit,value,steps,r,key=None,mistakes=()):
    y=rounded(value)
    # Factor errors stay attached to their original explanation after sorting.
    factors=[(2,'結果を二重に数えた。'),(.5,'不要な 1/2 を掛けた。'),
             (1.4142135623730951,'実効値に不要な √2 を掛けた。'),(1.7320508075688772,'不要な √3 倍をした。'),(10,'十進換算で一桁大きくした。'),(.1,'十進換算で一桁小さくした。'),
             (3,'不要な3倍をした。'),(1/3,'不要な3等分をした。'),
             (100,'百分率の換算を一度余分に掛けた。'),(.01,'百分率としてさらに100で割った。')]
    r.shuffle(factors)
    pool=[(y,'正しい。'+steps)]
    for z,why in list(mistakes)+[(value*f,m) for f,m in factors]:
        try:v=rounded(z)
        except Hold:continue
        if unit=='%' and not 0<v<=100:continue
        if any(abs(v-x)<max(D('.04'),max(abs(v),abs(x))*D('.006')) for x,_ in pool):continue
        if key and sum((x<y)==(v<y) for x,_ in pool if x!=y)>=(key-1 if v<y else 5-key):continue
        pool.append((v,why))
        if len(pool)==5:break
    pool.sort()
    order([x for x,_ in pool])
    prompt=target+'を小数第2位まで求めよ（第3位を四捨五入）。'
    return dict(kind=kind,givens=d,stem=prompt,unit=unit,choices=[f'{x:.2f} {unit}' for x,_ in pool],
                answer=1+next(i for i,(x,_) in enumerate(pool) if x==y),reasons=[m for _,m in pool],
                explanation=steps+f' よって {y:.2f} {unit}。',marks=5)

def check(q,v,unit):
    if any(not re.fullmatch(r'-?\d+\.\d{2} '+re.escape(unit),x) for x in q['choices']):raise Hold('unit')
    vals=[D(x.split()[0]) for x in q['choices']]
    order(vals)
    if vals[q['answer']-1]!=rounded(v):raise Hold('independent')
    if q['reasons'][q['answer']-1]!='正しい。'+q['explanation'].split(' よって ')[0]:raise Hold('reason')

def render(context,params):
    return context+' '+'、'.join(f'{k} = {v}' for k,v in params.items())+'。'

def read_display(stem):
    return [float(x) for x in re.findall(r' = (-?\d+(?:\.\d+)?)',stem)]

def linked(row,verify):
    d=read_display(row['stem'])
    answers=verify(row['family'],d)
    if len(answers)!=len(row['parts']):raise Hold('arity')
    for i,(q,(y,u)) in enumerate(zip(row['parts'],answers)):
        if d!=q['givens']:raise Hold('givens')
        check(q,y,u)
        if i and ('(a)' not in q['stem'] or re.search(r'\d',q['stem'].split('を小数')[0])):
            raise Hold('leak')
