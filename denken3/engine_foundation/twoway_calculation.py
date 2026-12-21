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
    def __init__(self,look,rule,unit_tip,condition,trap,image,*,fast_extra=()):
        self.look,self.rule,self.unit_tip,self.condition,self.trap,self.image=look,rule,unit_tip,condition,trap,image
        self.fast_extra=list(fast_extra)
        self.rows=[]; self.symbols=[]

    def line(self,symbol,meaning,term,unit,*,step_text=None):
        # Symbol names may be used in later lines, but their mathematical
        # values remain the exact unrounded expressions, not displayed digits.
        term=T(term); q=_rounded(term.value)
        mark=' = ' if sp.simplify(term.value-q)==0 else ' ≈ '
        suffix=' '+unit if unit else ''
        prose=step_text if step_text is not None else meaning+'を求める。'
        self.rows.append({'text':prose,'math':symbol+' = '+term.text+mark+_three(q)+suffix})
        self.symbols.append({'symbol':symbol,'meaning':meaning})
        return Term(term.value,symbol)

    def finish(self, result, scale, expected, target):
        if sp.simplify(result.value*scale-expected)!=0: raise ValueError('HOLD:2WAY_NUMERIC_BRIDGE')
        return {'schema':'explanation-2way/v1','kind':'calculation',
                'fast':{'look':self.look,'steps':[self.rule,*self.fast_extra,'選ぶ値は '+format_choice(expected,target)+'。'],
                        'shortcut':self.unit_tip,'conditions':self.condition,'pitfalls':self.trap},
                'detailed':{'intuition':self.image,'symbols':self.symbols,'steps':self.rows}}


def _theory(k,v):
    a,b,*tail=v
    c=tail[0] if tail else None
    if k in ('cap_series_voltage','cap_share_voltage','cap_charge_current_ramp'):
        L={
        'cap_series_voltage':('どの容量の両端を聞かれているかを見る。','全電圧に、反対側の容量が全容量の和に占める比を掛ける。','容量はどちらも µF のまま比にできる。','初めは無充電で、直列の二つに同じ大きさの電荷がたまる。','大きな容量ほど分担する電圧は小さい。','同じ量の電荷を受け取るなら、容量が小さい側の電圧が大きくなる。'),
        'cap_share_voltage':('充電済みの側と、電源を外したタイミングを見る。','充電済み側の容量に初期電圧を掛け、二つの容量の和で割る。','µF × V は µC。µC ÷ µF で V に戻る。','電源から切り離し、電荷の漏れがない並列接続で使う。','元の電源がつながったままならこの比は使えない。','最初は片方だけが持っていた電荷を、つないだ二つで分け合う。'),
        'cap_charge_current_ramp':(
            '直列接続された2個のコンデンサと、電圧が一定速度で上昇する時間 Δt を確認する。',
            '直列合成容量 C ＝ C1×C2÷(C1＋C2) [µF] に、電圧の上昇速度 s ＝ ΔV÷Δt [V/ms] を掛けて充電電流 I [mA] を求める。',
            'µF × V ÷ ms ＝ 10⁻⁶ ÷ 10⁻³ A ＝ 10⁻³ A ＝ mA となり、そのまま mA 単位で求まる。',
            '初め無充電で、直列コンデンサの端子電圧が一定の速さで上昇している区間に使う。',
            '①C1＋C2 と並列合成の式で足したり、片方の容量 C2 だけで計算しない（直列は積÷和）。②平均電圧 ΔV/2 とみなして半分にしたり、2倍したりしない。③ms と s の 1000 倍単位換算ズレに注意する。',
            '電圧が一定の速さで増えると毎秒送り込む電荷（＝充電電流）も一定になり、直列回路では合成容量 C を用いて I ＝ C×(ΔV÷Δt) で求まる。',
        ),
        }[k]; l=Lesson(*L)
        if k=='cap_share_voltage':
            q=l.line('Q','最初に蓄えた電荷',a*c,'µC'); z=l.line('C','つないだ後の全容量',a+b,'µF')
            return l,l.line('V','共通の電圧',q/z,'V'),1
        if k=='cap_series_voltage':
            z=l.line('k','一つ目が受け持つ電圧の割合',b/(a+b),'');return l,l.line('V','一つ目の端子電圧',c*z,'V'),1
        z=l.line('C','直列の合成容量',a*b/(a+b),'µF',step_text='直列接続のため積÷和で合成容量 C [µF] を求める。')
        rate=l.line('s','電圧が変わる速さ ΔV÷Δt',c/v[3],'V/ms',step_text='電圧の上昇量 [V] を所要時間 [ms] で割り、電圧変化速度 s [V/ms] を求める。')
        return l,l.line('I','充電電流',z*rate,'mA',step_text='µF × V/ms ＝ mA の関係から合成容量 C に変化速度 s を掛け、充電電流 I [mA] を求める。'),sp.Rational(1,1000)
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
        if star:
            l=Lesson(
                '平衡 Y 結線の各相に等しい抵抗 R があり、与えられた線間実効電圧から線電流の実効値 I を求める点を確認する。',
                '相電圧 Vp ＝ 線間電圧 ÷ √3 を求め、各相の抵抗 R で割って線電流 I ＝ Vp ÷ R [A]（Y 結線では線電流＝相電流）を出す。',
                '線間電圧 [V] を √3 で割っても単位は V のまま。V ÷ Ω ＝ A でそのまま実効値の線電流になる。',
                '平衡 Y 結線の各相が純抵抗 R で、電圧・電流とも正弦波の実効値である場合。',
                '①相電圧と線間電圧を取り違えて √3 で割り忘れたり、逆に √3 を掛けてしまわない（Y 結線の相電圧は線間電圧の 1/√3）。②線電流＝相電流なので 1/3 倍にしない。③実効値に √2 を掛けて波高値を答えない。',
                '平衡 Y 結線では各相の抵抗に加わる相電圧は線間電圧の 1/√3 になり、1 相を流れる相電流がそのまま供給線の線電流となる。',
            )
            z=l.line('Vp','各相に掛かる相電圧',a/T(3).root(),'V',step_text='Y 結線なので線間電圧 [V] を √3 で割り、1 相あたりの相電圧 Vp [V] を求める。')
            return l,l.line('I','線電流の実効値（相電流に等しい）',z/b,'A',step_text='相電圧 Vp [V] を 1 相の抵抗 R [Ω] で割り、線電流の実効値 I [A] を求める。'),1
        l=Lesson('Y 結線か Δ 結線かを先に見分ける。','線間電圧の二乗を枝の抵抗で割り、3 倍する。',
                 'V の二乗を Ω で割ると W。',
                 '三つの相が同じ抵抗で、電圧は実効値。','線間電圧と相電圧を区別する。','三角形の各辺には線間電圧がそのまま掛かる。')
        z=l.line('Pp','一つの枝の電力',a.sq()/b,'W');return l,l.line('P','三相合計の電力',T(3)*z,'W'),1
    if k=='loaded_divider':
        l=Lesson('負荷をつないだ後の並列部分に注目する。','下側二本を並列合成してから、電源電圧を分圧する。','同じ kΩ 表記のまま比が取れる。','負荷は下側の抵抗と並列につながる。','負荷を外した分圧比にはならない。','下側に電流の道が増えると、下側の見かけの抵抗は小さくなる。')
        z=l.line('Rp','下側の並列合成抵抗',c*v[3]/(c+v[3]),'kΩ');return l,l.line('V','負荷端子の電圧',a*z/(b+z),'V'),1
    raise ValueError('HOLD:2WAY_FAMILY')


