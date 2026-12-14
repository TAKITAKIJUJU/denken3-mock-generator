"""Controlled Japanese options and full five-option SMT truth checking."""

from dataclasses import dataclass
from random import Random

from pydantic import TypeAdapter

from ..knowledge.logic import (
    Bindings, Expression, ProofUnavailable, Signature, isolated_proof_arena, prove,
)

AST = TypeAdapter(Expression)


@dataclass(frozen=True)
class Concept:
    topic: str
    method: str
    facts: tuple[str, str, str]
    language: tuple[tuple[str, str], tuple[str, str], tuple[str, str]]
    cases: tuple[tuple[str, tuple[bool, bool, bool]], ...]
    explanation: str


CONCEPTS = {
    "diode-direction": Concept("semiconductor", "bias-to-conduction",
        ("forward", "conducts", "drop"),
        (("順方向の接続", "逆方向の接続"),
         ("電流が流れる", "電流は流れない"),
         ("素子の端子間電圧の大きさは電源電圧より小さい", "素子に電源電圧の全てがかかる")),
        (("一定順方向電圧降下0.7 Vのダイオードと抵抗を直列に接続し、直流5 Vを加える。"
          "アノードが電源の正極側にある。逆方向の漏れと降伏は無視する。", (True, True, True)),
         ("一定順方向電圧降下0.7 Vのダイオードと抵抗を直列に接続し、直流5 Vを加える。"
          "カソードが電源の正極側にある。逆方向の漏れと降伏は無視する。", (False, False, False))),
        "バイアスの向きからダイオードの導通を判定する。導通時は抵抗へも電圧が配分され、遮断時はダイオードが電源電圧を受け持つ。"),
    "semiconductor-carriers": Concept("semiconductor", "dopant-to-majority-carrier",
        ("donor", "electron-majority", "positive-ion"),
        (("添加不純物はドナー", "添加不純物はアクセプター"),
         ("多数キャリアは電子", "多数キャリアは正孔"),
         ("イオン化した不純物は正電荷をもつ", "イオン化した不純物は負電荷をもつ")),
        (("真性シリコンに微量のリンだけを添加した。不純物は完全イオン化し、添加によるキャリア濃度は真性キャリア濃度より十分大きい。", (True, True, True)),
         ("真性シリコンに微量のホウ素だけを添加した。不純物は完全イオン化し、添加によるキャリア濃度は真性キャリア濃度より十分大きい。", (False, False, False))),
        "四価のシリコンの格子に五価または三価の不純物が入ったときの電子の過不足を考える。"
        "電子を供給した固定イオンは正、電子を受け取った固定イオンは負になる。"),
    "logic-gate": Concept("electronics", "propagate-logic-through-gates",
        ("first", "complement", "output"),
        (("中間値Xは1", "中間値Xは0"), ("中間値Yは1", "中間値Yは0"),
         ("出力Zは1", "出力Zは0")),
        (("論理回路の入力Aは1、入力Bは0である。XはAとBのAND、YはBのNOT、ZはXとYのORである。", (False, True, True)),
         ("論理回路の入力Aは1、入力Bは1である。XはAとBのAND、YはBのNOT、ZはXとYのORである。", (True, False, True)),
         ("論理回路の入力Aは0、入力Bは1である。XはAとBのAND、YはBのNOT、ZはXとYのORである。", (False, False, False))),
        "まずANDの条件とNOTの反転を別々に評価し、その二つをORへ渡す。ORはどちらか一方が1なら1になる。"),
}


def conjunction(expressions):
    return {"op": "and", "arguments": expressions}


def negative(expression):
    return {"op": "not", "argument": expression}


def propositions(name, seed):
    recipe = CONCEPTS[name]
    rng = Random(seed)
    case = rng.randrange(len(recipe.cases))
    stem, expected = recipe.cases[case]
    baseline = [expected, *(tuple(value != (i == j) for i, value in enumerate(expected))
                            for j in range(3)), tuple(not value for value in expected)]
    # A negative question uses four true propositions and one misconception.
    negative_prompt = name == "logic-gate" and seed % 2 == 0
    assigned = {}
    truth_expressions = []
    variables = [{"op": "bool", "name": key} for key in recipe.facts]
    for pos, pattern in enumerate(baseline):
        terms = [v if bit else negative(v) for v, bit in zip(variables, pattern, strict=True)]
        expression = conjunction(terms)
        label = "、".join(phrases[0 if bit else 1] for phrases, bit in zip(recipe.language, pattern, strict=True))
        if negative_prompt:
            expression = {"op": "or", "arguments": terms}
            label = "「" + "」「".join(recipe.language[i][0 if bit else 1]
                                           for i, bit in enumerate(pattern)) + "」の少なくとも一つが成立する"
        truth_expressions.append(AST.validate_python(expression))
        assigned[f"statement-{pos+1}"] = label + "。"

    if name == "logic-gate":
        a, b = ((True, False), (True, True), (False, True))[case]
        # Encode the gate equations independently of the wording and option patterns.
        va, vb = ({"op":"bool", "name": key} for key in ("a", "b"))
        expressions = (conjunction([va, vb]), negative(vb), {"op":"or", "arguments": variables[:2]})
        premises = []
        for variable, expression in zip(variables, expressions, strict=True):
            premises.append(AST.validate_python({"op":"or", "arguments": [
                conjunction([variable, expression]), conjunction([negative(variable), negative(expression)]),
            ]}))
        signature = Signature(booleans=[*recipe.facts, "a", "b"])
        bindings = Bindings(booleans={"a": a, "b": b})
    else:
        # The physical idealizations supply the initial fact. Derive the others from
        # the model's forward/reverse or donor/acceptor implications.
        signature = Signature(booleans=list(recipe.facts))
        initial = case == 0
        bindings = Bindings(booleans={recipe.facts[0]: initial})
        premises = [AST.validate_python({"op":"or", "arguments": [
            conjunction([variables[0], variable]), conjunction([negative(variables[0]), negative(variable)]),
        ]}) for variable in variables[1:]]
    return stem, negative_prompt, assigned, signature, premises, bindings, truth_expressions


def checked_truths(signature, premises, bindings, keyed_claims):
    """Check a closed, authored theory option set. Never equate UNKNOWN with FALSE.

    Keep the default per-query cutoffs. Allow at most one fresh replay in the
    whole option set, only after a wall-clock timeout (e.g. descheduling).
    No retry for budget exhaustion, inconsistency or insufficient evidence.
    A fresh solver is created by prove for every claim, including retries.
    """
    findings = {}
    replayed = False
    with isolated_proof_arena():
        for key, claim in keyed_claims:
            result = prove(signature, premises, claim, bindings)
            if result.diagnostic == "timeout" and not replayed:
                replayed = True
                with isolated_proof_arena():
                    result = prove(signature, premises, claim, bindings)
            if (result.truth, result.diagnostic) not in (
                    ("TRUE", "entailed"), ("FALSE", "refuted")):
                raise ProofUnavailable(result.diagnostic)
            findings[key] = result.truth
    return findings


def assess(name, seed):
    stem, negative_prompt, statements, signature, premises, bindings, expressions = propositions(name, seed)
    findings = checked_truths(signature, premises, bindings, zip(statements, expressions, strict=True))
    expected = "FALSE" if negative_prompt else "TRUE"
    matches = [key for key, truth in findings.items() if truth == expected]
    if len(matches) != 1:
        raise ValueError("knowledge item does not have a unique answer")
    return stem, negative_prompt, statements, findings, matches[0]
