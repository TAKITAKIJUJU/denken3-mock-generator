"""Seeded single-step and inverse exercises. Display inputs are the sole givens."""
import math, random, secrets
from tools.specialist.balanced import load
from tools.specialist.generators.verify import Hold, certify

KINDS=['hydro','flow','drop','loss','efficiency','parallel','current','iron']
def draw(kind,r):
    c=r.choice
    if kind in ('hydro','flow'):
        h,e,g=c([40,60,75,90,120,150]),c([80,85,90]),c([90,95,96])
        q=c([4,6,8,10,12,15])
        return [h,e,g,q if kind=='hydro' else c([1800,2400,3000,4500,6000])]
    if kind in ('loss','drop'):
        return [c([60,80,100,120,150]),c([60,80]),c([0.12,0.18,0.24,0.3]),c([0.1,0.16,0.2,0.25])]
    if kind=='wind':
        return [c([40,50,60,80]),c([8,10,12]),c([30,35,40,45]),c([90,95])]
    if kind=='current':
        return [c([3,6,9,12]),c([0.1,0.2,0.25,0.4])]
    if kind=='iron':
        return [c([300,400,500]),c([60,80]),c([80,90]),c([97,98]),c([2,3,4])]
    if kind=='efficiency':
        return [c([200,300,500,750]),c([50,60,75,80]),c([80,90]),c([0.6,0.8,1.2]),c([2,3,4,5])]
    if kind=='parallel':
        return [c([200,300,400]),c([300,500,600]),c([3,4,5]),c([4,5,6]),c([180,240,300,330])]
    raise ValueError(kind)

