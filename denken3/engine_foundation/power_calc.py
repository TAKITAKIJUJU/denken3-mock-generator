"""Educational synthetic power questions; isolated, no registration/network I/O."""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json, math, random
import sympy as s
from .bank_corpus import max_similarity
from .bank_engineering import format_choice
from .power_blueprints import F
from .power_calc_blind import solve_blind, _balance, _parse
from .theory_bank import STAGES,PAST_THRESHOLD,PEER_THRESHOLD,_format_learner_five

S=s.Integer; root3=s.sqrt(3)
SCALE={'m':1,'m³/s':1,'MW':10**6,'h':3600,'MWh':3600*10**6,'kg/s':1,'MJ/kg':10**6,
       '%':s.Rational(1,100),'1':1,'kW':1000,'A':1,'kV':1000,'Ω':1,'V':1,'kvar':1000,'kJ/kg':1000}
PINT={'m':'meter','m³/s':'meter**3/second','MW':'megawatt','h':'hour','MWh':'megawatt*hour',
      'kg/s':'kilogram/second','MJ/kg':'megajoule/kilogram','%':'percent','1':'dimensionless','kW':'kilowatt',
      'A':'ampere','kV':'kilovolt','Ω':'ohm','V':'volt','kvar':'kilovolt*ampere','kJ/kg':'kilojoule/kilogram'}
TARGET_UNIT={'vout':'volt','p_w':'watt','q_var':'volt*ampere','pf':'dimensionless','gain':'dimensionless','i_rms_a':'ampere'}

@lru_cache(maxsize=1)
def _ureg():
    from pint import UnitRegistry
    return UnitRegistry()

def _calc(k,p,rho,g,day,root,rt3):
    a,b,*rest=p
    c=rest[0] if rest else None
    if k=='water_net':v=rho*g*c*(a-b)
    elif k=='hydro_pump':v=rho*g*a*b/c
    elif k=='hydro_cf':v=c/(a*b)
    elif k=='steam_input':v=a*b*c
    elif k=='cycle':v=a+(1-a)*b
    elif k=='sub_copper':v=b+a*c*c
    elif k=='sub_ct':v=c*(b/a)
    elif k=='sub_parallel':v=c*b/(a+b)
    elif k=='sub_tap':v=c*b/a
    elif k=='line_loss':v=3*a*b*b
    elif k=='dist_dc':v=c-2*a*b
    elif k=='dist_demand':v=(a+b)/c
    elif k=='qbank':v=b-a*c
    elif k=='relay_ratio':v=c/(a*b)
    elif k=='dist_bal':v=abs(a-b)
    elif k=='dist_daily':v=(a*b+c*(day-b))/(day*a)
    elif k=='dist_current':v=a/(rt3*b*c)
    elif k=='turbine_pair':
        v=a*b;return (v,v*(1-c))
    elif k=='heat_pair':
        v=a*(b-c);return (v,v*rest[1])
    elif k=='feeder_pair':
        v=(a+root(a*a-4*b*c))/2
        return (v,3*(c/(rt3*v))**2*b)
    else: raise ValueError('unsupported blueprint')
    return (v,)

def _author(k,raw):
    f=F[k];p=[s.Rational(str(v))*SCALE[u] for u,v in zip(f.units,raw)]
    out=_calc(k,p,1000,s.Rational(98,10),86400,s.sqrt,root3)
    U=_ureg()
    quantities=[U.Quantity(float(v),PINT[u]).to_base_units() for u,v in zip(f.units,raw)]
    dimensional=_calc(k,quantities,1000*U.kg/U.m**3,9.8*U.m/U.s**2,86400*U.s,lambda x:x**.5,math.sqrt(3))
    for v,q,(t,_,_) in zip(out,dimensional,f.prompts):
        if v.is_positive is not True or not math.isclose(float(v),q.to(TARGET_UNIT[t]).magnitude,rel_tol=1e-9):
            raise ValueError('Pint check of units or numerical scaling failed')
    return tuple(map(s.simplify,out)),p

