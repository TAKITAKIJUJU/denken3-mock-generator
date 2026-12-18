"""Worked substitutions in the units of the question, never an answer oracle.

A small arithmetic *display* tree keeps operands, parentheses, result and the
exact SI bridge together. No parsed/executable expression or rounded operand.
"""
from dataclasses import dataclass
from fractions import Fraction
import sympy as s

from .bank_engineering import _rounded, _three


def number(x):
    """Exact short decimal, otherwise an exact fraction (never a float)."""
    q=Fraction(s.Rational(x))
    den=q.denominator
    while den % 2==0: den//=2
    while den % 5==0: den//=5
    if den!=1: return str(q)
    n=0
    while 10**n % q.denominator: n+=1
    a=str(abs(q.numerator)*10**n//q.denominator).zfill(n+1)
    return ('−' if q<0 else '')+(a[:-n]+'.'+a[-n:] if n else a)


@dataclass(frozen=True)
class Term:
    value: s.Expr
    text: str
    precedence: int=4

    def group(self,level):
        return '('+self.text+')' if self.precedence < level else self.text

    def op(self,r,op,fn,prec,rightlevel):
        r=T(r)
        return Term(fn(self.value,r.value),self.group(prec)+' '+op+' '+r.group(rightlevel),prec)

    def __add__(self,r): return self.op(r,'+',lambda a,b:a+b,1,1)
    def __sub__(self,r): return self.op(r,'−',lambda a,b:a-b,1,2)
    def __mul__(self,r): return self.op(r,'×',lambda a,b:a*b,2,2)
    def __truediv__(self,r): return self.op(r,'÷',lambda a,b:a/b,2,3)
    def sq(self): return Term(self.value**2,self.group(4)+'²',3)
    def root(self): return Term(s.sqrt(self.value),'√('+self.text+')')
    def absolute(self): return Term(abs(self.value),'|'+self.text+'|')


def T(q):
    if isinstance(q,Term): return q
    v=s.Rational(q)
    return Term(v,number(v),2 if '/' in number(v) else 4)


def render(term, scale, unit, exact_si, note):
    if s.simplify(term.value*scale-exact_si)!=0:
        raise ValueError('worked substitution and independent SI answer disagree')
    rounded=_rounded(term.value)
    mark=' = ' if s.simplify(rounded-term.value)==0 else ' ≈ '
    return note+'：'+term.text+mark+_three(rounded)+(' '+unit if unit else '')+'。'


def power_working(k,i,raw,answers):
    """Raw values have exactly the units printed by power_blueprints.Frame."""
    v=list(map(T,raw)); a,b=v[:2]; c=v[2] if len(v)>2 else None
    pct=lambda t:T(t.value/100)
    if k=='water_net':
        return render(T('9.8')*c*(a-b),1000,'kW',answers[i],'水の密度と W→kW の換算をまとめる')
    if k=='hydro_pump':
        return render(T('9.8')*a*b/pct(c),1000,'kW',answers[i],'水動力を kW で求め、軸効率で割る')
    if k=='hydro_cf': op=c/(a*b); scale,u,note=1,'','MW・h・MWh を使う'
    elif k=='steam_input': op=a*b*pct(c); scale,u,note=10**6,'MW','MJ/s は MW なので'
    elif k=='cycle': op=pct(a)+(T(1)-pct(a))*pct(b); scale,u,note=1,'','効率は小数で代入'
    elif k=='sub_copper': op=b+a*pct(c).sq(); scale,u,note=1000,'kW','損失は kW のまま加算'
    elif k=='sub_ct': op=c*b/a; scale,u,note=1,'A','変流比を一次の実電流に掛ける'
    elif k=='sub_parallel': op=c*b/(a+b); scale,u,note=1,'A','同じ百分率単位の比を使う'
    elif k=='sub_tap': op=c*b/a; scale,u,note=1,'V','巻数比を一次電圧に掛ける'
    elif k=='line_loss': op=T(3)*a*b.sq()/1000; scale,u,note=1000,'kW','三相分の W を kW に換算'
    elif k=='dist_dc': op=c-T(2)*a*b; scale,u,note=1,'V','往復の電圧降下を差し引く'
    elif k=='dist_demand': op=(a+b)/c; scale,u,note=1000,'kW','電力は kW のまま計算'
    elif k=='qbank': op=b-a*c; scale,u,note=1000,'kvar','有効電力を kW、無効電力を kvar で扱う'
    elif k=='relay_ratio': op=c/(a*b); scale,u,note=1,'','電流を A でそろえる'
    elif k=='dist_bal': op=(a-b).absolute(); scale,u,note=1,'A','逆相の電流の差を取る'
    elif k=='dist_daily':
        hours=T(24-b.value); op=(a*b+c*hours)/(T(24)*a); scale,u,note=1,'',f'残りは 24 − {b.text} = {hours.text} h。kW・h のまま計算'
    elif k=='dist_current':
        op=a/(T(3).root()*T(c.value/1000)*b); scale,u,note=1,'A','電力は kW、線間電圧は kV にそろえる'
    elif k=='turbine_pair':
        op=a*pct(b); op=op*(T(1)-pct(c)) if i else op; scale,u,note=1000,'kW','軸動力と出力は kW で計算'
    elif k=='heat_pair':
        op=a*(b-c); op=op*pct(v[3]) if i else op; scale,u,note=1000,'kW','kg/s と kJ/kg の積は kW'
    elif k=='feeder_pair':
        voltage=(a+(a.sq()-T(4)*b*c).root())/2
        if not i: op=voltage; scale,u,note=1000,'kV','送電端を kV、負荷を MW として高電圧解を選ぶ'
        else:
            op=T(3)*(c/(T(3).root()*Term(voltage.value,'V受'))).sq()*b
            scale,u,note=10**6,'MW','V受 は (a) の丸め前の kV 値。MW/kV で kA を求める'
    elif k=='sub_eff_max':
        alpha=(b/c).root(); pout=alpha*a*v[3]
        op=pout/(pout+T(2)*b); scale,u,note=1,'','最大効率の負荷率 α＝√(Pi/Pc) と出力 αSn cosφ を kW で求める'
    elif k=='line_drop_pf':
        sinp=(T(1)-v[4].sq()).root()
        op=(v[3]/c)*(a+b*sinp/v[4]); scale,u,note=1000,'kV','MW/kV は kA、kA×Ω は kV のまま計算できる'
    elif k=='short_circuit_mva':
        ztot=v[3]*(a/c)+v[4]
        op=(T(100)*a/ztot)/(T(3).root()*b); scale,u,note=1000,'kA','%Z を基準容量へ換算し、MVA/(√3 kV) で kA を求める'
    else: raise ValueError('unsupported practical unit frame')
    return render(op,scale,u,answers[i],note)


def theory_working(k,raw,answer):
    v=list(map(T,raw)); a,b=v[:2]; c=v[2] if len(v)>2 else None
    if k in ('cap_series_voltage','cap_share_voltage'):
        op=c*(b if k=='cap_series_voltage' else a)/(a+b)
        u,note='V','容量比では µF の換算は不要'
    elif k=='cap_dielectric_voltage':
        op=v[4]*(c*b)/(c*b+v[3]*a); u,note='V','厚さは mm のまま比をとり、比誘電率の逆比で分圧'
    elif k=='cap_series_parallel_v':
        op=v[3]*a/(a+b+c); u,note='V','容量は µF のまま並列和と直列分圧を計算'
    elif k=='cap_charge_current_ramp':
        ceq=a*b/(a+b); op=ceq*c/v[3]
        return render(op,s.Rational(1,1000),'mA',answer,'µF × V ÷ ms はそのまま mA になる')
    elif k=='flux_ramp_emf': op=a*b/c; u,note='V','mWb/ms は Wb/s と同じ'
    elif k=='motional_emf':
        return render(a*T(b.value/100)*c,s.Rational(1,1000),'mV',answer,'長さは m、磁束密度は mT のまま計算')
    elif k=='solenoid_inductance':
        mu0_m=Term(4*s.pi*s.Rational(10)**(-4),'4π×10⁻⁴')
        op=mu0_m*c*v[3].sq()*T(b.value/10**4)/T(a.value/100)
        return render(op,s.Rational(1,1000),'mH',answer,'断面積は m²、磁路長は m に直し、mH で表す')
    elif k=='series_aiding_inductance':
        m=T(c.value/100)*(a*b).root(); op=a+b+T(2)*m
        return render(op,s.Rational(1,1000),'mH',answer,'mH のまま M＝k√(L1 L2) を求めて加算')
    elif k=='magnetic_circuit_current':
        mu0=Term(4*s.pi*s.Rational(10)**(-7),'4π×10⁻⁷')
        op=(T(v[4].value/1000)/(v[3]*mu0))*(T(a.value/100)/b+T(c.value/1000))
        u,note='A','等価空隙長 ℓc/μr と空隙 ℓg を m にそろえて起磁力を割る'
    elif k=='loaded_divider':
        parallel=c*v[3]/(c+v[3])
        op=a*parallel/(b+parallel); u,note='V','抵抗はすべて kΩ のまま分圧比に代入'
    elif k=='match_power': op=a.sq()/(T(4)*b); u,note='W','最適負荷の条件で出力を求める'
    elif k=='millman_node_voltage':
        op=(a/b+c/v[3])/(T(1)/b+T(1)/v[3]+T(1)/v[4]); u,note='V','ミルマンの定理に V と Ω をそのまま代入'
    elif k=='bridge_input_res':
        b1=a+b; b2=c*b1; op=b1*b2/(b1+b2); u,note='Ω','平衡ブリッジなので Rg を除き左右2枝の並列合成'
    elif k=='rc_transient_v':
        factor=Term(1-s.exp(-1),'(1 − e⁻¹)')
        op=a*factor; u,note='V','時定数 τ＝R[kΩ]×C[µF] [ms] の時刻では E(1−e⁻¹)'
    elif k=='delta_active_power': op=T(3)*a.sq()/b; u,note='W','1相分を3倍する'
    elif k=='star_line_current': op=a/(T(3).root()*b); u,note='A','線間電圧を √3 で割って相電圧にする'
    elif k=='star_rl_active_power': op=a.sq()*b/(b.sq()+c.sq()); u,note='W','Y結線の三相有効電力 P＝V²R/(R²＋XL²)'
    elif k=='delta_rl_line_current': op=T(3).root()*a/(b.sq()+c.sq()).root(); u,note='A','Δ結線の線電流 IL＝√3 V/√(R²＋XL²)'
    elif k=='star_reactive_power': op=a.sq()*c/(b.sq()+c.sq()); u,note='var','Y結線の三相無効電力 Q＝V²XL/(R²＋XL²)'
    elif k=='ammeter_shunt': op=a*b/(c-b); u,note='Ω','電流の比では mA の換算は不要'
    elif k=='voltmeter_multiplier':
        return render(c/b-T(a.value/1000),1000,'kΩ',answer,'V/mA は kΩ。内部抵抗も kΩ にそろえる')
    elif k=='bridge_balance_rx': op=b*c/a; u,note='Ω','対辺の積が等しい平衡条件 Rx＝R2 R3/R1'
    elif k=='two_wattmeter_pf':
        op=(a+b)/(T(2)*(a.sq()-a*b+b.sq()).root()); u,note='','二電力計法の力率公式に W のまま代入'
    elif k=='coulomb_equilibrium_dist':
        op=T(c.value/100)/(T(1)+b); u,note='m','d は m に直し、1＋√(q2/q1) で割る'
    elif k=='plate_cap_voltage_pull':
        op=a*c/(v[3]*b); u,note='V','間隔比 d2/d1 は mm のまま、εr で割る'
    elif k=='parallel_wires_current':
        op=(T(a.value/100)*T(b.value/1000)/Term(2*s.Rational(10)**(-7),'2×10⁻⁷',2)).root()
        u,note='A','r は m、F/ℓ は N/m に直して 2×10⁻⁷ で割り平方根をとる'
    elif k=='mutual_inductance_emf':
        m=T(c.value/100)*(a*b).root(); op=m*v[3]/v[4]
        u,note='V','mH ÷ ms は H ÷ s と同じなのでそのまま V になる'
    elif k=='thevenin_load_current':
        vth=a*c/(b+c); rth=b*c/(b+c); op=vth/(rth+v[3]+v[4])
        u,note='A','テブナン等価電圧 Vth と等価抵抗 Rth を求めて負荷電流を出す'
    elif k=='rl_transient_current':
        factor=Term(1-s.exp(-1),'(1 − e⁻¹)')
        op=(a/b)*factor; u,note='A','時定数 τ＝L/R の時刻では定常電流 E/R の (1−e⁻¹) 倍'
    elif k=='delta_rl_active_power':
        op=T(3)*a.sq()*b/(b.sq()+c.sq()); u,note='W','Δ結線の三相有効電力 P＝3 V² R/(R²＋XL²)'
    elif k=='star_apparent_power':
        op=a.sq()/(b.sq()+c.sq()).root(); u,note='VA','Y結線の三相皮相電力 S＝V²/√(R²＋XL²)'
    elif k=='ammeter_true_res':
        op=b/T(c.value/1000)-a; u,note='Ω','V÷A の見かけの抵抗から電流計内部抵抗 Ra を引く'
    elif k=='ac_bridge_inductance':
        op=a*b*T(c.value/1000)
        return render(op,s.Rational(1,1000),'mH',answer,'Ω×Ω×µF は µH なので 1000 で割って mH にする')
    elif k=='voltmeter_true_res':
        op=b/(c-b/a); return render(op,1000,'kΩ',answer,'V÷kΩ は mA なので mA のまま真の電流を引く')
    else: raise ValueError('unknown theory family')
    return render(op,1,u,answer,note)
