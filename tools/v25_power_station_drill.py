"""Build one isolated Power drill from independently pinned owner-side inputs.

External original/admitted candidate rows are additional exclusion inputs,
never additional stock. Supplying no supplements verifies against baseline
only, not any contemporary in-flight second original mock.
"""
import argparse, json
from pathlib import Path
from denken3.engine_foundation import sector_assembly as sa
from denken3.engine_foundation.bank_corpus import load_corpus
from denken3.engine_foundation.power_station_drill import build
from tools.v25_power_reuse_audit import _pinned, _checked_frame, _save_new, _check

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('corpus','exam','practice','witness','specs','out'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('exam','practice','witness','specs'):
        p.add_argument('--'+k+'-sha256',required=True)
    p.add_argument('--reserved',nargs=2,action='append',default=[],metavar=('JSON','PIN'),
                   help='private JSON with a nonempty items array of occupied families/parts')
    a=p.parse_args()
    n,h=sa.CORPORA['power']; co=load_corpus(a.corpus,expected_count=n,expected_sha256=h)
    active=_checked_frame(_pinned(a.exam,a.exam_sha256),'original',h)+_checked_frame(_pinned(a.practice,a.practice_sha256),'practice',h)
    w=_pinned(a.witness,a.witness_sha256)
    _check(w.get('schema')=='local-power-witness/1' and w.get('summary',{}).get('active_pins')==
           {'exam':a.exam_sha256,'practice':a.practice_sha256} and w['summary']['corpus_pin']==h
           and len(w.get('items',[]))==12, 'incompatible witness')
    extra=[]
    for path,pin in a.reserved:
        packet=_pinned(path,pin)
        _check(isinstance(packet,dict) and isinstance(packet.get('items'),list) and bool(packet['items']), 'missing reserved items')
        for g in packet['items']:
            _check(isinstance(g.get('kind'),str) and g['kind'] and isinstance(g.get('parts'),list) and g['parts']
                   and all(all(isinstance(r.get(k),str) and r[k] for k in ('id','case_fingerprint','stem'))
                           for r in g['parts']), 'unverifiable reserved identity')
        extra+=packet['items']
    specs=_pinned(a.specs,a.specs_sha256)
    out=build(co,w['items'],active,specs=specs,extra=extra)
    ev=out['evidence']
    ev['input_pins']={'exam':a.exam_sha256,'practice':a.practice_sha256,'witness':a.witness_sha256,'specs':a.specs_sha256,
                      'reserved':[pair[1] for pair in a.reserved]}
    _save_new(a.out,out)
    print(json.dumps({k:ev[k] for k in ('canonical_topic','major_count','distinct_families',
        'blind_unique','corpus_count','compared_reserved_slots','max_past_score','max_peer_score',
        'max_vs_reserved','reserved_family_conflicts','reserved_identity_conflicts','scope')},ensure_ascii=False))

if __name__=='__main__':
    main()
