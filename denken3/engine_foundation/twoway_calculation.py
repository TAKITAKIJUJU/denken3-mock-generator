"""Offline calculation pedagogy: authored routes evaluated from the current card.

Trusted arithmetic builders only. Never evaluate a stored answer or expression.
A missing route is not a license to present a paraphrase of the legacy steps.
"""
import re
import sympy as sp

from .practical_working import T, Term
from .bank_engineering import _rounded, _three, format_choice, too_close
from itertools import combinations


class Lesson:
    def __init__(self,look,rule,unit_tip,condition,trap,image):
        self.look,self.rule,self.unit_tip,self.condition,self.trap,self.image=look,rule,unit_tip,condition,trap,image
        self.rows=[]; self.symbols=[]

    def line(self,symbol,meaning,term,unit):
        # Symbol names may be used in later lines, but their mathematical
        # values remain the exact unrounded expressions, not displayed digits.
        term=T(term); q=_rounded(term.value)
        mark=' = ' if sp.simplify(term.value-q)==0 else ' ≈ '
        suffix=' '+unit if unit else ''
        self.rows.append({'text':meaning+'を求める。','math':symbol+' = '+term.text+mark+_three(q)+suffix})
        self.symbols.append({'symbol':symbol,'meaning':meaning})
        return Term(term.value,symbol)

    def finish(self, result, scale, expected, target):
        if sp.simplify(result.value*scale-expected)!=0: raise ValueError('HOLD:2WAY_NUMERIC_BRIDGE')
        return {'schema':'explanation-2way/v1','kind':'calculation',
                'fast':{'look':self.look,'steps':[self.rule,'選ぶ値は '+format_choice(expected,target)+'。'],
                        'shortcut':self.unit_tip,'conditions':self.condition,'pitfalls':self.trap},
                'detailed':{'intuition':self.image,'symbols':self.symbols,'steps':self.rows}}


