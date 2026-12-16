"""Offline abstraction. Only controlled categories leave the private input reader."""
import csv,json,re,sys
from collections import Counter
from pathlib import Path

# rule -> trigger, model, misapplication, independent control
RULES={
'capacity':('補償|容量|力率|無効|複合負荷','P,cosφ,S限度 → Q負荷−√(S限度²−P²)','補償後と補償量を混同','P²+(Q負荷−Qc)²で限度を再確認'),
'demand':('需要|統合|最大|時系列|重畳|曲線|比率','設備別時系列 → 同時最大と積算 → 需要率・不等率・負荷率','各最大値を同時刻と仮定','時間断面ごとの和と期間電力量を別集計'),
'ground':('接地|地絡|法定計算|規定の丸め','接地種別,地絡電流,遮断時間 → 適用条項 → 抵抗上限','遮断時間の区分違い','B種の係数と端数規則を現行条文で照合'),
'wire':('荷重|図形換算|幾何|強度|支持|張力|風圧|支線','風圧×投影面積 → モーメント → 支線張力 → 必要断面','作用点と角度を無視','水平成分と許容応力を逆算'),
'sag':('たるみ|弛度|径間','合成荷重,径間,水平張力 → 中央たるみ → 最低地上高','張力と水平張力を混同','放物線端部の傾きで確認'),
'fault':('故障|保護|試験|整定|検出','基準容量,変成比,事故点 → 等価回路 → 動作判定','一次と二次を混同','物理単位に戻して再計算'),
'frequency':('周波数|等価|分流','周波数別インピーダンス → 分流 → 合成','高調波の算術加算','枝電流の和と実効値を照合'),
'energy':('収支|出力|積算|運転|損失|時間|貯留','運転区間と効率 → 区間収支 → 総量逆算','入出力基準の逆転','全区間の保存則を確認'),
'integer':('整数|台数|規格|離散','必要量と単機定格 → 制約区間 → 整数選択','切捨てで下限割れ','隣接整数の不適合を確認'),
'change':('変化|切替|変更|前後|改善|保持|状態','初期条件 → 保存量 → 新しい条件で再計算','初期値と最終値を混同','保存式に戻す'),
'phase':('結線|ベクトル|位相|線量|複素','相量への変換 → 複素演算 → 線量','位相差または符号の脱落','直交座標と極座標の照合'),
'gain':('増幅|利得|閉ループ|符号','段別の伝達比 → 符号付き積','帰還極性を逆転','節点電流で再構成'),
'legal':('例外|手続|報告|事業|定義|主体|届出','主体,行為,時点,除外要件 → 義務判定','主体または期限の入替え','施行日と例外規定を照合'),
'limit':('条件|規定|基準|措置|施設|時期|電圧|区分|下限|上限','設備区分と施設条件 → 分岐表 → 判定','境界の等号を反転','上下境界を現行条文で照合'),
'concept':('','対象と成立条件 → 一条件変更 → 真偽判定','必要条件を十分条件と誤認','反例と適用除外を確認'),
'network':('','与条件を整理 → 等価化 → 目標量','基準の取り違え','元の関係に代入')}
def read(p):
    return [json.loads(x) for x in Path(p).read_text().splitlines() if x.startswith('{"task_type"')]

def build(index,detail,audit,out):
    entries=read(index)
    key=lambda x:(x['round_id'],int(x['position']))
    theory={key(x):x for x in read(detail)}
    with open(audit,encoding='utf-8-sig') as f:
        review={key(x):x for x in csv.DictReader(f)}
    assert len(review)==len(theory)==198 and set(review)==set(theory)
    result=[]
    for x in entries:
        s=x['subject']
        if s=='theory':
            assert theory[key(x)]['section']==x['section']
            x=theory[key(x)]
        signal=str(x.get('demand',''))+str(x.get('dependency_hint',''))+str(x.get('form',''))
        tags=[k for k,(rx,*_) in RULES.items() if rx and re.search(rx,signal)]
        if not tags:tags=['concept' if x['task_type']=='knowledge' else 'network']
        if s=='law' and x['section']=='A':
            tags.insert(0,'legal' if '法令' in str(x['topic_id']) else 'limit')
        result.append(dict(subject=s,anchor=key(x),section=x['section'],domain=x['topic_id'],mode=x['task_type'],
            dependency=x.get('dependency') or 'unspecified',possible_models=list(dict.fromkeys(tags)),
            high_load=review[key(x)]['high_load_d']=='TRUE' if s=='theory' else None,
            status='design_only' if x['topic_id'] else 'topic_unconfirmed'))
    assert len({(x['subject'],*x['anchor']) for x in result})==528
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    for s,n in [('law',13),('power',17),('theory',18)]:
        data=[x for x in result if x['subject']==s]
        assert list(Counter(x['anchor'][0] for x in data).values())==[n]*11
        models={k:dict(flow=v[1],trap=v[2],check=v[3]) for k,v in RULES.items()}
        pack=dict(subject=s,rows=data,models=models,notice='索引からの設計候補。原問内容への一致は未認定。法規は条文・施行日照合まで出題不可。')
        (out/(s+'.json')).write_text(json.dumps(pack,ensure_ascii=False))
        print(s,len(data),sum(x['section']=='B' for x in data))
if __name__=='__main__':build(*sys.argv[1:])
