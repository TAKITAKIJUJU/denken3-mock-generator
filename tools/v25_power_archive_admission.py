"""Recheck three fixed archived Power majors for local original-exam use ONLY.

The original private bytes are NOT committed; report only aggregate figures. No
remote clients, admission/Worker imports, catalog/fixture writes or registration.
"""
import argparse
import io
import json
import zipfile
from collections import Counter
from hashlib import sha256
from pathlib import Path

import sympy
from denken3.engine_foundation import power_calc, power_calc_blind, sector_assembly as sa
from denken3.engine_foundation.bank_corpus import load_corpus, max_similarity
from denken3.engine_foundation.bank_engineering import format_choice
from denken3.engine_foundation.natural_multiform import Stock, solve, shortfall
from denken3.engine_foundation.workload_calibration import REFERENCES, _code
from tools.v25_multiform_pilot import historical_targets, verified_stock
from tools.v25_natural_original import DATA, require
from tools.v25_power_reuse_audit import TOPIC, _checked_frame, _save_new

PINS = {
    'archive1':'5a5a2335a19550c54f418a8d273ed09baeb1bc6d99ee4a09c804afd716d6ba38',
    'archive2':'f41b45d4d5e732807c5cad21dca12f38d0eab964c11c409ba3b2a3409534255e',
    'power_exam':DATA['power'][2],
    'power_drill':'d326c7e220505a6ea9773c415863b371a900588ea0d5879a647d163d923ea95e',
    'mapped':'157cd9ff47bc328816a25b19e4e9de782c35367ff202e9e755b85fd57ae1c347',
    'theory_more':'b4b620c7e9aec5f73f64a1ec4f01259efcea275b2422b5a9032a1a969076994d',
    'theory_base':'ffc453ea1b3e33172a600cd6be2788a03143d4905a2a9d390abc2e1db2187342',
    'law_drill':'dd5a1bf6fab8bcbbae16c78132fa1206140fefc4459df4bfa925afc5d8374d83',
    'legacy':'7dee93c9c0df370f8c75fc14b0f8fecc338f32a5c4eb1f84f2d848b40b75bd51',
    'anchor':'2ca142e216c6db96f3686baeed972d3b0f3f859eed30109e90663b5a9d50297b',
    'upper':REFERENCES['power']['20260830'][0],
}
CANDIDATES={'pw_sub_copper':('archive1',1), 'pw_qbank':('archive1',9),
            'pw_relay_ratio':('archive2',4)}
# Scope: names in the pinned inventories, NOT a claim about all possible items.
# Shunt-sizing with unity target is a special case of sizing to a lag target.
def family_key(name):
    return {'facility_bank_size':'shunt_kvar_sizing',
            'pw_qbank':'shunt_kvar_sizing'}.get(name,name)


def checked_bytes(path,digest):
    raw=Path(path).read_bytes()
    require(sha256(raw).hexdigest()==digest,'byte pin mismatch')
    return raw


def independent(g):
    p,=g['parts']
    view={'stem':p['stem'],'choices':p['choices']}
    k,i,target,v=power_calc_blind._parse(view)
    expected,raw=power_calc._author(k,v)
    require(i==0 and g['kind']=='pw_'+k and target==p['target']
            and dict(zip(map(str,range(len(v))),v))=={s:sympy.Rational(n) for s,n in p['params'].items()},
            'learner/author case or unit mismatch')
    require(_code(g)=='C2' and g['section']=='A' and p['points']==5,
            'not reviewed A-standard workload')
    require(expected[0]==power_calc_blind._balance(k,i,v)==sympy.sympify(p['exact_answer'])
            and p['choices'][p['answer_index']]['text']==format_choice(expected[i],target),
            'numeric dimensional or printed result drift')
    require(not p['svg'] and not power_calc.F[k].sketch and p['gates']['svg']=='not_required_text_only'
            and not any(s in p['stem'] for s in ('図に','図の','表に','表の','下図','下表')),
            'unexpected/missing diagram or table')
    for offset in range(5):
        choices=p['choices'][offset:]+p['choices'][:offset]
        require(power_calc.solve_blind({'stem':p['stem'],'choices':choices})==p['answer_id'],
                'blind nonunique or key leaked through placement')
    return p


def reason(family, active, past, peer):
    if family_key(family) in {family_key(k) for k in active}:
        return 'HOLD_FAMILY_ALREADY_USED'
    if past>=sa.PAST_THRESHOLD or peer>=sa.PEER_THRESHOLD:
        return 'HOLD_SIMILAR'
    return 'ELIGIBLE_ISOLATED_ORIGINAL_ONLY'