def _theory(k,v):
    a,b,*tail=v
    c=tail[0] if tail else None
    if k in ('cap_series_voltage','cap_share_voltage','cap_charge_current_ramp'):
        L={
        'cap_series_voltage':('どの容量の両端を聞かれているかを見る。','全電圧に、反対側の容量が全容量の和に占める比を掛ける。','容量はどちらも µF のまま比にできる。','初めは無充電で、直列の二つに同じ大きさの電荷がたまる。','大きな容量ほど分担する電圧は小さい。','同じ量の電荷を受け取るなら、容量が小さい側の電圧が大きくなる。'),
        'cap_share_voltage':('充電済みの側と、電源を外したタイミングを見る。','充電済み側の容量に初期電圧を掛け、二つの容量の和で割る。','µF × V は µC。µC ÷ µF で V に戻る。','電源から切り離し、電荷の漏れがない並列接続で使う。','元の電源がつながったままならこの比は使えない。','最初は片方だけが持っていた電荷を、つないだ二つで分け合う。'),
        'cap_charge_current_ramp':('直列の二つと、電圧が上がる時間に印を付ける。','合成容量に、電圧の増分を時間で割った値を掛ける。','µF × V ÷ ms は mA。','電圧が一定の速さで変わる区間に使う。','二つの容量をそのまま足すのは並列の場合。','電圧が一定の速さで変わると、毎秒送り込む電荷も一定になる。'),
        }[k]; l=Lesson(*L)
        if k=='cap_share_voltage':
            q=l.line('Q','最初に蓄えた電荷',a*c,'µC'); z=l.line('C','つないだ後の全容量',a+b,'µF')
            return l,l.line('V','共通の電圧',q/z,'V'),1
        if k=='cap_series_voltage':
            z=l.line('k','一つ目が受け持つ電圧の割合',b/(a+b),'');return l,l.line('V','一つ目の端子電圧',c*z,'V'),1
        z=l.line('C','直列の合成容量',a*b/(a+b),'µF');rate=l.line('s','電圧が変わる速さ',c/v[3],'V/ms')
        return l,l.line('I','充電電流',z*rate,'mA'),sp.Rational(1,1000)
    if k in ('voltmeter_multiplier','ammeter_shunt','ammeter_true_res','voltmeter_true_res'):
        tips={
        'voltmeter_multiplier':('追加する抵抗だけを聞いている。','許容電圧を最大目盛電流で割り、計器自身の抵抗を引く。','V ÷ mA = kΩ。内部抵抗も kΩ にする。','倍率器は計器に直列に接続する。','求める値は計器を含む合計抵抗ではない。','電圧を計器と追加抵抗で分け、計器に流す電流を上限に保つ。'),
        'ammeter_shunt':('計器の並列経路に流す余りの電流を見る。','計器に掛かる電圧を、迂回する電流で割る。','Ω × mA は mV。mV ÷ mA は Ω。','分流器と計器の両端は同じ電圧になる。','全電流が分流器を通るわけではない。','細い計器の道を守るため、残りを別の道に流す。'),
        'ammeter_true_res':('電圧計の端子の内側に電流計があるかを見る。','測定電圧を電流で割り、電流計自身の抵抗を除く。','V ÷ mA は kΩ。Ωに直してから差を取る。','電圧が未知抵抗と電流計の直列部分全体に掛かる場合。','測定値の商だけでは内部抵抗を含む。','電圧計は、測りたい抵抗に加えて電流計で失われる分も拾う。'),
        'voltmeter_true_res':('電流計が測るのは分岐前か後かを見る。','全電流から電圧計に流れる電流を引き、その残りで電圧を割る。','V ÷ kΩ は mA、V ÷ mA は kΩ。','電圧計は未知抵抗と並列で、電流計は分岐前にある。','全電流をそのまま使うと抵抗が小さく出る。','未知抵抗に流れていない分の電流を取り除いてから計算する。'),
        };l=Lesson(*tips[k])
        if k=='voltmeter_multiplier':
            z=l.line('R','回路全体に必要な抵抗',c/b,'kΩ'); ri=l.line('Rg','計器自身の抵抗',a/1000,'kΩ');return l,l.line('Rm','追加する抵抗',z-ri,'kΩ'),1000
        if k=='ammeter_shunt':
            u=l.line('U','計器の電圧',a*b,'mV'); i=l.line('Is','分流器の電流',c-b,'mA');return l,l.line('Rs','分流器の抵抗',u/i,'Ω'),1
        if k=='ammeter_true_res':
            z=l.line('R','合計抵抗',b/c*1000,'Ω');return l,l.line('Rx','未知抵抗',z-a,'Ω'),1
        i=l.line('Iv','電圧計の電流',b/a,'mA');j=l.line('Ix','未知抵抗の電流',c-i,'mA');return l,l.line('Rx','未知抵抗',b/j,'kΩ'),1000
    if k in ('delta_active_power','star_line_current'):
        star=k=='star_line_current'
        l=Lesson('Y 結線か Δ 結線かを先に見分ける。','線間電圧を √3 で割ってから各相の抵抗で割る。' if star else '線間電圧の二乗を枝の抵抗で割り、3 倍する。',
                 'V と Ω を使うと電流は A。' if star else 'V の二乗を Ω で割ると W。',
                 '三つの相が同じ抵抗で、電圧は実効値。','線間電圧と相電圧を区別する。','星形では各枝が二線間の電圧を丸ごと受けるわけではない。' if star else '三角形の各辺には線間電圧がそのまま掛かる。')
        if star:
            z=l.line('Vp','各相に掛かる電圧',a/T(3).root(),'V');return l,l.line('I','線電流',z/b,'A'),1
        z=l.line('Pp','一つの枝の電力',a.sq()/b,'W');return l,l.line('P','三相合計の電力',T(3)*z,'W'),1
    if k=='loaded_divider':
        l=Lesson('負荷をつないだ後の並列部分に注目する。','下側二本を並列合成してから、電源電圧を分圧する。','同じ kΩ 表記のまま比が取れる。','負荷は下側の抵抗と並列につながる。','負荷を外した分圧比にはならない。','下側に電流の道が増えると、下側の見かけの抵抗は小さくなる。')
        z=l.line('Rp','下側の並列合成抵抗',c*v[3]/(c+v[3]),'kΩ');return l,l.line('V','負荷端子の電圧',a*z/(b+z),'V'),1
    raise ValueError('HOLD:2WAY_FAMILY')