def _mutations(k,i,z,p):
    a,b,*rest=p;c=rest[0] if rest else None
    if k=='water_net':
        vals=[(a/(a-b),'総落差をそのまま使う'),(b/(a-b),'損失水頭を有効落差にする'),((a+b)/(a-b),'損失水頭を足す'),(1/s.Rational(98,10),'重力加速度を落とす'),(s.Rational(1,1000),'密度換算を落とす')]
    elif k=='hydro_pump':
        vals=[(c,'水動力と軸入力を同一視'),(c*c,'効率を掛ける'),(1/c,'効率を二重に除算'),(1/s.Rational(98,10),'加速度の脱落'),(1000,'体積流量を誤換算')]
    elif k=='hydro_cf':
        vals=[(1/z**2,'利用率の分子分母を逆転'),(1/z,'定格で常時運転と誤認'),((1-z)/z,'停止相当率を答える'),(s.Rational(1,24),'日・時間を二重換算'),(s.Rational(1,100),'百分率をさらに小数化')]
    elif k=='steam_input':
        vals=[(1/c,'投入熱を発電出力にする'),(1/c**2,'効率で割る'),((1-c)/c,'廃熱のみを答える'),(s.Rational(1,60),'秒を分と誤認'),(s.Rational(1,1000),'MJ と kJ の取り違え')]
    elif k=='cycle':
        vals=[(v/z,r) for v,r in [(a+b,'両効率をそのまま足す'),(a*b,'直列機器として効率を掛ける'),(b*(1-a),'蒸気発電分のみ'),(1-z,'排熱割合を答える'),(a,'ガス系だけで計算')]]
    elif k=='sub_copper':
        vals=[(v/z,r) for v,r in [(a*c+b,'負荷損を電流に比例させる'),(a+b,'定格負荷の損失のまま'),(a*c*c,'無負荷損を除く'),((a+b)*c*c,'鉄損まで二乗比例させる'),(b,'鉄損だけを取る')]]
    elif k=='sub_ct':
        vals=[(v/z,r) for v,r in [(b,'定格二次電流を代入'),(c,'一次電流をそのまま読む'),(a*b/c,'負荷率を逆転'),(b-c*b/a,'定格までの余裕だけを答える'),(a,'一次定格を選ぶ')]]
    elif k=='sub_parallel':
        vals=[(v/z,r) for v,r in [(c-z,'T2 の電流を選ぶ'),(c/2,'容量が同じなので等分する'),(c,'全電流を 1 台分にする'),(c*b/a,'合計と他機電流を混同'),(c*a/b,'インピーダンス比をそのまま掛ける')]]
    elif k=='sub_tap':
        vals=[(v/z,r) for v,r in [(c*a/b,'巻数比を逆に使う'),(c,'異なる巻線を同電圧とする'),(c-z,'両巻線電圧の差を答える'),(z/root3,'単相の巻数比に相電圧換算を混入'),(z*root3,'線間補正を重複適用')]]
    elif k=='line_loss':
        vals=[(s.Rational(1,3),'導体 1 本分'),(s.Rational(2,3),'単相二線式の 2 本分'),(3,'線電流と相電流の誤換算'),(s.Rational(1,9),'線電流の換算と相数で二重除算'),(s.Rational(1,1000),'W と kW の混同')]
    elif k=='dist_dc':
        vals=[(v/z,r) for v,r in [(c-a*b,'片道だけ引く'),(2*a*b,'受電電圧と降下量の混同'),(c,'線路損失を無視'),(c+2*a*b,'送電と受電の向きを逆転'),(c-4*a*b,'往復を二重計上')]]
    elif k=='dist_demand':
        vals=[(v/z,r) for v,r in [(a+b,'時間的不一致を無視'),((a+b)*c,'不等率を掛ける'),(max(a,b),'最大の需要家だけ採用'),((a+b)/2,'2軒の平均'),(z/2,'合成最大を一需要家当たりと混同')]]
    elif k=='qbank':
        vals=[(v/z,r) for v,r in [(b,'遅れをすべて打ち消す'),(a*c,'目標の残留量を答える'),(b+a*c,'補償量に目標残留分を足す'),(z/3,'1相分だけを答える'),(s.sqrt(a*a+b*b),'皮相電力を無効容量にする')]]
    elif k=='relay_ratio':
        vals=[(1/z**2,'始動値と実測値を逆にする'),(b,'一次値のまま比較'),(1/b,'変流比を二重適用'),(1/z,'始動点にあると仮定'),((z-1)/z,'超過分だけを倍率とする')]
    elif k=='dist_bal':
        vals=[((a+b)/z,'両側の電流を加算'),(a/z,'片側の負荷だけを取る'),(b/z,'もう一方の負荷だけを取る'),(s.sqrt(a*a+b*b)/z,'位相差を90度とする'),(0,'不平衡でも相殺とする')]
    elif k=='dist_daily':
        vals=[(v/z,r) for v,r in [(c/a,'終日低負荷と仮定'),((1+c/a)/2,'時間によらず二つを単純平均'),(b/86400,'ピークの継続時間割合だけを答える'),(1-z,'容量の未利用分を答える'),(1,'終日最大負荷と仮定')]]
    elif k=='dist_current':
        vals=[(root3,'単相の電力式を使う'),(b,'力率を無視'),(b*b,'力率を掛ける'),(1/root3,'線間と相の両方を重複換算'),(1/b,'力率を重複適用')]
    elif k in {'turbine_pair','heat_pair'}:
        eff=b if k=='turbine_pair' else rest[1]
        ratio=(1-c if k=='turbine_pair' else eff) if i else (b if k=='turbine_pair' else s.Rational(1))
        if k=='heat_pair' and not i:
            vals=[(b/(b-c),'入口熱を全量仕事にする'),(c/(b-c),'出口の熱流を答える'),((b+c)/(b-c),'比エンタルピーを足す'),(eff,'発電損まで控除'),(s.Rational(1,1000),'kJ の換算を落とす')]
        else:
            vals=[(1/ratio,'該当段の変換・所内損失を無視'),(1/ratio**2,'比を逆に適用'),(ratio,'比を二度掛ける'),((1-ratio)/ratio,'失われる分のみを答える'),(s.Rational(1,1000),'kW と W の換算ミス')]
    elif k=='feeder_pair':
        vr=(a+s.sqrt(a*a-4*b*c))/2
        if i==0: vals=[(v/z,r) for v,r in [(a,'電圧降下を無視'),(a-vr,'高電圧側でなく低電圧解を採る'),(a-c*b/a,'電流を送電端電圧から近似'),(vr/root3,'相電圧を答える'),(a-s.sqrt(3)*c*b/a,'相・線間関係を誤る'),(vr*root3,'線間換算を二重適用')]]
        else: vals=[(v/z,r) for v,r in [(z/3,'1相分のみ'),(z*3,'相数を二重計上'),(c*c*b/(a*a),'送電端電圧で負荷電流を計算'),(c,'受電端電力を損失と誤認'),(c+z,'送電端電力を損失と誤認')]]
    else:raise ValueError('no error model')
    return [(why,s.simplify(z*v)) for v,why in vals]

