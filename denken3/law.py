"""Held law candidates tied to an archived official version and explicit scope."""

import argparse
from dataclasses import dataclass
from datetime import date
from fractions import Fraction as F
import json
import os
from pathlib import Path

from pydantic import TypeAdapter

from .catalog.checkpoint import sha256_file
from .job import save_json
from .knowledge.legal import egov_article, source_bytes
from .knowledge.logic import Bindings, Expression, Signature, Truth, prove
from .knowledge.models import Atom, Evidence, Period, Ref
from .knowledge.workflow import Registry
from .power import target
from .subject_candidates import KnowledgeFamily, NumericFamily, prepare

EXAM = date(2025, 8, 31)
SOURCE_DAY = EXAM
RETRIEVED = date(2026, 12, 11)
AST = TypeAdapter(Expression)
TOPICS = {"statutes": "法令系", "standards": "技術基準・解釈系", "facility": "電気施設管理"}


@dataclass(frozen=True)
class Statute:
    instrument: str
    version: str
    article: str
    title: str
    fragments: tuple[str, ...]

    @property
    def url(self):
        return f"https://laws.e-gov.go.jp/api/2/law_data/{self.instrument}?response_format=json&asof={SOURCE_DAY}"


BASES = {
    "retail-complaint": Statute("339AC0000000170", "339AC0000000170_20250606_505AC0000000044", "2_15",
        "電気事業法", ("小売電気事業者は", "小売供給を受けようとする者を含み",
                  "電気事業者である者を除く", "苦情及び問合せ", "適切かつ迅速にこれを処理しなければならない")),
    "electrician-training": Statute("335AC0000000139", "335AC0000000139_20250601_504AC0000000068", "4_3",
        "電気工事士法", ("第一種電気工事士は", "やむを得ない事由がある場合を除き",
                   "免状の交付を受けた日から五年以内", "当該講習を受けた日以降についても、同様とする")),
    "voltage-classification": Statute("409M50000400052", "409M50000400052_20230320_504M60000400096", "2",
        "電気設備に関する技術基準を定める省令",
        ("直流にあっては七百五十ボルト以下", "交流にあっては六百ボルト以下",
         "七千ボルト以下", "特別高圧七千ボルトを超える", "中性線と他の一線")),
}


def _article_text(raw, article):
    def text(node):
        return node if isinstance(node, str) else "".join(map(text, node.get("children", [])))

    root = json.loads(raw)["law_full_text"]
    pending = [(root, False)]
    while pending:
        node, selected = pending.pop()
        if isinstance(node, dict):
            tag = node.get("tag")
            if tag in {"MainProvision", "SupplProvision"}:
                selected = tag == "MainProvision"
            if selected and tag == "Article" and node["attr"].get("Num") == article:
                return text(node)
            pending.extend((child, selected) for child in node.get("children", []))
    raise ValueError("missing requested main provision")


def inspect_basis(name, path):
    basis = BASES[name]
    data = source_bytes(path)
    evidence = Evidence(origin="egov-v2", title=basis.title, sha256=sha256_file(path),
                        url=basis.url, retrieved_on=RETRIEVED)
    legal = egov_article(evidence, Ref(id=f"evidence-{name}", revision=1), data, basis.article)
    if (legal.official_revision_id != basis.version or not legal.enforced_on or legal.enforced_on > SOURCE_DAY):
        raise ValueError("source does not identify the pinned historical revision")
    article_text = _article_text(data, basis.article)
    if not all(fragment in article_text for fragment in basis.fragments):
        raise ValueError("required official clause text differs")
    return evidence, legal, data


def _bools(*names):
    return Signature(booleans=list(names))


def _bool(name):
    return {"op": "bool", "name": name}


def _not(arg):
    return {"op": "not", "argument": arg}


def _and(*args):
    return {"op": "and", "arguments": list(args)}


def _or(*args):
    return {"op": "or", "arguments": list(args)}


@dataclass(frozen=True)
class ObligationFamily(KnowledgeFamily):
    signature: Signature
    condition: dict
    cases: tuple[dict[str, bool], ...]

    def truths(self):
        predicate = AST.validate_python(self.condition)
        return [prove(self.signature, [], predicate, Bindings(booleans=case)).truth for case in self.cases]


def _voltage(op, limit):
    return {"op": op, "left": {"kind": "variable", "name": "voltage"},
            "right": {"kind": "quantity", "value": str(limit), "unit": "V"}}


def classify_voltage(volts, *, direct):
    if type(volts) is not int or volts <= 0 or type(direct) is not bool:
        raise ValueError("positive operating voltage and AC/DC classification required")
    low = _or(_and(_bool("direct"), _voltage("le", 750)),
              _and(_not(_bool("direct")), _voltage("le", 600)))
    high = _and(_not(low), _voltage("le", 7000))
    signature = Signature(booleans=["direct"], numbers={"voltage": "V"})
    supplied = Bindings(booleans={"direct": direct}, numbers={"voltage": str(volts)})
    laws = (low, high, _voltage("gt", 7000))
    decisions = [prove(signature, [], AST.validate_python(rule), supplied).truth for rule in laws]
    return next(i for i, value in enumerate(decisions, 1) if value == Truth.TRUE)