def _power(k,i,v):
    a,b,*tail=v;c=tail[0] if tail else None
    if k in ('water_net','hydro_pump'):
        pump=k=='hydro_pump'
        l=Lesson('求める動力が水側か軸側かを確かめる。','流量と揚程の積を 9.8 倍し、効率の小数値で割る。' if pump else '総落差から損失を引き、流量と 9.8 を掛ける。',
                 '水の流量を m³/s、高さを m とすると 9.8 倍した値は kW。',
                 '水の密度が 1000 kg/m³、重力加速度が 9.8 m/s² の場合。',
                 'ポンプの入力は水に渡す動力より大きい。' if pump else '水車の効率まで掛けると求める場所が変わる。',
                 'ポンプには、水が受け取る動力のほかに内部で失う分も入れなければならない。' if pump else '水路で失った高さは、水車を回すためにはもう使えない。')
        if pump:
            z=l.line('Pw','水に渡す動力',T('9.8')*a*b,'kW');r=l.line('η','入力のうち水に届く割合',c/100,'');return l,l.line('P','軸への入力',z/r,'kW'),1000
        h=l.line('H','実際に使える落差',a-b,'m');return l,l.line('Pw','水車に入る水の動力',T('9.8')*c*h,'kW'),1000
    if k in ('hydro_cf','dist_daily'):
        l=Lesson('期間を通した電力量どうしを比べる。','実績の電力量を、その期間ずっと基準出力だった場合の電力量で割る。',
                 '電力と時間をそれぞれ同じ単位で扱えば比から単位が消える。',
                 '同じ集計期間を分子と分母に使う。','電力と電力量をそのまま割り比べない。',
                 '一日なら、時刻別の出力を長方形の高さと見て、その面積の合計を比べる。')
        if k=='hydro_cf':
            d=l.line('Emax','定格で運転した場合の電力量',a*b,'MWh');return l,l.line('u','設備利用率',c/d,''),1
        h=l.line('tb','低負荷の時間',T(24)-b,'h');e=l.line('E','実際の電力量',a*b+c*h,'kWh')
        m=l.line('Emax','最大電力を一日続けた場合の電力量',T(24)*a,'kWh');return l,l.line('u','日負荷率',e/m,''),1
    if k=='line_loss':
        l=Lesson('抵抗の値が一線分かを確かめる。','線電流の二乗に一線の抵抗を掛け、三線分にする。','A² × Ω は W。kW にするには 1000 で割る。','三線に同じ実効電流が流れる場合。','√3 は電流から抵抗損を出す係数ではない。','三本でそれぞれ発熱するので、一線の損失を三つ足す。')
        z=l.line('P1','一線で生じる損失',a*b.sq(),'W');return l,l.line('P','三線合計の損失',T(3)*z/1000,'kW'),1000
    if k=='sub_copper':
        l=Lesson('一定の損失と、負荷で変わる損失に分ける。','定格負荷損だけに電流比の二乗を掛け、無負荷損を足す。','% は 100 で割ってから二乗する。','電圧と温度が一定である。','無負荷損まで電流比で縮めない。','電流を半分にすると巻線の発熱は四分の一になるが、一定の損失は残る。')
        r=l.line('r','定格に対する電流の割合',c/100,'');p=l.line('Pc','この電流での負荷損',a*r.sq(),'kW');return l,l.line('P','合計の損失',p+b,'kW'),1000
    if k=='dist_dc':
        l=Lesson('回路が往復の二線でできていることを見る。','一線の電圧降下を二倍し、送電端電圧から引く。','Ω × A は V。','往路と復路に同じ電流が流れ、抵抗が等しい。','片道だけの電圧降下で済ませない。','送りと戻りの両方の電線で、負荷に使える電圧が減る。')
        z=l.line('dV','一線あたりの電圧降下',a*b,'V');return l,l.line('Vr','受電端の電圧',c-T(2)*z,'V'),1
    if k=='steam_input':
        l=Lesson('発熱量が燃料 1 kg あたりで示されている。','燃料流量と発熱量の積に、電気に変わる割合を掛ける。','MJ/s は MW。','低位発熱量と効率の基準がそろっている。','発電端と送電端を混同しない。','燃料が持ち込む熱の全部が電気になるわけではない。')
        z=l.line('Q','毎秒入る熱量を動力で表した値',a*b,'MW');r=l.line('η','電気へ変わる割合',c/100,'');return l,l.line('P','発電端出力',z*r,'MW'),10**6
    if k=='sub_ct' or k=='sub_tap':
        ct=k=='sub_ct';l=Lesson('どちらが一次、どちらが二次の定格値かを読む。','二次定格と一次定格の比を、実際の一次の値に掛ける。',
                 '同じ単位どうしの比には単位が付かない。','理想変流器の定格比を使う。' if ct else '無負荷の理想変圧器で巻数比を使う。',
                 '定格比を逆向きに掛けない。','目盛りの縮尺を決めてから、実際の一次側の読みを二次側へ移す。')
        r=l.line('k','二次から見た変換の倍率',b/a,'');return l,l.line('I2' if ct else 'V2','二次側の電流' if ct else '二次側の電圧',c*r,'A' if ct else 'V'),1
    if k in ('heat_pair','turbine_pair'):
        t=k=='turbine_pair'
        l=Lesson('どの地点の出力を聞かれているかを確認する。','エネルギーの流れに沿って、次の段に届く割合だけを掛ける。','kg/s × kJ/kg は kW。' if not t else 'kW のまま、百分率を小数に直して掛ける。',
                 '各効率と所内消費の基準は問題に示された地点に合わせる。','前の段の表示値を丸め直して使わない。','流れに沿って利用できるエネルギーが次の段へ受け渡される。')
        if t:
            f=l.line('η','発電機で電気になる割合',b/100,'');z=l.line('Pg','発電機端の出力',a*f,'kW')
            if i: z=l.line('Pnet','所内分を除いた出力',z*(T(1)-c/100),'kW')
        else:
            h=l.line('Δh','蒸気一キログラムが渡すエネルギー',b-c,'kJ/kg');z=l.line('Pm','軸へ渡る動力',a*h,'kW')
            if i: z=l.line('Pg','発電機端の出力',z*(v[3]/100),'kW')
        return l,z,1000
    raise ValueError('HOLD:2WAY_FAMILY')