@lru_cache(maxsize=8)
def feeder_sparse(e,r,w):
    """Balanced two-bus constant-PQ NR, sparse SuperLU and residual check.

    UMFPACK and lightsim are explicitly off. With the pinned pandapower/SciPy,
    each Newton iteration calls scipy.sparse.linalg.spsolve on the Jacobian
    with SuperLU. In addition, factor the returned sparse Jacobian explicitly
    and check a nonzero RHS/residual; never patch library-global solver state.
    """
    import numpy as np
    import pandapower as pp
    from scipy.sparse import issparse
    from scipy.sparse.linalg import splu
    net=pp.create_empty_network(sn_mva=10)
    a,b=[pp.create_bus(net,vn_kv=e/1000) for _ in range(2)]
    pp.create_ext_grid(net,a,vm_pu=1)
    pp.create_line_from_parameters(net,a,b,length_km=1,r_ohm_per_km=r,x_ohm_per_km=0,c_nf_per_km=0,max_i_ka=2)
    pp.create_load(net,b,p_mw=w/10**6,q_mvar=0)
    pp.runpp(net,algorithm='nr',numba=False,lightsim2grid=False,init='flat',
             tolerance_mva=1e-13,use_umfpack=False,permc_spec='COLAMD')
    J=net._ppc['internal']['J'];n=int(net._ppc['iterations'])
    if not net.converged or n<1 or not issparse(J) or net._options['use_umfpack'] is not False:
        raise ValueError('pandapower Newton/SuperLU not certified')
    rhs=np.array([1.,0.]);v=splu(J.tocsc(),permc_spec='COLAMD').solve(rhs)
    if np.linalg.norm(J@v-rhs,np.inf)>1e-11:raise ValueError('sparse Jacobian residual')
    return {'receiving_v':float(net.res_bus.vm_pu.at[b]*e),'loss_w':float(net.res_line.pl_mw.at[0]*10**6),
            'sparse_lu_solves':n+1,'newton_iterations':n,'final_jacobian_residual_check':True}

