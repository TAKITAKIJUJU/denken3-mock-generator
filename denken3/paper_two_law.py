"""Second law paper scoped to version-checked historical provisions."""

from fractions import Fraction as F
from hashlib import sha256

from . import law
from .power import target
from .subject_candidates import NumericFamily
from .theory.figures import Branch, Canvas, network

TOPICS = law.TOPICS | {"b":"B問題"}
FAMILIES = {}
PROVISIONS = {}


def cases(name, source, article, fragments, stem, scope, choices):
    topic = "standards" if source == "technical" else "statutes"
    PROVISIONS[name] = source, article, fragments
    # Model all alternatives through the same two independent conditions.
    names = ("within-scope","condition-satisfied")
    FAMILIES[name] = law.ObligationFamily(topic,name,stem,scope,"scope",0,
        tuple((n,text,reason) for n,(text,reason,_,_) in enumerate(choices)),
        law._bools(*names),law._and(*(law._bool(symbol) for symbol in names)),
        tuple(dict(zip(names,flags,strict=True)) for _,_,*flags in choices))


cases("supply-capability-duty","business","2_12",("正当な理由がある場合を除き","必要な供給能力を確保"),
    "小売供給の相手方の需要に対する供給能力の確保について、この条の第1項による義務の対象となる例を選ぶ。",
    "第1項の義務は小売電気事業者にかかり、正当な理由がある場合が除かれる。",
    (("小売電気事業者に供給能力の不足があり、正当な理由もない。","義務主体で、除外条件が成立しない。",True,True),
     ("小売契約の取次ぎだけを行う者に、小売事業者の供給能力の不足がある。","取次ぎだけの者はこの項の義務主体でない。",False,True),
     ("小売電気事業者に不足があるが、この項の正当な理由が認められている。","条文の除外条件が成立する。",True,False),
     ("小売事業者の顧客が、他の契約者のために供給能力を確保していない。","小売事業者に向けた義務を顧客に移している。",False,True),
     ("小売を営まない卸会社に、取引先小売会社の顧客需要への直接供給能力がない。","この項は取引先顧客に対する卸会社の義務を定めていない。",False,True)))

cases("safety-rules-timing","business","42",("小規模事業用電気工作物を除く","その工事）の開始前"),
    "電気事業法の保安規程に関する規定を考える。事業用電気工作物の新設について、"
    "組織の使用開始前よりも前の段階で、工事開始前の届出が要求される例を選ぶ。",
    "対象組織の新設では通常は使用開始前。法律に示された自主検査を伴う工事は工事開始前が期限となる。",
    (("対象組織の設備で、規定された使用前自主検査を伴う工事。","使用前自主検査を伴うので条文の括弧書きが適用される。",True,True),
     ("対象組織の設備だが、規定された自主検査を伴わない工事。","通常の期限は使用開始前。",True,False),
     ("一般用電気工作物の工事で、任意に同等の検査を行う。","当該事業用の組織に適用する要件と異なる。",False,True),
     ("対象組織で、新設ではなく保安規程の文言だけを変更する。","変更時の別の届出要件である。",False,False),
     ("小規模事業用電気工作物のみを施設し、任意の検査を行う。","この条の対象から除外されている。",False,True)))

cases("supervisor-exception-choice","business","43",("主務大臣の許可を受けて","主任技術者免状の交付を受けていない者"),
    "主任技術者の免状を持たない者を選任する例外に該当するものを選ぶ。"
    "その他に適用される特例や委託による選任省略は考えない。",
    "自家用電気工作物に関して、所管大臣から規定の許可を受けた場合の特則である。",
    (("対象となる自家用電気工作物で、主務大臣の許可を受ける。","対象設備と所定の許可を満たす。",True,True),
     ("対象となる自家用電気工作物で、社内承認だけを受ける。","社内の承認は所定の許可と異なる。",True,False),
     ("一般用電気工作物の管理者を、事業者の役員会で指名する。","対象と許可のどちらも異なる。",False,False),
     ("対象となる自家用電気工作物で、許可を受けず月末まで仮選任する。","期間が短くても許可が不要となる規定ではない。",True,False),
     ("対象となる自家用電気工作物で、設備メーカーが資格相当と判定する。","メーカーの判定は主務大臣による許可に代わらない。",True,False)))

