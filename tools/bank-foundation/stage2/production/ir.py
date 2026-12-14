"""Closed, versioned extension of contracts.bank_ir. No text expression evaluator."""
from __future__ import annotations

from functools import lru_cache
import re
from types import UnionType
from typing import Literal, TypedDict, get_args, get_origin, get_type_hints, is_typeddict

from contracts.bank_ir import canonical, day, digest, field, need

Route = Literal["source", "recipe", "blueprint", "direct_ai", "knowledge_graph"]
Role = Literal["solver", "diagram", "similarity", "difficulty", "logic", "audit"]
Status = Literal["PASS", "FAIL", "HOLD", "UNSUPPORTED", "ERROR", "TIMEOUT"]
Observation = Literal["R0", "R1", "R2", "N", "U"]


class Quantity(TypedDict):
    symbol: str
    unit: str
    value: str | None  # exact decimal, None is unknown


class Variable(TypedDict):
    ref: str


class Constant(TypedDict):
    decimal: str


class Binary(TypedDict):
    op: Literal["add", "sub", "mul", "div"]
    left: Expression
    right: Expression


Expression = Variable | Constant | Binary


class Constraint(TypedDict):
    lhs: Expression
    relation: Literal["eq", "lt", "gt", "le", "ge"]
    rhs: Expression


class Terminal(TypedDict):
    id: str
    net: str
    role: str


class Element(TypedDict):
    id: str
    kind: str
    terminals: list[Terminal]
    quantity: str | None


class Incidence(TypedDict):
    terminal: str
    role: str


class Relation(TypedDict):
    id: str
    kind: Literal["mutual", "control", "measurement", "phase"]
    ports: list[Incidence]
    coefficient: str | None


class Circuit(TypedDict):
    nets: list[str]
    elements: list[Element]
    relations: list[Relation]


class Span(TypedDict):
    source_sha256: str
    start: int  # UTF-8 byte offsets [start, end)
    end: int


class Fact(TypedDict):
    proposition: str
    conditions: list[str]
    exceptions: list[str]
    evidence: list[Span]


class Similarity(TypedDict):
    peer_sha256: str
    kind: Literal["duplicate", "numeric_substitution", "shared_structure_other_skill",
                  "independent", "unknown"]
    method: Literal["unassessed", "retrieval", "review"]
    evidence_sha256: str | None


class Source(TypedDict):
    original_sha256: str
    rights_sha256: str
    key_basis_sha256: str
    reference_day: str


class Lineage(TypedDict):
    route: Route
    engine: str
    recipe_sha256: str
    source: Source | None


class Draft(TypedDict):
    schema: Literal["production-ir/2"]
    admission: Literal["HOLD"]
    observed: Observation  # empirical target; not the material's assigned category
    observation_sha256: str | None
    lineage: Lineage
    unknowns: list[str]
    method: str | None
    quantities: list[Quantity]
    constraints: list[Constraint]
    circuit: Circuit | None
    depends_on: list[list[int]]  # zero-based part indices
    facts: list[Fact]
    similarities: list[Similarity]


# The verifier receives only these displayed fields; not the production IR.
class VisibleChoice(TypedDict):
    text: str
    cells: list[str]
    math: str


class VisiblePart(TypedDict):
    number: str
    points: int
    prompt: str
    columns: list[str]
    choices: list[VisibleChoice]


class Visible(TypedDict):
    number: str
    stem: str
    figure: str
    parts: list[VisiblePart]


class Teaching(TypedDict):
    solution_figure: str
    lines_by_part: list[list[str]]


class Engine(TypedDict):
    role: Role
    name: str
    version: str
    code_sha256: str


class Outcome(TypedDict):
    role: Role
    status: Status
    output_sha256: str | None


class Record(TypedDict):
    schema: Literal["production-evidence/2"]
    admission: Literal["HOLD"]
    job: str
    environment_sha256: str
    blind_sha256: str | None
    engines: list[Engine]
    outcomes: list[Outcome]
    status: Status


