"""Offline replay of an independently reviewed Power original-form A-batch.

The published code contains no exam prose, expected answers, or private data.
The two calculation models support fresh independent evaluation; qualitative
decisions are bound to the complete reviewed learner projection (not a family
ID or a self-reported correct choice). This is NOT formal supply admission.
"""
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations
import json
import re
from xml.etree import ElementTree as ET

from .bank_corpus import max_similarity
from .bank_engineering import format_choice
from .power_second_b import isolated_work_code
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD

# Predetermined teaching targets, not individual questions or a bank of keys.
SLOTS={
    1:("runner_pressure","hydro","K2"),
    2:("combustion_drygas","thermal","C3"),
    3:("condenser_backpressure","thermal","K2"),
    4:("emission_train","thermal","K2"),
    5:("surge_tank","hydro","K2"),
    6:("interrupter_duty","substation","K1"),
    7:("transformer_angle","substation","K2"),
    8:("phase_transposition","transmission","K2"),
    9:("shield_wire","transmission","K2"),
    10:("reverse_flow_voltage","distribution","K2"),
    11:("impedance_window","protection","K2"),
    13:("string_efficiency","transmission","C3"),
    14:("triplen_neutral","distribution","K2"),
}

def require(condition, message):
    if not condition:
        raise ValueError("HOLD "+message)

def canonical(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True)+"\n").encode()

def learner(cases):
    return [{"number":x["n"],"stem":x["stem"],"figure":x["svg"],"options":x["options"]} for x in cases]

def check_blind(cases, receipt):
    view=learner(cases); digest=sha256(canonical(view)).hexdigest()
    require(receipt.get("independent_run_no_answer_access") is True and receipt.get("sha256")==digest,"blind projection changed")
    vs=receipt.get("solutions",[])
    require([v.get("number") for v in vs]==[v["number"] for v in view] and len(set(v["number"] for v in view))==len(view),"incomplete blind decisions")
    for x,v in zip(cases,vs):
        answer=v.get("choice1"); options=x["options"]
        require(len(options)==len(set(options))==5 and type(answer) is int and 1<=answer<=5
                and options[answer-1]==x["correct"] and bool(str(v.get("reason") or "").strip()),"non-unique/missing blind solution")
    return digest

def exact_air(dry_oxygen):
    """Invert dry volume analysis by atom balance per unit of *dry product*, independently of fuel input amount."""
    # y O2, f CO2, n N2; inlet oxygen n/4 = 2f + y.  f+n+y=1.
    y=F(dry_oxygen);require(0<y<F(1,5),"infeasible dry exhaust")
    f=(1-5*y)/9;n=1-y-f
    return (n/4)/(2*f)

def exact_string(stray_ratio):
    """Dirichlet nodal charge balance with voltage across the entire string fixed (not a drop recurrence)."""
    k=F(stray_ratio);require(0<k<1,"invalid shunt ratio")
    det=(2+k)**2-1; v1=1/det; v2=(2+k)/det
    require((2+k)*v1==v2 and (2+k)*v2-v1==1 and 0<v1<v2<1,"node residual")
    return 1/(3*max(v1,v2-v1,1-v2))

def check_numeric(case):
    stem=case["stem"]; opts=case["options"]; n=case["n"]
    if n==2:
        measure=re.findall(r'(\d+\.\d+)\s*%',stem)
        require(len(measure)==1 and '1：4' in stem,"dry gas assumption changed")
        ans=exact_air(F(measure[0])/100);suffix=''
    elif n==13:
        labels=[e.text or '' for e in ET.fromstring(case["svg"]).iter() if e.tag.endswith('}text')]
        caps=[s for s in labels if re.fullmatch(r'\d+\.\d+ C',s)]
        require(len(caps)==2 and len(set(caps))==1 and labels.count('C')==3
                and caps[0] in stem,"diagram capacitance mismatch")
        ans=100*exact_string(F(caps[0].split()[0]));suffix=' %'
    else:
        raise ValueError("unsupported quantitative task")
    val=[]
    for s in opts:
        raw=s.removesuffix(suffix) if suffix else s
        require(s==raw+suffix and re.fullmatch(r'\d+(?:\.\d+)?',raw) and format_choice(F(raw),'gain')==raw,
                "numeric format/unit mismatch")
        val.append(F(raw))
    require(all(abs(a-b)>max(abs(a),abs(b))/50 for a,b in combinations(val,2)), "rounded near collision")
    require(opts.count(format_choice(ans,'gain')+suffix)==1 and case['correct']==format_choice(ans,'gain')+suffix,"independent numeric failure")
    return ans

