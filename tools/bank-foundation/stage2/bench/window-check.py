"""Check the real history-window SELECT on disposable SQLite records only.
No account identifiers, network, D1 data, real plans or learner answers."""
import hashlib,json,re,sqlite3,sys
from pathlib import Path

def check(ok):
    if not ok:
        raise AssertionError('history window contract failed')

def main(source):
    raw=(source/'personal-generation.mjs').read_bytes()
    code=raw.decode('utf-8')
    quota=re.search(r'const quotaSql="([^"]+)";',code).group(1)
    statement=re.search(r'const quota=empirical \? await db.prepare\(`([^`]+)`\)\.bind\(owner,now-3600,owner,now-14\*86400,subject\)',code).group(1)
    query=statement.replace('${quotaSql}',quota)
    check(query.startswith('SELECT ') and ';' not in query)
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE plans(owner TEXT,course_index INTEGER,created INTEGER,frozen TEXT)')
    now=10000000
    def add(no,age=0,owner='a',subject='law',mode='empirical',course=-900,invalid=False):
        doc={'edition':{'rules':{'profile':{'subject':subject}}},
             'generated':{'kind':mode,'empirical':{'items':None if invalid else [no]}}}
        db.execute('INSERT INTO plans VALUES(?,?,?,?)',(owner,course,now-age,json.dumps(doc)))
    def read():
        n,recent=db.execute(query,('a',now-3600,'a',now-14*86400,'law')).fetchone()
        return n,[x[0] for x in json.loads(recent)]
    check(read()==(0,[]))
    add(1,age=14*86400); add(2,age=14*86400-1); add(3,owner='b')
    add(4,subject='power'); add(5,mode='legacy'); add(6,course=2); add(7,invalid=True)
    check(read()==(3,[2]))
    for n in range(8,13):
        add(n)
    check(read()==(8,[12,11,10,9]))
    for n in range(64):
        add(n,subject='theory')
    check(read()==(72,[]))
    db.close()
    print(json.dumps(dict(status='PASS',db='in-memory synthetic only',sqlite=sqlite3.sqlite_version,
        generatorHash=hashlib.sha256(raw).hexdigest(),sqlHash=hashlib.sha256(query.encode()).hexdigest(),
        ownerIsolated=True,honorSubjectAndKind=True,strictWindowDays=14,maxItems=4,
        checkedNewestByCreatedAndRowid=True,priorScanLimitBeforeSubjectFilter=64,quotaSeparate=True)))

if __name__=='__main__':
    main(Path(sys.argv[1]))
