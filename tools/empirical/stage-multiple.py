"""Prepare a source copy with current + flattened, nonexpired older private
pins. Never change Cloudflare or a prior source tree. Input: parent file,
new copy file, subject=/path/to/packet. Output copy must ALREADY exist.
"""
import argparse, hashlib, json, re, time
from pathlib import Path

def require(cond,msg):
    if not cond: raise ValueError(msg)

def pair(x):
    obj={k:x[k] for k in ('manifest','admission','until')}
    require(all(re.fullmatch('[0-9a-f]{64}',obj[k]) and obj[k]!='0'*64 for k in ('manifest','admission')), 'invalid SHA')
    require(obj['manifest']!=obj['admission'] and type(obj['until']) is int,'invalid pair')
    return obj

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path);ap.add_argument('target',type=Path)
    ap.add_argument('patches',nargs='+');args=ap.parse_args()
    require(args.source.resolve()!=args.target.resolve() and not args.source.samefile(args.target),'do not edit baseline')
    pat=re.compile(r'^const TRUSTED=Object.freeze\((\{[^\n]*\})\);$',re.M)
    pins=json.loads(pat.search(args.source.read_text())[1]);catalog,=pins
    target=args.target.read_text();require(json.loads(pat.search(target)[1])==pins,'target pins moved')
    now=int(time.time());used={}
    for patch in args.patches:
        name,_,directory=patch.partition('=');path=Path(directory)
        require(name in pins[catalog] and name not in used,'unknown or duplicate subject')
        live=pins[catalog][name]
        fresh=json.loads((path/'pins.json').read_bytes());tag=pair(fresh)
        require(fresh['qaOnly'] is False and tag['until']==live['until']>now,'qa or expired or extended pin')
        def obj(digest):
            raw=(path/'objects'/digest).read_bytes()
            require(hashlib.sha256(raw).hexdigest()==digest,'object mismatch')
            return json.loads(raw)
        m,a=map(obj,(tag['manifest'],tag['admission']))
        require(m['subject']==a['subject']==name and m['catalog']==a['catalog']==catalog and m['rules']==a['rules'],'not same contract')
        require(a['scope']=='owner-only' and a['independent'] is True and a['manifest']==tag['manifest'] and a['until']==tag['until'],'bad admission')
        require(len(m['profiles'])>=1 and {x['digest'] for x in m['candidates']}=={x['digest'] for x in a['proofs']},'unapproved candidate')
        prior=[]
        # Only the current active pin and directly listed, currently usable
        # resume-only pins qualify. Never resurrect untrusted nested records.
        for x in [live]+live.get('resumeOnly',[]):
            if x.get('catalog',catalog)!=catalog or x['until']<=now:continue
            t=pair(x)
            require(t['manifest']!=tag['manifest'] and t['admission']!=tag['admission'],'refusing replay')
            if t not in prior: prior.append(t)
        pins[catalog][name]={**tag,'resumeOnly':prior};used[name]=len(prior)
    result,count=pat.subn('const TRUSTED=Object.freeze('+json.dumps(pins,separators=(',',':'))+');',target)
    require(count==1 and json.loads(pat.search(result)[1])==pins,'injection failed')
    args.target.write_text(result)
    print(json.dumps({'preservedPriorPairs':used}))

if __name__=='__main__':main()