@dataclass(frozen=True)
class VoltageFamily(KnowledgeFamily):
    cases: tuple[tuple[int, bool], ...]
    matrix: tuple[tuple[int, ...], ...]

    def truths(self):
        classification = tuple(classify_voltage(v, direct=dc) for v, dc in self.cases)
        return [Truth.TRUE if option == classification else Truth.FALSE for option in self.matrix]


def _retail():
    names = ("counterparty", "prospective", "electricity-operator", "retail-conditions")
    condition = _and(_or(_bool(names[0]), _bool(names[1])), _not(_bool(names[2])), _bool(names[3]))
    options = (
        ((False, True, False, True), "申込みを検討する一般の世帯が、提示された料金について問い合わせた。",
         "供給を受けようとする者で、供給条件に関する問合せである。"),
        ((False, True, True, True), "別の電気事業者が、自社向けの小売供給の料金について問い合わせた。",
         "電気事業者である者は規定の対象から除外されている。"),
        ((True, False, False, False), "既契約者が、供給条件と無関係な小売事業者の採用条件を問い合わせた。",
         "設問の規定は小売供給の業務方法や費用その他の供給条件に関するものを扱う。"),
        ((False, False, False, True), "供給を受ける予定のない第三者が、他の地域向けの料金について問い合わせた。",
         "供給の相手方にも、供給を受けようとする者にも当たらない。"),
        ((True, False, True, True), "小売供給を受ける既契約の電気事業者が、適用料金について苦情を申し出た。",
         "既契約であっても電気事業者という除外に該当する。"),
    )
    return ObligationFamily("statutes", "小売供給の義務主体と対象範囲",
        "小売電気事業者が次の申出を受けた。電気事業法の苦情等の処理に関する規定で、"
        "同事業者に適切かつ迅速な処理が求められる申出を選ぶ。",
        "申出の主題と、申出者が供給を受ける者に含まれるかを分けて判断する。電気事業者は除外される。",
        "scope", 0, tuple((i, text, why) for i, (_, text, why) in enumerate(options)),
        _bools(*names), condition, tuple(dict(zip(names, values, strict=True)) for values, _, _ in options))


def _training():
    names = ("first-class", "deadline-reached", "recognized-exception", "attended-in-current-window")
    condition = _and(_bool(names[0]), _bool(names[1]), _not(_bool(names[2])), _not(_bool(names[3])))
    options = (
        ((True, True, False, False), "第一種の免状交付から5年が経過し、一度も受講していない。省令所定のやむを得ない事由はない。",
         "免状の交付後の期間を過ぎ、受講も例外も確認できない。"),
        ((False, True, False, False), "第二種の免状だけを受けて6年が経過し、第一種の講習を受けていない。",
         "この条による義務は第一種に関する。"),
        ((True, False, False, False), "第一種の免状交付から3年で、一度も受講していない。省令所定のやむを得ない事由はない。",
         "初回講習の期限をすでに過ぎているという条件に当てはまらない。"),
        ((True, True, True, False), "第一種の免状交付から5年を過ぎたが、省令所定のやむを得ない事由に該当する。",
         "設問の条文には当該事由について例外がある。事由終了後の扱いは本問の対象外。"),
        ((True, False, False, True), "第一種の免状交付から7年で、交付4年後に受講した。その後の受講はまだない。",
         "前回受講日からの期間を基準にしても、5年を経過していない。"),
    )
    return ObligationFamily("statutes", "免状交付・受講後の期限と例外",
        "電気工事士法の第一種電気工事士の保安講習に関する規定について、"
        "定められた期間内に受講すべきだったが未受講の者に当たるケースを選ぶ。"
        "ここでは免状交付または前回受講から5年が経過した状態では法定の期間を過ぎているものとする。",
        "資格の種類、免状交付・前回受講からの期間と、省令所定の例外を分けて確認する。",
        "scope", 0, tuple((i, text, why) for i, (_, text, why) in enumerate(options)),
        _bools(*names), condition, tuple(dict(zip(names, values, strict=True)) for values, _, _ in options))


def _classes():
    labels = {1: "低圧", 2: "高圧", 3: "特別高圧"}
    matrix = ((1, 2, 2), (2, 2, 2), (1, 1, 2), (1, 2, 3), (2, 1, 3))
    why = ("電流の種類ごとに低圧の上限を区別し、高圧の上限を含めて判定する。",
           "直流の上限を高圧側に含める解釈になっている。",
           "直流の低圧上限を交流側にも使っている。",
           "高圧の上限値を特別高圧側へ含めている。",
           "低圧の境界を直流・交流で逆にしている。")
    return VoltageFamily("standards", "交流・直流と電圧区分の境界",
        "省令の電圧区分を、（ア）直流750 V、（イ）交流601 V、（ウ）交流7000 Vにそれぞれ適用し、"
        "正しい順序の組合せを選ぶ。値は区分に用いる使用電圧とし、省令の適用除外や多線式電路の特例は適用しない。",
        "使用電圧を交流・直流で区別し、上限の「以下」と「超える」の境界を確認する。特例は問題条件で除いた。",
        "category", 0, tuple((i, "、".join(labels[number] for number in row), why[i])
                             for i, row in enumerate(matrix)),
        ((750, True), (601, False), (7000, False)), matrix)


