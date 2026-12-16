"""Two-stage original circuits and plant models. Inputs are visible quantities."""
from math import sqrt, exp
from .quality import linked, numeric, render, Hold

POWER = 'fault sag feeder pump heat dispatch'.split()
THEORY = 'sources share decay watts cascade tuned'.split()

def recipe(f,r):
    c=r.choice
    a,b,h=c([4,6,8]),c([10,12,15]),c([18,24,36])
    if f=='fault':
        s,t,z,v=c([240,360,480]),c([12,16,24]),a,c([6.6,11])
        p=t/(t/s+z/100)
        return ('電源と変圧器のリアクタンスだけを考える。二次母線で三相短絡した。故障直前は定格電圧とする。',
         {'電源短絡容量〔MVA〕':s,'変圧器容量〔MVA〕':t,'自己容量基準のリアクタンス〔%〕':z,'二次線間電圧〔kV〕':v},
         ('母線の短絡容量','MVA',p,f'直列なので同一容量基準で加える。電源は {t}/{s} pu、変圧器は {z}/100 pu。短絡容量は基準容量を合成値で割り、{t}/({t}/{s}+{z}/100) MVA。',s,'変圧器を無視した。'),
         ('短絡電流の実効値','kA',p/(sqrt(3)*v),f'三相の短絡容量 S = √3 VI から両辺を √3 V で割る。I = S/(√3 × {v})。MVA÷kV は kA。',p/v,'相と線間の換算を忘れた。'))
    if f=='sag':
        l,w,t=c([280,320,360]),b,c([11,13,16])
        d=w*l*l/(8000*t)
        return ('同じ高さの支持点間で、電線の形を放物線とし、水平距離当たりの荷重は一様とする。実長の補正はたるみの二乗の項までとする。',
        {'径間〔m〕':l,'単位荷重〔N/m〕':w,'水平張力〔kN〕':t},
        ('中央のたるみ','m',d,f'荷重と張力の単位を N にそろえる。放物線の中央たるみ D = wL²/(8T) = {w}×{l}²/(8×{t}×1000) m。',2*d,'半径間の荷重を端部に集中させた。'),
        ('実長が径間を超える分','cm',800*d*d/(3*l),f'傾きの二乗の平均は (4D/{l})²/3。長さの増分は径間×平均/2 なので 8D²/(3×{l}) m。cm へは100倍する。',800*d*d/l,'傾きの最大値を全区間に使った。'))
    if f=='feeder':
        i,j,u,v=a*10,b*4,a/100,b/100
        d=sqrt(3)*((i+j)*u+j*v)
        return ('平衡三相の放射状配電線で、中間点と末端に力率1の負荷がある。両電流は同相としリアクタンスを無視する。',
        {'中間負荷電流〔A〕':i,'末端負荷電流〔A〕':j,'上流一線抵抗〔Ω〕':u,'下流一線抵抗〔Ω〕':v},
        ('電源から末端までの線間電圧降下','V',d,f'上流では電流が合流し {i}+{j} A、下流では {j} A。各区間の IR を足して相電圧降下を求め、線間へ直すと √3×[({i}+{j})×{u}+{j}×{v}] V。',d/sqrt(3),'相電圧降下で止めた。'),
        ('末端線間電圧を一定に保ったまま中間負荷だけを切った場合の必要な送出線間電圧の低下幅','V',d-sqrt(3)*j*(u+v),f'切離し後は全区間に {j} A が流れる。もとの降下から新しい降下 √3×{j}×({u}+{v}) V を引く。',d,'末端負荷も切った。'))
    if f=='pump':
        p,e,x,y=h,c([78,83,87]),c([88,92,94]),c([84,89,91])
        w=p*a*e/100
        return ('揚水発電所でくみ上げた水を全て発電に使う。揚水効率は受電から上池の位置エネルギーまで、水路効率は上池から水車入口まで、発電効率はそこから発電端までとする。',
        {'揚水入力〔MW〕':p,'揚水時間〔h〕':a,'揚水効率〔%〕':e,'水路効率〔%〕':x,'発電効率〔%〕':y,'発電出力〔MW〕':b},
        ('蓄えた位置エネルギー','MWh',w,f'入力電力量は {p}×{a} MWh。蓄えられる割合は {e}/100 なので {p}×{a}×{e}/100 MWh。',p*a,'揚水損失を落とした。'),
        ('一定出力で発電できる時間','h',w*x*y/10000/b,f'蓄積量を W とすれば発電電力量は W×({x}/100)×({y}/100) MWh。時間は電力量÷出力なのでこれを {b} MW で割る。',w*y/100/b,'水路損失を落とした。'))
    if f=='heat':
        p,e,s,k=b*10,c([38,41,43]),a,h
        q=p/(1-s/100)/(e/100)
        return ('汽力発電所の所内率は発電端出力に対する割合である。運転状態は一定とする。',
        {'送電端出力〔MW〕':p,'発電端熱効率〔%〕':e,'所内率〔%〕':s,'発熱量〔MJ/kg〕':k,'運転時間〔h〕':b},
        ('燃料からの熱入力','MW',q,f'発電端は送電端を残存率で割り {p}/(1−{s}/100) MW。さらに熱効率で割るので {p}/[(1−{s}/100)×({e}/100)] MW。',p*100/e,'所内電力を無視した。'),
        ('運転中の燃料消費量','t',q*3.6*b/k,f'熱入力 Q MW は毎秒 Q MJ。総熱量 Q×3600×{b} MJ を {k} MJ/kg で割り、さらに1000で割って t に直す。',q*3.6/k,'毎時消費量で止めた。'))
    if f=='dispatch':
        s,p,k=b*100,a*100,c([64,68,72])
        # Maintain an overloaded initial state and a feasible lagging target.
        p=s*0.84
        q=p*sqrt(10000-k*k)/k
        rem=sqrt(s*s-p*p)
        return ('変圧器に遅れ負荷を接続したところ過負荷となった。有効電力と電圧は一定で、並列コンデンサの容量は連続的に選べる。',
        {'定格容量〔kVA〕':s,'負荷電力〔kW〕':int(p),'力率〔%〕':k},
        ('補償前の負荷無効電力','kvar',q,f'cosθ = {k}/100。sinθ = √(1−cos²θ) なので tanθ = √(10000−{k}²)/{k}。Q = P tanθ = {int(p)}×√(10000−{k}²)/{k} kvar。',p*100/k,'皮相電力を求めた。'),
        ('過負荷を解消する最小補償容量','kvar',q-rem,f'定格限界で S² = P² + Q残²。遅れ側の許容値は √({s}²−{int(p)}²) kvar。補償前の無効電力からこの許容値を引く。',q,'力率を1まで改善した。'))
    if f=='sources':
        v=(h*b+12*a)/(a+b)
        t=a*b/(a+b)
        return ('直流電源二つの負極を共通にし、各正極からそれぞれ直列抵抗を通じて同じ端子に接続する。内部抵抗は無視する。',
        {'第一起電力〔V〕':h,'第一抵抗〔Ω〕':a,'第二起電力〔V〕':12,'第二抵抗〔Ω〕':b,'負荷抵抗〔Ω〕':a+b},
        ('共通負極を基準とする端子の開放電圧','V',v,f'重ね合わせで片方ずつ電圧源を短絡する。第一の分圧は {h}×{b}/({a}+{b}) V、第二は 12×{a}/({a}+{b}) V。同極性なので和を取る。',h+12,'電源を直列とした。'),
        ('端子と共通負極の間に負荷を接続したときの負荷電流','A',v/(t+a+b),f'両電源を短絡すると抵抗は並列。1/R = 1/{a}+1/{b} = ({a}+{b})/({a}×{b})。逆数を取り R = {a}×{b}/({a}+{b}) Ω。開放電圧を R+{a+b} Ω で割る。',v/(a+b),'等価抵抗を無視した。'))
    if f=='share':
        t=a*b/(a+b)
        v=h*t/(t+a)
        return ('初め無電荷のコンデンサ A、B の直列回路を直流電源で十分充電して電源を外し、両端に無電荷の C を並列接続する。中点は孤立し、過渡現象は収まった。',
        {'A〔μF〕':a,'B〔μF〕':b,'C〔μF〕':a,'電源電圧〔V〕':h},
        ('接続後の C の端子電圧','V',v,f'直列合成容量を K とすると 1/K = 1/{a}+1/{b} = ({a}+{b})/({a}×{b})。よって K = {a}×{b}/({a}+{b}) μF。電荷保存から K×{h} = (K+{a})V。両辺を K+{a} で割り V = K×{h}/(K+{a}) V。',h/2,'直列合成容量と C が等しいとした。'),
        ('接続後に全体に蓄えられたエネルギー','μJ',(t+a)*v*v/2,f'同電圧の並列枝は容量を加える。電圧を V、直列合成容量を K として (K+{a})V²/2。μF×V² は μJ。',t*h*h/2,'接続前のエネルギーを用いた。'))
    if f=='decay':
        t=a*b
        v=h*exp(-100/t)
        return ('充電済みコンデンサに時刻零で抵抗だけを接続して放電させる。漏れは無視する。',
        {'初期電圧〔V〕':h,'抵抗〔kΩ〕':a,'容量〔μF〕':b,'経過時間〔ms〕':100},
        ('指定時間後の端子電圧','V',v,f'放電では電圧が指数関数的に減る。時定数 RC = {a}×{b} = {t} ms（kΩ×μF は ms）。V = {h} exp(−100/{t}) V。',h-v,'減少量を求めた。'),
        ('その時点までに抵抗で消費されたエネルギー','μJ',b*(h*h-v*v)/2,f'初期と残存の静電エネルギーの差を取る。{b}×{h}²/2 − {b}×V²/2 = {b}×({h}²−V²)/2。μF×V² は μJ。',b*v*v/2,'残存量を答えた。'))
    if f=='watts':
        u=h*10
        i=u/sqrt(a*a+b*b)
        q=3*i*i*b
        return ('平衡三相の各辺に同一の抵抗とコイルの直列回路を置き、Δ結線とする。二電力計法で測定する。',
        {'線間電圧〔V〕':u,'各辺の抵抗〔Ω〕':a,'各辺のリアクタンス〔Ω〕':b},
        ('線電流の実効値','A',sqrt(3)*i,f'Z = {a}+j{b} Ω。Z と共役の積は {a}²+{b}² なので |Z| = √({a}²+{b}²) Ω。Δでは相電圧は線間電圧に等しく、相電流は {u}/|Z| A。線電流は相電流のベクトル差で √3×{u}/|Z| A。',i,'相電流で止めた。'),
        ('符号を含む両電力計の指示の差の絶対値','W',q/sqrt(3),f'線電流 I から相電流は I/√3。無効電力 Q = 3×(I/√3)²×{b} = I²×{b} var。二電力計の差の絶対値を D とすると Q = √3 D より D = Q/√3 W。',q,'無効電力をそのまま用いた。'))
    if f=='cascade':
        x=c([80,120,160])
        g=b/a*(1+h/b)
        return ('理想反転増幅器の出力を理想非反転増幅器に直結する。いずれも抵抗による負帰還で飽和しない。',
        {'初段入力抵抗〔kΩ〕':a,'初段帰還抵抗〔kΩ〕':b,'次段接地抵抗〔kΩ〕':b,'次段帰還抵抗〔kΩ〕':h,'入力〔mV〕':x},
        ('総合電圧利得の絶対値','倍',g,f'初段は仮想接地から −{b}/{a} 倍。次段は帰還分圧比 {b}/({b}+{h}) の逆数で ({b}+{h})/{b} 倍。直結なので積の絶対値は ({b}+{h})/{a} 倍。',h/a,'次段を反転増幅とした。'),
        ('最終出力電圧の絶対値','V',g*x/1000,f'入力は {x}/1000 V。総合利得の絶対値を G とすれば G×{x}/1000 V。',x*b/a/1000,'初段の出力で止めた。'))
    if f=='tuned':
        w=100*b
        l=a/1000
        z=a*a+(w*l)**2
        cap=l/z*1e6
        return ('抵抗と理想コイルの直列枝に理想コンデンサを並列に接続し、正弦波電源から見た力率を1にする。',
        {'抵抗〔Ω〕':a,'インダクタンス〔mH〕':a,'角周波数〔rad/s〕':w,'電源実効値〔V〕':h},
        ('必要な静電容量','μF',cap,f'L = {a}/1000 H。共役を掛けて 1/(R+jωL) = (R−jωL)/(R²+ω²L²)。虚部を打ち消すので ωC = ωL/(R²+ω²L²)。ω で割り C = {l}/({a}²+({w}×{l})²) F。μF へは百万倍。',1e6/(w*w*l),'抵抗を無視した。'),
        ('調整後の電源電流','A',h*a/z,f'共振時は実部だけが残る。C = L/(R²+ω²L²) よりコンダクタンスは RC/L。C を F に戻し、電流は {h}×{a}×C/{l} A。',h/a,'直列共振として扱った。'))
    raise KeyError(f)

