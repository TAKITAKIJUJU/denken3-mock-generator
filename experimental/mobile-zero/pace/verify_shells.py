"""Static, spoiler-free guard for the isolated build (not a browser claim)."""
import argparse, base64, hashlib, json, re
from pathlib import Path
from build import HOOK, PIN, ROUTES, policy, sha, value

def script_src(page): return re.search(r'<script>(.*?)</script>',page,re.S)[1]
def private_contract(script):
    # UI starts later; the first IIFE owns access, attempt IO, scoring and storage.
    return script.split('\n"use strict";\nconst formalModeRegistry',1)[0]
def main(base,output):
    assert sha(base)==PIN
    pages=value(output,'paceViews')
    originals={
        'theory':value(base,'thirdFullViews')[1],
        'power':value(base,'r6Pages_power')[2],
        'law':value(base,'r6Pages_law')[2],
        'compare':value(base,'zeroSynthetic'),
        'compare-before':value(base,'zeroSynthetic'),
    }
    assert set(pages)==set(originals)
    suffix=output.rindex('\nconst paceViews=')
    assert output[:suffix].replace(ROUTES+HOOK,HOOK,1)==base
    for k,(page,header) in pages.items():
        assert policy(page)==header
        pin=lambda s: 'sha256-'+base64.b64encode(hashlib.sha256(script_src(s).encode()).digest()).decode()
        assert pin(page) in header
        assert policy(originals[k]).replace(pin(originals[k]),pin(page))==header
        assert private_contract(script_src(page))==private_contract(script_src(originals[k]))
        assert not re.search(r'<(?:script|link)[^>]*(?:src|href)=|<iframe',page.replace(script_src(page), "").replace('href="data:,"', ''))
    return {'baseline':sha(base),'candidate':sha(output),'oldRoutingAndDataBytePreserved':True,
            'unchangedAccessStorageAndRoundTrip':True,'nativeAssetsAndScoringUnchanged':True,
            'cspOnlyNewScriptHashes':True,'shells':{k:sha(v[0]) for k,v in pages.items()}}
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('base',type=Path);cli.add_argument('candidate',type=Path);a=cli.parse_args()
    print(json.dumps(main(a.base.read_text(),a.candidate.read_text()),indent=2))