EvidencePurpose = Literal[
    "source_original",
    "source_rights",
    "source_key_basis",
    "observation",
    "fact_source",
    "similarity_review",
    "verifier_output",
]


class EvidenceClaim(TypedDict):
    schema: Literal["production-claim/1"]
    admission: Literal["HOLD"]
    purpose: EvidencePurpose
    subject: Literal["theory", "power", "law"]
    target_sha256: str
    peer_sha256: str | None
    reference_day: str | None
    rules_sha256: str | None
    content_sha256: str


class StrictPolicy(TypedDict):
    """Out-of-band local intake pin. Dates not applicable MUST be explicit null."""
    schema: Literal["production-strict-policy/1"]
    admission: Literal["HOLD"]
    subject: Literal["theory", "power", "law"]
    packet_sha256: str
    descriptor_sha256: str
    draft_sha256: str
    rules_sha256: str
    rules_version: str
    reference_day: str | None
    checker_sha256: str
    environment_sha256: str
    valid_from: int
    expires_at: int


class RoleAttestation(TypedDict):
    schema: Literal["production-role-evidence/1"]
    admission: Literal["HOLD"]
    purpose: Literal["verifier_output"]
    role: Role
    job: str
    input_sha256: str
    packet_sha256: str
    descriptor_sha256: str
    rules_sha256: str
    blind_sha256: str
    environment_sha256: str
    engine: Engine
    status: Status
    payload_sha256: str


@lru_cache(maxsize=None)
def members(cls):
    # Hints originate in this module, never from an engine payload.
    return get_type_hints(cls)


def _branch(tp):
    if get_origin(tp) is list:
        return list
    if is_typeddict(tp):
        return dict
    return tp


def typed(x, tp, depth=0):
    """Exact builtin types only; no implicit str/int/bool conversions."""
    need(depth <= 24, "depth")
    if is_typeddict(tp):
        keys = members(tp)
        need(type(x) is dict and x.keys() == keys.keys(), "keys")
        for key, tag in keys.items():
            typed(x[key], tag, depth+1)
    elif get_origin(tp) is UnionType:
        match = [t for t in get_args(tp) if _branch(t) is type(x) and
                 (not is_typeddict(t) or x.keys() == members(t).keys())]
        need(len(match) == 1, "variant")
        typed(x, match[0], depth+1)
    elif get_origin(tp) is Literal:
        need(type(x) is str and x in get_args(tp), "enum")
    elif get_origin(tp) is list:
        need(type(x) is list and len(x) <= 512, "list")
        for value in x:
            typed(value, get_args(tp)[0], depth+1)
    else:
        need(type(x) is tp, "type")


def schema():
    """Generate shape schema; semantic checks and range limits still require validate()."""
    definitions = {}

    def describe(t):
        if is_typeddict(t):
            name = t.__name__
            if name not in definitions:
                definitions[name] = {}
                props = {k: describe(v) for k, v in members(t).items()}
                definitions[name] = {"type": "object", "required": list(props),
                                      "properties": props, "additionalProperties": False}
            return {"$ref": "#/$defs/" + name}
        if get_origin(t) is Literal:
            return {"enum": list(get_args(t))}
        if get_origin(t) is UnionType:
            return {"oneOf": [describe(arg) for arg in get_args(t)]}
        if get_origin(t) is list:
            return {"type": "array", "maxItems": 512, "items": describe(get_args(t)[0])}
        return {"type": {str: "string", int: "integer", type(None): "null"}[t]}

    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "oneOf": [describe(t) for t in (
                Draft, Visible, Teaching, Record, EvidenceClaim, RoleAttestation, StrictPolicy)],
            "$defs": definitions}


def _names(names):
    need(all(field(n) for n in names) and len(names) == len(set(names)), "names")
    return set(names)


def _decimal(value):
    need(re.fullmatch(r"-?(0|[1-9][0-9]{0,15})(\.[0-9]{1,12})?", value), "decimal")