def _electronics(k,t,p):
    if k.startswith('opamp'):
        inv=k=='opamp_inv'
        if t=='iin':
            if not inv:
                # An ideal input draws no current by definition. Do not turn
                # that direct conclusion into fake substitutions to meet a
                # generic calculation contract.
                raise ValueError('HOLD:2WAY_ZERO_INPUT_ROUTE')
            l=Lesson('抵抗に流れる入力源の電流か、素子の端子へ入る電流かを確かめる。',
                     '反転側の節点を 0 V と見て、入力電圧を入力抵抗で割る。',
                     '入力抵抗を kΩ にそろえると V ÷ kΩ は mA。',
                     '非反転端子を接地し、理想オペアンプの負帰還が働く場合。',
                     '素子の端子に入る電流はゼロでも、入力抵抗には電流が流れる。',
                     '帰還の働きで反転側の電位も接地と同じになる。入力側からは、抵抗の先が接地されたように見える。')
            ri=l.line('Ri','入力側の抵抗を実用単位にそろえた値',p['rin']/1000,'kΩ')
            return l,l.line('Ii','入力源が入力抵抗へ流す電流',p['vin']/ri,'mA'),sp.Rational(1,1000)
        l=Lesson('入力が＋端子か、抵抗を介した－端子かに注目する。','帰還抵抗を入力抵抗で割り、1 を足す。' if not inv else '帰還抵抗を入力抵抗で割り、負の利得として用いる。',
                 '二つの抵抗は同じ単位のまま割れる。V を kΩ で割れば mA。',
                 '理想オペアンプの負帰還が働き、出力が電源範囲内にある。',
                 '入力端子に流れ込む電流と、入力源が抵抗に流す電流は別。',
                 '出力が動いて二つの入力端子の電圧差をほぼゼロに保つ。')
        ratio=l.line('r','帰還側と入力側の抵抗比',p['rf']/p['rin'],'')
        g=l.line('G','符号を含む電圧利得',(T(0)-ratio if inv else T(1)+ratio),'')
        if t=='gain':return l,g,1
        if t=='vout':return l,l.line('Vo','出力電圧',p['vin']*g,'V'),1
    if k.startswith('npn'):
        fixed=k=='npn_fixed'
        l=Lesson('ベース電流を決める電圧と抵抗を先に追う。','ベース・エミッタ間で使う電圧を引き、残りをベース側から見た抵抗で割る。',
                 'V ÷ kΩ は mA。mA × kΩ は V。','素子がオンで、電流増幅率を使える動作範囲である。',
                 'エミッタ電流にはベース電流も含まれる。','ベースの小さな電流がコレクタの電流を決め、抵抗での電圧降下もそこから決まる。')
        if fixed:
            vt=p['vcc']; re=T(0); rt=l.line('Rb','ベース抵抗',p['rb']/1000,'kΩ')
        else:
            re=p['re']/1000
            vt=l.line('Vth','分圧器の開放電圧',p['vcc']*p['r2']/(p['r1']+p['r2']),'V')
            rt=l.line('Rth','分圧器をベースから見た抵抗',p['r1']*p['r2']/(p['r1']+p['r2'])/1000,'kΩ')
        d=l.line('Vd','ベース側の抵抗に使える電圧',vt-p['vbe'],'V')
        ib=l.line('Ib','ベース電流',d/rt if fixed else d/(rt+(p['beta']+1)*re),'mA')
        if t=='ib': return l,ib,sp.Rational(1,1000)
        ic=l.line('Ic','コレクタ電流',p['beta']*ib,'mA')
        if t=='ic': return l,ic,sp.Rational(1,1000)
        if fixed:
            return l,l.line('Vce','エミッタが接地されているため、接地から測ったコレクタ電圧がそのまま端子間電圧',p['vcc']-ic*(p['rc']/1000),'V'),1
        vc=l.line('Vc','接地から見たコレクタ電圧',p['vcc']-ic*(p['rc']/1000),'V')
        ve=l.line('Ve','接地から見たエミッタ電圧',(ib+ic)*re,'V')
        return l,l.line('Vce','エミッタを基準にしたコレクタ電圧',vc-ve,'V'),1
    if k=='zener':
        l=Lesson('電源からの電流が負荷とツェナーの二手に分かれる点を見る。','直列抵抗には電源から出力を引いた分、負荷には出力電圧が掛かる。',
                 'V ÷ kΩ は mA。V × mA は mW。','逆方向のツェナー電流が流れ、定格電力未満で電圧を保つ。',
                 '直列抵抗の電流すべてがツェナーに流れるわけではない。','負荷が必要としなかった残りの電流だけをツェナーが引き受ける。')
        if t=='il':
            rl=l.line('Rl','負荷の抵抗',p['rl']/1000,'kΩ');return l,l.line('Il','負荷の電流',p['vz']/rl,'mA'),sp.Rational(1,1000)
        d=l.line('U','直列抵抗に掛かる電圧',p['vs']-p['vz'],'V');i=l.line('Is','電源から来る電流',d/(p['rs']/1000),'mA')
        if t=='is':return l,i,sp.Rational(1,1000)
        il=l.line('Il','負荷の電流',p['vz']/(p['rl']/1000),'mA');iz=l.line('Iz','ツェナーに流れる残りの電流',i-il,'mA')
        if t=='iz':return l,iz,sp.Rational(1,1000)
        return l,l.line('Pz','ツェナーの消費電力',p['vz']*iz,'mW'),sp.Rational(1,1000)
    raise ValueError('HOLD:2WAY_FAMILY')