cases("license-issuing-jurisdiction","electrician","4",("都道府県知事が交付する",),
    "第二種電気工事士試験に合格し、免状の交付を申請する。免状の交付主体と合格の扱いの組合せを選ぶ。",
    "試験合格は交付の資格の一つ。試験実施や合格通知と、法定の免状交付は別である。",
    (("都道府県知事が交付する。合格通知だけでは免状の交付に当たらない。","交付主体と交付の手続を区別している。",True,True),
     ("都道府県知事が交付するが、試験当日に合格すれば免状も交付済みとみなす。","合格は実際の免状交付とは別。",True,False),
     ("経済産業大臣が、都道府県知事に代わってすべて交付する。","第四条の交付主体とは異なる。",False,True),
     ("試験機関が合格発表とともに免状を交付する。","試験の実施・合格発表と免状の交付は別。",False,False),
     ("受験会場の所在市町村が試験の合否とは無関係に交付する。","交付主体、資格要件とも異なる。",False,False)))

cases("high-voltage-touch-separation","technical","9",("取扱者以外の者が容易に触れるおそれがない","接触による危険のおそれがない場合"),
    "高圧又は特別高圧の機器について、技術基準省令の接触防止規定のうち第1項の原則の適用を受ける例を選ぶ。",
    "機器の電圧区分と、接触が危険を生むかを別々に判定する。",
    (("高圧機器で、取扱者以外が触ると危険が生じる。","対象区分であり、ただし書の危険なしに該当しない。",True,True),
     ("高圧機器だが、接触しても危険のおそれがないと確認された。","第1項ただし書の対象となる。",True,False),
     ("特別高圧機器だが、接触による危険のおそれがないと確認された。","電圧区分だけで例外を退けない。",True,False),
     ("低圧機器で接触危険がある。","他の安全規定の検討は必要だが、第1項が定める区分と異なる。",False,True),
     ("低圧の測定器で、接触による危険はない。","電圧区分にも接触危険の条件にも該当しない。",False,False)))

cases("arc-fire-separation","technical","9",("動作時にアークを生ずるもの","耐火性の物で両者の間を隔離した場合"),
    "省令第九条第2項に従って、高圧遮断器と木製壁の配置を検討する。"
    "第2項の離隔要求が適用され、ただし書に該当しないケースを選ぶ。",
    "高圧・特別高圧で動作時アークを生じる器具が対象。耐火性の物で隔離した例外を区別する。",
    (("動作時にアークを生じ、木製壁との間に耐火性の隔離物がない。","対象で、明示された隔離の例外がない。",True,True),
     ("動作時にアークを生じるが、耐火性の隔離物で木製壁と隔てる。","ただし書の隔離条件が成立する。",True,False),
     ("動作時にアークを生じない形式で、隔離物はない。","アークを生ずる機器という対象条件がない。",False,True),
     ("動作時にアークを生じない形式を耐火性の壁で隔離する。","対象条件がなく、隔離も行われている。",False,False),
     ("動作時にアークを生じるが、耐火性のある区画で壁と隔離した。","区画の隔離による例外に当たる。",True,False)))

cases("remote-transformer-grounding","technical","12",("変圧器から離れた箇所における接地","施設の方法又は構造によりやむを得ない"),
    "高圧電路と低圧電路を結ぶ変圧器。省令が当該変圧器の適切な箇所への接地に代わる措置を認める例を選ぶ。",
    "変圧器への接地が構造等でやむを得ず困難で、代替措置で損傷・感電・火災の危険を防ぐことが必要。",
    (("構造上やむを得ず、離れた箇所の接地で規定の危険を防げる。","やむを得なさと代替措置の実効性の両方を満たす。",True,True),
     ("構造上問題はないが、離れた方が施工費が安価。","構造等によるやむを得なさがない。",False,True),
     ("構造上やむを得ないが、代替対策後も低圧機器の損傷のおそれが残る。","低圧側の危険を防げない。",True,False),
     ("構造上やむを得ず、代替対策を必要としないと判断するだけ。","危険を防ぐ措置の成立を確認できない。",True,False),
     ("構造上問題がなく、低圧側の火災のおそれも残る。","特則の条件をいずれも満たさない。",False,False)))