def work_code(g):
    matches=[(n,d,c) for n,(k,d,c) in SLOTS.items() if g['kind']=='p2a_'+k]
    if not matches:return isolated_work_code(g)
    n,d,code=matches[0]
    require((g['number'],g['section'],g['domain'],len(g['parts']),g['parts'][0]['target'])==
            (n,'A',d,1,g['kind']),"unreviewed position, domain or demand")
    return code

def make_rows(cases,receipt,*,corpora,peers,more_stems=()):
    """Caller authenticates files. IDs derive from a sealed public-facing projection."""
    require([x['n'] for x in cases]==sorted(SLOTS), "case batch incomplete")
    pin=check_blind(cases,receipt)
    require(len(corpora)==2 and tuple(map(len,corpora))==(539,579) and peers and more_stems,"required private comparator missing")
    known={g['kind'] for g in peers}
    stems=tuple(p['stem'] for g in peers for p in g['parts'])+tuple(more_stems)
    found=[]; views=learner(cases)
    for x,v in zip(cases,views):
        n=x['n'];family,domain,code=SLOTS[n];kind='p2a_'+family
        require(kind==x['kind'] and domain==x['domain'] and kind not in known,"wrong or occupied series")
        require(set(x['options'])-{x['correct']}=={w for w,why in x['wrong'] if why} and len(x['wrong'])==4,"unexplained choice")
        if code.startswith('C'):check_numeric(x)
        past=max(max_similarity(x['stem'],c) for c in corpora)
        peer=max_similarity(x['stem'],stems+tuple(y['stem'] for y in cases if y is not x))
        require(past<PAST_THRESHOLD and peer<PEER_THRESHOLD,"similarity threshold")
        h=sha256(canonical(v)).hexdigest()
        cs=[{'id':sha256((h+s).encode()).hexdigest()[:12],'text':s} for s in x['options']]
        a=x['options'].index(x['correct'])
        part={'id':'p2a-field-'+h[:18],'kind':kind,'target':kind,'status':'candidate','stem':x['stem'],'choices':cs,
              'svg':x['svg'],'case_fingerprint':h,'answer_index':a,'answer_id':cs[a]['id'],'steps':x['steps'],
              'points':5,'distractor_reasons':{c['id']:dict(x['wrong'])[c['text']] for c in cs if c['text']!=x['correct']},
              'past_score':past,'peer_score':peer,'gates_passed':True,
              'gates':{'independent':'independent_visible_reviewer_and_exact_balance' if code[0]=='C' else 'independent_visible_proposition_review',
                       'rounded_five':'separated_3sf' if code[0]=='C' else 'distinct_propositions','past_similarity':'pinned_real_source',
                       'peer_similarity':'active_and_cross_fields','blind':'sealed_unassisted_learner_view',
                       'svg':'reviewed_visible_figure' if x['svg'] else 'not_required_text_only'},
              'verification':{'blind_projection_sha256':pin,'independently_reviewed':True}}
        g={'id':'p2a-major-'+h[:18],'family':kind,'kind':kind,'domain':domain,'section':'A','source_type':'calculation' if code[0]=='C' else 'knowledge',
           'shared_stem':'','number':n,'parts':[part]}
        require(work_code(g)==code,"changed work code")
        found.append(g)
    return found