def _ac(k,t,p):
    r,v=p['r_ohm'],p['v_rms']
    lm=T(p['l_h'].value*1000); cu=T(p['c_f'].value*10**6)
    if k=='parallel_resonance':
        l=Lesson('まず理想的な並列共振かを確認する。','周波数なら L と C の積を使う。共振時の電源電流なら抵抗の枝だけを考える。',
                 'mH と µF の積は 10⁻⁹ s²。V ÷ Ω は A。','L と C の損失を無視する並列接続である。','共振しても抵抗の枝の電流は残る。',
                 'コイルとコンデンサへ流れる電流は、電源から見ると逆向きに打ち消し合う。')
        if t=='f0_hz':
            lc=l.line('LC','秒の二乗に直した二つの定数の積',lm*cu/T(10**9),'s²')
            w=l.line('ω0','共振する角周波数',T(1)/lc.root(),'rad/s')
            return l,l.line('f','一秒あたりの繰返し回数',w/(T(2)*Term(sp.pi,'π')),'Hz'),1
        # At resonance XL=XC=sqrt(L/C). Show the two opposite
        # currents actually cancelling, instead of adding an unexplained zero.
        x=l.line('X','共振時のコイルとコンデンサに共通する通しにくさ',(lm*1000/cu).root(),'Ω')
        coil=l.line('IL','コイル枝の遅れ電流の大きさ',v/x,'A')
        cap=l.line('IC','コンデンサ枝の進み電流の大きさ',v/x,'A')
        net=l.line('Ishift','逆向きの二つを差し引いた電流',cap-coil,'A')
        ir=l.line('Ir','抵抗の枝の電流',v/r,'A')
        i=l.line('I','電源電流の実効値',(ir.sq()+net.sq()).root(),'A')
        if t=='i_rms_a':return l,i,1
        return l,l.line('Z','電源から見た抵抗に相当する値',v/i,'Ω'),1
    w=p['omega_rad_s']
    l=Lesson('抵抗と同じ枝につながっているのが L か C かを見る。','各枝の電流を、電圧と同じ向きの成分と四分の一周期ずれた成分に分けて足す。',
             'mH を使うときは角周波数との積を 1000 で割れば Ω。',
             '正弦波の定常状態。電圧は実効値、遅れの無効電力を正とする。',
             '直列の枝を、一つずつ独立した並列の枝として足さない。',
             '向きが違う電流は、長さを足すのではなく同じ向きの成分どうしを足す。')
    xl=l.line('XL','コイルが交流を通しにくくする大きさ',w*lm/1000,'Ω')
    xc=l.line('XC','コンデンサが交流を通しにくくする大きさ',T(10**6)/(w*cu),'Ω')
    if k=='parallel_rlc':
        gr=T(1)/r; bi=T(1)/xc-T(1)/xl
    elif k=='series_rl_parallel_c':
        den=l.line('D','直列の抵抗とコイルで決まる二乗の和',r.sq()+xl.sq(),'Ω²')
        gr=r/den; bi=T(1)/xc-xl/den
    else:
        den=l.line('D','直列の抵抗とコンデンサで決まる二乗の和',r.sq()+xc.sq(),'Ω²')
        gr=r/den; bi=xc/den-T(1)/xl
    g=l.line('G','電圧と同じ向きに流れる成分の通りやすさ',gr,'S')
    if t=='p_w':return l,l.line('P','回路が実際に消費する電力',v.sq()*g,'W'),1
    b=l.line('B','進みを正とした成分の通りやすさ',bi,'S')
    if t=='q_var':return l,l.line('Q','遅れを正として数えた無効電力',(T(0)-b)*v.sq(),'var'),1
    y=l.line('Yabs','二方向を合わせた通りやすさ',(g.sq()+b.sq()).root(),'S')
    if t=='pf':return l,l.line('cosφ','電圧と同じ向きの成分の割合',g/y,''),1
    if t=='i_rms_a':return l,l.line('I','電源から流れる電流の実効値',v*y,'A'),1
    re=l.line('Rz','合成値の抵抗分',g/y.sq(),'Ω')
    im=l.line('Xz','合成値のリアクタンス分',(T(0)-b)/y.sq(),'Ω')
    comp=re.value+sp.I*im.value
    # Both components were projected from the very same exact admittance.
    l.rows.append({'text':'実数部と、j が付く部分を組み合わせる。','math':'Z = Rz + j Xz ≈ '+format_choice(comp,'z_ohm')})
    l.symbols.append({'symbol':'j','meaning':'電圧との四分の一周期のずれを区別する印'})
    return l,Term(comp,'Z'),1