cases("power-supply-disturbance-scope","technical","18",("高圧又は特別高圧の電気設備","電気の供給に著しい支障"),
    "技術基準省令第十八条第1項の供給支障の防止を検討する。電圧と保護目的の組合せとして適切なものを選ぶ。",
    "高圧または特別高圧の設備の損壊が、一般送配電または配電事業者の供給に著しい支障を及ぼさないようにする。",
    (("高圧設備の損壊で配電事業者の供給に著しい支障を生じないようにする。","電圧区分・防止対象の両方が規定に対応。",True,True),
     ("低圧設備を同項の高圧設備とみなして適用する。","低圧は同項の区分にない。",False,True),
     ("高圧設備なら、課金の処理時間を短縮することだけで適合する。","法の目的は損壊による電気供給支障の防止。",True,False),
     ("特別高圧設備でも、外観の損傷がなければ供給支障は検討対象外とする。","設備の外観と供給支障は別。",True,False),
     ("低圧設備の導入費のみに着目すれば同項の供給支障対策となる。","区分と防止目的が異なる。",False,False)))

cases("normal-conductor-mechanics","technical","6",("弱電流電線及び光ファイバケーブル","通常の使用状態において断線のおそれ"),
    "技術基準省令第六条で、電気設備の保安用に施設する光ファイバケーブルを含む線について、"
    "対象と使用条件の組合せとして正しいものを選ぶ。",
    "弱電流電線等には光ファイバケーブルが含まれ、通常使用状態で断線のおそれがないように施設する。",
    (("対象に含め、通常の使用状態で断線のおそれがないようにする。","対象も通常使用という条件も該当する。",True,True),
     ("対象に含めるが、断線は異常時だけ考慮すればよい。","通常使用状態が明示されている。",True,False),
     ("光の伝送媒体なので一律に弱電流電線等から除かれる。","定義に光ファイバケーブルを含む。",False,True),
     ("電力を流していないから対象外で、機械的強度は常に不要。","対象の定義と断線防止の目的を取り違えている。",False,False),
     ("対象には含めるが、保安用に施設した線は機械的な断線確認を省略する。","その保安用の線も条文の対象となる。",True,False)))

cases("retail-contract-document","business","2_14",("遅滞なく","当該媒介により小売供給契約が成立したとき"),
    "小売供給契約の締結の媒介を業とする者について、書面交付の時点を選ぶ。"
    "省令の除外も、承諾を得た電子的方法への代替もないケースに限る。",
    "媒介の場合は当該媒介により契約が成立した時点が基準で、書面は遅滞なく交付する。",
    (("媒介による契約の成立後に遅滞なく交付する。","義務の基準時点と要求される時期が条文に合う。",True,True),
     ("事情を問わず成立前に交付すれば成立後の義務はない。","成立時に生じる義務である。",False,True),
     ("成立していても年度末にだけ一括交付する。","遅滞なく交付という要件を満たさない。",True,False),
     ("媒介では契約が成立しても書面交付の対象にはならない。","条文は媒介による成立を明記している。",False,False),
     ("成立後、電子代替への承諾がなくても書面を交付しない。","除外・代替を認めない設問の条件に合わない。",True,False)))



def _earth_model(u,a,b,threshold):
    total = F(u,a)+F(u,b)
    return total, F(threshold)-total


