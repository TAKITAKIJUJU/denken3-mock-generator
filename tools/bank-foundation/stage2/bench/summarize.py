"""Render only aggregates. No question-level curriculum or material content."""
import json,sys
from pathlib import Path

def req(x):
    if not x:raise ValueError("evidence inconsistent")

def build(folder):
    def load(file):return json.loads((folder/file).read_bytes())
    inv=load('inventory.json')
    bench=load('benchmark.json')
    query=load('window.json')
    req(inv['status']==bench['status']==query['status']=='PASS')
    req(inv['runtimeHash']==bench['runtimeHash'] and inv['selectorHash']==bench['selectorHash'])
    rows=[r for r in bench['comparisons'] if r['method']=='online-mrv']
    req(all(r['status']=='PASS' and r['constraints']['violations']==0 for r in rows))
    req(all(r['status']=='UNSUPPORTED' and r['operations'] is None for r in bench['comparisons'] if r['method']!='online-mrv'))
    def total(key,typed=None):
        return sum(x['operations'][key] for x in rows if not typed or x['kind']==typed)
    runs=total('selectorCalls')
    nreal=total('selectorCalls','reviewed-local-only')
    jp={'theory':'理論','power':'電力','law':'法規'}
    lines=['# 本試験再現型D：教材の厚みと編成の検証（F10・F11）','',
        '本番用の承認済み組合せをローカルで再生。実際の利用者の答案・履歴は取得していない。各回は公表筆記の観測に基づく。CBT固有の出題確率・正答率・学習効果は測定していない。','',
        '## 同じ設問や類題を避けて何回組めるか','',
        '|科目|候補／family|ID構成／family構成|互いに重なりなし|3回取る際どこか1組が重なる最低大問数|',
        '|---|---:|---:|---:|---:|']
    def low(f,i):
        return next((x['cap'] for x in f['frontier'] if x['exact']>=i),None)
    def fmt(x):
        return str(x) if x is not None else '成立せず'
    for s,r in inv['subjects'].items():
        f=r['overall']
        lines.append(f"|{jp[s]}|{r['approved']}／{r['uniqueFamilies']}|{f['n']}／{f['familySets']}|{f['frontier'][0]['exact']}回|{fmt(low(f,3))}／{f['size']}|")
    lines+=['','全組合せを検査し、ID・family・元設問参照・確認済み祖先のいずれかを共有する表示位置を各方向で数え、大きい方を組ごとの重複数にした。理論の選択設問も両方とも画面に出るため含む。familyは現行台帳の区分であり、別familyなら数学的に異なると保証するものではない。ID構成の数だけ別の学習体験を得られるわけではない。','',
        '「X問まで重複可」とした場合の、全ての組が条件を満たす最大回数。診断のため全ての上限を調べ、値が変わる点だけを掲載。本番に新しいしきい値は設定していない。']
    for s,r in inv['subjects'].items():
        f=r['overall']['frontier']
        changes='、'.join(f"{x['cap']}問→{x['exact']}回" for i,x in enumerate(f) if i==0 or x['exact']!=f[i-1]['exact'])
        lines.append(f"- {jp[s]}：{changes}。")
    lines+=['','## 供給上の制約','',
        '|科目|対象の筆記回|観測区分未確定／全表示|1候補のみ|複数候補だが同一family|同じ区分のまま別familyに交換可能|',
        '|---|---:|---:|---:|---:|---:|']
    for s,r in inv['subjects'].items():
        ps=r['profiles'];g=r['positionsByGap'];n=r['displayedPositions']
        lines.append(f"|{jp[s]}|{len(ps)}回|{sum(x['unknown'] for x in ps)}／{n}|{g.get('single-id',0)}|{g.get('single-family',0)}|{g.get('alternative-family',0)}／{n}|")
    lines+=['','交換可能は少なくとも一つの成立する区分ベクトルでの値。区分が変わる場合だけ交換できる枠は除く。複数候補があっても技能、配点、法令日付など全条件を満たす構成に入らなければ除外。観測の未確定は再利用区分の未確定であり、教材そのものの審査省略や新規問題への読み替えではない。','']
    for s,r in inv['subjects'].items():
        a=r['recentWritten'];g=r['axes']['topic']
        lines.append(f"- {jp[s]}：近年の筆記{a['observedPapers']}回中、観測未確定は表示{a['displayed']}問のうち{a['unclassifiedPositions']}問。採用済み回の主分野{g['uniqueKeys']}分類のうち、全枠で区分固定時の別family入替ができない分野は{g['noSameVectorChange']}。")
    lines+=['','## ローカル選択検証','',
        f"- 計{runs:,}編成（合成{runs-nreal:,}、既承認の実教材{nreal:,}）。3科目で50・150・500大問の合成バンク、実バンク、および履歴0・1・最大4回を比較。全編成で今回検査した制約違反0。同じseedで既往歴だけを変えた場合にも観測回・区分の位置別配列を維持。",
        f"- 既存選択器を変更せずに、V8で探索関数の呼出しを実測。MRV {total('mrvVisitEntries'):,}回、直近重複の回避探索 {total('recencyPreferEntries'):,}回。枝刈り直前の呼出しを含む。Workers上のCPU時間・スマホの表示速度ではない。",
        '- 追加の分枝限定最適化、ビーム、事前編成、CP-SATの実教材への接続は未実装。未実装に0件や成功を記録していない。難度は既存の負荷ラベルと段階数の集計のみ。5段階への校正・本人の体感・実測正答率の代用にはしていない。','',
        '|科目|32回の表示大問延べ数|系列中に初めて現れたID／family|直近最大4回のいずれとも重ならない延べ大問数|',
        '|---|---:|---:|---:|']
    for x in rows:
        if x['kind']=='reviewed-local-only' and x['historyLength']==4:
            y=x['exposure']['firstSeenInSequence']; z=x['exposure']['notSeenInInput']
            lines.append(f"|{jp[x['subject']]}|{y['slots']}|{y['newItems']}／{y['newFamilies']}|{z['noKnownOverlap']}|")
    lines += ['','第1回や履歴の浅い回を含む。上表は固定seedのシミュレーション1系列で、初見率や本番の将来値ではない。履歴入力は所有者別・14日未満・先に最新64プランに絞り、その中から同科目の本試験再現型を最大4回分使う現行SQLを別途SQLiteで検証した。','']
    return '\n'.join(lines)

if __name__=='__main__':
    p=Path(sys.argv[1]);(p/'results.md').write_text(build(p),encoding='utf-8')
