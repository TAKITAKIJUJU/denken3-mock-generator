"""Bounded similarity features for editing and fixed candidate selection."""

from collections import Counter
from itertools import permutations, product
import re
import unicodedata

from ..models import duplicate_signature
from .generate import CONCEPTS, NUMERIC, method_for

NUMBERS = re.compile(r"\d+(?:\.\d+)?")
OPERATORS = re.compile(r"\\[a-z]+|[+\-^=]")


def text_features(text, *, mask=False):
    clean = "".join(unicodedata.normalize("NFKC", text).casefold().split())
    return NUMBERS.sub("#", clean) if mask else clean


def grams(text):
    return {text[i:i+3] for i in range(max(1, len(text)-2))} if text else set()


def lexical_similarity(left, right, *, mask=False):
    a, b = (grams(text_features(text, mask=mask)) for text in (left, right))
    return len(a & b)/len(a | b) if a or b else 0.0


def _pin_role(item, component):
    # Measurement terminals and source polarity must survive relabeling.
    metrics = tuple(sorted(part.metric or part.id for part in item.parts if part.measurement == component.id))
    return component.kind, metrics


def circuit_match(left, right):
    a, b = left.circuit, right.circuit
    if a is None or b is None:
        # Schematics generated directly from a trusted template carry its topology contract.
        models = [NUMERIC.get(item.recipe) for item in (left, right)]
        return bool(a is b is None and all(model and model.figure for model in models) and models[0].figure == models[1].figure)
    if a.voltage_basis != b.voltage_basis or len(a.layout) != len(b.layout):
        return False

    def classes(item, circuit):
        result = {}
        for node in circuit.layout:
            incidents = Counter((role, pin) for edge in circuit.components
                                for pin, terminal in enumerate((edge.plus, edge.minus))
                                if terminal == node for role in [_pin_role(item, edge)])
            key = node == circuit.ground, frozenset(incidents.items())
            result.setdefault(key, []).append(node)
        return result

    groups, targets = classes(left, a), classes(right, b)
    if groups.keys() != targets.keys() or any(len(group) != len(targets[key]) for key, group in groups.items()):
        return False
    dest = {(_pin_role(right, edge), edge.plus, edge.minus) for edge in b.components}
    origin = [(node, key) for key, group in groups.items() for node in group]
    for combination in product(*(permutations(targets[key]) for key in groups)):
        mapping = {entry[0]: terminal for entry, terminal in zip(origin, (n for p in combination for n in p), strict=True)}
        if {(_pin_role(left, edge), mapping[edge.plus], mapping[edge.minus]) for edge in a.components} == dest:
            return True
    return False


def compare(left, right):
    raw = lexical_similarity(left.stem, right.stem)
    masked = lexical_similarity(left.stem, right.stem, mask=True)
    topology = bool(circuit_match(left, right))
    method = method_for(left.recipe) == method_for(right.recipe) if all(
        item.recipe in NUMERIC or item.recipe in CONCEPTS for item in (left, right)
    ) else left.objective == right.objective
    same_targets = [p.id for p in left.parts] == [p.id for p in right.parts]
    concepts = left.topic == right.topic
    ops = [set(OPERATORS.findall(" ".join(p.formula for p in NUMERIC[item.recipe].parts)))
           if item.recipe in NUMERIC else set() for item in (left, right)]
    formula_overlap = len(ops[0] & ops[1]) / len(ops[0] | ops[1]) if any(ops) else 0.0
    if duplicate_signature(left) == duplicate_signature(right):
        label = "exact"
    elif left.family == right.family or (method and same_targets and (topology or masked >= 0.83)):
        label = "variant"
    elif concepts and (topology or masked >= 0.70 or method):
        label = "review"
    else:
        label = "distinct"
    return {"class": label, "text": round(raw, 4), "masked_text": round(masked, 4), "topology": topology,
            "formula_overlap": round(formula_overlap, 4), "knowledge_domain": concepts,
            "thinking_path": method, "same_targets": same_targets}
