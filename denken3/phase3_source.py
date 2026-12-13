"""Read-only association of actual printed sittings. It does not authorize release."""

from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path
import json
import re
import sqlite3
import unicodedata

from .exam_session import THEORY, POWER, SessionProfile
from .models import digest
from .session_ledger import Sitting

BASE = "https://www.shiken.or.jp/chief/upload/"
R7_KEY = BASE + "20250831_ch_third_a01.pdf"
R7_THEORY = Sitting(year=2025, term="first", profile=THEORY)
R6_THEORY = Sitting(year=2024, term="second", profile=SessionProfile(
    **{**THEORY.model_dump(), 'id': 'theory-r6-lower', 'session': date(2025, 3, 23),
       'paper_url': BASE + '20250323_ch_third_q01.pdf', 'answers_url': BASE + '2024_3_2.pdf'}))
R7_POWER = Sitting(year=2025, term="first", profile=SessionProfile(
    **{**POWER.model_dump(), 'answers_url': R7_KEY, 'rules_state': 'recorded-topic-and-scoring'}))
R7_LAW = Sitting(year=2025, term="first", profile=SessionProfile(
    id='law-r7-upper', revision=1, subject='law', session=date(2025, 8, 31),
    minutes=65, paper_url=BASE+'20250831_ch_third_q04.pdf', answers_url=R7_KEY,
    rules_state='recorded-topic-and-scoring', legal_reference_day=date(2025,4,1),
    a=(6,)*10, required_b=((6,7),(6,7),(7,7))))
SITTINGS = (R7_THEORY, R6_THEORY, R7_POWER, R7_LAW)
DIGEST = re.compile(r"[0-9a-f]{64}")
KEY_ROW = re.compile(r"問\s*([1-9][0-9]?)\s*(?:\(([ab])\))?\s+([1-5])(?:\s+(\d{1,2}))?")


def parse_key_column(column: str, *, with_points: bool) -> dict:
    """Accept only exact one-answer rows from a separately selected official PDF column.

    A column with an unparseable or duplicate question row is unusable. This
    never uses a suggested/catalog answer to fill an official gap.
    """
    if not isinstance(column, str) or len(column) > 40_000:
        raise ValueError("invalid official table input")
    parsed = {}
    for line in unicodedata.normalize("NFKC", column).splitlines():
        line = line.strip()
        if not re.match(r"問\s*[0-9]", line):
            continue
        m = KEY_ROW.fullmatch(line)
        if not m or bool(m[4]) != with_points:
            raise ValueError("incomplete official key row")
        key = (int(m[1]), m[2] or "main")
        if key in parsed:
            raise ValueError("duplicate official key row")
        parsed[key] = (int(m[3]), int(m[4]) if with_points else None)
    if not parsed:
        raise ValueError("no official key rows")
    return parsed


def key_shape(sitting, key, *, with_points):
    wanted = {(int(s['number']), part): points for s in sitting.rules()['slots']
              for part, points in zip(('main',) if s['section']=='A' else ('a','b'), s['points'], strict=True)}
    if wanted.keys() != key.keys() or any((v[1] if with_points else points) != points
                                          for k,points in wanted.items() for v in [key[k]]):
        raise ValueError("official key rows or points do not match sitting profile")


def open_readonly(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise ValueError("private catalog must be a regular existing file")
    con = sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        if con.execute("PRAGMA user_version").fetchone() != (1,):
            raise ValueError("unsupported catalog schema")
        return con
    except Exception:
        con.close()
        raise


def inspect_sitting(db, sitting, *, official_key=None, source_hashes=None, with_points=False):
    """Link printed sitting and candidate positions, never presume text or figure equivalence."""
    if not sitting.matches_profile():
        raise ValueError("mismatched sitting profile")
    if official_key is not None:
        key_shape(sitting, official_key, with_points=with_points)
        if (set(source_hashes or {})!={"paper","key"} or
                any(not isinstance(h,str) or not DIGEST.fullmatch(h) for h in source_hashes.values())):
            raise ValueError("official file hashes required")
    ledger = sitting.ledger(db)
    states=Counter()
    private=[]
    for slot,row in zip(ledger['rules']['slots'],ledger['coverage'],strict=True):
        matches=row['candidates']
        state='missing' if not matches else 'ambiguous' if len(matches)!=1 else 'associated'
        q=int(slot['number'])
        comparisons=[]
        if state=='associated':
            r=matches[0]
            targets={target:json.loads(data) for target,data in db.execute(
                'SELECT target,data FROM targets WHERE item=? AND revision=?',(r['item'],r['revision']))}
            roles=['main'] if slot['section']=='A' else ['a','b']
            if len(targets)==1 and roles==['main'] and not r.get('part'):
                targets={'main':next(iter(targets.values()))}
            elif roles==['a','b'] and len(targets)==2 and set(targets)!=set(roles):
                suffixes={k.rsplit('-',1)[-1]:v for k,v in targets.items()}
                if set(suffixes)==set(roles):
                    targets=suffixes
            if set(targets)!=set(roles) or r.get('part'):
                state='structure_differs'
            if state=='associated' and official_key is not None:
                for part in roles:
                    target=targets[part]
                    raw=target.get('printed_answer',[])
                    explain=target.get('explanation_answer',[])
                    ans=official_key[q,part][0]
                    if raw==[ans] and (not explain or explain==[ans]):
                        flag='key_position_matches'
                    elif not raw:
                        flag='key_position_unavailable'
                    else:
                        flag='key_position_mismatch'
                    comparisons.append(flag)
        states[state]+=1
        states.update(comparisons)
        private.append({'number': q, 'status':state,'catalog_refs':matches,
                        'key_comparisons':comparisons,'stem_figure_options_position_equivalence':'unreviewed',
                        'eligible_for_real_c':False})
    safe={'subject':sitting.profile.subject,'sitting':ledger['rules']['sitting'],
          'rules_sha256':digest(ledger['rules']),'counts':dict(states),
          'slots':len(private),'maximum':sitting.profile.maximum,'minutes':sitting.profile.minutes,
          'choice_routes':len(sitting.profile.optional_b) or 1,
          'actual_c_verified_slots':0,'actual_c_complete':0,
          'official_full_item_comparisons':0,'publication_rights_confirmed':0,
          'independent_expert_approvals':0,'state':'hold', 'mode':'actual_catalog_association_only'}
    return safe, {'summary':safe,'official_file_sha256':source_hashes,'rules':ledger['rules'],
                  'slots':private,'unmatched':ledger['unmatched']}
