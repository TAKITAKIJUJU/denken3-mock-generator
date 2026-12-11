"""A held historical-law fixed paper using the pinned e-Gov versions."""

import argparse
from fractions import Fraction as F
import json
import os
from pathlib import Path

from . import law
from .exam_session import SessionProfile
from .job import save_json
from .power import target
from .subject_candidates import KnowledgeFamily, NumericFamily, prepare

PROFILE = SessionProfile(id="law-r7-upper", revision=2, subject="law", session=law.EXAM, minutes=65,
    paper_url="https://www.shiken.or.jp/chief/upload/20250831_ch_third_q04.pdf",
    answers_url="https://www.shiken.or.jp/chief/upload/20250831_ch_third_a01.pdf",
    rules_state="recorded-topic-and-scoring", a=(6,)*10, required_b=((6,7),(6,7),(7,7)))

# These short anchors must be present in the actual archived main provision.
# Topic wording is authored; the holdings and exceptions remain transcriptions
# for independent specialist review.
CLAUSES = {
    "retailer-name": ("business", "2_16", "その名義を他人に小売電気事業のため利用させてはならない",
        "小売電気事業者が別事業者に自社名義で小売電気事業を営ませる場合、電気事業法の当該条で禁止される行為を選ぶ。",
        ("自社の名義で他社に小売電気事業を経営させる", "自己の名義で自ら小売供給する", "計量機器を購入する",
         "自社の顧客から問合せを受ける", "顧客に自社の連絡先を示す")),
    "wire-junction": ("technical", "7", "絶縁性能の低下（裸電線を除く。）",
        "省令上の電線の接続について、接続後も絶縁被覆が必要な電線を対象とする。接続部分に求められる設計を選ぶ。",
        ("電気抵抗増加・絶縁性能低下・通常使用時断線のおそれを防ぐ", "絶縁性能を維持すれば抵抗増加を許す",
         "抵抗が増えなければ絶縁性能の低下を許す", "通常使用時の断線のおそれは設備外であれば考慮しない",
         "接続後の抵抗の増加だけを確認し、絶縁と断線を考慮しない")),
    "equipment-heating": ("technical", "8", "通常の使用状態においてその電気機械器具に発生する熱に耐える",
        "省令の熱的強度の規定に照らし、電路に施設する機器の選定時に確認すべき性能を選ぶ。",
        ("通常使用時に当該機器に発生する熱に耐える性能", "停止中の外気温だけに耐える性能",
         "別系統の機器に放熱できることだけを示す性能", "投入の瞬間だけの発熱に耐える性能",
         "機器内部の発熱を考慮せず外箱の耐候性だけを満たす性能")),
    "earthing-method": ("technical", "11", "電流が安全かつ確実に大地に通ずる",
        "電気設備に接地を施す。省令の接地方法に関する規定が求める電流経路の条件を選ぶ。",
        ("安全かつ確実に大地へ通じる", "大地との導通は不要で外箱に電流を閉じ込めればよい",
         "安全性を問わず大地につながればよい", "通常開放で大地へつながる条件を定めなくてよい",
         "接地線を絶縁物で中断して大地との導通を抑える")),
    "direct-transform-exception": ("technical", "13", "発電所等公衆が立ち入らない場所",
        "特別高圧を直接低圧に変成する変圧器について、省令に列挙された施設制限の例外を選ぶ。"
        "各記述にある事項以外の例外要件は満たさないものとする。",
        ("公衆が立ち入らない発電所に施設する", "公衆が立ち入る場所で単に筐体の色を変える",
         "公衆が立ち入る場所で混触対策なしに変圧器の銘板を追加する", "混触に対する保安措置なしで外観点検の回数だけを増やす",
         "公衆が立ち入る場所で保安措置なしに変圧比の表示だけを追加する")),
    "overcurrent-protection": ("technical", "14", "過電流遮断器を施設しなければならない",
        "過電流保護を要する箇所で、省令が過熱焼損と火災を防ぐ対策として求める設備を選ぶ。",
        ("過電流遮断器", "電流表示だけの測定計器", "遮断接点を持たない時刻記録装置",
         "過電流の遮断機能を持たない断路器", "系統情報を表示するだけの監視端末")),
    "ground-fault-exception": ("technical", "15", "地絡による危険のおそれがない場合は、この限りでない",
        "地絡による危険がある電路と、地絡による危険のおそれがないと確認された電路を比較する。"
        "省令の地絡保護に関する規定の読み方を選ぶ。",
        ("前者で適切な保護措置を講じ、後者にただし書を適用する", "危険の有無にかかわらず両方にただし書を適用する",
         "設備に乾燥場所という表示があれば前者も例外にする", "保護措置は後者だけに必要とする",
         "前者では地絡のおそれがあっても電路の長さだけで例外の適否を決める")),
}

FAMILIES = dict(law.FAMILIES)
for name, (source, article, anchor, prompt, candidates) in CLAUSES.items():
    FAMILIES[name] = KnowledgeFamily("statutes" if source == "business" else "standards",
        name, prompt, f"照会した歴史版の本則第{article}条の該当条件を適用する。", "scope", 0,
        tuple((i, text, "当該条に示された条件に対応する。" if not i else
               "この記述は当該条で求める条件または例外に該当しない。") for i,text in enumerate(candidates)))


def _loss(*, u, r, p, cap):
    current = F(p,u)
    return current, current*current*r


def _loss_independent(*, u, r, p, cap):
    return F(p,u), F(r*p*p,u*u)