def review(paths):
    raw={k:checked_bytes(paths[k],pin) for k,pin in PINS.items()}
    docs={k:json.loads(v) for k,v in raw.items() if k not in ('legacy','anchor','upper')}
    n,pin=sa.CORPORA['power']
    cp=load_corpus(paths['power_corpus'],expected_count=n,expected_sha256=pin)
    tc=load_corpus(paths['theory_corpus'],expected_count=579,expected_sha256=DATA['theory'][1])
    old=[*_checked_frame(docs['power_exam'],'original',pin),*_checked_frame(docs['power_drill'],'practice',pin)]
    mapped=[g for g in docs['mapped']['items'] if g['kind'] in TOPIC]
    require(len(mapped)==len(TOPIC)==8,'mapped drill family count')
    protected=old+mapped+docs['law_drill']['items']
    standalone=docs['theory_base']['items']+docs['theory_more']['items']
    require(len(standalone)==35,'unexpected theory drill size')
    protected_parts=[p for g in protected for p in g['parts']]+standalone
    taken={g['kind'] for g in protected}|{p['kind'] for p in standalone}
    peer_stems=[p['stem'] for p in protected_parts]
    with zipfile.ZipFile(io.BytesIO(raw['legacy'])) as z:
        legacy=json.loads(z.read('bank/approved.json'))
    require(len(legacy)==348 and len({g['draft']['id'] for g in legacy})==348,'legacy bank mismatch')
    for g in legacy:
        draft=g['draft'];require(g['approval']['practiceApproved'] is True,'legacy receipt')
        row=draft['row'];peer_stems.extend(row['stem']+' '+p['prompt'] for p in row['parts'])
    # Section and cognitive demand, not exact official wording, item position,
    # or measured difficulty: R1 Q8 is a protection A calculation using a CT
    # and pickup as intermediate operations, but also needs fault/curve work.
    # R8-upper Q12 independently supplies a standard C2 A-position witness.
    # Never present this short synthetic task as a full R1 Q8 reproduction.
    require(REFERENCES['power']['20260830'][1].split()[11]=='C2','reference workload drift')
    audits={}; chosen=[]
    for k,(source,pos) in CANDIDATES.items():
        group=_checked_frame(docs[source],'original',pin)[pos-1]
        require(group['kind']==k and group['family']==k and group['number']==pos,'source position drift')
        p=independent(group)
        past=max(max_similarity(p['stem'],cp),max_similarity(p['stem'],tc))
        peer=max_similarity(p['stem'],tuple(peer_stems))
        verdict=reason(k,taken,past,peer)
        if any(p[key]==q.get(key) for key in ('id','case_fingerprint') for q in protected_parts):
            verdict='HOLD_ITEM_OR_CASE' if not verdict.startswith('HOLD') else verdict
        if verdict.startswith('ELIGIBLE'):
            chosen.append(group);taken.add(k);peer_stems.append(p['stem'])
        audits[k]=dict(state=verdict,display_blind=True,unit_exact=True,
                       diagram='not_needed',source_position=pos,workload='A-C2',
                       max_corpus=round(past,3),max_cross=round(peer,3))
    stock,conflicts=verified_stock('power',paths['power_exam'])
    stock += [Stock(g['id'],g['kind'],'A','C',g['domain'],(g['parts'][0]['answer_index']+1,))
              for g in chosen]
    goals=historical_targets('power',paths['reference'])['matched_reference_pair']
    options={'conflicts':conflicts,'require_power_sparse':True}
    result=solve('power',stock,goals,**options)
    deficit=shortfall('power',stock,goals,**options)
    return dict(scope='isolated_original_eligibility_not_formal_registration',candidates=audits,
                corpus_counts=[len(cp),len(tc)],protected_learning_fields=len(protected_parts),
                private_legacy_bank_count=len(legacy),count=len(chosen),tested_stock=len(stock),
                two_forms=result['state'],deficit=deficit),chosen


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in [*PINS,'power_corpus','theory_corpus','reference']:
        ap.add_argument('--'+k.replace('_','-'),type=Path,required=True)
    ap.add_argument('--private-rows',type=Path)
    paths=vars(ap.parse_args()); output=paths.pop('private_rows')
    report,rows=review(paths)
    if output:_save_new(output,dict(scope='local-only',items=rows))
    print(json.dumps(report,ensure_ascii=False,sort_keys=True))
if __name__=='__main__':main()
