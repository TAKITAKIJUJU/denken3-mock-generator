"""Power knowledge A supplement. Review-only, fixed vocabulary and source snapshots.

The author pack contains original wording, explanations and independently checked
receipts kept out of Git. Blind receives only stem and five presented labels/IDs.
The verifier checks both clauses of each option against the scoped primary
evidence. Unsupported clauses, source/choice drift and ambiguity fail closed.
"""
from functools import lru_cache
from hashlib import sha256
import html
import json
from pathlib import Path
import re

from .bank_corpus import max_similarity
from .knowledge import Evidence, load_knowledge_pack, generate_knowledge_candidate
from .rules import load_decision_table
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD, STAGES

# Publisher/manufacturer/utility documents, not a reproduction of an exam.
BASIS = "2026-04-01"  # Knowledge-pack review anchor, NOT a legal effective date.
KINDS = {
    "pwk_ferranti": ("transmission", "K2"),
    "pwk_corona": ("transmission", "K2"),
    "pwk_hrsg": ("thermal", "K2"),
    "pwk_regen": ("thermal", "K2"),
    "pwk_buchholz": ("protection", "K2"),
    "pwk_oltc": ("substation", "K2"),
    "pwk_feeder_restore": ("distribution", "K2"),
}
SOURCES = {
    "pwk_ferranti": ("ferranti.pdf", "https://www.jstage.jst.go.jp/article/ieejpes1990/113/12/113_12_1389/_pdf", "電気学会論文誌B §2.3・系統復旧時の電圧と充電容量"),
    "pwk_corona": ("corona.html", "https://jeea.or.jp/course/contents/07109/", "日本電気技術者協会 05・超高圧架空電線"),
    "pwk_hrsg": ("hrsg.html", "https://power.mhi.com/jp/products/boilers/lineup/hrsg/", "三菱重工・排熱回収ボイラーの機能"),
    "pwk_regen": ("regeneration.html", "https://power.mhi.com/jp/products/steamturbines/lineup/industrial/condensing", "三菱重工・復水式蒸気タービンの抽気"),
    "pwk_buchholz": ("buchholz.html", "https://www.hitachienergy.com/us/en/products-and-solutions/insulation-and-components/transformer-insulation-components/measurement-and-safety-devices/pressure-and-flow-devices/buchholz-relays/conventional-buchholz-relays", "日立エナジー・内部ガスと油流の保護"),
    "pwk_oltc": ("tap.html", "https://www.hitachienergy.com/latam/es/news-and-events/blogs/2025/05/one-size-does-not-fit-all-it-is-time-to-embrace-the-change", "日立エナジー・負荷時の変圧器電圧調整"),
    "pwk_feeder_restore": ("feeder.html", "https://powergrid.chuden.co.jp/anteikyokyu/setsubi/haiden/", "中部電力パワーグリッド・配電線自動化と健全区間復旧"),
}

# Digests bind the reviewed private packet, not learner content in Git.
PINS = {'grammar.json': '7882d48dae1bcfc1b0b0fe953b2cf0d835845c980d2a12b60db450f815988579',
        'buchholz.html': '76e4a87f633967374b0671fb9d678ba1c7e4eedf0d611bdafd3096cb66b9cb2d',
 'corona.html': '6fb5c9e44435b2ada002a6292a2195e073e40542ff06fb552adc2ca78eb86fc2',
 'feeder.html': 'ad00aebe177a6b1bbd4b26a49bf2c377fe8dfa0e61668a1c328b46053bde1494',
 'ferranti.pdf': '6de3ecb23ef73b61d48851190d2243af4900dd29958ab5568b1b99a307daf750',
 'ferranti.proof.txt': 'a5c333079e49d008188cf5b1926ffdd6df0c9e69be69b6ca19988f74aee7d789',
 'gate.json': 'f5f5c4c5e940e93e41748787c6bb58b3da24b6aa7e85644ca75fc189a04c0dbb',
 'hrsg.html': 'bf80e5d7fb4811a64e592e4f957bab9a8093c9d5464050883a00f31ad3869cda',
 'pack.json': '6aafef15631884caba843b91ff7dd45bb1cf838d7aa8aa2dd9dc42e7211b17a9',
 'reactor.html': '2c30d7fb9daf60b79d9543a6ad1b70027d4575fca7447d8b3c965a476539a4a1',
 'receipts.json': '92911c6ee37043723ce6e956c3d9c646bcb22950407ac603a672b3d64b6214f8',
 'regeneration.html': '5093f7fc1a78ef95d50993e09779952e4aff4bb8e33de2cbdef01be10be2f1b3',
 'tap.html': '5a97a3bb6d649ceabcbf907e31c47ba4a62c8e09d554e10ed6ef074be814bfab'}
