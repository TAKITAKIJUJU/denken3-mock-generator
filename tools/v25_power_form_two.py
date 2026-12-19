"""Build the isolated second Power exam from pinned private input; never deploy."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import io
from itertools import groupby
import json
from pathlib import Path
import zipfile

from denken3.engine_foundation.bank_corpus import load_corpus
from denken3.engine_foundation import power_second_a as a
from denken3.engine_foundation.sector_assembly import CORPORA,_sparse
from denken3.engine_foundation.theory_bank import PAST_THRESHOLD,PEER_THRESHOLD
from denken3.engine_foundation.theory_full_exam import _project_choices
from denken3.engine_foundation.workload_calibration import _compare_with_code
from tools.v25_natural_original import DATA,pinned
from tools.v25_power_reuse_audit import _save_new,_checked_frame

PINS={'cases':'04c3bfc7cbe2f89b051f055a4df761fa8529676c061651776763bd5d07916067',
      'blind':'f2f98dc00e9c002fa2770f0a0fad7a45108e769e5d925dff4e568c589dc19e00',
      'original':DATA['power'][2],
      'drill':'d326c7e220505a6ea9773c415863b371a900588ea0d5879a647d163d923ea95e',
      'station':'0f405fee2f7ab723a64e208d5b4b64c8ede4ff1921765c371c847b2c50bd779a',
      'reserve':'0db2e0ac65fabfbf611ebbb3fd69eda9735a7d16c2be069b9cafa582b7c8df22',
      'witness':'157cd9ff47bc328816a25b19e4e9de782c35367ff202e9e755b85fd57ae1c347',
      'archive':'5e907e922c314a73b66fca0c88192ca2bb5dfa8cbf73d1ba26c1fb6286ad9174',
      'b':'ace58cd783c7151e7ce34f483517923373a598b141a5ae45b6da4f5627be2329'}
LEGACY='7dee93c9c0df370f8c75fc14b0f8fecc338f32a5c4eb1f84f2d848b40b75bd51'

def build(paths):
    d={k:pinned(paths[k],h) for k,h in PINS.items()}
    orig=d['original'];old=_checked_frame(orig,'original',DATA['power'][1])
    peers=old+_checked_frame(d['drill'],'practice',DATA['power'][1])+d['station']['items']+d['reserve']['items']+d['witness']['items']
    legacy=Path(paths['legacy']).read_bytes();a.require(sha256(legacy).hexdigest()==LEGACY,'legacy bytes')
    with zipfile.ZipFile(io.BytesIO(legacy)) as z:
        extra=json.loads(z.read('bank/approved.json'))
    a.require(len(extra)==348 and all(g['approval']['practiceApproved'] is True for g in extra),'legacy admission')
    more=[g['draft']['row']['stem']+' '+p['prompt'] for g in extra for p in g['draft']['row']['parts']]
    corpora=tuple(load_corpus(paths[s+'_corpus'],expected_count=DATA[s][0],expected_sha256=DATA[s][1]) for s in ('power','theory'))
    new=a.make_rows(d['cases'],d['blind'],corpora=corpora,peers=peers,more_stems=more)
    oldone,=d['archive']['items'];oldone=deepcopy(oldone);oldone['number']=12
    groups=sorted(new+[oldone]+d['b'],key=lambda g:g['number'])
    a.require([g['number'] for g in groups]==list(range(1,18)) and len({g['kind'] for g in groups})==17
              and not {g['kind'] for g in old}&{g['kind'] for g in groups},'reuse or frame failure')
    original_choices=[[dict(c) for c in p['choices']] for g in groups for p in g['parts']]
    a.require(not _project_choices(groups) and [p['choices'] for g in groups for p in g['parts']]==original_choices,
              'learner order changed after blind sign-off')
    parts=[p for g in groups for p in g['parts']]; keys=[p['answer_index']+1 for p in parts]
    a.require(Counter(keys)==dict.fromkeys(range(1,6),4) and all(len(list(v))<=2 for _,v in groupby(keys)),
              'unbalanced projected answers')
    a.require(sum(_sparse(g) for g in groups)==1,'uncertified sparse reference')
    report={'scope':'second_original_mock_local_only_not_registration','corpus_count':539,'corpus_sha256':CORPORA['power'][1],
            'major_count':17,'part_count':20,'blind_unique':20,'past_threshold':PAST_THRESHOLD,'peer_threshold':PEER_THRESHOLD,
            'new_A_blind_reviewer_count':13,'new_A_exact_numeric_count':2,
            'new_A_figures':sum(bool(g['parts'][0]['svg']) for g in new),
            'new_A_peer_majors_checked':len(peers),'legacy_majors_checked':len(extra),
            'max_new_A_past':max(g['parts'][0]['past_score'] for g in new),
            'max_new_A_peer':max(g['parts'][0]['peer_score'] for g in new),
            'active_first_borrowed':0,'empirical_difficulty':'NOT_MEASURED',
            'position_counts':dict(Counter(keys)),'sparse_verified':sum(_sparse(g) for g in groups)}
    doc={**{k:v for k,v in orig.items() if k not in {'title','items','evidence'}},
         'title':'電力・完全オリジナル模試（第2回・隔離）','items':groups,'evidence':report}
    desc=_compare_with_code('power',doc,a.work_code)['fixed']
    a.require(desc['structural_gate']=='REVIEW','written structure: '+','.join(desc['reasons']))
    report['workload']=desc
    return doc

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in (*PINS,'power_corpus','theory_corpus','legacy','output'):
        ap.add_argument('--'+k.replace('_','-'),type=Path,required=True)
    args=vars(ap.parse_args());out=args.pop('output');_save_new(out,build(args))
if __name__=='__main__':main()