def _annual(part):
    from . import theory_annual as a, theory_annual_blind as blind
    k=part['kind']; target=a.KINDS[k][1]; stem=part['stem']
    ev=part.get('evidence',{})
    if (part['target']!=target or type(ev) is not dict or
        ev.get('independent')!='exact-forward-response' or ev.get('blind')!='display-only-unique' or
        ev.get('rounding')!='3sf-pairwise-2pct' or ev.get('source_answer_changed') is not True or
        type(ev.get('changed_parameters')) is not int or ev['changed_parameters']<2):
        raise ValueError('HOLD:2WAY_ANNUAL_EVIDENCE')
    # The blind oracle recognizes only three closed, fully anchored grammars.
    # Bound token lengths *before* handing numeric strings to the exact solver.
    if type(stem) is not str or len(stem)>650:raise ValueError('HOLD:2WAY_STEM')
    tokens=re.findall(r'[0-9]+(?:\.[0-9]+)?',stem)
    if len(tokens)!=len(a.FIELDS[k]) or any(len(v)>18 for v in tokens):raise ValueError('HOLD:2WAY_STEM')
    visible,ix=blind.solve(stem,[c['text'] for c in part['choices']])
    if ix!=part['answer_index']:raise ValueError('HOLD:2WAY_FROZEN_KEY')
    raw=tuple(map(sp.Rational,tokens))
    if k=='coil':raw=(raw[2],raw[0],raw[1]/1000)
    expected=a._solve(k,raw)
    if (expected!=visible or a._content(k,raw,expected)[0]!=stem or not a._forward(k,raw,expected)):
        raise ValueError('HOLD:2WAY_NUMERIC_BRIDGE')
    v=list(map(T,raw))
    if k=='coil':
        n,i,phi=v
        l=Lesson('磁束が一巻あたりか全巻分かを先に見る。','一巻の磁束を巻数倍してから電流で割る。',
            'mWb ÷ A なら mH。','各巻を同じ磁束が通る線形コイルである。',
            'すでに全巻分の値なら巻数を二度掛けない。','輪を何枚も重ねるように各巻に通る磁束を数える。')
        total=l.line('Ψ','全巻に通る磁束を足した値',n*T(phi.value*1000),'mWb')
        result=l.line('L','磁束を電流で割った値',total/i,'mH');scale=sp.Rational(1,1000)
    elif k=='cell':
        ra,i,rb,j=v
        l=Lesson('二回とも同じ電池であることに注目する。','負荷端子の電圧差を電流差で割って内部抵抗を出し、内部で失う電圧を戻す。',
            'A × Ω は V。V ÷ A は Ω。','二回の測定で起電力と内部抵抗が変わらない。',
            '端子電圧だけを起電力としない。','電池の内部でも電圧が下がる。電流を変えた二回を比較するとその分を取り出せる。')
        u=l.line('U1','初めの負荷電圧',ra*i,'V');w=l.line('U2','次の負荷電圧',rb*j,'V')
        r=l.line('r','内部抵抗',(w-u)/(i-j),'Ω');result=l.line('E','内部の電圧降下を戻した起電力',u+i*r,'V');scale=1
    else:
        e,i,d,j=v
        l=Lesson('周波数も電圧も変わらず、抵抗のみを足した二回の測定を見る。','電圧を各電流で割って二乗し、差を取るとコイル側の項が消える。',
            'V ÷ A は Ω。抵抗を足す前後で単位をそろえる。',
            '同じ理想コイルで周波数が一定の直列回路。','二つの大きさを単に引いても抵抗の差にはならない。',
            '抵抗分とコイル分は直角な二辺のように合成される。同じ辺の二乗を差し引けば、変わった辺を比べられる。')
        z=l.line('Z1','最初の通しにくさの大きさ',e/i,'Ω');y=l.line('Z2','抵抗追加後の通しにくさの大きさ',e/j,'Ω')
        diff=l.line('D','二乗の差から追加抵抗自身の二乗を引いた値',y.sq()-z.sq()-d.sq(),'Ω²')
        result=l.line('R','初めからあった抵抗',diff/(T(2)*d),'Ω');scale=1
    return (l,result,scale),expected