def _demands(*, first, second, peak, extra):
    reduced = first + second - peak
    return reduced, peak + extra


def _independent_demands(*, first, second, peak, extra):
    second_at_peak = peak - first
    headroom = second - second_at_peak
    return headroom, first + second - headroom + extra


FACILITY = NumericFamily("facility", "需要の同時性から増設後の設備負荷を評価",
    "施設の二負荷の個別最大需要電力は {first} W、{second} Wで、施設の同時最大需要電力は {peak} Wであった。"
    "その時刻に前者は個別最大値となっている。二負荷に変化がない状態で、全時間帯に一定の {extra} Wを消費する"
    "追加設備を接続する。法令上の設備容量の上限を求める問題ではない。",
    {"first": (1400, 1600), "second": (1800, 2000), "peak": (2400, 2600, 2800), "extra": (300, 450, 550)},
    (target("difference", "W", "同時最大となった時刻の後者の電力と後者の個別最大値との差",
            "同時最大値から前者の値を引くとその時刻の後者の電力が得られる。個別最大からこれを引く。", (
        ("同時最大時の後者の電力そのもの。", lambda p,x:p["peak"]-p["first"]),
        ("前者の個別最大値を差として扱った値。", lambda p,x:p["first"]),
        ("後者の個別最大値を差として扱った値。", lambda p,x:p["second"]),
        ("二負荷の個別最大値の差を用いた値。", lambda p,x:p["second"]-p["first"]),
    )), target("peak", "W", "追加設備を接続した後の施設の最大需要電力",
               "既存の同時最大は個別最大の和から前小問の差を引いた値。常時一定の追加電力をこれに足す。", (
        ("既存二負荷の個別最大が同時に生じるとして追加電力を足した値。", lambda p,x:p["first"]+p["second"]+p["extra"]),
        ("追加電力を無視した値。", lambda p,x:p["peak"]),
        ("追加電力を負荷の低減と取り違えた値。", lambda p,x:p["peak"]-p["extra"]),
        ("前者の負荷を見落として計算した値。", lambda p,x:x-p["first"]),
    ))), _demands, _independent_demands, lambda a,first,second,peak,extra: first+second-a+extra)

FAMILIES = {"retail-complaint": _retail(), "electrician-training": _training(),
            "voltage-classification": _classes(), "coincident-demand": FACILITY}
SLOTS = (("retail-complaint", (5,)), ("electrician-training", (5,)), ("voltage-classification", (5,)),
         ("coincident-demand", (5, 5)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    for name in ("catalog", "business", "electrician", "technical"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20250831)
    args = parser.parse_args()
    os.umask(0o077)
    inspected = {name: inspect_basis(name, path) for name, path in zip(
        BASES, (args.business, args.electrician, args.technical), strict=True)}
    args.directory.mkdir(parents=True, exist_ok=True)
    registry = Registry(args.directory / "legal-preview.sqlite3", catalog=args.catalog)
    references = {}
    for name, (evidence, legal, raw) in inspected.items():
        registry.register_evidence(legal.citation.evidence, evidence, content=raw)
        legal_ref = Ref(id=f"legal-{name}", revision=1)
        registry.register_legal(legal_ref, legal)
        family = FAMILIES[name]
        predicate = AST.validate_python(family.condition if isinstance(family, ObligationFamily) else
                                       {"op": "truth", "value": "UNKNOWN"})
        signature = family.signature if isinstance(family, ObligationFamily) else Signature()
        atom_rule = ({"type": "conditional_norm", "modality": "obligation", "legal": legal_ref}
                     if isinstance(family, ObligationFamily) else {"type": "numeric_rule"})
        registry.register_atom(Ref(id=f"atom-{name}", revision=1), Atom(
            origin="authored", author="Law candidate transcription", effective=Period(start=legal.enforced_on),
            citations=[legal.citation], signature=signature, exception_status="unverified",
            rule=atom_rule | {"description": family.premise, "proposition": predicate},
        ))
        references[name] = {"source": evidence.model_dump(mode="json"), "provision": legal.model_dump(mode="json"),
                            "state": "pending-specialist-and-exception-review"}
    rules = {"id": "law-r7-upper-fragment", "revision": 1, "subject": "law", "exam_date": str(EXAM),
             "source_lookup_date": str(SOURCE_DAY), "authored_on": str(RETRIEVED),
             "official_basis_date": None, "rules_state": "partial-unverified", "minutes_reference": 65,
             "scoring": "provisional checks only", "evidence": {n: v[0].sha256 for n, v in inspected.items()}}
    summary = prepare(args.directory, subject="law", families=FAMILIES, slots=SLOTS, topics=TOPICS,
                      seed=args.seed, rules=rules, catalog=args.catalog)
    save_json(args.directory / "legal-evidence.json", references, immutable=True)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
