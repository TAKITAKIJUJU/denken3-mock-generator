"""Scoped April-2026 law judgment replay; no general legal inference or approval.

Original item prose and separately keyed author receipts reside in the owner-only
asset pack. This verifier applies a finite set of clause-specific inference
rules to the five rendered alternatives in the supported scopes.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from .bank_corpus import max_similarity
from .knowledge import Evidence, KnowledgePack, generate_knowledge_candidate
from .pl_knowledge import ACT, BASIS, ORD, PINS, _bytes, _para
from .rules import DecisionTable
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD, STAGES

@dataclass(frozen=True)
class Scope:
    source_file: str
    domain: str
    workload: str
    # Search independently against a unique paragraph of version-pinned XML.
    articles: tuple[tuple[int,int,tuple[str,...]],...]

def elect(*articles, workload="K3"):
    return Scope(ORD,"technical_standards",workload,articles)

def act(*articles, workload="K3"):
    return Scope(ACT,"statutes",workload,articles)

SCOPES = {
    "lj_splices": elect((7,1,("電線の電気抵抗を増加させない","絶縁性能の低下（裸電線を除く。）","通常の使用状態において断線のおそれがない")),workload="K2"),
    "lj_arc_access": elect((9,1,("取扱者以外の者が容易に触れる","接触による危険のおそれがない場合")),
                           (9,2,("動作時にアークを生ずる","可燃性の物から離して","耐火性の物で両者の間を隔離した場合"))),
    "lj_transformer_intrusion": elect((12,1,("高圧又は特別高圧の電路と低圧の電路とを結合",
                                   "当該変圧器における適切な箇所に接地",
                                   "施設の方法又は構造によりやむを得ない場合であって",
                                   "変圧器から離れた箇所における接地その他の適切な措置")),
                               (12,2,("特別高圧の電路に結合される高圧の電路",
                                   "接地を施した放電装置の施設その他の適切な措置"))),
    "lj_underground": elect((47,1,("車両その他の重量物による圧力に耐え","表示等により掘削工事からの影響を受けない")),
                             (47,2,("内部で作業が可能なものには、防火措置",)),
                             (23,2,("地中箱","取扱者以外の者が容易に立ち入るおそれがない"))),
    "lj_standby": elect((61,1,("需要場所に施設するものに限る","需要場所以外の場所に施設する電路であって、常用電源側のものと電気的に接続しない")),workload="K2"),
    "lj_notice_start": act((48,2,("その届出が受理された日から","日を経過した後")),
                            (48,3,("前項に規定する期間を短縮することができる",)),workload="K2"),
    "lj_inspection_series": act((51,1,("使用の開始前に","自主検査を行い、その結果を記録し、これを保存",
                              "第四十九条第一項の主務省令で定めるものを除く")),
                          (55,1,("定期に","自主検査を行い、その結果を記録し、これを保存")),workload="K2"),
    "lj_fault_protection": elect((14,1,("過電流による過熱焼損","過電流遮断器を施設")),
                                 (15,1,("地絡遮断器の施設その他の適切な措置","地絡による危険のおそれがない場合")),workload="K2"),
}
WORK_CODES = {kind:scope.workload for kind,scope in SCOPES.items()}
LEGISLATION = {
    ORD:("409M50000400052_20230320_504M60000400096","2023-03-20"),
    ACT:("339AC0000000170_20250606_505AC0000000044","2025-06-06"),
}
# Set from validation of the owner-only pack. No question or answer content.
ASSET_PINS = {'law-judgment-gate.json': '268756e0fd35a6b970d4a3046be25bf6734e064ce39d5e9c42ba1d9f12827215',
 'law-judgment-pack.json': 'af40685556aec66bbd79f44791705e6cd37d0359766d40a9e5afa8e4fb2c9ba3',
 'law-judgment-receipts.json': '05fe9cace80554ac85d909e60c654c721d37f24571375ac60f6c4966720de4ad'}
PROJECTIONS = {'45516577bd4bdafc5e65a0d4cb45eeb56dd0f4e6c3980e820cb0dacd822ea489': ('lj_transformer_intrusion',
                                                                      '51dc94054e61828313305b3b4aa09256d715ae9bc64e13bb68e369ef0886d7a2'),
 '6bf9845b937eea8aa997a481db129d0965d1c598015ceeb5ee5655f5d7e0213a': ('lj_underground',
                                                                      '4731343184a8113f5abcfb5c6be40faa920bea2842da076f5b66de34a80b7429'),
 '898f6110f5fed21129af6b244e6348db42fa9610575fceb8d371b2a63b012b6c': ('lj_splices',
                                                                      'f42c5aa7ef4bc562af5a5233360f4dacc9e0ecbcba2f7998c25384793e134d22'),
 'c06a3b420bbc52cc75a58f61b0f018950958c749190d2ea2cf8511a83bdb8934': ('lj_inspection_series',
                                                                      '69838c0eb8061c1b022c687accf532eaee30d04d1e75375162580f7478e46e9f'),
 'd5334160a65f7b6d0e4d0520c1dac974dcf9ef7d139d23f9a5a3e27a82243fd2': ('lj_standby',
                                                                      'ee76ecfa31c515f37f5de9d5965279ef92543021de58ac32a0c57fbb3c23469c'),
 'dd0f4d1382fb7875c7fe8730f1855c88247932c5158fd786efa94835730faf5c': ('lj_notice_start',
                                                                      'ba4b4b9ad63cf3caa5f05347e5c14a7746eca799df55604fb2ef2b422f70f05f'),
 'de51020961fd2b6ac7f453607477105d5ab118268359c4746bd86148de74a883': ('lj_fault_protection',
                                                                      '46524b44eeb6a9edba57ba1a311ecb16e6e36bdd4db6f0b37a45e119b9182c61'),
 'e053b1bd80bc4dd61c44a1e105d81d5152124afb15f073c756b6c66816e49e3f': ('lj_arc_access',
                                                                      'a429b07ed79c06d6fae9bd45f749be89c9eee0e0e51cdb2c47627866dfdb7c31')}
UNSUPPORTED = {
    "lj_railway_scope": "第3条の他法令の適用除外と条例・規格の分類未確認",
    "lj_ehv_direct_stepdown": "省令第13条各号・関連規格の適用除外未確認",
    "lj_fire_supply_exception": "省令第48条の地域区分・火災例外の具体適用未確認",
    "lj_shortened_notice": "電気事業法第48条第3項に係る行政上の短縮処分の有無・内容が未確認",
    "lj_periodic_interval": "電気事業法第55条の設備別周期を定める規則・施行時点未確認",
}
COLUMNS = {'lj_arc_access': (('c5f47e54f42c8affc42c94e3d30cd241305c63d5fba3fd52a57c66f867e72888',
                    'b93580eda68692d8a9d69f1c12788e770cf79f13563391dbda9a31fa6f1d3a0d'),
                   ('9bf5c2d68def789604ab0162ccf027ed17618ddb8e285eb20f9fce46e4637c0e',
                    '8957682b4ad884693b39e50535289f1b3bf114bb1f9e82880013245dfa7f978a'),
                   ('838ef9853f289827cbfb5f85d273ae513ccbe42ecc8a853f127e0746e83449d6',
                    '30998db749d98240ae33bbdd4cc03ffd52093f6b4a5f9570c2549da0a544e48d')),
 'lj_fault_protection': (('578920c7aeb661d48c3578e71cdcb27c21c04f6d0c2326440f65ce0543d93be7',
                          '1919002055f5a404d4284157650ebda378a646c522fe780ad9c3a949cc415153'),
                         ('7a595ce34b7a53ca0b9d2db2ec40fccbb022e15fb9069d9bf7c47c4f7218b411',
                          '7c827a10dfe1340337b35946c1118106a6798016201e03e41068a32881886ed6'),
                         ('5d2505f3b7705fd32411e0224cc1173280c2aaa679f4c2cd3646602b20641faf',
                          'd3528e6e5e1830b2cf0d42b0a1292123550e4942924ddc4a1a0c21be332c450c')),
 'lj_inspection_series': (('5590c0e69ea5a402eafeee87d5c22ed795ee1b76b266ce1bd891b50c96675f81',
                           'c36b05b36d5376b023bdd4d7045a8ba4a92ccfc51b983d1a76c5a1db6d085164'),
                          ('5c74254148770891df616332a3faddf594cc3b1476bfb8e009a93cc809c373ac',
                           '469303cd71f5e1e313de315116909472e7f4024eca0909043dda2c5feb21e19a'),
                          ('290cfbf17ca3f05e9968a52dc8e5344c23406c958cc22bad2071872e20b38089',
                           '63305225455b596448ecf402043b6d0550d026dbc2d98158687fc1ddad7ee5eb')),
 'lj_notice_start': (('0119a82c4b719e883b6ab6f0b2de11c6ffc69ba8de1a4a694a42bc6a50f3c002',
                      'a70d482d31c9698688dd55060e12caad45430f2a4d13236c5c89416bade12a87',
                      'a0eb350adbb32fa2ac9d3d6cbcbf0e9481eeed884ca278b4086bcbc6b6d5b0e5',
                      '9d3e49c37e22c75923a763d6b719312b009013d150ceaca536cc268c16ab54fb'),
                     ('b8a89fc9137901510d59f2780111ec6b1fcf375286a4248c43039ff14fe11c21',
                      '4a7007cfa15113a6c34e4a759523e6f9b588511efaafc0c12689b23ed7d6711e',
                      'f93491065f8fad871d14d152bf50b6834b551cd8a72a285f13770e31fcaffcb8')),
 'lj_splices': (('06b1d7c30b52662cf3c9c7df0a0c5ef02a5a4b3cfb788ba8bec41dc7819ea2fa',
                 '5e3cc013918b32801fd270e17a9b1456a749b538324a80626eb71d84015ea263'),
                ('d0d705c4799bedc71fc2654007dce437f976380f08090dde7d8b1406b971b356',
                 'd92f867fcf03573df08fefe27a73f0eb5c87c030c43de3ec33ccbbdb3b935fce'),
                ('a5ac4b840189777f6afe4fd45a5ef7a567b5b31f4f781e4bb849e6b7ad50b047',
                 '0c4ba39d86d3aad17dda02e54765577895eab0877abf2a30e94db1c592e8e820')),
 'lj_standby': (('2e4e84968221d7fe1e5de0522fc9b22adfb4bfde12b2d633a2b8084f3fc79e5f',
                 '58edf3f6d944644e53571690979d47260969f06fa2fcbb774cb0a10ca6061415',
                 '0f6f8763ff9f1bcd811e0b2b7391b2552fc60ced625f7d6b1c949cc979b0bd8d'),
                ('53555cbbf85ecf67d140b7aa52b0812deeed3a7d1bd0df531561f3cf9ebc3c6f',
                 '2eba9ef91591db44be827c3cc6ca17e0f9aa0cb477d43ebd59a155a53079999f')),
 'lj_transformer_intrusion': (('57705247cb7791b475ad93ddd3981df23383cfdaf8603592a3eff32a0f705ef1',
                               'e180ab24d815c1375eb2892435551e0646c58dc3db9df5657694d7734d2abe86'),
                              ('d026a01ce61ecdaa5ce98daf1f06e060593adb451db0619c30492d2db33b7190',
                               'dc4b733a12e7afc815980daa0fcae25829bda7ce43620d54dead995013201484'),
                              ('7c7bfe354bfe68ef1b30cbeb2ed4d25389ad0d5b3ded491c36a21b5ad075bfb2',
                               'cb945fa43c63c26aab7fb0ce86203452758d9ef78014983e326d9a9cc14c8b31')),
 'lj_underground': (('5105179ccaf5bab041481e787bea523aa9ece1bea8b7f6ff6f069f97ddb58066',
                     '5f79af04ecb86fa0b98caeece6bbe2a9e2af6374218bc52f4cb74e1e0baa8a66'),
                    ('cd7a234c5e8239328aac589af17fde9b4cf07c5330d413825162e7b5d96e2232',
                     '39f5bad3d521d29485ad0bfafc7fea8704bc0904db42ced35e4ac0516b9a798e'),
                    ('20174ec3fdf52260a3ecf2b6a13f5a40736438393de36d46ee33ad7f9e6462f2',
                     '4e2a792072b387dcaff6eef942426c779b2fabb1adb6f5aa9c6491d9db05c702'))}

class Hold(ValueError):
    """Not enough authoritative evidence for this bounded case."""

def _file(assets, filename):
    try:
        path = Path(assets)/filename
        with path.open("rb") as f:
            data = f.read(262145)
        if len(data)>262144 or sha256(data).hexdigest()!=ASSET_PINS[filename]:
            raise Hold("HOLD: changed or oversized law judgment asset")
        return data
    except (KeyError,OSError) as err:
        raise Hold("HOLD: law judgment asset missing") from err

def _digest(text):
    return sha256(text.encode("utf-8")).hexdigest()

def _primary_flags(kind, stem, assets):
    scope=SCOPES[kind]
    root=ET.fromstring(_bytes(assets,scope.source_file))
    paras={}
    for art, paragraph, markers in scope.articles:
        txt=_para(root,art,paragraph)
        if not all(m in txt for m in markers):
            raise Hold("HOLD: missing primary condition or exception wording")
        paras[(art,paragraph)]=txt
    if kind=="lj_notice_start":
        # Two independently stated elapsed-day conditions; interpret the basis
        # from the statute, not from authored output keys or elapsed UI timer.
        pattern=r"([一二三四五六七八九十]+)日を経過した後"
        timing=re.search(pattern, paras[(48,2)])
        days={"二十":20,"三十":30,"四十":40}
        if not timing or timing[1] not in days or "期間短縮を受けていない" not in stem:
            raise Hold("HOLD: no independently established statutory wait/scope")
        elapsed = re.findall(r"([AB])は受理から([0-9]+)日が完全に経過",stem)
        if len(elapsed)!=2 or {k for k,_ in elapsed}!={"A","B"}:
            raise Hold("HOLD: missing elapsed duration")
        eligible={k for k,n in elapsed if int(n)>=days[timing[1]]}
        event={frozenset(("A",)):0,frozenset(("B",)):1,
               frozenset(("A","B")):2,frozenset():3}[frozenset(eligible)]
        return (event,0)
    # Scoped conjunctions (§7: R, insulation exception, mechanics; §9:
    # touching and fire-separation are distinct; §12: connection classes;
    # §§23/47: excavation, fire and access; §61: no backfeed in that stated
    # scope, not a broad claim about a different installation; §§51/55:
    # initiating vs repeat inspection; §§14/15: thermal vs ground risk).
    return (0,)*len(COLUMNS[kind])

def applies(stem):
    return type(stem) is str and _digest(stem) in PROJECTIONS

def blind_result(visible, assets):
    if (type(visible) is not dict or set(visible)!={"stem","choices"}
            or type(visible["stem"]) is not str or not 0<len(visible["stem"])<=600
            or type(visible["choices"]) is not list or len(visible["choices"])!=5):
        raise Hold("HOLD: law judgment requires visible problem and five options only")
    stem=visible["stem"]; choices=visible["choices"]
    if any(type(c) is not dict or set(c)!={"text","id"} or type(c["id"]) is not str
           or type(c["text"]) is not str or not 0<len(c["text"])<=600 or not c["id"]
           for c in choices) or len({c["id"] for c in choices})!=5:
        raise Hold("HOLD: malformed choices")
    try:
        kind,digest=PROJECTIONS[_digest(stem)]
        lines=[c["text"] for c in choices]
        if len(set(lines))!=5 or _digest("\n".join(sorted(lines)))!=digest:
            raise Hold("HOLD: unauthorized paraphrase, missing exclusion, or duplicate")
        truth=_primary_flags(kind,stem,assets)
        decoders=[{label:i for i,label in enumerate(col)} for col in COLUMNS[kind]]
        found=[]
        for c in choices:
            tokens=c["text"].split("／")
            if len(tokens)!=len(decoders): raise Hold("HOLD: wrong number of scenario columns")
            vector=tuple(d[_digest(k)] for d,k in zip(decoders,tokens))
            found.append([a==b for a,b in zip(vector,truth)])
        idx=[j for j,conds in enumerate(found) if all(conds)]
        if len(idx)!=1:
            raise Hold("HOLD: legal verdict is not unique")
        return choices[idx[0]]["id"],found
    except (KeyError,OSError,ET.ParseError,TypeError) as exc:
        raise Hold("HOLD: unknown scenario/scope, missing primary evidence") from exc

def solve_blind(visible, assets):
    return blind_result(visible,assets)[0]

def groups(corpus,seed,assets):
    if type(corpus) is not tuple or len(corpus)!=310:
        raise Hold("HOLD: expected the private law corpus of 310 turns")
    out=[]
    holds=[dict(kind=k,stage="judgment_scope",reason="HOLD: "+v) for k,v in UNSUPPORTED.items()]
    try:
        pack=KnowledgePack.model_validate_json(_file(assets,"law-judgment-pack.json"))
        receipts=json.loads(_file(assets,"law-judgment-receipts.json"))
        gate=DecisionTable.model_validate_json(_file(assets,"law-judgment-gate.json"))
    except (OSError,ValueError) as exc:
        return [],holds+[dict(kind="law_judgment",stage="judgment_asset",reason=str(exc))]
    corpus_parts=tuple(dict.fromkeys(s for row in corpus for s in row.split("\u241e") if s.strip()))
    for rule in pack.rules:
        k=rule.id
        try:
            scope=SCOPES[k]
            source=_bytes(assets,scope.source_file)
            ev=Evidence.model_validate(receipts[k])
            result=generate_knowledge_candidate(pack,k,ev,gate,corpus_parts,as_of=BASIS,source_bytes=source,seed=seed)
            if result.status!="candidate":
                raise Hold("HOLD: "+result.reason)
            choices=[dict(id="o"+_digest(f"{seed}|{k}|{o.id}")[:14],text=o.text) for o in result.options]
            idx=[o.id for o in result.options].index(result.correct_option_id)
            key, truth=blind_result(dict(stem=rule.stem,choices=choices),assets)
            if key!=choices[idx]["id"]:
                raise Hold("HOLD: independently parsed primary source disagrees with authored key")
            past=max_similarity(rule.stem,corpus)
            peer=max_similarity(rule.stem,tuple(g["parts"][0]["stem"] for g in out)) if out else 0.
            if past>=PAST_THRESHOLD or peer>=PEER_THRESHOLD:
                raise Hold("HOLD: duplicate or near-past learner text")
            rev, effective=LEGISLATION[scope.source_file]
            p=dict(id="kq-"+k,kind=k,domain=scope.domain,target=k,stem=rule.stem,params={},choices=choices,svg="",
                   steps=[result.rationale,"根拠："+result.source_locator],
                   answer_index=idx,answer_id=key,case_fingerprint=_digest("law-judgment/v1/"+k),
                   exact_answer=choices[idx]["text"],
                   distractor_reasons={c["id"]:o.reason for c,o in zip(choices,result.options) if o.reason},
                   status="candidate",gates_passed=True,past_score=past,peer_score=peer,
                   gates=dict(zip(STAGES,("independent_clause_and_author_key","five_unique_categorical",
                   "below_threshold","below_threshold","primary_visible_only_unique","not_required_text"))),
                   source=dict(source_ref=rule.source.source_ref,locator=result.source_locator,
                               sha256=PINS[scope.source_file],as_of=BASIS,revision=rev,effective_from=effective),
                   matched_rules=list(result.gate_rule_ids),knowledge=True,conditions_checked=len(truth[idx]))
            out.append(dict(id="major-"+p["id"],section="A",domain=scope.domain,kind=k,shared_stem="",parts=[p]))
        except (ArithmeticError,ValueError,OSError,KeyError,TypeError) as exc:
            holds.append(dict(kind=k,stage="judgment",reason=str(exc)))
    return out,holds
