"""Visible-only solve through inverse physical equations. Never imports author or seed."""
import re
from itertools import combinations
from functools import lru_cache
import sympy as s
from .bank_engineering import format_choice,parse_choice,too_close
from .power_blueprints import F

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
    else:raise ValueError('unsupported physics')
    sol=[v for v in s.solve(eq,x) if v.is_positive is True]
    if k=='feeder_pair':
        # High-voltage solution has delivered > half of input (I R drop < V).
        sol=[v for v in sol if ((e/2<v<e) if i==0 else (0<v<received))]
    if len(sol)!=1:raise ValueError('nonunique, nonphysical, or singular operating point')
    if k in {'hydro_cf','cycle','dist_daily'} and sol[0]>1:raise ValueError('invalid efficiency or load factor')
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