def solve(k,d):
    if k in ('hydro','flow'):
        h,t,g,x=d
        factor=9.8*h*t*g/10000
        inv=k=='flow'
        y=x/factor if inv else x*factor
        stem=f'有効落差 {h} m、水車効率 {t} %、発電機効率 {g} % の水力発電所で、重力加速度は 9.8 m/s²、水の密度は 1000 kg/m³ とする。'
        stem+=f'発電機の電気出力が {x} kW のとき、使用水量' if inv else f'使用水量が {x} m³/s のとき、発電機の電気出力'
        steps=f'水の位置エネルギーのうち、二つの効率を順に掛けた分が電気になる。P〔kW〕= 9.8QHηtηg。流量 1 m³/s 当たり 9.8 × {h} × {t/100} × {g/100} = {factor:.6g} kW。'
        steps+=f'したがって {x} '+('÷' if inv else '×')+f' {factor:.6g}。'
        return stem,'m³/s' if inv else 'kW',steps,y,[(y*(g/100 if inv else 100/g),'発電機効率を省いた。'),(y*(t/100 if inv else 100/t),'水車効率を省いた。'),(y*(t*g/10000 if inv else 10000/(t*g)),'損失を両方とも無視した。'),(y*10,'小数点が一桁ずれている。')]
    if k in ('drop','loss'):
        i,p,r,x=d
        a=load(line_v=6600,watts=10000,pf_percent=p,direction='lag')
        co,si=float(a.watts/a.va),float(a.vars/a.va)
        stem=f'平衡三相3線式の短距離線路で、受電端の線電流は {i} A、負荷力率は遅れ {p} %、電線1条の抵抗は {r} Ω、リアクタンスは {x} Ω である。充電電流を無視する。'
        if k=='loss':
            y=3*i*i*r/1000
            return stem+'三相合計の抵抗損','kW',f'1条の発熱は I²R。3条に同じ電流が流れるので 3 × {i}² × {r} / 1000 kW。無効電流も発熱に寄与する。',y,[(y/3,'1条だけを数えた。'),(y*co**2,'有効分電流だけを使った。'),(y*2/3,'往復2線とした。'),(y*math.hypot(r,x)/r,'抵抗に代えてインピーダンスの大きさを使った。')]
        y=math.sqrt(3)*i*(r*co+x*si)
        return stem+'受電端相電圧と同相の降下成分だけを用いた線間電圧降下の近似値','V',f'遅れなので抵抗分とリアクタンス分を加える。sinθ = √(1 − {co}²) = {si}。相から線間へ換算し、√3 × {i} × ({r} × {co} + {x} × {si})。',y,[(y/math.sqrt(3),'線間への √3 倍が抜けた。'),(math.sqrt(3)*i*(r*si+x*co),'正弦と余弦が逆。'),(math.sqrt(3)*i*r*co,'リアクタンス分を無視した。'),(math.sqrt(3)*i*math.hypot(r,x),'同相成分でなく電圧差ベクトルの大きさを用いた。')]
    if k=='wind':
        diameter,v,cp,e=d
        power=0.5*1.2*math.pi*(diameter/2)**2*v**3/1000
        y=power*cp*e/10000
        return f'水平軸風車のロータ直径 {diameter} m、風速 {v} m/s、パワー係数 {cp} %、発電機効率 {e} % とする。空気密度は 1.2 kg/m³ で、伝達損失は無視する。発電機出力','kW',f'毎秒通過する空気の質量に単位質量の運動エネルギーを掛ける。風の動力は 1.2 × π × ({diameter}/2)² × {v}³ / 2000 kW。電気出力はこの値の {cp/100} × {e/100} 倍。',y,[(power,'風の動力をそのまま使った。'),(y*100/e,'発電機効率を無視した。'),(4*y,'直径を半径とした。'),(y/v,'空気の質量流量に風速を掛け忘れた。')]
    if k=='current':
        w,r=d
        y=math.sqrt(w*1000/(3*r))
        return f'平衡三相3線式の送電線で、1条の抵抗は {r} Ω、3条合計の抵抗損は {w} kW である。線電流の実効値','A',f'各線の損失は等しい。1条当たりの損失を抵抗で割れば電流の二乗になるので、√({w} × 1000 / (3 × {r}))。',y,[(y*math.sqrt(3),'損失を3で割っていない。'),(y/math.sqrt(1000),'kW を W に換算していない。'),(y*math.sqrt(1.5),'2線分として計算した。'),(y/math.sqrt(3),'線電流をさらに √3 で割った。')]
    if k=='iron':
        s,l,p,e,c=d
        w=s*l*p/10000
        loss=w*(100-e)/e
        copper=c*(l/100)**2
        y=loss-copper
        if y<=0 or loss<=c:raise Hold()
        return f'定格 {s} kVA の変圧器を定格電圧、負荷率 {l} %、力率 {p} % で運転し効率が {e} % であった。全負荷銅損は {c} kW で損失は鉄損と銅損だけとする。鉄損','kW',f'有効出力は {s} × {l/100} × {p/100} = {w:g} kW。入力は出力を効率で割る。入力から出力と実際の銅損を引き、{w:g} / {e/100} − {w:g} − {c} × {l/100}²。',y,[(loss,'銅損を引いていない。'),(loss-c,'全負荷銅損を引いた。'),(loss-c*l/100,'銅損を負荷率に比例させた。'),(loss*100/p-copper,'皮相電力を出力とした。')]
    if k=='efficiency':
        s,l,p,f,c=d
        w=s*l*p/10000
        def eta(v,loss):return 100*v/(v+loss)
        loss=f+c*(l/100)**2
        return f'定格 {s} kVA の変圧器を定格電圧、負荷率 {l} %、力率 {p} % で運転する。鉄損は一定で {f} kW、全負荷銅損は {c} kW、他の損失は無視する。効率','%',f'有効出力 P = {s} × {l/100} × {p/100} = {w:g} kW。銅損は電流の二乗に比例し、全損失は {f} + {c} × {l/100}² = {loss:g} kW。効率は 100P / (P + 全損失)。',eta(w,loss),[(eta(w,f+c),'全負荷銅損を使った。'),(eta(w,f+c*l/100),'銅損を電流に比例させた。'),(eta(w,loss-f),'鉄損を落とした。'),(eta(s*l/100,loss),'皮相電力を出力とした。')]
    s,t,a,b,w=d
    if a==b or s==t:raise Hold()
    y=w*(s/a)/(s/a+t/b)
    if y>s or w-y>t:raise Hold()
    return f'定格電圧、変圧比、極性が同じ単相変圧器 A（{s} kVA）と B（{t} kVA）を並列運転する。各自己容量基準の百分率インピーダンスは順に {a} %、{b} % で、インピーダンス角は等しい。励磁電流を無視する。合計 {w} kVA の負荷のうち A の分担容量','kVA',f'共通端子間の電圧降下が等しいので電流は実インピーダンスに反比例する。同電圧なら実インピーダンスは百分率を定格容量で割った値に比例。A の分担は {w} × ({s}/{a}) / ({s}/{a} + {t}/{b})。',y,[(w-y,'B の分担を求めた。'),(w*s/(s+t),'容量比だけで分けた。'),(w*b/(a+b),'自己容量の違いを無視した。'),(w/2,'均等分担とした。')]

def generate(kind,seed=None,blocked=(),fixed=None):
    seed=secrets.randbits(63) if seed is None else seed
    r=random.Random(seed)
    for _ in range(1 if fixed is not None else 100):
        try:
            d=fixed if fixed is not None else draw(kind,r)
            stem,u,why,y,wrong=solve(kind,d)
            options=[(y,'正しい。'+why)]+wrong
            if any(abs((v*100)%1-.5)<1e-8 for v,_ in options):continue
            options.sort(key=lambda x:x[0])
            labels=[f'{v:.2f} {u}' for v,_ in options]
            q=dict(kind=kind,seed=seed,givens=d,stem=stem+'を小数第2位まで求めよ（第3位を四捨五入）。',choices=labels,
                   answer=labels.index(f'{y:.2f} {u}')+1,explanation=why+f' よって {y:.2f} {u}。',reasons=[m for _,m in options])
            if q['stem'] in blocked:continue
            certify(q)
            return q
        except Hold:continue
    raise Hold('no certified variant')
