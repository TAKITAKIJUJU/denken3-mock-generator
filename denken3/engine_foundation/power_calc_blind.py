"""Visible-only solve through inverse physical equations. Never imports author or seed."""
import re
from itertools import combinations
from functools import lru_cache
import sympy as s
from .bank_engineering import format_choice,parse_choice,too_close
from .power_blueprints import F

# Independently require the learner-visible modelling assumptions even if a
# future edit removes them from the author's shared wording/template.
_REQUIRED = {
    'short_circuit_mva': ('理想電源', '故障前の線路末端電圧は基準値', '同一の基準電圧',
                          'リアクタンス', '抵抗と並列アドミタンスは無視', '線路末端で三相完全短絡'),
    'sub_eff_max': ('二次端子電圧を定格値に保', '無負荷損は一定', '負荷損は電流の二乗に比例',
                    'その他の損失はない', '定格電流以下'),
    'line_drop_pf': ('遅れ力率', '線路の並列アドミタンスは無視', '近似式'),
}

# Only the presentation grammar/units are shared. Independent inverse balances
# below use *learner-unit* measurements, not the author's quantity dictionary.
def _parse(view):
    if not isinstance(view,dict) or set(view)!={'stem','choices'}: raise ValueError('visible input only')
    stem=view['stem']
    if not isinstance(stem,str) or len(stem)>600:raise ValueError('visible stem')
    for k,f in F.items():
        for i,(target,q,_) in enumerate(f.prompts):
            template=f.given+('\n' if len(f.prompts)>1 else '')+q
            pat=re.escape(template).replace(r'\{\}',r'([1-9][0-9]{0,6}(?:\.[0-9]{1,4})?|0\.[0-9]{1,4})')
            m=re.fullmatch(pat,stem)
            if m:
                if any(condition not in stem for condition in _REQUIRED.get(k, ())):
                    raise ValueError('missing required visible modelling assumption')
                return k,i,target,tuple(map(s.Rational,m.groups()))
    raise ValueError('missing or ambiguous visible engineering condition')

@lru_cache(maxsize=512)
def _balance(k,i,p):
    x=s.Symbol('x',real=True)
    a,b,*more=p
    c=more[0] if more else None
    if any(v<=0 for v in p):raise ValueError('nonpositive measurement')
    if k=='water_net':eq=x/(1000*c*s.Rational(98,10))+b-a
    elif k=='hydro_pump':eq=x*c/100/(1000*a)-s.Rational(98,10)*b
    elif k=='hydro_cf':eq=x*a*b-c
    elif k=='steam_input':eq=x*(100/c)/(10**6*b)-a
    elif k=='cycle':eq=(1-x)-(1-a/100)*(1-b/100)
    elif k=='sub_copper':eq=(x/1000-b)*10000-a*c*c
    elif k=='sub_ct':eq=x*a-c*b
    elif k=='sub_parallel':eq=x*a-(c-x)*b
    elif k=='sub_tap':eq=c/a-x/b
    elif k=='line_loss':eq=x/b**2-3*a
    elif k=='dist_dc':eq=(c-x)/(2*a)-b
    elif k=='dist_demand':eq=x*c/1000-a-b
    elif k=='qbank':eq=1000*b-x-1000*a*c
    elif k=='relay_ratio':eq=x*a*b-c
    elif k=='dist_bal':eq=x**2-(a*a+b*b+2*a*b*s.cos(s.pi))
    elif k=='dist_daily':eq=x*24*a-a*b-c*(24-b)
    elif k=='dist_current':eq=x*(c/s.sqrt(3))*3*b-1000*a
    elif k=='turbine_pair':
        eq=(x/(1-c/100) if i else x)*100/b-1000*a
    elif k=='heat_pair':
        d=p[3];eq=(x*100/d if i else x)/(1000*a)+c-b
    elif k=='feeder_pair':
        # Distributed losses independently derived from sending power balance.
        e=1000*a;received=c*10**6
        if i==0:eq=x*(e-x)-b*received
        else:eq=(received+x)**2*b-x*e**2
    elif k=='sub_eff_max':
        # Minimise loss/output, b/(t*a*d) + t*c/(a*d), on 0<t<=1.
        # This independently derives the optimum instead of assuming iron loss
        # equals load loss. Above-rated unconstrained optima are out of scope.
        if not (0 < p[3] < 1) or b > c:
            raise ValueError('outside the supported lagging/rated-current optimum')
        t=s.Symbol('t',positive=True)
        loss_over_output=(b+c*t**2)/(t*a*p[3])
        roots=[r for r in s.solve(s.diff(loss_over_output,t),t) if r.is_positive and r<=1]
        if len(roots)!=1:raise ValueError('nonunique maximum-efficiency operating point')
        eq=x*(1+loss_over_output.subs(t,roots[0]))-1
    elif k=='line_drop_pf':
        if not (0 < p[4] < 1):raise ValueError('lagging power factor required')
        # Per-phase complex current reconstructed from P+jQ; project the series
        # phasor drop on receiving voltage, as specified by the approximation.
        v_phase=1000*c/s.sqrt(3)
        power_w=p[3]*10**6
        reactive=power_w*s.sqrt(1/p[4]**2-1)
        i_phase=(power_w-s.I*reactive)/(3*v_phase)
        eq=x-s.sqrt(3)*s.re((a+s.I*b)*i_phase)
    elif k=='short_circuit_mva':
        # Faulted single phase: convert each reactance to ohms separately on
        # its own MVA base; apply Thevenin voltage / series reactance.
        line_volts=1000*b
        x_tf=line_volts**2/(c*10**6)*p[3]/100
        x_line=line_volts**2/(a*10**6)*p[4]/100
        eq=x*(x_tf+x_line)-line_volts/s.sqrt(3)
    else:raise ValueError('unsupported physics')
    sol=[v for v in s.solve(eq,x) if v.is_positive is True]
    if k=='feeder_pair':
        # High-voltage solution has delivered > half of input (I R drop < V).
        sol=[v for v in sol if ((e/2<v<e) if i==0 else (0<v<received))]
    if len(sol)!=1:raise ValueError('nonunique, nonphysical, or singular operating point')
    if k in {'hydro_cf','cycle','dist_daily','sub_eff_max'} and sol[0]>1:raise ValueError('invalid efficiency or load factor')
    if ((k in {'water_net'} and b>=a) or (k=='dist_daily' and (b>=24 or c>=a))
        or (k in {'steam_input','hydro_pump','turbine_pair'} and c>=100)
        or (k=='turbine_pair' and b>100) or (k=='heat_pair' and (p[3]>100 or b<=c))
        or (k=='cycle' and max(a,b)>=100) or (k=='dist_demand' and (c<1 or sol[0]/1000<max(a,b)))
        or (k=='dist_current' and b>1)):raise ValueError('inconsistent visible physical condition')
    return sol[0]

def solve_blind(view):
    k,i,target,p=_parse(view);v=_balance(k,i,p);opts=view['choices']
    if (not isinstance(opts,list) or len(opts)!=5 or any(type(c)!=dict or set(c)!={'id','text'}
        or not isinstance(c['id'],str) for c in opts) or len(set(c['id'] for c in opts))!=5):
        raise ValueError('invalid choice identities')
    labels=[c['text'] for c in opts]
    if any(format_choice(parse_choice(t,target),target)!=t for t in labels) or any(too_close(u,v,target) for u,v in combinations(labels,2)):
        raise ValueError('noncanonical or near duplicate options')
    keys=[c['id'] for c in opts if c['text']==format_choice(v,target)]
    if len(keys)!=1:raise ValueError('HOLD: no unique printed solution')
    return keys[0]
