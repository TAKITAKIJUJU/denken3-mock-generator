"""Closed, owner-supplied knowledge cases for the isolated Power/Law modes.

Blind evaluation opens only fixed primary snapshots, not candidate truth labels,
evidence receipts, explanations, generator state, or seeds. The finite vocabulary
and exact premise fingerprints are deliberate: unsupported language is HOLD,
not a claim to understand arbitrary Japanese or an arbitrary law.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

from .bank_corpus import max_similarity
from .knowledge import Evidence, generate_knowledge_candidate, load_knowledge_pack
from .rules import load_decision_table
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD, STAGES

BASIS = "2026-04-01"
ORD = "409M50000400052.xml"
ACT = "339AC0000000170.xml"
TURBINES = "www.jema-net.or.jp.html"
FILES = {
    "voltage_boundary_pair": (ORD, "technical_standards"),
    "ungrounded_insulation_minimum": (ORD, "technical_standards"),
    "maintain_duty": (ACT, "statutes"),
    "rules_deadline": (ACT, "statutes"),
    "chief_direction": (ACT, "statutes"),
    "split_phase_loss": ("split-phase-proof.txt", "distribution"),
    "shunt_upstream_current": ("shunt-compensation-proof.txt", "protection"),
    "bucket_turbine": (TURBINES, "hydro"),
    "movable_runner": (TURBINES, "hydro"),
}
# Digests only; no private exam or learner text in the repository.
def _sha(b): return hashlib.sha256(b).hexdigest()
def _fp(text): return _sha(text.encode("utf-8"))

PINS = {'339AC0000000170.xml': 'd06ae43969e1ce5f6a16c1c8190a61839d941348b403351013b1c0fdf718743e',
 '409M50000400052.xml': '5c1c12d54abd9482679767b62a0611f19f2d926a64f39ce4fdad8bc8f329f48d',
 'law-base-gate.json': '4d4123ef7323d92426d602b7745d27793846685aaa85b5b05d180ea147b2ceed',
 'law-extra-gate.json': '50e37c384c944eb16316a2796ce454d81f2963006b06d95f78e9ae42bad32999',
 'law-pack.json': 'eaccf7267f5755eefb288703f4bac5a25021aa81850697b5c04e0f51534d4823',
 'law-receipts.json': '58558128af2b0b78ebc16a22728f6f841c20022c5e591428c2949a67e12e761d',
 'power-base-gate.json': '87393a91c65a7a51ee9515431d3e4eccb927ac127ed65800a6187f3e7d98cc7f',
 'power-pack.json': '4479a01a351d1e0e9d0148d7328304d52392be7df22a1f10a8a0b3631c67c358',
 'power-receipts.json': '034c1301b4a0557fe937831c65ea737856c3183320469bc6ad3a96800dc1fc4c',
 'shunt-compensation-proof.txt': '5ff0dbed71c8907a48dfa423743ea33e1bbbb21c7297d719fb26aa5c7672fc19',
 'split-phase-proof.txt': 'e021b9f73451e76ef036d8df70744350a58c6f8b0f00712df933148697ba5952',
 'www.jema-net.or.jp.html': '341871a4f327789e3b855c9c399e88385bf400341ba8a8f9ca0428132fb7b97f'}
STEMS = {'0cbadb0ea5abb0b18f926f0dfaf208a9aefb1a9ada189f57afc552c2637099ce': ('bucket_turbine',
                                                                      '2b7eb1eee22f4f50cc6af267e134ca9a2ae47b4d5aea1bb734182cc22c4ef9a0'),
 '225f91e7a6beae27076e7e2581a0a4b441ebad053cb53aa26c368f03ee62cc18': ('rules_deadline',
                                                                      '9018231c410341b66b055078dca85c80cce70f71ba017ff30eaed8b7c24668d1'),
 '514ff89d7a96815a7cff8757722bcb372fa84ff13268a71797a3358f73312e91': ('maintain_duty',
                                                                      '7165a309ecf44d2b06a607e14474c085bd0eae5065d9d76623a989537141c168'),
 '5eda72a64e2b31ec50a4777c47aa221771bedbf0b62d96cfeaba9e6328905d89': ('chief_direction',
                                                                      '5a9382b4f2d6db6b4f4eef2536727a68be9b30a87c9f01bc5512d0a67bd7c7a6'),
 '7d0eb26291e50ae53e84169f90e919a79dfd5b6fb94662bc3ae033cc93817cc4': ('split_phase_loss',
                                                                      '9166cb32f1b1d33f5820835ba33f155ff7c204392f984499ff492550190eaca0'),
 '8d2f2df59ace858c621b0f4441801f33932be3d3c99a76ce197236210a2f1ada': ('ungrounded_insulation_minimum',
                                                                      '3f6ac3434483f74ad25d37c011875a236aba82ca2cfd327538f695dfd3a5f3b9'),
 '94f3ef406da74682594a0118e46ad1122e56124d4261445504139b35ad496b24': ('movable_runner',
                                                                      'fc73748df6f7471131b5672472aa4a77d574182b5f69480c50ec849437299835'),
 'aa6efea56f40ffc9c086b0e84df98d4dd7fb7cf85e5303ce365c3da5463982f0': ('voltage_boundary_pair',
                                                                      '899982bb27c6135ca3b84a7bf3ac307db30d837c81dcb9fb2e066dad6e628de2'),
 'd90b3709265d66189455d21458c4de4b56c172a313c29a46c7036a9fe1b4bf3b': ('shunt_upstream_current',
                                                                      '1bc828ac4ef29fe856a1b908b344cfd75d1271f72c9366e08a2b1b43b7b68ff0')}


def _bytes(root, name):
    data = (Path(root)/name).read_bytes()
    if _sha(data) != PINS[name]:
        raise ValueError("HOLD: changed primary, rule, source date or evidence pack")
    return data


def _text(node):
    if node is None:
        raise ValueError("HOLD: absent article or paragraph")
    return "".join("".join(node.itertext()).split())


def _para(root, number, para=1):
    return _text(root.find(f".//MainProvision//Article[@Num='{number}']/Paragraph[@Num='{para}']"))


def _thresholds(s):
    labels = ("低圧", "高圧", "特別高圧")
    if not all(x in s for x in (*labels, "交流にあっては六百ボルト以下", "七千ボルト以下", "七千ボルトを超える")):
        raise ValueError("HOLD: unsupported definition of voltage classes")
    return lambda v: labels[0 if v<=600 else 1 if v<=7000 else 2]


def _matches(kind, stem, labels, data):
    """Return all five truth values; for a changed vocabulary do not guess."""
    if FILES[kind][0] in (ACT, ORD):
        root = ET.fromstring(data)
        if kind=="voltage_boundary_pair":
            classify = _thresholds(_para(root, 2))
            vals = [int(v.replace(",", "")) for v in re.findall(r"電路[AB]は([0-9,]+) V", stem)]
            if len(vals)!=2: raise ValueError("HOLD: missing A/B voltage")
            return [t.split("／")==list(map(classify, vals)) for t in labels]
        if kind=="ungrounded_insulation_minimum":
            volts, = re.findall(r"交流([0-9]+) V（線間）", stem)
            text = _para(root, 58)
            for v in ["三百ボルト以下","非接地式電路においては電線間の電圧","〇・一メガオーム","〇・二メガオーム","〇・四メガオーム"]:
                if v not in text: raise ValueError("HOLD: unfamiliar statutory table")
            # Non-earthed circuit: earth reference category uses the line voltage.
            v = int(volts); required = Decimal("0.4" if v>300 else "0.2" if v>150 else "0.1")
            return [Decimal(t.removesuffix(" MΩ"))==required for t in labels]
        if kind=="maintain_duty":
            subject,sep,rest=_para(root,39).partition("は、")
            if not sep or "適合するように維持しなければならない" not in rest:
                raise ValueError("HOLD: missing statutory duty")
            # Compare the visible role phrase with the grammatical subject of
            # the pinned paragraph, independently of the receipt's option ID.
            return [label.replace("その電気工作物", "事業用電気工作物").replace(
                "の設置者", "を設置する者") == subject for label in labels]
        if kind=="rules_deadline":
            item=_para(root,42)
            if not all(term in item for term in ("小規模事業用電気工作物を除く","自主検査を伴うもの","主務大臣に届け出")):
                raise ValueError("HOLD: unverified exceptions")
            ordinary=re.sub(r"（[^（）]*）","",item)
            qualifier,=re.findall(r"事業用電気工作物の(使用)の(開始前)に",ordinary)
            event={"使用":"設備の使用","工事":"工事"}[qualifier[0]]+qualifier[1]
            return [t==event for t in labels]
        if kind=="chief_direction":
            subject,sep,pred=_para(root,43,5).partition("は、")
            if not sep or "保安のためにする指示に従わなければならない" not in pred:
                raise ValueError("HOLD: directions/exception scope absent")
            duties,=re.findall(r"電気工作物の(.+)に従事する者",subject)
            rendered=duties.replace("、","・").replace("又は","・")+"のいずれかに従事する者"
            return [t==rendered for t in labels]
    if kind in ("split_phase_loss","shunt_upstream_current"):
        # Different path from the receipt: compare normalized currents/losses at
        # a chosen operating point (P=120 W, 120 V rms).
        if kind=="split_phase_loss":
            line_i=Decimal(120)/Decimal(120); branch_i=line_i/2
            ratio=(2*branch_i**2)/(2*line_i**2)
        else:
            old_pf,=re.findall(r"遅れ力率(0\.\d+)",stem)
            new_pf,=re.findall(r"電源側の力率を(1\.0)",stem)
            ratio=(120/(Decimal(120)*Decimal(new_pf)))/(120/(Decimal(120)*Decimal(old_pf)))
        return [Decimal(t.removesuffix("倍"))==ratio for t in labels]
    raw=html.unescape(re.sub(r"<[^>]+>", "", data.decode("utf-8")))
    pattern=(r"「([^「」]+水車)」は、水の勢いをおわん形の羽根で受け" if kind=="bucket_turbine"
             else r"プロペラ水車のうち、羽根が稼働するものと「([^「」]+水車)」")
    turbine,=re.findall(pattern,raw)
    return [t==turbine for t in labels]


def solve_blind(visible, assets):
    """Opaque choice IDs are carried, never interpreted; exact learner view only."""
    if set(visible)!={"stem","choices"} or len(visible["choices"])!=5:
        raise ValueError("HOLD: unexpected blind projection")
    choices=visible["choices"]
    if any(set(c)!={"text","id"} for c in choices) or len({c['id'] for c in choices})!=5:
        raise ValueError("HOLD: invalid five choices")
    try:
        kind, allowed=STEMS[_fp(visible["stem"])]
        labels=[c["text"] for c in choices]
        if _fp("\n".join(sorted(labels))) != allowed:
            raise ValueError("HOLD: unreviewed option wording, duplicate or ambiguous alternative")
        truth=_matches(kind,visible["stem"],labels,_bytes(assets,FILES[kind][0]))
        if truth.count(True)!=1:
            raise ValueError("HOLD: multiple or no supported choices")
        return choices[truth.index(True)]["id"]
    except (OSError,KeyError,ArithmeticError) as err:
        raise ValueError("HOLD: unable to apply the scoped primary-source verifier") from err


def _format(t):
    numeric=re.fullmatch(r"(\d+(?:\.\d+)?)\s*(倍|MΩ)",t)
    return (f"{float(numeric[1]):#.3g}"+(" " if numeric[2]=="MΩ" else "")+numeric[2]) if numeric else t


def groups(subject, corpus, seed, assets):
    if subject not in {"power","law"} or not isinstance(corpus,tuple) or len(corpus)!={"power":539,"law":310}[subject]:
        raise ValueError("HOLD: incorrect private corpus type or size")
    a=Path(assets)
    for f in ("-pack.json","-receipts.json","-base-gate.json"): _bytes(a,subject+f)
    pack=load_knowledge_pack(a/(subject+"-pack.json"))
    receipts=json.loads(_bytes(a,subject+"-receipts.json"))
    gate=load_decision_table(a/(subject+"-base-gate.json"))
    prompts=tuple(dict.fromkeys(s for r in corpus for s in r.split("\u241e") if s.strip()))
    out=[];holds=[]
    for rule in pack.rules:
        k=rule.id
        try:
            file,domain=FILES[k]
            tgate=gate
            if file==ACT:
                _bytes(a,"law-extra-gate.json")
                tgate=load_decision_table(a/"law-extra-gate.json")
            ev=Evidence.model_validate(receipts[k])
            result=generate_knowledge_candidate(pack,k,ev,tgate,prompts,as_of=BASIS,
                                               source_bytes=_bytes(a,file),seed=seed)
            if result.status!="candidate": raise ValueError("HOLD: "+result.reason)
            choices=[{"id":"o"+_fp(f"{seed}|{k}|{o.id}")[:14],"text":_format(o.text)} for o in result.options]
            ids=[o.id for o in result.options]
            position=ids.index(result.correct_option_id)
            key=solve_blind(dict(stem=rule.stem,choices=choices),a)
            if key!=choices[position]["id"]: raise ValueError("HOLD: independent source disagrees")
            past=max_similarity(rule.stem,corpus)
            peers=[g['parts'][0]['stem'] for g in out]; peer=max_similarity(rule.stem,tuple(peers)) if peers else 0.
            if past>=PAST_THRESHOLD or peer>=PEER_THRESHOLD: raise ValueError("HOLD: visible wording similarity")
            num=[float(v.group(1)) for c in choices if (v:=re.fullmatch(r"([\d.]+)\s*(?:MΩ|倍)",c['text']))]
            if num and (len(num)!=5 or any(abs(x-y) <= max(abs(x),abs(y))*.02 for i,x in enumerate(num) for y in num[i+1:])):
                raise ValueError("HOLD: rounded knowledge options too close")
            steps=[result.rationale,"根拠："+result.source_locator]
            p=dict(id="kq-"+k,kind=k,domain=domain,target=k,stem=rule.stem,params={},choices=choices,svg="",steps=steps,
                   answer_index=position,answer_id=key,case_fingerprint=_fp("knowledge/v1/"+k),
                   exact_answer=choices[position]["text"],distractor_reasons={c["id"]:o.reason for c,o in zip(choices,result.options) if o.reason},
                   status="candidate",gates_passed=True,past_score=past,peer_score=peer,
                   gates=dict(zip(STAGES,("primary_and_receipt","three_digit_separated" if num else "not_numeric", "below_threshold",
                                      "below_threshold","primary_visible_only_unique","not_required_text"))),
                   source=dict(source_ref=rule.source.source_ref,locator=result.source_locator,sha256=rule.source.document_sha256,as_of=BASIS),
                   matched_rules=list(result.gate_rule_ids),knowledge=True)
            out.append(dict(id="major-"+p["id"],section="A",domain=domain,kind=k,shared_stem="",parts=[p]))
        except (ArithmeticError, KeyError, TypeError, ValueError, OSError) as e:
            holds.append(dict(kind=k,stage="knowledge",reason=str(e)))
    return out,holds
