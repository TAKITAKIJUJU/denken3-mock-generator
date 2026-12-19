"""Offline, render-only upgrade for already isolated original exam/drill packets.

Creates a new file; never writes an input, grading record or object storage.
Only recognized original templates with matching frozen keys are projected.
"""
import argparse
from collections import Counter
import copy
import json
import os

from . import bank_ac, bank_electronics, full_families, law_facility, power_calc
from .practical_working import power_working
from .twoway_calculation import project_calculation_2way


def project_part(p):
    k=p['kind']
    if p.get('knowledge') or not p.get('gates_passed'):
        return p   # primary-source references and all HOLD evidence stay verbatim
    if k.startswith('pw_'):
        f=power_calc.F[k[3:]]
        raw=[p['params'][str(i)] for i in range(len(f.units))]
        realstem=f.given.format(*raw)
        i=next((i for i,(_,q,_) in enumerate(f.prompts) if p['stem']==realstem+('\n' if len(f.prompts)>1 else '')+q),None)
        if i is None:raise ValueError('power display and original inputs disagree')
        aa,_=power_calc._author(k[3:],raw);a=aa[i]
        steps=[p['steps'][0],power_working(k[3:],i,raw,aa),p['steps'][-1]]
    elif k.startswith('facility_'):
        f,j,t,x=law_facility._read(p['stem'])
        if k!='facility_'+f or t!=p['quantity']:raise ValueError('facility template mismatch')
        a,_,_=law_facility._alternative(f,j,x)
        steps=[p['steps'][0],law_facility._working(f,j,x),p['steps'][-1]]
    elif k in full_families.SPEC:
        raw=[p['params']['x'+str(i)] for i in range(len(full_families.SPEC[k][2]))]
        if full_families._stem(k,raw)!=p['stem']:raise ValueError('theory template mismatch')
        a,_,steps=full_families._author(k,raw)
    elif k in bank_ac.TARGETS or k in bank_electronics.SCHEMA:
        from .bank_learner import render_learner
        if render_learner(p)!=p['stem']:raise ValueError('bank display mismatch')
        a,_,steps=(bank_ac if k in bank_ac.TARGETS else bank_electronics).author(p)
    else: raise ValueError('unrecognized calculation family')
    if str(a)!=p['exact_answer']:
        raise ValueError('render-only upgrade does not match source key')
    return {**p,'steps':steps}


def project_review_part(part):
    """Post-submission structured view; fail the entire projection on a bad card.

    For knowledge the ordered per-choice editorial judgments must already be
    supplied with the verified part. Never infer them from the grading key.
    """
    from .explanation2way import validate_explanation2way
    if not part.get('knowledge'):
        return project_calculation_2way(part)
    pos=part.get('answer_index'); choices=part.get('choices')
    if (part.get('gates_passed') is not True or part.get('status')!='candidate' or
            type(pos) is not int or not 0<=pos<5 or type(choices) is not list or len(choices)!=5
            or not all(type(c) is dict and isinstance(c.get('id'),str) and c['id'].strip()
                       and isinstance(c.get('text'),str) and c['text'].strip() for c in choices)
            or len({c['id'] for c in choices})!=5 or len({c['text'] for c in choices})!=5
            or part.get('answer_id')!=choices[pos]['id']):
        raise ValueError('HOLD:2WAY_KNOWLEDGE_KEY')
    validate_explanation2way(part.get('explanation2way'),expected_kind='knowledge',correct_index=pos)
    return dict(part)


def _two_way_document(data):
    """Accept a nonempty typed packet, never recursively search for nice rows."""
    from .explanation2way import VERSION
    if (type(data) is not dict or type(data.get('items')) is not list
            or not data['items'] or data.get('explanationPolicy',VERSION)!=VERSION
            or data.get('mode') not in ('original','annual_partial','annual','practice')):
        raise ValueError('HOLD:2WAY_PACKET')
    d=copy.deepcopy(data)
    n=knowledge=0
    for i,major in enumerate(d['items']):
        if type(major) is not dict:
            raise ValueError('HOLD:2WAY_PACKET')
        grouped='parts' in major
        if grouped and 'choices' in major:raise ValueError('HOLD:2WAY_PACKET')
        parts=major['parts'] if grouped else [major]
        if type(parts) is not list or not parts:raise ValueError('HOLD:2WAY_PACKET')
        for j,p in enumerate(parts):
            if type(p) is not dict or 'choices' not in p or 'parts' in p:
                raise ValueError('HOLD:2WAY_PACKET')
            declared=major.get('source_type')
            if declared not in (None,'knowledge','calculation','mixed'):
                raise ValueError('HOLD:2WAY_PACKET')
            if declared=='calculation' and p.get('knowledge'):raise ValueError('HOLD:2WAY_PACKET')
            if declared=='knowledge' and p.get('knowledge') is False:raise ValueError('HOLD:2WAY_PACKET')
            q=project_review_part({**p,'knowledge':True} if declared=='knowledge' else p)
            if 'knowledge' not in p:q.pop('knowledge',None)
            if grouped:parts[j]=q
            else:d['items'][i]=q
            n+=1;knowledge+=int(q['explanation2way']['kind']=='knowledge')
    d['explanationPolicy']=VERSION
    return d,{'checked':n,'explanation2way_checked':n,'knowledge_checked':knowledge}


def project_document(data, *, two_way=False):
    """Default legacy behavior unchanged. 2WAY requires every scored part."""
    if two_way:return _two_way_document(data)
    d=copy.deepcopy(data);audit=Counter()
    def walk(x):
        if isinstance(x,list):
            return [walk(v) for v in x]
        if isinstance(x,dict):
            if 'choices' in x and 'steps' in x:
                y=project_part(x)
                audit['checked']+=1;audit['changed']+=y['steps']!=x['steps']
                audit['knowledge_unchanged']+=int(bool(x.get('knowledge')))
                return y
            return {k:walk(v) for k,v in x.items()}
        return x
    return walk(d),dict(audit)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('input');ap.add_argument('new_private_output')
    ap.add_argument('--two-way',action='store_true',help='require validated private review payloads for every part')
    args=ap.parse_args()
    with open(args.input,encoding='utf8') as f:d=json.load(f)
    projected,audit=project_document(d,two_way=args.two_way)
    with os.fdopen(os.open(args.new_private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf8') as f:
        json.dump(projected,f,ensure_ascii=False,separators=(',',':'),sort_keys=True);f.write('\n')
    print(json.dumps(audit,sort_keys=True))

if __name__=='__main__':main()