VISIBLE = {'15f017109b7859d874bbff21d05e9f6ed586e8dddb116616b3b7a3ce636d58c9': ('pwk_hrsg', '34ed5fd443a4e00948a33518c8e056e8280cf3dc9db6178e22696ec398c75f25'),
 '2d8fd1a1f36705e553f19bf7318438f364ca1b65cf23ffffa936a9cb80634bfd': ('pwk_corona', '14d8a3bcbf04b694aeb0699590b3f15d3a70e1cd98fff4feda21c611b0eea16c'),
 '42461db5deafbeee72ce587bf517f24de051acddd1b0037429b60f0f09608799': ('pwk_buchholz', 'f1f014318206ac0b05b77e30d19d5b390f2b9a24de52986a15ac1620e482c0db'),
 '5458cc4c87365be5b8732edc4d3aa65d880197a4c38b1e90ee4d1cc4917a7ce9': ('pwk_ferranti', 'e13afe3dffec15a4d65851e003fa43bde4874a42f17d0633bb781b08c075994e'),
 '9c4fa488125958e515c1d6edf8ce24ec3afb49b2b63a94f65e497d2305ae9414': ('pwk_oltc', '655a83a65dcb10c429cf37d24366740be44026b7e724822d0f437858bd0218ea'),
 'b7aed74aef1edba3bc33926ae9c0ef973754830bc80aa6e47b6518a70b081771': ('pwk_regen', '5eba79da3036c8a391333ff3c354be95b5c59ea147562cab40d0802fab00bae8'),
 'd02359b34770e7003c424e0dec46e71a5f27663e82183a958673a94cbe0fa5e9': ('pwk_feeder_restore', 'c20f9836a4d2d5a0d8ca49238e4a005ce4dadb0fa24df8f90dc996575d75111a')}


def _sha(b):
    return sha256(b).hexdigest()


def _visible(text):
    return _sha(text.encode("utf-8"))


def _bytes(root, name):
    data = (Path(root)/name).read_bytes()
    if PINS.get(name) != _sha(data):
        raise ValueError("HOLD: changed Power knowledge source or receipt")
    return data


@lru_cache(maxsize=9)
def _normalized(raw):
    text = raw.decode("utf-8")
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", "", text, flags=re.S|re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return "".join(text.split()).casefold()


def _matches(anchors, text, *, window=900):
    """Co-location requirement: unrelated mentions on a page are not evidence."""
    anchored = [list(re.finditer(re.escape("".join(a.split()).casefold()), text)) for a in anchors]
    return any(all(any(abs(m.start()-first.start())<=window for m in other)
                   for other in anchored[1:]) for first in anchored[0])


def _witness(kind, root):
    """Operational/causal propositions checked from viewed primary snapshots."""
    raw = _bytes(root,SOURCES[kind][0])
    if kind=="pwk_ferranti":
        _bytes(root,"ferranti.pdf")  # publication and local PDF extraction pinned independently
        proof=_normalized(_bytes(root,"ferranti.proof.txt"))
        reactor=_normalized(_bytes(root,"reactor.html"))
        okay=_matches(("軽負荷","充電容量","受電端電圧が送電端電圧よりも高く"),proof)
        okay &= _matches(("absorber of reactive power","long high-voltage transmission lines"),reactor)
        result=("line_charge","shunt_inductive")
    else:
        proof=_normalized(raw)
        anchors, result = {
            "pwk_corona":(("コロナ放電が発生","電界緩和","複導体が採用"),
                           ("phase_bundle","suppress_peak_surface_field")),
            "pwk_hrsg":(("排ガスから","蒸気として回収","蒸気タービンの動力源"),
                         ("combustion_turbine_exhaust","steam_turbine")),
            "pwk_regen":(("中間段より","蒸気の一部を抽出","給水の加熱"),
                          ("intermediate_steam_extraction","feedwater")),
            "pwk_buchholz":(("Internal gas accumulation and oil flow", "Buchholz relay"),
                             ("gas_flow_relay","gas_accumulation_oil_surge")),
            "pwk_oltc":(("On-load tap-changers","regulate voltage under load"),
                         ("oltc","effective_turns_ratio")),
            "pwk_feeder_restore":(("故障区間を切り離す","健全な範囲へ素早く送電"),
                                   ("section_isolation","transfer_healthy_only")),
        }[kind]
        okay = _matches(anchors,proof,window=1500 if kind=="pwk_hrsg" else 900)
    if not okay:
        raise ValueError("HOLD: Power primary claim not present in scoped section")
    return result


def handles(stem):
    return isinstance(stem,str) and _visible(stem) in VISIBLE


def _project_clauses(labels,kind,root):
    grammar=json.loads(_bytes(root,"grammar.json"))
    if set(grammar)!=set(KINDS):
        raise ValueError("HOLD: Power judgment grammar scope changed")
    table=grammar[kind]
    parts=[t.split("／") for t in labels]
    if len(table)!=2 or any(len(v)!=2 or not all(v) for v in parts):
        raise ValueError("HOLD: unsupported paired wording")
    vectors=[(table[0][a],table[1][b]) for a,b in parts]
    if len(set(vectors))!=5: raise ValueError("HOLD: semantically duplicate paired alternatives")
    return vectors