FAMILIES["facility-feeder-limit"] = NumericFamily("facility", "末端負荷と線路損失の切分け",
    "直流設備の負荷端電圧は {u} V、有効負荷は {p} Wである。往復を含めた配線の合成抵抗は {r} Ω。"
    "設計上の電流上限は {cap} Aで、並列の負荷はない。以下は与条件による設備計算とする。",
    {"u":(100,120), "r":(1,2), "p":(1200,2400,3600), "cap":(40,)},
    (target("current","A","負荷電流","負荷端電圧と負荷の消費電力から電流を求める。",(
        ("電力を片道と往復に二重計上した値。",lambda p,x:2*x),
        ("二線で電流を等分した値。",lambda p,x:x/2),
        ("電力の単位換算を取り違えた値。",lambda p,x:x/10),
        ("設計上限を負荷の実電流とした値。",lambda p,x:p["cap"]))),
     target("loss","W","配線全体の熱損失","前小問の電流と往復抵抗から熱損失を求める。",(
        ("往復抵抗を片線分として二重計上した値。",lambda p,x:2*x),
        ("往復抵抗を半分にした値。",lambda p,x:x/2),
        ("負荷端電力を損失と見なした値。",lambda p,x:p["p"]),
        ("実電流でなく設計上限を使った値。",lambda p,x:p["r"]*p["cap"]**2)))),
    _loss,_loss_independent,lambda a,u,r,p,cap:a*a*r)


def _energy(*, p, q, h, off):
    daily = p*h+q*(24-h)
    return F(daily,24), F(daily-q*off,24)


FAMILIES["facility-load-shutdown"] = NumericFamily("b", "運転時間帯別のエネルギー収支",
    "施設の負荷は毎日 {h} 時間だけ {p} W、それ以外の時間は {q} Wである。"
    "省エネ運用では低負荷時間帯のうち {off} 時間だけ完全停止とし、他の時間帯の消費は従来どおりとする。"
    "1日の平均電力はその日の消費電力量を24時間で割った値とする。",
    {"p":(1400,1800), "q":(200,300), "h":(6,8), "off":(3,4)},
    (target("daily","W","従来の1日の平均電力",
        "高負荷・低負荷それぞれの電力に継続時間を掛け、合計を24時間で割る。",(
        ("全時間を高負荷とした値。",lambda p,x:p["p"]),
        ("低負荷時間帯を計上しない値。",lambda p,x:F(p["p"]*p["h"],24)),
        ("全時間を低負荷とした値。",lambda p,x:p["q"]),
        ("低負荷時間として高負荷の継続時間を使った値。",lambda p,x:F(p["h"]*(p["p"]+p["q"]),24)))),
     target("reduced","W","変更後の1日の平均電力",
        "従来の平均から、停止時間帯に消費していた電力量を24時間で割った分だけを引く。",(
        ("停止時間を高負荷時間帯から引いた値。",lambda p,x:x-F(p["off"]*(p["p"]-p["q"]),24)),
        ("停止時間の消費を加えた値。",lambda p,x:x+F(2*p["q"]*p["off"],24)),
        ("低負荷を全時間停止した値。",lambda p,x:F(p["p"]*p["h"],24)),
        ("従来値から変更しなかった値。",lambda p,x:x+F(p["q"]*p["off"],24))))),
    _energy,lambda p,q,h,off:(q+F((p-q)*h,24),F(p*h+q*(24-h-off),24)),
    lambda a,p,q,h,off:a-F(q*off,24))

ORDER = (*tuple(law.BASES), *CLAUSES, "facility-feeder-limit", "facility-load-shutdown", "coincident-demand")
SLOTS = tuple(zip(ORDER, (*((p,) for p in PROFILE.a), *PROFILE.required_b), strict=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    for key in ("catalog", "business", "electrician", "technical"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20250831)
    args = parser.parse_args()
    os.umask(0o077)
    sources = {name: getattr(args, key) for name,key in zip(law.BASES,("business","electrician","technical"),strict=True)}
    source_meta = {name: law.inspect_basis(name,p)[:2] for name,p in sources.items()}
    args.directory.mkdir(parents=True, exist_ok=True)
    registry = law.Registry(args.directory / "legal-fixed.sqlite3", catalog=args.catalog)
    for name, (evidence, provision) in source_meta.items():
        registry.register_evidence(provision.citation.evidence, evidence, content=law.source_bytes(sources[name]))
        registry.register_legal(law.Ref(id=f"legal-{name}", revision=1), provision)
    clauses = {}
    for name,(key,article,anchor,*_) in CLAUSES.items():
        ancestor = "retail-complaint" if key == "business" else "voltage-classification"
        official = law.BASES[ancestor]
        evidence, _ = source_meta[ancestor]
        raw = law.source_bytes(getattr(args,key))
        citation = law.egov_article(evidence, law.Ref(id=f"evidence-{ancestor}",revision=1),raw,article)
        if anchor not in law._article_text(raw,article):
            raise ValueError("official clause anchor differs")
        registry.register_legal(law.Ref(id=f"legal-{name}", revision=1), citation)
        clauses[name] = {"basis": citation.model_dump(mode="json"), "sha256": evidence.sha256}
    rules = PROFILE.model_dump(mode="json") | {"source_lookup_date": str(law.SOURCE_DAY),
        "official_basis_date": None, "evidence": {n:e.sha256 for n,(e,_) in source_meta.items()}}
    topics = law.TOPICS | {"b":"B問題"}
    result = prepare(args.directory, subject="law", families=FAMILIES, slots=SLOTS,
                     rules=rules, catalog=args.catalog, topics=topics, seed=args.seed)
    save_json(args.directory/"clauses.json", clauses, immutable=True)
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    main()