def _raw_fields(params, keys):
    if type(params) is not dict or set(params)!=set(keys):
        raise ValueError('HOLD:2WAY_PARAMETERS')
    raw=[params[k] for k in keys]
    if any(type(v) not in (int,str) or not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,6})?',str(v)) for v in raw):
        raise ValueError('HOLD:2WAY_PARAMETERS')
    return raw



def _expanded_plan(k, v, *, power_part=None):
    """Dispatch to nonoverlapping authored routes without weakening any legacy gate."""
    if power_part is None:
        from . import twoway_theory_a, twoway_theory_b, twoway_theory_c
        modules=(twoway_theory_a,twoway_theory_b,twoway_theory_c)
        matches=[m for m in modules if k in m.KINDS]
        if len(matches)>1:raise ValueError("HOLD:2WAY_FAMILY")
        return matches[0].plan(k,v,Lesson) if matches else None
    from . import twoway_power_a, twoway_power_b
    matches=[m for m in (twoway_power_a,twoway_power_b) if k in m.KINDS]
    if len(matches)>1:raise ValueError("HOLD:2WAY_FAMILY")
    return matches[0].plan(k,power_part,v,Lesson) if matches else None

def _project(part):
    from . import bank_ac as ac, bank_electronics as el, full_families as fam, power_calc as pw
    from .bank_learner import render_learner
    from .explanation2way import validate_explanation2way
    if (type(part) is not dict or part.get('gates_passed') is not True or part.get('status')!='candidate'
            or part.get('knowledge')): raise ValueError('HOLD:2WAY_NOT_VERIFIED_CALC')
    k=part['kind']; t=part['target']
    annual=k in ('coil','cell','load')
    if annual:
        plan,expected=_annual(part)
    elif k in fam.SPEC:
        if t!=fam.SPEC[k][1]:raise ValueError('HOLD:2WAY_TARGET')
        raw=_raw_fields(part['params'],['x'+str(j) for j in range(len(fam.SPEC[k][2]))])
        if fam._stem(k,raw)!=part['stem']: raise ValueError('HOLD:2WAY_STEM')
        v=list(map(T,raw)); expected=fam._author(k,raw)[0]
        plan=_expanded_plan(k,v)
        if plan is None:
            plan=_theory(k,v)
        else:
            independently_calculated,_=fam._reference(k,raw)
            if sp.simplify(independently_calculated-expected)!=0:
                raise ValueError('HOLD:2WAY_INDEPENDENT_RESULT')
            from .full_family_blind import solve_visible
            if solve_visible({'stem':part['stem'],'choices':part['choices']})!=part['answer_id']:
                raise ValueError('HOLD:2WAY_INDEPENDENT_RESULT')
    elif k.startswith('pw_') and k[3:] in pw.F:
        family=pw.F[k[3:]];raw=_raw_fields(part['params'],[str(j) for j in range(len(family.units))])
        ctx=family.given.format(*raw)+('\n' if len(family.prompts)>1 else '')
        i=next((j for j,(_,q,_) in enumerate(family.prompts) if ctx+q==part['stem']),None)
        if i is None:raise ValueError('HOLD:2WAY_STEM')
        t=family.prompts[i][0]
        semantic={'turbine_pair':('generator_terminal_p','net_export_p'),'heat_pair':('steam_shaft_p','generator_terminal_p')}.get(k[3:],[q[0] for q in family.prompts])[i]
        if part.get('unit_target')!=t or part.get('target')!=semantic:raise ValueError('HOLD:2WAY_TARGET')
        v=list(map(T,raw)); expected=pw._author(k[3:],raw)[0][i]
        plan=_expanded_plan(k[3:],v,power_part=i)
        if plan is None:
            plan=_power(k[3:],i,v)
        else:
            visible={'stem':part['stem'],'choices':part['choices']}
            bk,bi,bt,bv=pw._parse(visible)
            if (bk,bi,bt)!=(k[3:],i,t) or sp.simplify(pw._balance(bk,bi,bv)-expected)!=0 or pw.solve_blind(visible)!=part['answer_id']:
                raise ValueError('HOLD:2WAY_INDEPENDENT_RESULT')
    elif k in ac.TARGETS:
        if render_learner(part)!=part['stem']:raise ValueError('HOLD:2WAY_STEM')
        ak,at,vals=ac._inputs(part);plan=_ac(ak,at,{s:T(q) for s,q in vals.items()}); expected=ac.author(part)[0]
    elif k in el.SCHEMA:
        if render_learner(part)!=part['stem']:raise ValueError('HOLD:2WAY_STEM')
        ek,et,vals=el._read(part);plan=_electronics(ek,et,{s:T(q) for s,q in vals.items()}); expected=el.author(part)[0]
    else: raise ValueError('HOLD:2WAY_FAMILY')
    choices=part['choices']; pos=part['answer_index']; label=format_choice(expected,t)
    if ((not annual or 'exact_answer' in part) and str(expected)!=part.get('exact_answer') or type(pos) is not int or not 0<=pos<5 or
        len(choices)!=5 or choices[pos]['id']!=part['answer_id'] or choices[pos]['text']!=label or
        len({v['id'] for v in choices})!=5 or len({v['text'] for v in choices})!=5):
        raise ValueError('HOLD:2WAY_FROZEN_KEY')
    if any(too_close(x['text'],y['text'],t) for x,y in combinations(choices,2)):
        raise ValueError('HOLD:2WAY_FROZEN_KEY')
    l,z,scale=plan
    explanation=l.finish(z,scale,expected,t)
    validate_explanation2way(explanation,expected_kind='calculation',correct_index=pos)
    return {**part,'explanation2way':explanation}


def project_calculation_2way(part):
    """Post-submission projection. Never change inputs or emit payload in errors."""
    try:return _project(part)
    except (KeyError,TypeError,IndexError,ArithmeticError,ValueError,AttributeError) as exc:
        # Never expose original data in a log or echo an exception from an oracle.
        code=exc.args[0] if type(exc) is ValueError and exc.args else None
        if isinstance(code,str) and code in {
            'HOLD:2WAY_NOT_VERIFIED_CALC','HOLD:2WAY_TARGET','HOLD:2WAY_STEM','HOLD:2WAY_FAMILY',
            'HOLD:2WAY_ZERO_INPUT_ROUTE','HOLD:2WAY_INDEPENDENT_RESULT','HOLD:2WAY_FROZEN_KEY','HOLD:2WAY_NUMERIC_BRIDGE','HOLD:2WAY_PARAMETERS','HOLD:2WAY_ANNUAL_EVIDENCE'}:
            raise ValueError(code) from None
        raise ValueError('HOLD:2WAY_INVALID_CALC') from None