def _earth_picture(p):
    canvas=Canvas(height=139)
    nodes={"source":(27,39),"left":(113,39),"right":(243,39),
           "bottom-left":(113,103),"bottom-right":(243,103),"base":(27,103)}
    network(canvas,nodes,[Branch("source","left"),Branch("left","right"),
      Branch("left","bottom-left","resistor",f"{p['a']} kΩ",label_at=(60,76)),
      Branch("right","bottom-right","resistor",f"{p['b']} kΩ",label_at=(260,76)),
      Branch("bottom-right","bottom-left"),Branch("bottom-left","base"),Branch("base","source","source")],
      ground=("bottom-left",))
    canvas.text(17,26,f"{p['u']} V")
    return canvas.svg()


FAMILIES["insulation-parallel-margin"] = NumericFamily("b","絶縁モデルの並列電流と警報余裕",
    "図は220 V未満の対地電圧を想定した点検用の直流等価回路である。絶縁抵抗以外の漏れと容量性電流は無視する。"
    "点検上の警報設定を {threshold} mA とし、値は設問で与える点検条件である。",
    {"u":(100,120),"a":(15,18,20),"b":(28,30,34),"threshold":(18,20,22)},
    (target("leakage","mA","二つの絶縁抵抗を通る合計電流","対地電圧は両枝で共通。各漏れ電流を求めて合計する。",(
        ("小さい方の抵抗の枝だけ。",lambda p,x:F(p["u"],p["a"])),
        ("大きい方の抵抗の枝だけ。",lambda p,x:F(p["u"],p["b"])),
        ("二つを直列とした値。",lambda p,x:F(p["u"],p["a"]+p["b"])),
        ("分岐を二重に数えた値。",lambda p,x:2*x))),
     target("margin","mA","警報値まで追加できる漏れ電流","設定値から現在の合計を差し引く。各枝の抵抗から合計を再計算してもよい。",(
        ("現在の電流を答えた値。",lambda p,x:p["threshold"]-x),
        ("二枝の片方を計上しなかった値。",lambda p,x:p["threshold"]-F(p["u"],p["a"])),
        ("現在の電流を加算した値。",lambda p,x:2*p["threshold"]-x),
        ("現在の電流を無視した値。",lambda p,x:p["threshold"])))),
    _earth_model,lambda u,a,b,threshold:(F(u*(a+b),a*b),F(threshold*a*b-u*(a+b),a*b)),
    lambda first,u,a,b,threshold:threshold-first,_earth_picture)


FAMILIES["demand-interval-control"] = NumericFamily("facility","平均需要の積分と上限運用",
    "設備の30分区間の平均有効電力を {limit} W 以下とする社内運用を行う。"
    "初めの10分は {a} W、続く10分は {b} Wであった。残り10分は一定の電力とする。",
    {"limit":(2200,2400,2600),"a":(3000,3300),"b":(1200,1500,1800)},
    (target("first-average","W","最初の20分の平均電力","二つの区間は同じ長さなので各電力の算術平均になる。",(
        ("30分平均として残りをゼロにした値。",lambda p,x:F(2*x,3)),
        ("二つの区間の電力を足した値。",lambda p,x:2*x),
        ("電力が大きい最初の値だけを使った値。",lambda p,x:p["a"]),
        ("最初の電力を半分の重み、次を全重みとした値。",lambda p,x:F(p["a"],2)+p["b"]))),
     target("available","W","残り10分に許される最大電力","30分に許されるエネルギーから最初の二つの区間の消費を引き、"
        "残り時間で割る。最初の20分平均を使う場合は20分を掛けて消費分へ換算する。",(
        ("残りの上限が常に平均電力上限と同じとした値。",lambda p,x:p["limit"]),
        ("前半の平均を1区間分しか引かなかった値。",lambda p,x:x+F(p["a"]+p["b"],2)),
        ("前半の平均を無視して残り時間へ全量を配分した値。",lambda p,x:3*p["limit"]),
        ("区間の上限と最大値の差を使った値。",lambda p,x:abs(p["a"]-p["limit"]))))),
    lambda limit,a,b:(F(a+b,2),3*limit-a-b),
    lambda limit,a,b:(F(a*10+b*10,20), F(30*limit-10*a-10*b,10)),
    lambda avg,limit,a,b:3*limit-2*avg)