def _power(k,i,v):
    a,b,*tail=v;c=tail[0] if tail else None
    if k=='water_net':
        l=Lesson(
            '総落差 H0 [m] から損失水頭 hL [m] を差し引く前の「水車入口の水の動力 Pw」が問われている点を確認する。',
            '有効落差 H ＝ H0 − hL を先に求め、Pw ＝ 9.8 × Q × H [kW] で水動力を計算する。',
            '密度 1000 kg/m³ と W→kW 換算（÷1000）が打ち消し合うため、9.8 × Q[m³/s] × H[m] がそのまま kW（1000 kW 以上なら MW 表示）になる。',
            '水の密度 ρ ＝ 1000 kg/m³、重力加速度 g ＝ 9.8 m/s² の定常流とし、水車効率を掛ける前の水動力を対象とする。',
            '①総落差 H0 をそのまま使う誤りや損失水頭を足して H0＋hL にする誤りは、必ず H ＝ H0 − hL に直す。②損失水頭 hL だけを有効落差と取り違えない。③9.8 の掛け忘れや W⇄kW の 1000 倍換算ミス（水車効率の誤乗算を含む）に注意する。',
            '水路の摩擦などで失われた損失水頭 hL は水車を回す仕事に使えないため、総落差から引いた有効落差 H に単位時間の水重さを掛けて水動力 Pw を出す。',
            fast_extra=['1000 kW 以上の場合は 1 MW ＝ 1000 kW で選択肢の単位接頭語に合わせる。'],
        )
        h=l.line('H','総落差から損失水頭を引いた有効落差',a-b,'m',step_text='総落差から損失水頭を引き、水車に有効に働く有効落差 H [m] を求める。')
        pww=l.line('PwW','W単位の水車入口水動力',T(1000)*T('9.8')*c*h,'W',step_text='SI基本単位で ρ × g × Q × H を計算し、W 単位の水動力 PwW を求める。')
        return l,l.line('Pw','kWに換算した水車入口の水の動力',pww/T(1000),'kW',step_text='1 kW ＝ 1000 W より PwW を 1000 で割り、kW 単位の水動力 Pw に換算する。'),1000
    if k=='hydro_pump':
        l=Lesson(
            '水が受け取る理論水動力 Pw ではなく、損失を含めてポンプ軸へ供給する軸入力 P が問われている点を確認する。',
            '水動力 Pw ＝ 9.8 × Q × H [kW] を求め、ポンプ効率の小数値 η で割って軸入力 P ＝ Pw ÷ η [kW] を出す。',
            'ρ ＝ 1000 kg/m³ と W→kW（÷1000）が相殺して 9.8 × Q × H が kW になり、効率 % は 100 で割って小数 η に直す。',
            '水の密度 1000 kg/m³、重力加速度 9.8 m/s² で、ポンプ効率 η が軸入力に対する水動力の比で定義される場合。',
            '①効率 η を割らずに掛けて Pw × η とする誤り（入力＜水動力となり物理的に矛盾）は Pw ÷ η に直す。②効率換算を忘れて Pw をそのまま選ばない。③効率の二重除算、9.8 の脱落、W⇄kW の 1000 倍単位ズレを避ける。',
            'ポンプ内部の損失を補う必要があるため、軸入力 P は水へ渡す動力 Pw より必ず大きくなり、P ＝ Pw ÷ η の関係が成り立つ。',
            fast_extra=['軸入力 P は水動力 Pw より大きくなる（η ＜ 1 で割る）ことを検算する。'],
        )
        pww=l.line('PwW','W単位の理論水動力',T(1000)*T('9.8')*a*b,'W',step_text='SI基本単位 ρ × g × Q × H により、水が受け取る W 単位の動力 PwW を求める。')
        z=l.line('Pw','kWに換算した理論水動力',pww/T(1000),'kW',step_text='1 kW ＝ 1000 W の関係から PwW を 1000 で割り、kW 単位の水動力 Pw に換算する。')
        r=l.line('η','小数に換算したポンプ効率',c/T(100),'',step_text='ポンプ効率の百分率 [%] を 100 で割り、無次元の小数効率 η に直す。')
        return l,l.line('P','ポンプ軸に必要な軸入力',z/r,'kW',step_text='水動力 Pw [kW] を小数効率 η で割り、ポンプ軸入力 P [kW] を求める。'),1000
    if k=='hydro_cf':
        l=Lesson(
            '定格出力 [MW]・集計時間 [h]・実発電電力量 [MWh] の3量から、百分率ではなく「小数の設備利用率 u」を求める点を確認する。',
            '定格で全期間運転した基準電力量 Emax ＝ 定格出力 × 時間 [MWh] を出し、実発電電力量を Emax で割る（u ＝ E ÷ Emax）。',
            'MW × h ＝ MWh なので分子・分母がともに MWh でそろい、比 u は単位なしの小数（0 ＜ u ≦ 1）になる。',
            '分子の実発電電力量と分母の基準電力量 Emax に同一の集計期間を用いる場合。',
            '①分母と分子を逆にして 1 を超える値（Emax ÷ E）にする誤りは E ÷ Emax に直す。②時間を掛け忘れ MWh を MW で直接割らない。③停止率（1 − u）、24 時間の二重換算、小数をさらに 100 で割る % 二重換算に注意する。',
            '集計期間ずっと定格出力を出し続けた電力量 Emax を基準の箱とし、実際に発生した電力量がその何割を占めるかを小数で表す。',
            fast_extra=['設問は小数指定なので、求めた比 u（0〜1）をさらに 100 で割ったり % 倍したりしない。'],
        )
        d=l.line('Emax','定格出力で全期間運転した場合の基準電力量',a*b,'MWh',step_text='定格出力 [MW] に集計期間 [h] を掛け、基準電力量 Emax [MWh] を求める。')
        upct=l.line('upct','百分率で表した設備利用率',(c/d)*T(100),'%',step_text='実発電電力量 [MWh] と基準電力量 Emax [MWh] の比に 100 を掛け、百分率の目安 upct [%] を確認する。')
        return l,l.line('u','小数で表した設備利用率',upct/T(100),'',step_text='設問の小数指定に合わせ、upct を 100 で割った無次元の設備利用率 u（＝ 実発電電力量 ÷ Emax）を求める。'),1
    if k=='dist_daily':
        l=Lesson('期間を通した電力量どうしを比べる。','実績の電力量を、その期間ずっと基準出力だった場合の電力量で割る。',
                 '電力と時間をそれぞれ同じ単位で扱えば比から単位が消える。',
                 '同じ集計期間を分子と分母に使う。','電力と電力量をそのまま割り比べない。',
                 '一日なら、時刻別の出力を長方形の高さと見て、その面積の合計を比べる。')
        h=l.line('tb','低負荷の時間',T(24)-b,'h');e=l.line('E','実際の電力量',a*b+c*h,'kWh')
        m=l.line('Emax','最大電力を一日続けた場合の電力量',T(24)*a,'kWh');return l,l.line('u','日負荷率',e/m,''),1
    if k=='line_loss':
        l=Lesson(
            '与えられた抵抗 R [Ω] が導体1本分であり、電流 I [A] が線電流の実効値であることを確認する。',
            '導体1本の抵抗損 P1 ＝ R × I² [W] を3本分（3倍）して Pw ＝ 3 P1 [W] とし、1000 で割って P [kW] に換算する。',
            'Ω × A² ＝ W なので、3本分の合計 Pw [W] を 1 kW ＝ 1000 W で割ると kW になる。',
            '平衡三相3線式で、3本の導体それぞれに同じ実効値の線電流 I [A] が流れ、漏れ電流を無視できる場合。',
            '①導体1本分の I²R で止める誤りや単相2線式の 2I²R にする誤りは、三相3線式なので 3I²R に直す。②線電流が直接与えられているのに √3 を掛けたり割ったりして 9I²R や I²R/3 にしない（√3 は線間電圧を使う電力式の係数）。③W と kW の 1000 倍単位ズレに注意する。',
            '3本の送電線それぞれに線電流 I が流れてジュール熱 I²R が発生するため、三相合計の線路損失は1本分のちょうど3倍になる。',
            fast_extra=['W で求めた 3I²R をそのまま選ばず、1000 で割った kW 値と照合する。'],
        )
        z=l.line('P1','導体1本あたりの抵抗損',a*b.sq(),'W',step_text='1線の抵抗 [Ω] に線電流 [A] の二乗を掛け、導体1本分の抵抗損 P1 [W] を求める。')
        pw_tot=l.line('Pw','3本合計の線路損失（W単位）',T(3)*z,'W',step_text='三相3線式の導体3本分を合計し、W 単位の全線路損失 Pw ＝ 3 × P1 [W] を求める。')
        return l,l.line('P','kWに換算した3本合計の有効電力損失',pw_tot/T(1000),'kW',step_text='1 kW ＝ 1000 W の単位換算として Pw を 1000 で割り、有効電力損失 P [kW] を求める。'),1000
    if k=='sub_copper':
        l=Lesson('一定の損失と、負荷で変わる損失に分ける。','定格負荷損だけに電流比の二乗を掛け、無負荷損を足す。','% は 100 で割ってから二乗する。','電圧と温度が一定である。','無負荷損まで電流比で縮めない。','電流を半分にすると巻線の発熱は四分の一になるが、一定の損失は残る。')
        r=l.line('r','定格に対する電流の割合',c/100,'');p=l.line('Pc','この電流での負荷損',a*r.sq(),'kW');return l,l.line('P','合計の損失',p+b,'kW'),1000
    if k=='dist_dc':
        l=Lesson(
            '直流2線式の配電線では往路と復路の2本それぞれで電圧降下が生じ、負荷端子の受電端電圧 Vr が問われている点を確認する。',
            '1線あたりの電圧降下 dV ＝ R × I [V] を求め、往復2本分の 2dV を送電端電圧 Vs から引いて Vr ＝ Vs − 2dV [V] を出す。',
            '抵抗 [Ω] × 電流 [A] ＝ 電圧降下 [V] なので、そのまま送電端電圧 [V] から差し引ける。',
            '直流2線式で往路と復路に同じ負荷電流 I [A] が流れ、各導体の抵抗がともに R [Ω] の場合。',
            '①片道1線分だけの電圧降下（Vs − dV）で止めたり、往復を二重計上（Vs − 4dV）しない（必ず往復2本分の 2dV）。②送電端と受電端を逆にして 2dV を足さない（受電端は送電端より低い）。③線路損失を無視して送電端電圧そのままを選ばない。',
            '電流は往路を通って負荷へ行き復路を通って電源へ戻るため、往路と復路の両方の抵抗で同じ電圧降下 dV が生じ、負荷に届く電圧は送電端より 2dV だけ低くなる。',
        )
        z=l.line('dV','往路・復路1線あたりの電圧降下',a*b,'V',step_text='1線あたりの抵抗 [Ω] に負荷電流 [A] を掛け、1本分の電圧降下 dV [V] を求める。')
        return l,l.line('Vr','往復2線分の降下を引いた受電端の電圧',c-T(2)*z,'V',step_text='往復2本分の電圧降下 2×dV を送電端電圧 [V] から引き、受電端の負荷端子電圧 Vr [V] を求める。'),1
    if k=='steam_input':
        l=Lesson(
            '燃料供給量が毎秒 [kg/s]、低位発熱量が [MJ/kg]、発電端熱効率が [%] で与えられている点を確認する。',
            '毎秒の投入熱量 Q ＝ 燃料流量 × 発熱量 [MW] に、小数へ直した熱効率 η を掛けて発電端出力 P ＝ Q × η [MW] を求める。',
            'kg/s × MJ/kg ＝ MJ/s ＝ 10⁶ J/s ＝ MW なので単位換算係数なしで MW になり、効率 % は 100 で割って小数 η にする。',
            '定常運転で低位発熱量基準の投入熱量と発電端熱効率の定義が一致している場合。',
            '①熱効率 η を掛け忘れて投入熱量 Q [MW] を選ぶ誤りや、逆に Q ÷ η と割る誤りは Q × η に直す。②排熱損失 (1 − η)Q を選ばない。③毎秒 [kg/s] を毎分と誤認して 60 で割るミスや、MJ/s（MW）と kJ/s（kW）の 1000 倍取り違えに注意する。',
            '毎秒ボイラへ入る燃料の化学エネルギー Q [MJ/s ＝ MW] のうち、発電端熱効率 η の割合だけが発電機端の有効電力 P [MW] として取り出される。',
            fast_extra=['1 MJ/s ＝ 1 MW であることを確認し、不要な 1000 倍・60 割りを入れない。'],
        )
        qkjs=l.line('QkW','kWに換算した毎秒の投入熱量',a*b*T(1000),'kW',step_text='1 MJ ＝ 1000 kJ より毎秒の投入熱量を kJ/s ＝ kW 単位の QkW として確認する。')
        z=l.line('Q','MWに換算した毎秒の投入熱量',qkjs/T(1000),'MW',step_text='1 MW ＝ 1000 kW（すなわち 1 MJ/s ＝ 1 MW）より、MW 単位の投入熱量 Q を求める。')
        r=l.line('η','小数に換算した発電端熱効率',c/T(100),'',step_text='発電端熱効率 [%] を 100 で割り、小数効率 η に換算する。')
        return l,l.line('P','発電端有効出力',z*r,'MW',step_text='投入熱量 Q [MW] に小数効率 η を掛け、発電端有効出力 P [MW] を求める。'),10**6
    if k=='sub_ct':
        l=Lesson(
            '理想変流器の定格一次電流と定格二次電流の比（変流比）から、実際の一次実効電流に対応する二次電流計の指示値 I2 を求める点を確認する。',
            '一次から二次への縮小倍率 k ＝ 定格二次電流 ÷ 定格一次電流 を求め、実際の一次電流に掛けて I2 ＝ I1 × k [A] を出す。',
            'A ÷ A の比 k は無次元であり、実際の一次電流 [A] に掛けるとそのまま二次電流 [A] になる。',
            '理想変流器として変流比が定格一次電流／定格二次電流に等しく、誤差を無視できる場合。',
            '①負荷率や変流比を逆向きに掛けて過大な電流にしない。②定格二次電流そのものや一次電流を無換算のまま選ばない。③定格までの余裕（定格二次電流 − I2）と実際の指示値 I2 を取り違えない。',
            '変流器は大きな一次電流を計器で測れる小さな二次電流へ定格比どおりに縮小するため、一次電流が定格の何割かがそのまま二次電流にも比例して現れる。',
        )
        r=l.line('k','二次から見た変換の倍率（定格二次÷定格一次）',b/a,'',step_text='定格二次電流 [A] を定格一次電流 [A] で割り、一次から二次への縮小倍率 k を求める。')
        return l,l.line('I2','二次電流計が示す二次側の電流',c*r,'A',step_text='実際の一次電流 [A] に縮小倍率 k を掛け、二次電流計の指示値 I2 [A] を求める。'),1
    if k=='sub_tap':
        l=Lesson('どちらが一次、どちらが二次の定格値かを読む。','二次定格と一次定格の比を、実際の一次の値に掛ける。',
                 '同じ単位どうしの比には単位が付かない。','無負荷の理想変圧器で巻数比を使う。',
                 '定格比を逆向きに掛けない。','目盛りの縮尺を決めてから、実際の一次側の読みを二次側へ移す。')
        r=l.line('k','二次から見た変換の倍率',b/a,'');return l,l.line('V2','二次側の電圧',c*r,'V'),1
    if k=='turbine_pair':
        if not i:
            l=Lesson(
                '小問(a)では所内電力を引く前の「発電機端子出力 Pg」が問われている点を確認する。',
                '水車軸動力 Pm [kW] に、発電機効率を小数に直した ηg を掛けて Pg ＝ Pm × ηg [kW] を求める。',
                '効率 [%] を 100 で割って小数 ηg にすれば、kW × 無次元 ＝ kW（1000 kW 以上は MW 表示）のまま求まる。',
                '水車軸動力 Pm がすべて発電機へ伝わり、発電機効率 ηg で電気出力 Pg に変換される場合。',
                '①効率を掛けずに軸動力 Pm を選ぶ誤りや、Pm ÷ ηg と割る誤りは Pm × ηg に直す。②この段階で所内電力率まで引いたり、発電機損失 (1 − ηg)Pm を答えない。③kW と W の 1000 倍単位ズレに注意する。',
                '水車軸の機械動力 Pm のうち、発電機内部の損失を除いた割合 ηg が発電機端子の電力 Pg として出力される。',
            )
            f=l.line('ηg','小数に換算した発電機効率',b/T(100),'',step_text='発電機効率 [%] を 100 で割り、無次元の小数効率 ηg に換算する。')
            z=l.line('Pg','発電機端子の有効出力',a*f,'kW',step_text='水車軸動力 [kW] に発電機効率 ηg を掛け、発電機端子出力 Pg [kW] を求める。')
            return l,z,1000
        l=Lesson(
            '小問(b)では発電機端子出力 Pg から所内消費分を差し引いた「送電端出力 Pnet」が問われている点を確認する。',
            '未丸めの発電機出力 Pg ＝ Pm × ηg に、送電端に残る割合 ksend ＝ 1 − 所内率÷100 を掛けて Pnet ＝ Pg × ksend を求める。',
            '所内率 [%] を 100 で割った小数を 1 から引けば、Pg [kW] に掛けるだけで送電端出力 Pnet [kW] が出る。',
            '所内電力が発電機端子出力 Pg に対する百分率で定義され、他の損失がない場合。',
            '①小問(a)の有効数字3桁丸め値を再代入せず、未丸めの Pg を使う。②所内消費分 Pg × (所内率÷100) だけを選んで答えない。③ksend で割ったり二重に掛けたりするミスや、kW⇄W の 1000 倍換算ミスを避ける。',
            '発電機端子で生まれた電力 Pg の一部は発電所内の補機で消費され、残りの割合 ksend が系統へ送出される送電端出力 Pnet になる。',
        )
        f=l.line('ηg','小数に換算した発電機効率',b/T(100),'',step_text='発電機効率 [%] を 100 で割り、小数効率 ηg に換算する。')
        pg=l.line('Pg','未丸めの発電機端子出力',a*f,'kW',step_text='水車軸動力 [kW] に ηg を掛け、丸め前の発電機端子出力 Pg [kW] を求める。')
        ks=l.line('ksend','所内電力を除いて系統へ送れる割合',T(1)-c/T(100),'',step_text='所内電力率 [%] を 100 で割って 1 から引き、送電端に残る割合 ksend を求める。')
        z=l.line('Pnet','系統へ送出できる送電端出力',pg*ks,'kW',step_text='発電機端子出力 Pg [kW] に ksend を掛け、送電端出力 Pnet [kW] を求める。')
        return l,z,1000
    if k=='heat_pair':
        if not i:
            l=Lesson(
                '小問(a)では発電機に入る前の「タービン軸出力 Pm」が問われている点を確認する。',
                '入口・出口の比エンタルピー差 Δh ＝ h1 − h2 [kJ/kg] に蒸気流量 [kg/s] を掛けて Pm [kW] を求める。',
                'kg/s × kJ/kg ＝ kJ/s ＝ 1000 J/s ＝ kW（1000 kW 以上なら MW 表示）となり、1000 の追加乗除は不要。',
                '運動・位置エネルギー変化と放熱を無視できる定常流タービンの場合。',
                '①出口エンタルピーを引かず入口熱流 m×h1 にする誤り、出口側 m×h2 にする誤り、和 h1＋h2 にする誤りは、必ず差 Δh ＝ h1 − h2 に直す。②軸出力の設問で発電機効率 ηg まで掛けない。③kJ/s ＝ kW を誤ってさらに 1000 で割らない。',
                '蒸気 1 kg がタービンを通過するときに失う比エンタルピー差 Δh が機械仕事に変わるため、毎秒の蒸気質量を掛けるとそのままタービン軸出力 Pm [kW] になる。',
            )
            h=l.line('Δh','蒸気1kgあたりの比エンタルピー差',b-c,'kJ/kg',step_text='入口比エンタルピーから出口比エンタルピーを引き、仕事に変わる比エンタルピー差 Δh [kJ/kg] を求める。')
            pmw=l.line('PmW','W単位に換算したタービン軸出力',a*h*T(1000),'W',step_text='1 kJ ＝ 1000 J より、質量流量 [kg/s] × Δh [kJ/kg] × 1000 で W 単位の軸出力 PmW [W] を確認する。')
            z=l.line('Pm','kW単位のタービン軸出力',pmw/T(1000),'kW',step_text='1 kW ＝ 1000 W より PmW を 1000 で割り、kW 単位のタービン軸出力 Pm（1000 kW 以上は MW 表示）を求める。')
            return l,z,1000
        l=Lesson(
            '小問(b)ではタービン軸出力 Pm に発電機効率を反映した「発電機端子出力 Pg」が問われている点を確認する。',
            '未丸めの軸出力 Pm ＝ 蒸気流量 × (h1 − h2) [kW] に、小数へ直した発電機効率 ηg を掛けて Pg ＝ Pm × ηg [kW] を求める。',
            '発電機効率 [%] を 100 で割って小数 ηg に直せば、Pm [kW] × ηg がそのまま Pg [kW]（または ÷1000 で MW）になる。',
            'タービン軸出力が全量発電機へ伝達され、発電機効率 ηg で電力に変換される場合。',
            '①発電機効率を掛け忘れて軸出力 Pm を選ばない。②Pm ÷ ηg と割る誤りや ηg を2回掛ける誤りは Pm × ηg に直す。③発電機損失 (1 − ηg)Pm を答えるミス、小問(a)丸め値の流用、kW⇄W の 1000 倍単位ズレを避ける。',
            'タービン軸が発生した機械出力 Pm [kW] のうち、発電機効率 ηg の割合が端子から有効電力 Pg として取り出される。',
        )
        h=l.line('Δh','蒸気1kgあたりの比エンタルピー差',b-c,'kJ/kg',step_text='入口と出口の比エンタルピー差 Δh ＝ h1 − h2 [kJ/kg] を求める。')
        pm=l.line('Pm','未丸めのタービン軸出力',a*h,'kW',step_text='kg/s × kJ/kg ＝ kW の関係から、蒸気流量に Δh を掛けて未丸めの軸出力 Pm [kW] を求める。')
        fg=l.line('ηg','小数に換算した発電機効率',v[3]/T(100),'',step_text='発電機効率 [%] を 100 で割り、小数効率 ηg に換算する。')
        z=l.line('Pg','発電機端子に取り出せる有効電力',pm*fg,'kW',step_text='未丸めの軸出力 Pm [kW] に発電機効率 ηg を掛け、発電機端子出力 Pg [kW] を求める。')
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
            l=Lesson('抵抗 Rin に流れる信号源電流 Iin か、オペアンプ入力端子へ入る電流（0 A）かを区別する。',
                     '仮想接地で反転入力節点が 0 V になるため、Iin ＝ Vin ÷ Rin で入力電流を求める。',
                     'Rin を Ω→kΩ（÷1000）に直すと V ÷ kΩ ＝ mA（1 mA 未満は ×1000 で µA 表示）になる。',
                     '非反転端子を接地し、理想オペアンプの負帰還により線形動作する場合。',
                     '①オペアンプ端子電流の 0 A と混同しない。②Vin÷Rf、Vout÷Rin、Vin÷(Rin＋Rf) の誤代入や符号反転を避け、仮想接地節点までの Rin で Vin を割る。',
                     '負帰還により反転入力節点が接地と同電位（0 V）に保たれるため、入力源から見ると Rin の先が接地されたのと等価になる。')
            ri=l.line('Rink','kΩに換算した入力抵抗 Rin',p['rin']/1000,'kΩ',step_text='1 kΩ ＝ 1000 Ω より、入力抵抗 Rin を Ω から kΩ 単位の Rink へ換算する。')
            return l,l.line('Iin','信号源から入力抵抗 Rin へ流れる入力電流',p['vin']/ri,'mA',step_text='仮想接地（0 V）を用いて Vin [V] を Rink [kΩ] で割り、mA 単位の入力電流 Iin を求める。'),sp.Rational(1,1000)
        if inv:
            look='信号 Vin が入力抵抗 Rin を介して反転入力（－端子）に入り、＋端子が接地されていることを確認する。'
            rule='反転増幅の符号付き電圧利得 Av ＝ −(Rf ÷ Rin) を求め' + ('る。' if t=='gain' else '、Vout ＝ Av × Vin [V] を計算する。')
            trap=(
                '①非反転増幅の式 1＋Rf/Rin と取り違えたり、マイナス符号を落として正の Rf/Rin にしない（必ず −Rf/Rin）。'
                '②抵抗比を逆にした −Rin/Rf や受動分圧比 Rf/(Rin＋Rf)・Rin/(Rin＋Rf) にしない。'
                + ('' if t=='gain' else '③Vin が負のときは負×負で Vout が正になる符号計算と、mV⇄V（1 V ＝ 1000 mV）の単位換算を確認する。')
            )
            image='負帰還で反転入力節点が 0 V（仮想接地）に保たれ、Rin を流れる電流 Vin/Rin がそのまま Rf を出力側へ流れるため、出力電圧 Vout は入力と逆極性の −(Rf/Rin)Vin になる。'
        else:
            look='信号 Vin が非反転入力（＋端子）に直接入り、出力から Rf と Rin で－端子へ分圧帰還されていることを確認する。'
            rule='非反転増幅の電圧利得 Av ＝ 1 ＋ (Rf ÷ Rin) を求め' + ('る。' if t=='gain' else '、Vout ＝ Av × Vin [V] を計算する。')
            trap=(
                '①「1＋」を忘れて Rf/Rin にしたり、反転増幅の −Rf/Rin や 1−Rf/Rin と取り違えない（必ず 1＋Rf/Rin）。'
                '②抵抗比を逆にした 1＋Rin/Rf や、分圧比 Rin/(Rin＋Rf) をそのまま利得にしない。'
                + ('' if t=='gain' else '③Vin の符号をそのまま引き継ぐことと、mV⇄V（1 V ＝ 1000 mV）の単位換算を確認する。')
            )
            image='負帰還により－端子電位が＋端子の Vin と等しくなり、Rin と Rf の直列分圧 Vout × Rin/(Rin＋Rf) ＝ Vin を逆に解くと利得 Av ＝ 1＋Rf/Rin が導かれる。'
        l=Lesson(look,rule,
                 'Rin と Rf を同じ kΩ にそろえれば抵抗比 kr ＝ Rf÷Rin の単位は消え、Vout ＝ Av × Vin [V]（1 V 未満は ×1000 で mV 表示）になる。',
                 '理想オペアンプに負帰還が掛かり、出力電圧 Vout が電源電圧 ±Vs の範囲内で飽和せず線形動作する場合。',
                 trap,image)
        rink=l.line('Rink','kΩに換算した抵抗 Rin',p['rin']/T(1000),'kΩ',step_text='1 kΩ ＝ 1000 Ω より Rin を kΩ 単位の Rink に換算して問題文の表示単位とそろえる。')
        rfk=l.line('Rfk','kΩに換算した帰還抵抗 Rf',p['rf']/T(1000),'kΩ',step_text='同様に帰還抵抗 Rf を 1000 で割り、kΩ 単位の Rfk に換算する。')
        ratio=l.line('kr','帰還抵抗と入力側抵抗の比 Rf/Rin',rfk/rink,'',step_text='同じ kΩ 単位どうしで Rfk ÷ Rink を計算し、無次元の抵抗比 kr を求める。')
        g=l.line('Av','符号を含む電圧利得 Vout/Vin',(T(0)-ratio if inv else T(1)+ratio),'',
                 step_text=('反転増幅の符号を付けて電圧利得 Av ＝ −kr を求める。' if inv else '非反転増幅の 1 を加えて電圧利得 Av ＝ 1 ＋ kr を求める。'))
        if t=='gain':return l,g,1
        if t=='vout':return l,l.line('Vout','接地基準の出力電圧',p['vin']*g,'V',step_text='入力電圧 Vin [V] に電圧利得 Av を掛け、出力電圧 Vout [V]（1 V 未満は mV 換算表示）を求める。'),1
    if k.startswith('npn'):
        fixed=k=='npn_fixed'
        if fixed:
            rule_map={
                'ib':'ベース抵抗の両端電圧 VRB ＝ VCC − VBE を RB [kΩ] で割って IBmA [mA] を出し、1000 倍して IB [µA] に換算する。',
                'ic':'IBmA ＝ (VCC − VBE) ÷ RB [mA] を先に求め、直流電流増幅率 β を掛けて IC ＝ β × IBmA [mA] を出す。',
                'vce':'IC ＝ β × (VCC − VBE) ÷ RB [mA] からコレクタ抵抗の電圧降下 VRC ＝ IC × RC [V] を出し、VCC から引いて VCE を求める。',
            }
            trap_map={
                'ib':'①VBE を引き忘れて VCC÷RB にしたり、(VCC＋VBE)÷RB にする誤りは (VCC−VBE)÷RB に直す。②コレクタ抵抗 RC を分母に足さない。③IC（β倍）や IE（(β＋1)倍）との混同、mA→µA（×1000）の単位換算漏れに注意する。',
                'ic':'①VBE の引き忘れ（VCC÷RB×β）や加算ミスを避ける。②β を掛け忘れてベース電流 IB のまま答えない。③エミッタ電流 IE ＝ (β＋1)IB と混同しない。④kΩ と mA・µA の単位桁を確認する。',
                'vce':'①コレクタ抵抗の電圧降下 IC×RC をそのまま VCE として選ばない（必ず VCC − IC×RC）。②RC に流す電流を IB や IE にしない（コレクタ枝の電流は IC）。③VCB ＝ VCE − VBE や VBE そのものと混同しない。',
            }
            l=Lesson(
                'エミッタが直接接地（VE ＝ 0 V）された固定バイアス回路であり、問われている量が ' + {'ib':'ベース電流 IB','ic':'コレクタ電流 IC','vce':'コレクタ・エミッタ間電圧 VCE'}[t] + ' であることを確認する。',
                rule_map[t],
                '抵抗を kΩ にそろえると V ÷ kΩ ＝ mA、1 mA ＝ 1000 µA、また mA × kΩ ＝ V となって単位換算が一貫する。',
                'NPNトランジスタが能動領域（IB ＞ 0 かつ VCE ＞ VBE）で動作し、IC ＝ β IB が成り立つ場合。',
                trap_map[t],
                'エミッタ接地ではベースの電位がそのまま VBE に固定されるため、RB の両端電圧 VCC − VBE から IB が一意に決まり、β 倍した IC と RC の電圧降下から VCE が順に定まる。',
            )
            rbk=l.line('RBk','kΩに換算したベース抵抗 RB',p['rb']/T(1000),'kΩ',step_text='1 kΩ ＝ 1000 Ω より、ベース抵抗 RB を kΩ 単位の RBk に換算する。')
            d=l.line('VRB','ベース抵抗 RB に掛かる電圧',p['vcc']-p['vbe'],'V',step_text='電源電圧 VCC からベース・エミッタ間電圧 VBE を引き、RB に掛かる電圧 VRB [V] を求める。')
            ib_ma=l.line('IBmA','mA単位のベース電流',d/rbk,'mA',step_text='V ÷ kΩ ＝ mA の関係から VRB ÷ RBk を計算し、mA 単位のベース電流 IBmA を求める。')
            if t=='ib':
                return l,l.line('IB','µAに換算したベース電流',ib_ma*T(1000),'µA',step_text='1 mA ＝ 1000 µA の単位換算として IBmA に 1000 を掛け、µA 単位のベース電流 IB を求める。'),sp.Rational(1,10**6)
            ic=l.line('IC','mA単位のコレクタ電流',p['beta']*ib_ma,'mA',step_text='ベース電流 IBmA [mA] に直流電流増幅率 β を掛け、コレクタ電流 IC [mA] を求める。')
            if t=='ic': return l,ic,sp.Rational(1,1000)
            rck=l.line('RCk','kΩに換算したコレクタ抵抗 RC',p['rc']/T(1000),'kΩ',step_text='1 kΩ ＝ 1000 Ω より、コレクタ抵抗 RC を kΩ 単位の RCk に換算する。')
            vrc=l.line('VRC','コレクタ抵抗 RC での電圧降下',ic*rck,'V',step_text='mA × kΩ ＝ V より IC × RCk を計算し、コレクタ抵抗の電圧降下 VRC [V] を求める。')
            return l,l.line('VCE','エミッタ基準のコレクタ・エミッタ間電圧',p['vcc']-vrc,'V',step_text='エミッタ接地（VE ＝ 0 V）なので VCC から電圧降下 VRC を引き、端子間電圧 VCE [V] を求める。'),1
        # npn_divider
        l=Lesson(
            'ベース電流を無視しない分圧バイアス回路なので、R1・R2 をテブナン等価電源（Vth, Rth）に置き換え、RE に流れる IE ＝ (β＋1)IB を考慮する点を確認する。',
            'Vth ＝ VCC×R2/(R1＋R2)、Rth ＝ R1×R2/(R1＋R2) [kΩ] を求め、IB ＝ (Vth − VBE) ÷ [Rth ＋ (β＋1)RE] でベース電流を出してから目的量を計算する。',
            'R1・R2・RE・RC をすべて kΩ にそろえると V ÷ kΩ ＝ mA、さらに IB は ×1000 で µA、電位は mA × kΩ ＝ V で求まる。',
            'NPNトランジスタが能動領域にあり、ベース電流による分圧点電位の低下（Rth での電圧降下）を無視しない条件。',
            '①エミッタ帰還 (β＋1)RE を忘れて (Vth−VBE)÷Rth にする誤りや、逆に Rth を省いて (Vth−VBE)÷[(β＋1)RE] にする誤りは分母を Rth＋(β＋1)RE に直す。'
            '②VBE の引き忘れ・加算ミス、RC をベース分母へ混ぜるミス、IC/IE と IB の取り違え、VCE でエミッタ電位 VE を引き忘れるミス（VC のまま答える）、mA⇄µA の 1000 倍単位ズレに注意する。',
            '分圧回路 R1・R2 は開放電圧 Vth と内部抵抗 Rth の等価電源に見え、エミッタ抵抗 RE には (β＋1)IB が流れるためベース側から見ると (β＋1)RE の直列抵抗として働く。',
        )
        r1k=l.line('R1k','kΩに換算した電源側分圧抵抗 R1',p['r1']/T(1000),'kΩ',step_text='1 kΩ ＝ 1000 Ω より分圧抵抗 R1 を kΩ 単位の R1k に換算する。')
        r2k=l.line('R2k','kΩに換算した接地側分圧抵抗 R2',p['r2']/T(1000),'kΩ',step_text='同様に分圧抵抗 R2 を kΩ 単位の R2k に換算する。')
        vt=l.line('Vth','ベース分圧回路のテブナン開放電圧',p['vcc']*r2k/(r1k+r2k),'V',step_text='ベースを切り離した分圧比 R2k/(R1k＋R2k) を VCC に掛け、開放電圧 Vth [V] を求める。')
        rt=l.line('Rth','ベースから見た分圧回路のテブナン等価抵抗',r1k*r2k/(r1k+r2k),'kΩ',step_text='R1k と R2k の並列合成抵抗を計算し、等価内部抵抗 Rth [kΩ] を求める。')
        rek=l.line('REk','kΩに換算したエミッタ抵抗 RE',p['re']/T(1000),'kΩ',step_text='エミッタ抵抗 RE を 1000 で割り、kΩ 単位の REk に換算する。')
        req=l.line('Req','ベース側から見たエミッタ帰還込みの合成抵抗',rt+(p['beta']+T(1))*rek,'kΩ',step_text='IE ＝ (β＋1)IB により REk を (β＋1) 倍して Rth に足し、ベース回路の合成抵抗 Req [kΩ] を求める。')
        d=l.line('Vd','ベース回路の合成抵抗に掛かる有効電圧',vt-p['vbe'],'V',step_text='テブナン開放電圧 Vth から VBE を引き、有効駆動電圧 Vd [V] を求める。')
        ib_ma=l.line('IBmA','mA単位のベース電流',d/req,'mA',step_text='Vd [V] を合成抵抗 Req [kΩ] で割り、mA 単位のベース電流 IBmA を求める。')
        if t=='ib':
            return l,l.line('IB','µAに換算したベース電流',ib_ma*T(1000),'µA',step_text='1 mA ＝ 1000 µA より IBmA に 1000 を掛け、選択肢と同じ µA 単位のベース電流 IB に換算する。'),sp.Rational(1,10**6)
        ic=l.line('IC','mA単位のコレクタ電流',p['beta']*ib_ma,'mA',step_text='IBmA [mA] に β を掛け、コレクタ電流 IC [mA] を求める。')
        if t=='ic': return l,ic,sp.Rational(1,1000)
        ie=l.line('IE','mA単位のエミッタ電流',ib_ma+ic,'mA',step_text='ベース電流 IBmA とコレクタ電流 IC を足し、エミッタ電流 IE [mA] を求める。')
        vc=l.line('VC','接地基準のコレクタ電位',p['vcc']-ic*(p['rc']/T(1000)),'V',step_text='VCC からコレクタ抵抗での電圧降下 IC × (RC÷1000) を引き、コレクタ電位 VC [V] を求める。')
        ve=l.line('VE','接地基準のエミッタ電位',ie*rek,'V',step_text='エミッタ電流 IE [mA] に REk [kΩ] を掛け、エミッタ電位 VE [V] を求める。')
        return l,l.line('VCE','エミッタ基準のコレクタ・エミッタ間電圧',vc-ve,'V',step_text='コレクタ電位 VC からエミッタ電位 VE を引き、端子間電圧 VCE [V] を求める。'),1
    if k=='zener':
        if t=='il':
            l=Lesson(
                'ツェナーダイオードが負荷抵抗 RL と並列に逆方向導通しているため、負荷 RL の両端電圧がツェナー電圧 VZ に固定されている点を確認する。',
                '負荷 RL に掛かる電圧は電源 VS ではなく VZ なので、IL ＝ VZ ÷ RL で負荷電流を求めて mA で表す。',
                'RL を kΩ にそろえれば V ÷ kΩ ＝ mA になり、Ω で計算した A 値に 1000 を掛けても同じく mA（1 A ＝ 1000 mA）になる。',
                'ツェナーダイオードが定電圧領域（IZ ＞ 0 かつ消費電力 PZ ＜ Pmax）で正常に定電圧動作している場合。',
                '①電源電圧を直接使って VS÷RL とする誤りや、RS と単純直列とみなして VS÷(RS＋RL) にする誤りは、定電圧 VZ÷RL に直す。'
                '②直列抵抗の電流 IS ＝ (VS−VZ)÷RS やツェナー電流 IZ ＝ IS−IL、さらに VZ÷RS と取り違えない。③A と mA（×1000）の単位換算を確認する。',
                '並列のツェナーダイオードが出力端子電圧を一定の VZ [V] に保つため、負荷抵抗 RL には常に VZ が加わり、オームの法則 IL ＝ VZ ÷ RL だけで負荷電流が決まる。',
            )
            rlk=l.line('RLk','kΩに換算した負荷抵抗 RL',p['rl']/T(1000),'kΩ',step_text='1 kΩ ＝ 1000 Ω より、負荷抵抗 RL [Ω] を 1000 で割って kΩ 単位の RLk を確認する。')
            ila=l.line('ILA','A単位で求めた負荷電流',p['vz']/p['rl'],'A',step_text='定電圧に保たれた負荷端子電圧 VZ [V] を負荷抵抗 RL [Ω] で割り、A 単位の負荷電流 ILA を求める。')
            return l,l.line('IL','mAに換算した負荷電流',p['vz']/rlk,'mA',step_text='1 A ＝ 1000 mA（すなわち VZ [V] ÷ RLk [kΩ] ＝ ILA × 1000）により、mA 単位の負荷電流 IL に換算する。'),sp.Rational(1,1000)
        if t=='is':
            l=Lesson(
                '電源から回路全体へ供給される電流 IS は、すべて直列抵抗 RS を通過してから負荷枝とツェナー枝に分流する点を確認する。',
                '直列抵抗 RS の両端電圧 VRS ＝ VS − VZ を先に求め、RS で割って IS ＝ (VS − VZ) ÷ RS を mA へ換算する。',
                'V ÷ Ω ＝ A で求めた電流に 1000 を掛けると mA（1 A ＝ 1000 mA）になり、RS を kΩ（÷1000）にして V ÷ kΩ で割っても一致する。',
                'ツェナーダイオードが逆方向導通して並列節点の電位を VZ [V] に保ち、IZ ＞ 0・PZ ＜ Pmax を満たす場合。',
                '①VZ を引き忘れて VS÷RS にする誤りや VZ÷RS にする誤り、ツェナーを無視して VS÷(RS＋RL) にする誤りは (VS−VZ)÷RS に直す。'
                '②負荷電流 IL ＝ VZ÷RL やツェナー電流 IZ ＝ IS−IL、あるいは IS＋IL と取り違えない。③A→mA（×1000）の単位換算漏れに注意する。',
                '直列抵抗 RS の入力側は電源電圧 VS、出力側はツェナーで固定された VZ になるため、その電位差 VS − VZ を RS で割れば電源供給電流 IS が直接求まる。',
            )
            vrs=l.line('VRS','直列抵抗 RS に掛かる差電圧',p['vs']-p['vz'],'V',step_text='電源電圧 VS からツェナー電圧 VZ を引き、直列抵抗 RS の両端電圧 VRS [V] を求める。')
            isa=l.line('ISA','A単位の電源供給電流',vrs/p['rs'],'A',step_text='差電圧 VRS [V] を直列抵抗 RS [Ω] で割り、A 単位の電源供給電流 ISA を求める。')
            return l,l.line('IS','mAに換算した電源供給電流',isa*T(1000),'mA',step_text='1 A ＝ 1000 mA の単位換算として ISA に 1000 を掛け、mA 単位の供給電流 IS を求める。'),sp.Rational(1,1000)
        l=Lesson('直列抵抗 RS を通る全電流 IS が、並列節点で負荷電流 IL とツェナー電流 IZ に分かれる点を見る。',
                 'IS ＝ (VS − VZ) ÷ RS と IL ＝ VZ ÷ RL をそれぞれ mA で求め、差 IZ ＝ IS − IL' + (' を出す。' if t=='iz' else ' に VZ を掛けて消費電力 PZ [mW] を出す。'),
                 'V ÷ kΩ ＝ mA（または A × 1000 ＝ mA）、さらに V × mA ＝ mW を使うと単位が直結する。',
                 '逆方向のツェナー電流 IZ ＞ 0 が流れ、許容電力 Pmax 未満で出力電圧を VZ に保つ場合。',
                 '①IS のすべてがツェナーへ流れるとみなしたり、節点で差ではなく和 IS＋IL を取らない（必ず IZ ＝ IS − IL）。②PZ では VS×IZ や (VS−VZ)×IZ、負荷電力 VZ×IL と混同しない。',
                 '電源から RS を通って届く電流 IS のうち、負荷 RL が消費する IL を差し引いた残り IZ だけをツェナーダイオードが引き受ける。')
        d=l.line('VRS','直列抵抗 RS に掛かる電圧',p['vs']-p['vz'],'V',step_text='電源電圧 VS からツェナー電圧 VZ を引き、RS の両端電圧 VRS [V] を求める。')
        i=l.line('IS','mA単位の電源供給電流',(d/p['rs'])*T(1000),'mA',step_text='VRS ÷ RS [A] に 1000 を掛けて A→mA 換算し、電源供給電流 IS [mA] を求める。')
        il=l.line('IL','mA単位の負荷電流',p['vz']/(p['rl']/T(1000)),'mA',step_text='出力電圧 VZ [V] を kΩ 換算した負荷抵抗 RL÷1000 で割り、負荷電流 IL [mA] を求める。')
        iz=l.line('IZ','ツェナーダイオードを流れる電流',i-il,'mA',step_text='節点の電流則により供給電流 IS から負荷電流 IL を引き、ツェナー電流 IZ [mA] を求める。')
        if t=='iz':return l,iz,sp.Rational(1,1000)
        return l,l.line('PZ','ツェナーダイオードの消費電力',p['vz']*iz,'mW',step_text='ツェナー電圧 VZ [V] にツェナー電流 IZ [mA] を掛け、消費電力 PZ [mW] を求める。'),sp.Rational(1,1000)
    raise ValueError('HOLD:2WAY_FAMILY')