@lru_cache(maxsize=4)
def sketch(name):
    """Single-line illustrations; text/units remain entirely in learner stem."""
    if not name:return ''
    import schemdraw
    from schemdraw import elements as el
    from xml.etree import ElementTree as ET
    d=schemdraw.Drawing(canvas='svg',show=False);d.config(inches_per_unit=.4,fontsize=12,color='#1e3650',lw=2,margin=.35)
    def line(a,b):d.add(el.Line().at(a).to(b))
    def r(a,b,label): d.add(el.ResistorIEC().at(a).to(b).label(label,fontsize=11))
    def lab(x,y,v):d.add(el.Label().at((x,y)).label(v,fontsize=11))
    title={'parallel':'並列変圧器の一相等価回路','twowire':'二線式配電線の往復抵抗','radial':'平衡三相短距離線路の単線図'}[name]
    if name=='parallel':
        for y,n in ((0,'Z2'),(2.5,'Z1')):r((0,y),(4,y),n)
        for x in (0,4):line((x,0),(x,2.5));d.add(el.Dot().at((x,1.25)))
        line((-.8,1.25),(0,1.25));line((4,1.25),(4.8,1.25))
    elif name=='twowire':
        for y in (0,2.5):r((0,y),(4,y),'r')
        r((4,2.5),(4,0),'Load')
        for y,t in ((0,'−'),(2.5,'+')):d.add(el.Dot(open=True).at((0,y)));lab(-.4,y,t)
    else:
        for x in (0,4):line((x,-.55),(x,.55));d.add(el.Dot().at((x,0)))
        r((0,0),(4,0),'R');d.add(el.Arrow().at((4,0)).to((5.4,0)))
        lab(0,-.95,'Vs');lab(4,-.95,'Vr');lab(5.4,-.5,'P')
    root=ET.fromstring(d.get_imagedata('svg'));root.set('width','300');vb=list(map(float,root.get('viewBox').split()));root.set('height',f'{300*vb[3]/vb[2]:.3f}');root.set('role','img');root.set('aria-label',title)
    root.attrib.pop('{http://www.w3.org/XML/1998/namespace}lang',None)
    ET.register_namespace('','http://www.w3.org/2000/svg')
    return ET.tostring(root,encoding='unicode')