FAMILIES["current-transformer-trip-margin"] = NumericFamily("b","計器用変流器の換算と追加余力",
    "理想変流器の定格一次電流は {primary} A、定格二次電流は5 Aである。"
    "監視端の電流は現在 {secondary} A、監視設定値は {alarm} A。"
    "直列に挿入した変流器は設定値まで線形に動作する。追加負荷の電流は現負荷電流と同相とする。",
    {"primary":(100,150,200),"secondary":(2,3),"alarm":(4,5)},
    (target("actual","A","現在の一次電流","二次の実測値と定格二次電流の比を定格一次電流へ適用する。",(
        ("二次電流をそのまま使った値。",lambda p,x:p["secondary"]),
        ("定格一次電流を現在値とした値。",lambda p,x:p["primary"]),
        ("変比を逆にした値。",lambda p,x:F(5*p["secondary"],p["primary"])),
        ("警報設定に対応する一次電流を使った値。",lambda p,x:F(p["primary"]*p["alarm"],5)))),
     target("margin","A","一次側で追加できる電流の最大値","設定値を一次側へ換算し、現在の一次電流との差を取る。"
        "二次側で先に差を取ってから変比を掛ける手順でも同じ結果になる。",(
        ("二次での差をそのまま使った値。",lambda p,x:p["alarm"]-p["secondary"]),
        ("現在の負荷を無視した一次側設定値。",lambda p,x:F(p["primary"]*p["alarm"],5)),
        ("差の変比を逆に用いた値。",lambda p,x:F(5*(p["alarm"]-p["secondary"]),p["primary"])),
        ("現在値を設定値に加算した値。",lambda p,x:F(p["primary"]*(p["alarm"]+p["secondary"]),5))))),
    lambda primary,secondary,alarm:(F(primary*secondary,5),F(primary*(alarm-secondary),5)),
    lambda primary,secondary,alarm:(F(secondary,F(5,primary)),F(alarm,F(5,primary))-F(secondary,F(5,primary))),
    lambda first,primary,secondary,alarm:F(primary*alarm,5)-first)

A = tuple(PROVISIONS)
B = ("insulation-parallel-margin","demand-interval-control","current-transformer-trip-margin")


def verify_evidence(root):
    if root is None:
        raise ValueError("provide historical e-Gov responses")
    keys = dict(zip(("business","electrician","technical"),law.BASES,strict=True))
    sources = {}
    for key,name in keys.items():
        evidence, _, raw = law.inspect_basis(name,root/f"egov-asof-{key}.json")
        sources[key] = evidence,raw
    result = {}
    for name,(key,article,anchors) in PROVISIONS.items():
        evidence,raw = sources[key]
        record = law.egov_article(evidence,law.Ref(id=f"evidence-{key}",revision=1),raw,article)
        text = law._article_text(raw,article)
        if not all(anchor in text for anchor in anchors):
            raise ValueError("required historical provision text differs")
        result[name] = {"sha256":evidence.sha256,"article_text_sha256":sha256(text.encode()).hexdigest(),
                        "version":record.official_revision_id,"article":record.article,
                        "source":evidence.url,"enforced_on":str(record.enforced_on),
                        "state":"historical_text_checked-specialist_pending"}
    return result


def record_evidence(root, registry):
    """Persist the second paper's official text references as pending."""
    checked = verify_evidence(root)
    source_ids = dict(zip(("business","electrician","technical"),law.BASES,strict=True))
    for key, base in source_ids.items():
        evidence, _, raw = law.inspect_basis(base,root/f"egov-asof-{key}.json")
        pin = law.Ref(id=f"second-evidence-{key}",revision=1)
        registry.register_evidence(pin,evidence,content=raw)
        for name,(kind,article,_) in PROVISIONS.items():
            if key != kind:
                continue
            payload = law.egov_article(evidence,pin,raw,article)
            if payload.official_revision_id != checked[name]["version"]:
                raise ValueError("historical version changed during registration")
            registry.register_legal(law.Ref(id=f"second-legal-{name}",revision=1),payload)
    return len(checked)
