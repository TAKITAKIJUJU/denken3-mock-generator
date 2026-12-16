from math import sqrt
from .quality import numeric,render
MODELS=['electron','coulomb','reactor']

def single(f,r,k):
    x=r.choice([3,5,7])
    y=r.choice([8,9,12])
    if f=='electron':
        p={'加速電圧〔V〕':y*10,'電荷質量比の絶対値〔C/kg〕':176000000000}
        s='真空中で静止していた電子を電場で加速する。相対論的効果を無視する。'
        args=('加速後の速さ','km/s',sqrt(2*176e9*y*10)/1000,
        f'電気力の仕事が運動エネルギーになる。eV = mv²/2 から v² = 2(e/m)V。正の平方根を取り √(2×1.76×10¹¹×{y*10}) m/s。1000で割って km/s とする。')
    elif f=='coulomb':
        p={'第一電荷〔μC〕':x,'第二電荷〔μC〕':y,'距離〔cm〕':x*10,'比例定数〔N m²/C²〕':9000000000}
        s='真空中に二つの点電荷を置く。'
        args=('電荷間に働く力の大きさ','N',.009*x*y/(x/10)**2,
        f'クーロン力は距離の二乗に反比例する。電荷はともに百万分の一倍して C に、距離は {x*10}/100 m に換算する。F = 9×10⁹×{x}×{y}×10⁻¹²/({x*10}/100)² N。')
    else:
        p={'熱出力〔MW〕':y*200,'発電端熱効率〔%〕':33,'所内率〔%〕':x}
        s='原子力発電所が一定出力で運転する。所内率は発電端出力を基準とする。'
        args=('送電端出力','MW',y*200*.33*(1-x/100),f'熱出力に効率を掛けると発電端は {y*200}×33/100 MW。送電端は所内消費分を引くのでこれに (100−{x})/100 を掛ける。')
    return dict(family=f,stem=render(s,p),parts=[numeric(list(p.values()),f,*args,r,k)])

def verify(f,d):
    if f=='electron':
        u,j=d
        return [(sqrt(u/(.5/j)*1e-6),'km/s')]
    if f=='reactor':
        p,e,a=d
        return [(p-(p*(100-e)/100+p*e*a/10000),'MW')]
    x,y,l,k=d
    field=k*x/100/l**2
    return [(field*y*1e-6,'N')]