def verify(f,d):
    """Reconstruct by alternative networks, energy balances or inverse laws."""
    if f=='fault':
        s,t,z,v=d
        ohm=v*v/s+v*v*z/(100*t)
        i=(v/sqrt(3))/ohm
        return [(sqrt(3)*v*i,'MVA'),(i,'kA')]
    if f=='sag':
        l,w,t=d
        slope=(l/2*w)/(1000*t)
        return [(l*slope/4,'m'),(100*l*slope**2/6,'cm')]
    if f=='feeder':
        i,j,u,v=d
        return [(sqrt(3)*(i*u+j*(u+v)),'V'),(sqrt(3)*i*u,'V')]
    if f=='pump':
        p,t,e,x,y,b=d
        seconds=p*3600*t/(100/e)/(100/x)/(100/y)/b
        return [(seconds*b*10000/(x*y*3600),'MWh'),(seconds/3600,'h')]
    if f=='heat':
        p,e,s,k,b=d
        kg=p*3600*b/(k*e*(100-s)/10000)
        return [(kg*k/(3600*b),'MW'),(kg/1000,'t')]
    if f=='dispatch':
        s,p,k=d
        q=sqrt((100*p/k)**2-p*p)
        return [(q,'kvar'),((100*p/k-s)*(100*p/k+s)/(q+sqrt((s-p)*(s+p))),'kvar')]
    if f=='sources':
        u,a,v,b,t=d
        j=u/a+v/b
        return [(j/(1/a+1/b),'V'),(j/(1+t/a+t/b),'A')]
    if f=='share':
        a,b,c,h=d
        v=h/(1+c/a+c/b)
        q=(h-v)*a*b/(a+b)
        return [(q/c,'V'),((q*q/c+(v*a*b/(a+b))**2*(1/a+1/b))/2,'μJ')]
    if f=='decay':
        h,a,b,t=d
        i=h/a/exp(t/b/a)
        return [(a*i,'V'),((h/a-i)*(h/a+i)*a*a*b/2,'μJ')]
    if f=='watts':
        u,a,b=d
        j=u/sqrt(3)/(complex(a,b)/3)
        x=u*j*complex(sqrt(3)/2,.5)
        y=u*j*complex(sqrt(3)/2,-.5)
        return [(abs(j),'A'),(abs(x.real-y.real),'W')]
    if f=='cascade':
        a,b,c,h,x=d
        mid=x/a*b
        out=mid+mid/c*h
        return [(out/x,'倍'),(out/1000,'V')]
    a,l,w,h=d
    current=h/complex(a,w*l/1000)
    return [(-current.imag*1e6/h/w,'μF'),(current.real,'A')]

def block(f,r,positions=(None,None)):
    for _ in range(120):
        text,p,*tasks=recipe(f,r)
        try:
            parts=[]
            for i,(task,key) in enumerate(zip(tasks,positions)):
                name,u,y,s,z,m=task
                parts.append(numeric(list(p.values()),f,('(a) の結果を用いて求めた' if i else '')+name,u,y,s,r,key,[(z,m)]))
            row=dict(family=f,stem=render(text,p),parts=parts)
            linked(row,lambda k,d:verify(k,d)[:len(parts)])
            return row
        except Hold:continue
    raise Hold(f)