def _finger(x):return sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def generate_power_groups(seed,corpus,*,holds=None):
    if type(seed)!=int or not 0<=seed<2**64 or type(corpus)!=tuple or len(corpus)!=539 or not all(isinstance(z,str) and z.strip() for z in corpus):raise ValueError('need 539 complete power occurrence stems and integer seed')
    groups=[];holds=[] if holds is None else holds
    for k,f in F.items():
        rng=random.Random(int(_finger([seed,k,'power-v1'])[:16],16))
        samples=list(f.samples);rng.shuffle(samples)
        for raw in samples:
            try:
                answers,p=_author(k,raw);ctx=f.given.format(*raw);parts=[];pp_evidence={}
                if k=='feeder_pair':
                    pp_evidence=feeder_sparse(*map(float,p))
                    if not all(math.isclose(pp_evidence[key],float(x),rel_tol=2e-10,abs_tol=1e-8) for key,x in zip(('receiving_v','loss_w'),answers)):raise ValueError('pandapower mismatch')
                for i,((target,prompt,explain),z) in enumerate(zip(f.prompts,answers)):
                    wrong=_mutations(k,i,z,p);rng.shuffle(wrong)
                    opts,pos,reasons,removed=_format_learner_five(z,wrong,rng,target)
                    stem=ctx+('\n' if len(answers)>1 else '')+prompt
                    view={'stem':stem,'choices':opts};vk,vi,vt,vr=_parse(view)
                    if _balance(vk,vi,vr)!=z and s.simplify(_balance(vk,vi,vr)-z)!=0:raise ValueError('exact blind mismatch')
                    if solve_blind(view)!=opts[pos]['id']:raise ValueError('printed blind mismatch')
                    past=max_similarity(stem,corpus)
                    peer=max_similarity(stem,tuple(r['stem'] for r in parts)) if parts else 0.
                    if past>=PAST_THRESHOLD or peer>=PEER_THRESHOLD:raise ValueError('lexical similarity limit')
                    key=_finger([k,i,raw])
                    sem=({'turbine_pair':('generator_terminal_p','net_export_p'),'heat_pair':('steam_shaft_p','generator_terminal_p')}.get(k,[t[0] for t in f.prompts]))[i]
                    parts.append(dict(id='pcalc-'+key[:20],kind='pw_'+k,domain=f.domain,target=sem,unit_target=target,params=dict(zip(map(str,range(len(raw))),map(str,raw))),case_fingerprint=key,**view,
                            answer_id=opts[pos]['id'],answer_index=pos,exact_answer=str(z),steps=[explain,
                            _substitution(k,i,p,answers),f'単位をそろえ、有効数字3桁で {format_choice(z,target)}。'],
                            svg=sketch(f.sketch),past_score=past,peer_score=peer,distractor_reasons=reasons,
                            removed_distractors=removed,status='candidate',gates_passed=True,
                            gates=dict(zip(STAGES,('exact_inverse_balance_and_pint','five_separated_3sf','below_threshold','below_threshold','exactly_one_displayed_choice','schemdraw_generated' if f.sketch else 'not_required_text_only'))),
                            verification={'sympy_visible_exact':True,'pint':True,**({'pandapower_NR_SuperLU':pp_evidence} if pp_evidence else {})}))
                sec='A' if len(parts)==1 else 'B'
                group=dict(id='pow-'+_finger([pt['id'] for pt in parts])[:20],kind='pw_'+k,domain=f.domain,section=sec,parts=parts,shared_stem=ctx if sec=='B' else '')
                if sec=='B':
                    z0=answers[0]
                    expect=({'turbine_pair':lambda:z0*(1-p[2]),'heat_pair':lambda:z0*p[3],'feeder_pair':lambda:(p[0]-z0)*p[2]/z0}[k])()
                    if s.simplify(expect-answers[1])!=0:raise ValueError('unrounded dependency')
                    group['dependency']={'from':'a','to':'b','basis':'exact_unrounded','verified':True}
                groups.append(group);break
            except (ValueError,ArithmeticError,TypeError,RuntimeError) as ex:
                holds.append({'kind':k,'sample':_finger(raw)[:12],'reason':str(ex)})
    return groups

def _substitution(k,i,p,ans):
    """Numbers below are explicitly SI base magnitudes, and do not round intermediates."""
    a,b,*rest=map(str,p);c=rest[0] if rest else '';d=rest[1] if len(rest)>1 else ''
    text={'water_net':f'1000 × 9.8 × {c} × ({a} − {b})',
      'hydro_pump':f'1000 × 9.8 × {a} × {b} ÷ ({c})',
      'hydro_cf':f'{c} ÷ ({a} × {b})','steam_input':f'{a} × {b} × ({c})','cycle':f'({a}) ＋ (1 − {a}) × ({b})',
      'sub_copper':f'{b} ＋ {a} × ({c})²','sub_ct':f'{c} × {b} ÷ {a}',
      'sub_parallel':f'{c} × ({b}) ÷ ({a} ＋ {b})','sub_tap':f'{c} × {b} ÷ {a}','line_loss':f'3 × {a} × {b}²',
      'dist_dc':f'{c} − 2 × {a} × {b}','dist_demand':f'({a} ＋ {b}) ÷ ({c})','qbank':f'{b} − {a} × ({c})',
      'relay_ratio':f'{c} ÷ ({a} × {b})','dist_bal':f'|{a} − {b}|','dist_daily':f'({a} × {b} ＋ {c} × (86400 − {b})) ÷ (86400 × {a})',
      'dist_current':f'{a} ÷ (√3 × {c} × ({b}))','turbine_pair':f'{ans[0]} × (1 − {c})' if i else f'{a} × ({b})',
      'heat_pair':f'{ans[0]} × ({d})' if i else f'{a} × ({b} − {c})',
      'feeder_pair':f'3 × [{c}/(√3 × {ans[0]})]² × {b}' if i else f'({a} ＋ √({a}² − 4 × {b} × {c}))/2'}[k]
    return 'SI単位で代入：'+text+'。'
