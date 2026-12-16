import math
from ..quality import numeric,linked,render
from ..verify import Hold
from .verify import compute

GROUPS=[('thevenin','bridge','parallel_dc'),('capacitors','dielectric'),('magnet','force','induction'),
        ('series','rl','rc','parallel_ac','resonance'),('star','delta','yd'),('shunt','multiplier','meters','invert','noninvert')]
def recipe(f,r):
    c=r.choice
    u=c([24,36,48,60,72]);a=c([6,8,10,12,15]);b=c([18,20,24,30,36]);n=c([3,4,5,6])
    tasks=[]
    def ask(target,unit,y,solution,*errors):
        if tasks:target='(a) の結果を用いて、'+target
        tasks.append((target,unit,y,solution,errors))
    if f=='thevenin':
        intro='理想直流電源に抵抗 R と S を順に直列接続し、S の両端を出力端子とする。'
        params={'電源〔V〕':u,'R〔Ω〕':a,'S〔Ω〕':b}
        v=u*b/(a+b);t=a*b/(a+b)
        ask('外部負荷を外したときの端子電圧','V',v,f'同じ電流が流れるので I = E/(R+S) = {u}/({a}+{b}) A。端子は S の両端だから V = IS = {u} × {b}/({a}+{b}) V。',(u-v,'R 側の電圧を求めた。'),(u,'分圧を無視した。'))
        ask('端子に接続した可変抵抗に供給できる最大電力','W',v*v/(4*t),f'電圧源を短絡すると R と S は並列。1/r = 1/R + 1/S = (R+S)/(RS)、よって r = {a} × {b}/({a}+{b}) Ω。負荷が r のとき整合し電圧は V/2。P = (V/2)²/r = V²/(4r)。V は開放時の分圧式で代入する。',(v*v/t,'開放電圧がそのまま加わるとした。'))
    elif f=='bridge':
        intro='直流ブリッジの左枝は上から A、B、右枝は上から C、未知抵抗 X。上下に電源をつなぐと両中点間の電流は零であった。'
        params={'A〔Ω〕':a,'B〔Ω〕':b,'C〔Ω〕':u}
        ask('抵抗 X','Ω',b*u/a,f'中点は等電位なので分圧比 B/(A+B) = X/(C+X)。分母を払うと BC + BX = AX + BX。両辺から BX を引き、A で割ると X = BC/A = {b} × {u}/{a} Ω。',(a*u/b,'分圧比を逆にした。'))
    elif f=='parallel_dc':
        intro='二つの抵抗 A、B を並列にした回路に直流を流す。'
        params={'全電流〔A〕':n,'A〔Ω〕':a,'B〔Ω〕':b}
        ask('A の枝電流','A',n*b/(a+b),f'電圧が等しいので A I₁ = B I₂。I₂ = I − I₁ を入れて (A+B)I₁ = BI。I₁ = {b} × {n}/({a}+{b}) A。',(n*a/(a+b),'B の電流を求めた。'))
    elif f=='capacitors':
        intro='未充電の理想コンデンサ A、B を直列にし、直流電源で十分に充電した。'
        params={'A〔μF〕':a,'B〔μF〕':b,'電源〔V〕':u}
        ce=a*b/(a+b);v=ce*u/a
        ask('A の端子電圧','V',v,f'直列では電荷 Q が共通。1/C = 1/A + 1/B = (A+B)/(AB)。逆数をとり C = AB/(A+B)。Q = CU より Vₐ = Q/A = BU/(A+B) = {b} × {u}/({a}+{b}) V。',(u-v,'容量に比例するとした。'))
        ask('両コンデンサに蓄えられたエネルギーの合計','μJ',ce*u*u/2,f'Q = A Vₐ。充電時の平均電圧は U/2 なので W = QU/2 = A Vₐ U/2。Vₐ に BU/(A+B) を代入して {a} × {b} × {u}² / (2 × ({a}+{b}))。μF × V² は μJ。')
    elif f=='dielectric':
        intro='平行板の間が真空であるコンデンサの極板間隔を元の n 倍にし、すき間全体に誘電体を入れた。電源につないだままとし、端効果を無視する。'
        params={'初期容量〔μF〕':a,'一定電圧〔V〕':u,'比誘電率':b,'n':n}
        ask('変更後の静電エネルギー','μJ',a*b*u*u/(2*n),f'C = εS/d より誘電率で {b} 倍、距離で 1/{n} 倍。電圧一定なので W = CV²/2 = {a} × {b} × {u}² / (2 × {n}) μJ。',(a*b*u*u/2,'間隔変化を無視した。'))
    elif f=='magnet':
        intro='線形な閉磁路に巻いたコイルに直流を流す。漏れ磁束と残留磁気は無視する。'
        params={'巻数':b*10,'電流〔A〕':n,'磁気抵抗〔kA/Wb〕':a*100}
        phi=b*10*n/(a*100)
        ask('磁束','mWb',phi,f'電気回路の電圧に相当する起磁力は NI = {b*10} × {n} A。磁束は起磁力を磁気抵抗で割る。{b*10*n}/({a*100} × 1000) Wb。mWb に直すために1000倍する。')
        ask('蓄積磁気エネルギー','mJ',b*10*phi*n/2,f'鎖交磁束 NΦ = LI。両辺を I で割り L = NΦ/I。W = LI²/2 に入れると W = NΦI/2 = {b*10} × Φ × {n}/2。Φ を mWb とすれば mJ。')
    elif f=='force':
        intro='一様磁界に直角な直線導体に電流を流した。'
        params={'磁束密度〔T〕':a/20,'磁界内長さ〔cm〕':b,'電磁力〔N〕':n}
        ask('電流の大きさ','A',100*n/(a/20*b),f'直角だから F = BIl。l = {b}/100 m。両辺を Bl で割り I = F/(Bl) = {n}/({a/20} × {b}/100) A。')
    elif f=='induction':
        intro='コイルの各巻線を貫く同方向の磁束が一定の割合で増加した。'
        params={'巻数':u,'初期磁束〔mWb〕':a,'終期磁束〔mWb〕':b,'時間〔ms〕':n*10}
        ask('誘導起電力の大きさ','V',u*(b-a)/(n*10),f'ファラデーの法則より絶対値は N|ΔΦ|/Δt。磁束変化は {b} − {a} mWb。mWb/ms = Wb/s = V だから {u} × ({b} − {a})/{n*10} V。',(u*b/(n*10),'初期磁束を引いていない。'))
    elif f=='series':
        intro='抵抗、理想コイル、理想コンデンサを直列にし、正弦波電源を接続した。電圧は実効値。'
        params={'電圧〔V〕':u,'R〔Ω〕':a,'周波数〔Hz〕':50,'L〔mH〕':b*5,'C〔μF〕':n*10}
        xl=100*math.pi*b*5/1000
        xc=1e6/(100*math.pi*n*10)
        i=u/math.hypot(a,xl-xc)
        ask('電流実効値','A',i,f'角周波数は 2π × 50 = 100π。mH を H に、μF を F に直す。Xₗ = 100π × {b*5}/1000、X_C = 10⁶/(100π × {n*10})。コイルは +jXₗ、コンデンサは −jX_C。Z = {a} + j(Xₗ − X_C) Ω。実部と虚部は直交するので |Z| = √({a}² + (Xₗ − X_C)²)。電圧を |Z| で割り I = {u}/|Z| A。',(u/math.hypot(a,xl+xc),'リアクタンスを足した。'),(u/a,'虚部を無視した。'))
        ask('有効電力','W',i*i*a,f'電力を消費するのは抵抗だけ。P = I²R。I の分数式を二乗すると P = {u}² × {a}/({a}² + (Xₗ − X_C)²) W。')
    elif f in ('rl','rc','parallel_ac'):
        freq=c([50,60])
        intro='正弦波電源に抵抗と理想'+('コイル' if f=='rl' else 'コンデンサ')+'を'+('並列' if f=='parallel_ac' else '直列')+'に接続した。'
        if f=="rl":b*=5
        params={'電圧実効値〔V〕':u,'R〔Ω〕':a,'周波数〔Hz〕':freq,('L〔mH〕' if f=='rl' else 'C〔μF〕'):b*5}
        x=2*math.pi*freq*b*5/1000 if f=='rl' else 1e6/(2*math.pi*freq*b*5)
        step=f'ω = 2π × {freq}。'+(f'X = ωL = ω × {b*5}/1000 Ω。' if f=='rl' else f'X = 1/(ωC) = 10⁶/(ω × {b*5}) Ω。')
        if f=='rl':ask('力率の大きさ','%',100*a/math.hypot(a,x),step+f'Z = R + jX。インピーダンス三角形の隣辺が R なので cosθ = R/|Z| = {a}/√({a}² + X²)。100倍して百分率にする。')
        elif f=='rc':ask('無効電力（遅れを正とする）','var',-u*u*x/(a*a+x*x),step+f'Z = R − jX。|I|² = V²/|Z|² = {u}²/({a}² + X²)。容量性なので Q = −X|I|² var。',(u*u*x/(a*a+x*x),'容量性の符号が逆。'))
        else:ask('合成インピーダンスの大きさ','Ω',1/math.hypot(1/a,1/x),step+f'並列は電流を足す。I/V = 1/R + 1/(−jX) = 1/R + j/X。絶対値を取り、逆数に戻すと |Z| = 1/√((1/{a})² + (1/X)²) Ω。')
    elif f=='resonance':
        intro='抵抗と理想コイルと理想コンデンサの直列回路が共振している。電圧は実効値。'
        params={'電源〔V〕':u,'抵抗〔Ω〕':a,'L〔mH〕':b,'コイル電圧〔V〕':u*n}
        ask('共振周波数','Hz',a*n*1000/(2*math.pi*b),f'共振で虚部が消えるから I = {u}/{a} A。コイル電圧は 2πfLI。両辺を 2πLI で割って f = {u*n}/(2π × {b}/1000 × ({u}/{a})) Hz。')
    elif f=='star':
        intro='平衡三相の各相に抵抗と誘導リアクタンスの直列負荷を置き、Y結線した。'
        params={'線間電圧〔V〕':u*5,'一相の抵抗〔Ω〕':a,'一相のリアクタンス〔Ω〕':b}
        i=u*5/math.sqrt(3)/math.hypot(a,b)
        ask('線電流実効値','A',i,f'Yでは線間電圧 = √3 × 相電圧。両辺を √3 で割り相電圧は {u*5}/√3 V。Z = {a} + j{b} Ω、|Z| = √({a}² + {b}²)。線電流は相電流と同じなので {u*5}/(√3 × |Z|) A。',(i*math.sqrt(3),'線間電圧をそのまま使った。'))
        ask('三相の有効電力','W',3*i*i*a,f'一相の消費電力は I²R。三相分は 3I²R。I² = {u*5}²/(3 × ({a}² + {b}²)) を代入し、3 を約分して {u*5}² × {a}/({a}² + {b}²) W。')
    elif f=='delta':
        intro='同じ抵抗三つを Δ 結線した平衡三相負荷。'
        params={'線間電圧実効値〔V〕':u*5,'各抵抗〔Ω〕':a}
        ask('線電流実効値','A',math.sqrt(3)*u*5/a,f'Δでは各抵抗に線間電圧がかかる。相電流は {u*5}/{a} A。線電流は120°ずれた二相の差。大きさは √(2 − 2cos120°) = √3 倍なので √3 × {u*5}/{a} A。',(u*5/a,'相電流で止めた。'))
    elif f=='yd':
        intro='平衡三相の純抵抗 Y 負荷を等価な Δ 負荷に置き換える。'
        params={'線間電圧〔V〕':u*5,'線電流〔A〕':n}
        ask('Δ の一辺の抵抗','Ω',math.sqrt(3)*u*5/n,f'Y の相電圧は {u*5}/√3 V。相電流は {n} A。Rᵧ = {u*5}/(√3 × {n})。端子間で 2Rᵧ = 2RΔ/3 だから RΔ = 3Rᵧ = √3 × {u*5}/{n} Ω。')
    elif f=='meters':
        intro='平衡三相の遅れ負荷を二電力計法で測定した。'
        params={'大きい指示〔kW〕':b,'小さい指示〔kW〕':a}
        ask('三相有効電力','kW',a+b,f'二つの指示の代数和が三相有効電力。P = {b} + {a} kW。')
        ask('無効電力の大きさ','kvar',math.sqrt(3)*(b-a),f'小さい指示を W とすると大きい指示は P − W。指示差は P − 2W。指示差は線間電圧 × 線電流 × sinθ だから、三相無効電力は √3 × (P − 2 × {a}) kvar。')
    elif f in ('shunt','multiplier'):
        intro='可動コイル形の直流計器を用いる。'
        params={'内部抵抗〔Ω〕':u,'最大目盛電流〔mA〕':n}
        if f=='shunt':
            params['電流範囲の倍率']=a
            ask('並列分流器の抵抗','Ω',u/(a-1),f'分流器には全電流から計器電流を引いた ({a} − 1) × {n} mA が流れる。両端電圧が等しいから {n} × {u} = ({a} − 1) × {n} × R。両辺を ({a} − 1) × {n} で割り R = {u}/({a} − 1) Ω。')
        else:
            params['測定上限〔V〕']=b
            ask('直列倍率器の抵抗','Ω',b*1000/n-u,f'測定上限で最大目盛電流を流す。全抵抗は {b} V ÷ {n} mA = {b}/{n} kΩ。1000倍して Ω に直し、内部抵抗を引くと {b} × 1000/{n} − {u} Ω。')
    else:
        inv=f=='invert'
        intro=('理想反転増幅器で非反転端子は接地。' if inv else '理想非反転増幅器で R は反転端子と接地間。')+'負帰還が働き、飽和しない。'
        params={('入力抵抗 R〔kΩ〕' if inv else 'R〔kΩ〕'):a,'帰還抵抗〔kΩ〕':b,'入力〔V〕':n/10}
        gain=-b/a if inv else 1+b/a
        ask('符号付き電圧利得','倍',gain,(f'仮想接地により Vi/{a} = −Vo/{b}。両辺に {b}/Vi を掛け Vo/Vi = −{b}/{a}。' if inv else f'帰還分圧により Vi = Vo × {a}/({a}+{b})。両辺を Vi で割って逆数を掛けると Vo/Vi = ({a}+{b})/{a}。')+'kΩ 同士なので単位は消える。',(-gain,'符号を反転した。'))
        ask('出力電圧','V',gain*n/10,f'電圧利得 A = Vo/Vi の両辺に Vi を掛ける。Vo = A × {n/10} V。A は丸め前の分数で代入する。')
    return intro,params,tasks

def block(f,r,positions):
    for _ in range(60):
        intro,p,tasks=recipe(f,r)
        try:
            row=dict(family=f,stem=render(intro,p),parts=[numeric(list(p.values()),f,t,u,v,s,r,k,m) for (t,u,v,s,m),k in zip(tasks,positions,strict=True)])
            linked(row,compute)
            return row
        except Hold:continue
    raise Hold(f)