def _ac(k,t,p):
    r,v=p['r_ohm'],p['v_rms']
    lm=T(p['l_h'].value*1000); cu=T(p['c_f'].value*10**6)
    if k=='parallel_resonance':
        if t=='f0_hz':
            l=Lesson(
                'R・L・C がすべて並列に接続された理想素子の並列共振回路であり、共振周波数 f0 [Hz] が問われている点を確認する。',
                'L を mH→H（÷1000）、C を µF→F（÷10⁶）に換算し、ω0 ＝ 1 ÷ √(L×C) をさらに 2π で割って f0 ＝ 1 ÷ (2π√(LC)) [Hz] を求める。',
                '1 mH × 1 µF ＝ 10⁻³ H × 10⁻⁶ F ＝ 10⁻⁹ s²。角周波数 ω0 [rad/s] から周波数 f0 [Hz] へ直すには必ず 2π で割る。',
                'コイル L とコンデンサ C の内部損失を無視できる並列 RLC 回路の場合（並列抵抗 R は共振周波数 f0 に影響しない）。',
                '①2π で割り忘れて角周波数 ω0 [rad/s] の数値をそのまま Hz として選ばない。②2 を逆に掛けて 2f0 にしたり、2π で二重に割らない。③RC 回路や RL 回路の折点周波数 1/(2πRC)・R/(2πL) と混同しない。',
                '並列共振ではコンデンサの進みサセプタンス ωC とコイルの遅れサセプタンス 1/(ωL) が等しくなって打ち消し合うため、ω0 ＝ 1/√(LC) から一意に f0 ＝ ω0/(2π) が決まる。',
            )
            lh=l.line('LH','Hに換算したインダクタンス L',lm/T(1000),'H',step_text='1 H ＝ 1000 mH より、コイルの L [mH] を 1000 で割って H 単位の LH に換算する。')
            cf=l.line('CF','Fに換算した静電容量 C',cu/T(10**6),'F',step_text='1 F ＝ 10⁶ µF より、コンデンサの C [µF] を 1000000 で割って F 単位の CF に換算する。')
            lc=l.line('LC','SI単位での L と C の積',lh*cf,'s²',step_text='LH [H] と CF [F] を掛け合わせ、秒の二乗 [s²] 単位の積 LC を求める。')
            w=l.line('ω0','共振角周波数',T(1)/lc.root(),'rad/s',step_text='ω0 ＝ 1 ÷ √(LC) より、サセプタンスが相殺する共振角周波数 ω0 [rad/s] を求める。')
            return l,l.line('f0','共振周波数',w/(T(2)*Term(sp.pi,'π')),'Hz',step_text='1周期 ＝ 2π rad の関係から ω0 を 2π で割り、共振周波数 f0 [Hz] を求める。'),1
        l=Lesson(
            '理想並列 RLC 回路の並列共振時であり、L 枝と C 枝の無効電流が互いに逆位相で打ち消し合う点を確認する。',
            '共振時は L 枝と C 枝の合成電流が 0 A になるため、電源からは抵抗枝 R のみに電流が流れると見て Irms ＝ Vrms ÷ R [A]' + (' を求める。' if t=='i_rms_a' else ' から Z ＝ R [Ω] を得る。'),
            '共振時の特性リアクタンス X0 ＝ √(L/C) [Ω] で IL ＝ IC ＝ Vrms/X0 となり、差 IC − IL ＝ 0 A から実効電流は Vrms[V] ÷ R[Ω] ＝ A（1 A 未満は mA 表示）に簡約される。',
            'コイル L とコンデンサ C に直列内部抵抗がない理想並列 RLC 共振回路で、電源電圧 Vrms が実効値で与えられている場合。',
            '①直列共振（Z ＝ 0）と混同して電流 0 A や過大値にしたり、R を忘れて Vrms÷X0 を選ばない。②逆向きの IL と IC を同相で足して Vrms×(1/R＋2/X0) にしたり、直列回路の Vrms÷√(R²＋X0²) にしない。③実効値 Irms に √2 を掛けて最大値（波高値）を答えない。',
            '並列共振ではコイル枝の 90° 遅れ電流 IL とコンデンサ枝の 90° 進み電流 IC が同じ大きさで完全に相殺するため、電源端子からは純抵抗 R だけがつながっているように見える。',
        )
        lh=l.line('LH','Hに換算したインダクタンス L',lm/T(1000),'H',step_text='1 H ＝ 1000 mH より L [mH] を H 単位の LH に換算する。')
        cf=l.line('CF','Fに換算した静電容量 C',cu/T(10**6),'F',step_text='1 F ＝ 10⁶ µF より C [µF] を F 単位の CF に換算する。')
        x=l.line('X0','共振時のL枝・C枝のリアクタンス大きさ',(lh/cf).root(),'Ω',step_text='共振角周波数 ω0 ＝ 1/√(LH×CF) における各リアクタンス X0 ＝ √(LH÷CF) [Ω] を求める。')
        coil=l.line('IL','コイル枝に流れる遅れ電流の大きさ',v/x,'A',step_text='電圧 Vrms [V] を X0 [Ω] で割り、90°遅れのコイル枝電流 IL [A] を求める。')
        cap=l.line('IC','コンデンサ枝に流れる進み電流の大きさ',v/x,'A',step_text='同様に Vrms ÷ X0 を計算し、90°進みのコンデンサ枝電流 IC [A] を求める。')
        net=l.line('Ishift','逆位相の2枝を合成した無効電流',cap-coil,'A',step_text='互いに逆向きの進み電流 IC と遅れ電流 IL を差し引き、無効電流合計 Ishift ＝ 0 A を確認する。')
        ir=l.line('IR','抵抗枝に流れる同相電流',v/r,'A',step_text='電源電圧 Vrms [V] を並列抵抗 R [Ω] で割り、同相の抵抗枝電流 IR [A] を求める。')
        i=l.line('Irms','電源電流の実効値',(ir.sq()+net.sq()).root(),'A',step_text='直交成分を合成して √(IR² ＋ Ishift²) より電源電流の実効値 Irms [A] を求める。')
        if t=='i_rms_a':return l,i,1
        return l,l.line('Z','共振時に電源端子から見た合成インピーダンス',v/i,'Ω',step_text='端子電圧 Vrms [V] を電源電流 Irms [A] で割り、合成インピーダンス Z [Ω] を求める。'),1
    w=p['omega_rad_s']
    if k=='series_rl_parallel_c':
        topo_look='「R と L の直列枝」と「コンデンサ C の単独枝」が電源 Vrms に対して並列接続された直並列回路であることを確認する。'
        topo_rule='XL ＝ ωL、XC ＝ 1/(ωC) を出し、RL直列枝の複素逆数 1/(R＋jXL) ＝ (R−jXL)/(R²＋XL²) から G ＝ R/D と遅れ分 BL ＝ XL/D を分け、進み分 BC ＝ 1/XC との差 B ＝ BC − BL で合成アドミタンス Y ＝ √(G²＋B²) を求める。'
        topo_trap=(
            '①3素子をすべて直列 R＋j(XL−XC) や単純並列 1/R＋j(1/XC−1/XL) とみなす回路取り違えを避ける（RL枝は必ず分母 D ＝ R²＋XL² で有理化する）。'
            '②複素分数の有理化で虚部符号を間違えて BC＋BL と同向きに足さない（Lの遅れ BL と Cの進み BC は逆向きなので B ＝ BC − BL）。'
            '③同相電流 Vrms×G だけで止めたり、実効値に √2 を掛けて波高値を答えない。'
        )
    elif k=='series_rc_parallel_l':
        topo_look='「R と C の直列枝」と「コイル L の単独枝」が電源 Vrms に対して並列接続された直並列回路であることを確認する。'
        topo_rule='XL ＝ ωL、XC ＝ 1/(ωC) を出し、RC直列枝の複素逆数 1/(R−jXC) ＝ (R＋jXC)/(R²＋XC²) から G ＝ R/D と進み分 BC ＝ XC/D を分け、遅れ分 BL ＝ 1/XL との差 B ＝ BC − BL で合成アドミタンス Y ＝ √(G²＋B²) を求める。'
        topo_trap=(
            '①3素子をすべて直列 R＋j(XL−XC) や単純並列 1/R＋j(1/XC−1/XL) とみなす回路取り違えを避ける（RC枝は必ず分母 D ＝ R²＋XC² で有理化する）。'
            '②複素分数の有理化 1/(R−jXC) ＝ (R＋jXC)/D の符号を反転させたり、進み BC と遅れ BL を同じ向きに足さない（必ず B ＝ BC − BL）。'
            '③同相電流 Vrms×G だけで止めたり、実効値に √2 を掛けて波高値を答えない。'
        )
    else:
        topo_look='抵抗 R・コイル L・コンデンサ C の3枝がすべて電源 Vrms に並列接続されていることを確認する。'
        topo_rule='XL ＝ ωL、XC ＝ 1/(ωC) からコンダクタンス G ＝ 1/R とサセプタンス B ＝ 1/XC − 1/XL を求め、大きさ Y ＝ √(G²＋B²) から目的量を計算する。'
        topo_trap=(
            '①3枝をすべて直列接続とみなしたり、L枝またはC枝を無視して2素子直列として計算しない（並列は必ずアドミタンスで合成する）。'
            '②並列アドミタンスの虚部で進み 1/XC と遅れ 1/XL を同じ向きに足さない（逆位相なので差 B ＝ 1/XC − 1/XL）。また、3素子のアドミタンスを同相で単純加算しない。'
            '③複素アドミタンス Y ＝ G＋jB からインピーダンス Z ＝ (G−jB)/Y² へ有理化する際に虚部の符号を反転させない。Y [S] と Z [Ω]・実効値と波高値（√2倍）を取り違えない。'
        )
    l=Lesson(topo_look,topo_rule,
             'L [mH] は ÷1000 で H、C [µF] は ÷10⁶ で F に直すと XL・XC が Ω になり、Ω の逆数がジーメンス S（1 S ＝ 1000 mS）、V × S ＝ A（1 A ＝ 1000 mA）になる。',
             '正弦波定常状態で電圧・電流は実効値とし、複素アドミタンス Y ＝ G ＋ jB（進みサセプタンス B ＞ 0、遅れ無効電力 Q ＞ 0）で扱う。',
             topo_trap,
             '並列につながる枝はインピーダンスのまま足さず、複素アドミタンス（通りやすさ）に直して電圧と同相の実部 G と 90° ずれた虚部 B を別々に合計する。')
    xl=l.line('XL','コイルの誘導性リアクタンス ωL',w*lm/T(1000),'Ω',step_text='1 H ＝ 1000 mH の単位換算を含めて ω × L÷1000 を計算し、誘導性リアクタンス XL [Ω] を求める。')
    xc=l.line('XC','コンデンサの容量性リアクタンス 1/(ωC)',T(10**6)/(w*cu),'Ω',step_text='1 F ＝ 10⁶ µF の単位換算を含めて 10⁶ ÷ (ω × C) を計算し、容量性リアクタンス XC [Ω] を求める。')
    if k=='parallel_rlc':
        g=l.line('G','抵抗枝のコンダクタンス 1/R',T(1)/r,'S',step_text='抵抗 R [Ω] の逆数を取り、電圧と同相のコンダクタンス G [S] を求める。')
        if t=='p_w':return l,l.line('P','回路が消費する有効電力',v.sq()*g,'W',step_text='Vrms² × G により回路全体の有効電力 P [W] を求める。'),1
        bc=l.line('BC','コンデンサ枝の進みサセプタンス',T(1)/xc,'S',step_text='容量性リアクタンス XC の逆数を取り、進みサセプタンス BC [S] を求める。')
        bl=l.line('BL','コイル枝の遅れサセプタンス大きさ',T(1)/xl,'S',step_text='誘導性リアクタンス XL の逆数を取り、遅れサセプタンスの大きさ BL [S] を求める。')
        b=l.line('B','進みを正とした合成サセプタンス',bc-bl,'S',step_text='進み分 BC から遅れ分 BL を引き、合成サセプタンス B ＝ BC − BL [S] を求める。')
    elif k=='series_rl_parallel_c':
        den=l.line('D','RL直列枝インピーダンス大きさの二乗 R²＋XL²',r.sq()+xl.sq(),'Ω²',step_text='複素分数 1/(R＋jXL) を共役 (R−jXL) で有理化するため、分母 D ＝ R² ＋ XL² [Ω²] を求める。')
        g=l.line('G','有理化したRL直列枝の実部コンダクタンス R/D',r/den,'S',step_text='(R−jXL)÷D の実部を取り、同相コンダクタンス G ＝ R ÷ D [S] を求める。')
        if t=='p_w':return l,l.line('P','回路が消費する有効電力',v.sq()*g,'W',step_text='Vrms² × G により回路全体の有効電力 P [W] を求める。'),1
        bl=l.line('BL','有理化したRL直列枝の遅れサセプタンス大きさ XL/D',xl/den,'S',step_text='(R−jXL)÷D の虚部の大きさから、RL枝の遅れサセプタンス BL ＝ XL ÷ D [S] を求める。')
        bc=l.line('BC','並列コンデンサ枝の進みサセプタンス 1/XC',T(1)/xc,'S',step_text='並列コンデンサ枝の XC [Ω] の逆数を取り、進みサセプタンス BC ＝ 1 ÷ XC [S] を求める。')
        b=l.line('B','進みを正とした合成サセプタンス BC−BL',bc-bl,'S',step_text='進み分 BC から遅れ分 BL を差し引き、回路全体の合成サセプタンス B [S] を求める。')
    else:
        den=l.line('D','RC直列枝インピーダンス大きさの二乗 R²＋XC²',r.sq()+xc.sq(),'Ω²',step_text='複素分数 1/(R−jXC) を共役 (R＋jXC) で有理化するため、分母 D ＝ R² ＋ XC² [Ω²] を求める。')
        g=l.line('G','有理化したRC直列枝の実部コンダクタンス R/D',r/den,'S',step_text='(R＋jXC)÷D の実部を取り、同相コンダクタンス G ＝ R ÷ D [S] を求める。')
        if t=='p_w':return l,l.line('P','回路が消費する有効電力',v.sq()*g,'W',step_text='Vrms² × G により回路全体の有効電力 P [W] を求める。'),1
        bc=l.line('BC','有理化したRC直列枝の進みサセプタンス XC/D',xc/den,'S',step_text='(R＋jXC)÷D の虚部から、RC枝の進みサセプタンス BC ＝ XC ÷ D [S] を求める。')
        bl=l.line('BL','並列コイル枝の遅れサセプタンス大きさ 1/XL',T(1)/xl,'S',step_text='並列コイル枝の XL [Ω] の逆数を取り、遅れサセプタンスの大きさ BL ＝ 1 ÷ XL [S] を求める。')
        b=l.line('B','進みを正とした合成サセプタンス BC−BL',bc-bl,'S',step_text='進み分 BC から遅れ分 BL を差し引き、回路全体の合成サセプタンス B [S] を求める。')
    if t=='q_var':return l,l.line('Q','遅れを正とした無効電力',(T(0)-b)*v.sq(),'var',step_text='遅れを正（Q ＝ −Vrms² × B）として回路全体の無効電力 Q [var] を求める。'),1
    y=l.line('Yabs','合成アドミタンスの大きさ √(G²＋B²)',(g.sq()+b.sq()).root(),'S',step_text='直交する実部 G と虚部 B から、合成アドミタンスの大きさ Yabs ＝ √(G² ＋ B²) [S] を求める。')
    if t=='pf':return l,l.line('cosφ','回路全体の力率 G/Yabs',g/y,'',step_text='合成アドミタンス大きさ Yabs に対する実部 G の比を取り、力率 cosφ を求める。'),1
    if t=='i_rms_a':return l,l.line('Irms','電源から流れる電流の実効値',v*y,'A',step_text='電源電圧実効値 Vrms [V] に合成アドミタンス大きさ Yabs [S] を掛け、電流実効値 Irms [A]（1 A 未満は ×1000 で mA 表示）を求める。'),1
    re=l.line('Rz','合成インピーダンスの抵抗分',g/y.sq(),'Ω',step_text='Z ＝ 1/(G＋jB) ＝ (G−jB)/Yabs² の実部として抵抗分 Rz [Ω] を求める。')
    im=l.line('Xz','合成インピーダンスのリアクタンス分',(T(0)-b)/y.sq(),'Ω',step_text='同じく (G−jB)/Yabs² の虚部としてリアクタンス分 Xz [Ω] を求める。')
    comp=re.value+sp.I*im.value
    # Both components were projected from the very same exact admittance.
    l.rows.append({'text':'実数部 Rz と虚数部 jXz を組み合わせて複素インピーダンス Z を表す。','math':'Z = Rz + j Xz ≈ '+format_choice(comp,'z_ohm')})
    l.symbols.append({'symbol':'j','meaning':'虚数単位（電圧に対する90°の位相差を表す記号）'})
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
        phi_mwb=T(phi.value*1000)
        l=Lesson(
            '与えられた磁束 Φm [mWb] が「1巻あたり（各巻）」の磁束であり、巻数 N と直流電流 I [A] から自己インダクタンス L を求める点を確認する。',
            '総鎖交磁束 Ψm ＝ N × Φm [mWb] を電流 I [A] で割って LmH [mH] を求め、必要に応じて 1 H ＝ 1000 mH で換算する。',
            'mWb ÷ A ＝ mH（ミリ同士が対応）、さらに 1000 mH ＝ 1 H（mH ÷ 1000 ＝ H）で選択肢の単位に直結する。',
            '漏れ磁束を無視でき、全 N 巻のそれぞれに同じ磁束が鎖交する線形コイルの場合。',
            '①巻数 N を掛け忘れて 1巻分の Φ/I にする誤りや、逆に巻数を二重に掛けて N²Φ/I にする誤りは NΦ/I に直す（N² は磁気抵抗から L を出す式の形）。'
            '②電流 I で割るところを掛けて NΦI にしない。③mWb と Wb（mH と H）の 1000 倍換算ミスや、磁気エネルギー (1/2)LI² の係数 1/2 を混ぜるミスを避ける。',
            '自己インダクタンス L は「電流 1 A あたりにコイル全体で作る鎖交磁束 Ψ ＝ NΦ」を表す比例定数であり、L ＝ Ψ ÷ I で定義される。',
        )
        total=l.line('Ψm','mWb単位の総鎖交磁束 N×Φm',n*phi_mwb,'mWb',step_text='1巻あたりの磁束 [mWb] に巻数 N を掛け、全巻の総鎖交磁束 Ψm [mWb] を求める。')
        lmh=l.line('LmH','mH単位の自己インダクタンス',total/i,'mH',step_text='mWb ÷ A ＝ mH の関係から総鎖交磁束 Ψm を電流 I [A] で割り、自己インダクタンス LmH [mH] を求める。')
        result=l.line('L','Hに換算した自己インダクタンス',lmh/T(1000),'H',step_text='1 H ＝ 1000 mH の単位換算として LmH を 1000 で割り、SI基本単位の自己インダクタンス L [H] を確認する。')
        scale=1
    elif k=='cell':
        ra,i,rb,j=v
        l=Lesson(
            '同じ電池に異なる2つの負荷抵抗をつないだ測定結果から、内部抵抗 r の電圧降下を考慮して起電力 E を求める点を確認する。',
            '2回の端子電圧 U1 ＝ R1×I1・U2 ＝ R2×I2 の差を電流差 (I1 − I2) で割って内部抵抗 r [Ω] を求め、E ＝ U1 ＋ I1×r [V] で起電力を出す。',
            '抵抗 [Ω] × 電流 [A] ＝ 端子電圧 [V]、電圧差 [V] ÷ 電流差 [A] ＝ 内部抵抗 [Ω] となり、すべて基本単位で統一できる。',
            '2回の測定を通じて電池の起電力 E と内部抵抗 r がともに一定である場合。',
            '①1回目または2回目の端子電圧（U1・U2）をそのまま起電力としない（内部抵抗での電圧降下 I×r を戻す必要がある）。②2回の端子電圧を単純に足し合わせたり、異なる測定どうしの抵抗と電流を掛け違えない。',
            '電池の端子電圧は起電力 E から内部抵抗での電圧降下 I×r を引いた残り（U ＝ E − I×r）になる。電流を変えた2回の差から r を求め、失われた電圧 I×r を戻すと真の起電力 E が得られる。',
        )
        u=l.line('U1','1回目の負荷端子電圧 R1×I1',ra*i,'V',step_text='1回目の負荷抵抗 [Ω] と電流 [A] を掛け、端子電圧 U1 [V] を求める。')
        w=l.line('U2','2回目の負荷端子電圧 R2×I2',rb*j,'V',step_text='2回目の負荷抵抗 [Ω] と電流 [A] を掛け、端子電圧 U2 [V] を求める。')
        r=l.line('r','2回の測定差から求めた電池の内部抵抗',(w-u)/(i-j),'Ω',step_text='端子電圧の差 (U2 − U1) を電流の差 (I1 − I2) で割り、内部抵抗 r [Ω] を求める。')
        result=l.line('E','内部の電圧降下を戻した電池の起電力',u+i*r,'V',step_text='1回目の端子電圧 U1 に内部抵抗での電圧降下 I1×r を加え、起電力 E [V] を求める。');scale=1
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