def _expr(e, symbols, depth=0):
    need(depth <= 8, "expression_depth")
    if "ref" in e:
        need(e["ref"] in symbols, "symbol")
    elif "decimal" in e:
        _decimal(e["decimal"])
    else:
        _expr(e["left"], symbols, depth+1)
        _expr(e["right"], symbols, depth+1)


def _circuit(c: Circuit, symbols):
    nets = _names(c["nets"])
    elements = c["elements"]
    relations = c["relations"]
    need(elements and nets, "empty_circuit")
    terms = [p for e in elements for p in e["terminals"]]
    ports = _names([p["id"] for p in terms])
    _names([e["id"] for e in elements])
    _names([r["id"] for r in relations])
    for e in elements:
        need(field(e["kind"]) and len(e["terminals"]) >= 2
             and (e["quantity"] is None or e["quantity"] in symbols), "element")
    for p in terms:
        need(p["net"] in nets and field(p["role"]), "terminal")
    for r in relations:
        need(len(r["ports"]) >= 2 and (r["coefficient"] is None or r["coefficient"] in symbols)
             and all(link["terminal"] in ports and field(link["role"]) for link in r["ports"]),
             "relation")
        _names([link["role"] for link in r["ports"]])


def validate(d: Draft, ir: dict):
    """Validate companion for a previously bound packet. Does not solve or classify."""
    typed(d, Draft)
    need(d["observed"] == "U" or d["observation_sha256"] is not None, "missing_observation")
    if d["observation_sha256"] is not None:
        digest(d["observation_sha256"])
    lineage = d["lineage"]
    digest(lineage["recipe_sha256"])
    need(lineage["engine"] == ir["producer"], "producer")
    src = lineage["source"]
    if lineage["route"] == "source" or ir["category"] != "N":
        need(src is not None, "source_evidence")
    if src:
        for k in ("original_sha256", "rights_sha256", "key_basis_sha256"):
            digest(src[k])
        need(day(src["reference_day"]) and (not ir["reference_day"] or
             src["reference_day"] == ir["reference_day"]), "reference_day")
    need(lineage["route"] != "source" or ir["category"] == "R0", "not_source")
    deps = d["depends_on"]
    need(len(deps) == len(ir["slot"]["points"]), "part_count")
    for i, refs in enumerate(deps):
        need(len(refs) == len(set(refs)) and all(0 <= j < i for j in refs), "dependency")
    quantities = d["quantities"]
    symbols = _names([q["symbol"] for q in quantities])
    for q in quantities:
        need(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", q["symbol"]) and field(q["unit"]), "quantity")
        if q["value"] is not None:
            _decimal(q["value"])
    _names(d["unknowns"])
    need(d["method"] is None or field(d["method"]), "method")
    for c in d["constraints"]:
        _expr(c["lhs"], symbols)
        _expr(c["rhs"], symbols)
    if d["circuit"] is not None:
        _circuit(d["circuit"], symbols)
    if lineage["route"] == "knowledge_graph":
        need(d["facts"], "missing_facts")
    for fact in d["facts"]:
        need(field(fact["proposition"]) and fact["evidence"]
             and all(field(t) for t in fact["conditions"]+fact["exceptions"]), "fact")
        for span in fact["evidence"]:
            digest(span["source_sha256"])
            need(0 <= span["start"] < span["end"], "span")
    _names([m["peer_sha256"] for m in d["similarities"]])
    for match in d["similarities"]:
        digest(match["peer_sha256"])
        need(match["peer_sha256"] != ir["packet_sha256"], "self_peer")
        if match["method"] != "review":
            need(match["kind"] == "unknown", "unreviewed_similarity")
        if match["method"] != "unassessed":
            digest(match["evidence_sha256"])
        elif match["evidence_sha256"] is not None:
            digest(match["evidence_sha256"])


if __name__ == "__main__":
    print(canonical(schema()).decode())