def solve_blind(visible, assets):
    """Use a pinned learner grammar and primary-source propositions, not answer metadata."""
    if set(visible)!={"stem","choices"} or not handles(visible["stem"]):
        raise ValueError("HOLD: wrong Power judgment projection or unseen premise")
    cs=visible["choices"]
    if (not isinstance(cs,list) or len(cs)!=5 or any(
        not isinstance(c,dict) or set(c)!={"id","text"} or
        any(not isinstance(c[k],str) or not c[k] for k in ("id","text")) for c in cs)
        or len({c["id"] for c in cs})!=5):
        raise ValueError("HOLD: need five distinct opaque choices")
    kind, checksum = VISIBLE[_visible(visible["stem"])]
    labels=[c["text"] for c in cs]
    if checksum!=_visible("\n".join(sorted(labels))) or len(set(labels))!=5:
        raise ValueError("HOLD: unreviewed Power option wording or duplicate")
    root=Path(assets)/"power-judgment"
    try:
        pair=_witness(kind,root)
        vectors=_project_clauses(labels,kind,root)
    except (OSError,KeyError,TypeError,IndexError) as err:
        raise ValueError("HOLD: missing scoped source or Power grammar") from err
    hits=[i for i,p in enumerate(vectors) if p==pair]
    if len(hits)!=1:
        raise ValueError("HOLD: unresolved paired engineering claims")
    return cs[hits[0]]["id"]


def groups(corpus,seed,assets):
    if not isinstance(corpus,tuple) or len(corpus)!=539:
        raise ValueError("need complete isolated Power corpus")
    root=Path(assets)/"power-judgment"
    rows=[]; holds=[]
    try:
        _bytes(root,"pack.json")
        pack=load_knowledge_pack(root/"pack.json")
        receipts=json.loads(_bytes(root,"receipts.json"))
        _bytes(root,"gate.json")
        gate=load_decision_table(root/"gate.json")
        if {r.id for r in pack.rules}!=set(KINDS) or set(receipts)!=set(KINDS):
            raise ValueError("HOLD: wrong Power judgment scope")
    except (OSError,ValueError) as e:
        return [],[dict(kind=k,stage="power_judgment",reason="HOLD: unavailable or invalid supplementary inputs") for k in KINDS]

    prompts=tuple(dict.fromkeys(s for r in corpus for s in r.split("\u241e") if s.strip()))
    for rule in pack.rules:
        k=rule.id
        try:
            snap,url,_=SOURCES[k]; domain,_=KINDS[k]
            data=_bytes(root,snap)
            ev=Evidence.model_validate(receipts[k])
            if rule.source.source_ref != url or rule.category != domain:
                raise ValueError("HOLD: source/subject mismatch")
            candidate=generate_knowledge_candidate(pack,k,ev,gate,prompts,as_of=BASIS,source_bytes=data,seed=seed)
            if candidate.status!="candidate":raise ValueError("HOLD: "+candidate.reason)
            choices=[{"id":"o"+_visible(f"{seed}|{k}|{o.id}")[:14],"text":o.text} for o in candidate.options]
            solved=solve_blind({"stem":rule.stem,"choices":choices},assets)
            i=next(i for i,o in enumerate(candidate.options) if o.id==candidate.correct_option_id)
            if solved!=choices[i]["id"]:raise ValueError("HOLD: receipt disagrees with blind judgment")
            past=max_similarity(rule.stem,corpus)
            peer=max_similarity(rule.stem,tuple(g["parts"][0]["stem"] for g in rows)) if rows else 0.
            if past>=PAST_THRESHOLD or peer>=PEER_THRESHOLD:raise ValueError("HOLD: Power judgment lexical similarity")
            p=dict(id="pj-"+k,kind=k,domain=domain,target=k,stem=rule.stem,params={}, choices=choices,
                svg="",steps=[candidate.rationale,"根拠："+candidate.source_locator],
                answer_index=i,answer_id=solved,case_fingerprint=_visible("power/judgment/v1/"+k),
                exact_answer=choices[i]["text"],distractor_reasons={c["id"]:o.reason
                    for c,o in zip(choices,candidate.options,strict=True) if o.reason},
                status="candidate",gates_passed=True,past_score=past,peer_score=peer,
                gates=dict(zip(STAGES,("checked_primary_and_receipt","paired_qualitative_no_numeric_rounded_choices",
                    "below_threshold","below_threshold","paired_primary_visible_only_unique","not_required_text"))),
                source=dict(source_ref=url,locator=candidate.source_locator,sha256=rule.source.document_sha256,
                    as_of=BASIS),matched_rules=list(candidate.gate_rule_ids),knowledge=True)
            rows.append(dict(id="major-"+p["id"],section="A",domain=domain,kind=k,shared_stem="",parts=[p]))
        except (OSError,ValueError,TypeError,KeyError) as e:
            holds.append(dict(kind=k,stage="power_judgment",reason=str(e)))
    return rows,holds
