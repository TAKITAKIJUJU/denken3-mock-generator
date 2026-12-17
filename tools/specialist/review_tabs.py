"""Optional private supplement for one pinned R5e paper."""
import base64, json, re
from pathlib import Path
from .japanese import lint

def supplement(path):
    src=Path(path).read_text()
    if src.lstrip().startswith('{'):
        return json.loads(src)
    # A delivered offline file is also the private source for repeat builds.
    payload=json.loads(re.search(r'id="offline">(.*?)</script>',src,re.S)[1])
    keys=json.loads(base64.b64decode(payload['courses'][0]['packed']))
    return {slot:v['tabs'] for slot,v in keys.items()}

def attach(keys,notes):
    if set(keys)!=set(notes) or len(keys)!=20:raise ValueError('pilot coverage')
    for slot,t in notes.items():
        a,b=t['easy'],t['tactical']
        if not a or len(b)!=3 or set(a)&set(b):raise ValueError('review content')
        for s in a+b:
            if not s.strip():raise ValueError('blank')
            lint(s)
        keys[slot]['tabs']=t

def install(page,script):
    root=Path(__file__).parent
    anchor='  const notes = review.teaching;'
    if script.count(anchor)!=1:raise ValueError('review hook')
    script=script.replace(anchor,'''  if (review.tabs) details = pilotPanels(details, review);
''' +anchor)
    script=script.replace('const details = element("details", undefined, target);','let details = element("details", undefined, target);')
    script=script.replace("safeMarkup(review.formula, details);","if (!review.tabs) safeMarkup(review.formula, details);")
    script+='\n'+(root/'review_tabs.js').read_text()
    return page.replace('</style>',(root/'review_tabs.css').read_text()+'</style>'),script
