"""Strong Kleene logic over bounded, quantifier-free linear real arithmetic."""

from contextlib import contextmanager
from enum import StrEnum
from threading import local
from fractions import Fraction
import operator
from typing import Annotated, Literal

from pydantic import Field, model_validator
import z3

from ..models import ID, Model, Number

Unit = Literal["1", "V", "mV", "uA", "var", "mH", "A", "mA", "ohm", "H", "Hz", "W", "mW", "uF", "uC", "kOhm", "mWb", "ms", "cm", "m2", "pF", "pF-per-m", "T"]


class Truth(StrEnum):
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"
    TRUE = "TRUE"

    def negate(self):
        return {Truth.TRUE: Truth.FALSE, Truth.FALSE: Truth.TRUE}.get(self, Truth.UNKNOWN)

    def conjunction(self, other):
        order = (Truth.FALSE, Truth.UNKNOWN, Truth.TRUE)
        return order[min(order.index(self), order.index(other))]

    def disjunction(self, other):
        order = (Truth.FALSE, Truth.UNKNOWN, Truth.TRUE)
        return order[max(order.index(self), order.index(other))]


class Constant(Model):
    op: Literal["truth"]
    value: Literal["TRUE", "FALSE", "UNKNOWN"]


class Boolean(Model):
    op: Literal["bool"]
    name: ID


class Variable(Model):
    kind: Literal["variable"]
    name: ID


class Quantity(Model):
    kind: Literal["quantity"]
    value: Number
    unit: Unit


class Linear(Model):
    kind: Literal["linear"]
    unit: Unit
    terms: dict[ID, Number] = Field(min_length=1, max_length=32)
    offset: Number = "0"


Term = Annotated[Variable | Quantity | Linear, Field(discriminator="kind")]


class Compare(Model):
    op: Literal["eq", "ne", "lt", "le", "gt", "ge"]
    left: Term
    right: Term


class Not(Model):
    op: Literal["not"]
    argument: "Expression"


class Junction(Model):
    op: Literal["and", "or"]
    arguments: list["Expression"] = Field(min_length=2, max_length=16)


Expression = Annotated[Constant | Boolean | Compare | Not | Junction, Field(discriminator="op")]
Not.model_rebuild()
Junction.model_rebuild()


class Signature(Model):
    numbers: dict[ID, Unit] = Field(default_factory=dict, max_length=32)
    booleans: list[ID] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def distinct(self):
        if set(self.booleans) & self.numbers.keys() or len(set(self.booleans)) != len(self.booleans):
            raise ValueError("symbol declarations must be distinct")
        return self


class Bindings(Model):
    numbers: dict[ID, Number] = Field(default_factory=dict, max_length=32)
    booleans: dict[ID, bool] = Field(default_factory=dict, max_length=32)


class Result(Model):
    truth: Literal["TRUE", "FALSE", "UNKNOWN"] = "UNKNOWN"
    diagnostic: Literal["entailed", "refuted", "insufficient", "contradiction",
                        "timeout", "resource_limit", "unsupported"]
    witness: dict[str, str] | None = None
    counterexample: dict[str, str] | None = None


class ProofUnavailable(ValueError):
    """A proof did not settle the claim. Do not mistake this for FALSE.

    Only diagnostic categories cross this boundary, never a witness, a rule,
    a solver's raw reason or an option identifier.
    """
    def __init__(self, diagnostic, prefix=""):
        self.diagnostic = diagnostic if diagnostic in (
            "timeout", "resource_limit", "contradiction", "insufficient"
        ) else "unsupported"
        super().__init__(prefix + self.diagnostic)


def _term_unit(term, signature):
    if isinstance(term, Variable):
        return signature.numbers[term.name]
    if isinstance(term, Linear) and any(signature.numbers[name] != term.unit for name in term.terms):
        raise ValueError("linear terms must use the declared unit")
    return term.unit


def validate_expressions(signature, expressions):
    """Check scope, dimensional consistency and worst-case size before compilation."""
    pending = [(expression, 1) for expression in expressions]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        if count > 256 or depth > 16:
            raise ValueError("expression size or depth exceeds the verifier limit")
        if isinstance(node, Boolean) and node.name not in signature.booleans:
            raise ValueError(f"undeclared symbol: {node.name}")
        if isinstance(node, Compare):
            try:
                left = _term_unit(node.left, signature)
                right = _term_unit(node.right, signature)
            except KeyError as exc:
                raise ValueError(f"undeclared symbol: {exc.args[0]}") from None
            if left != right:
                raise ValueError("comparison requires matching units")
        if isinstance(node, Not):
            pending.append((node.argument, depth + 1))
        if isinstance(node, Junction):
            pending.extend((child, depth + 1) for child in node.arguments)


_arena = local()


@contextmanager
def isolated_proof_arena():
    """One synchronous synthetic candidate, one thread, no solver reuse.

    Reuse only the native AST allocation domain. Every claim still creates
    a fresh SolverFor, sets both cutoffs and checks every assumption. Never
    share constraints, truth results or the arena across candidate boundaries.
    """
    previous = getattr(_arena, "context", None)
    _arena.context = z3.Context()
    try:
        yield
    finally:
        _arena.context = previous


class _Solver:
    def __init__(self, signature, timeout_ms, resource_limit):
        self.context = getattr(_arena, "context", None) or z3.Context()
        self.numbers = {name: z3.Real(name, self.context) for name in signature.numbers}
        self.booleans = {name: z3.Bool(name, self.context) for name in signature.booleans}
        self.solver = z3.SolverFor("QF_LRA", ctx=self.context)
        self.solver.set(timeout=timeout_ms, rlimit=resource_limit)
        self.resource_limit = resource_limit

    def resource_ticks(self):
        stats = self.solver.statistics()
        return stats.get_key_value("rlimit count") if "rlimit count" in stats.keys() else 0

    def real(self, value):
        return z3.RealVal(str(Fraction(value)), self.context)

    def term(self, term):
        if isinstance(term, Variable):
            return self.numbers[term.name]
        if isinstance(term, Quantity):
            return self.real(term.value)
        return self.real(term.offset) + z3.Sum(
            [self.real(scale) * self.numbers[name] for name, scale in term.terms.items()]
        )

    def encode(self, node):
        """Encode separate true and false conditions. Both false represents UNKNOWN."""
        match node:
            case Constant(value=value):
                return (z3.BoolVal(value == "TRUE", self.context),
                        z3.BoolVal(value == "FALSE", self.context))
            case Boolean(name=name):
                result = self.booleans[name]
            case Compare(op=op, left=left, right=right):
                compare = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt,
                           "le": operator.le, "gt": operator.gt, "ge": operator.ge}
                result = compare[op](self.term(left), self.term(right))
            case Not(argument=argument):
                yes, no = self.encode(argument)
                return no, yes
            case Junction(op=op, arguments=arguments):
                yes, no = zip(*(self.encode(argument) for argument in arguments), strict=True)
                return (z3.And(*yes), z3.Or(*no)) if op == "and" else (z3.Or(*yes), z3.And(*no))
            case _:
                raise TypeError("unsupported AST")
        return result, z3.Not(result)

    def check(self, *assumptions):
        ticks_before = self.resource_ticks()
        status = self.solver.check(*assumptions)
        if status == z3.sat:
            model = self.solver.model()
            return {name: str(model.eval(symbol, model_completion=True))
                    for name, symbol in (self.numbers | self.booleans).items()}
        if status == z3.unsat:
            return None
        reason = self.solver.reason_unknown().lower()
        if "resource" in reason:
            raise _SolverStopped("resource_limit")
        if reason == "canceled":
            # Z3 4.16 reports both configured cutoffs as "canceled".
            spent = self.resource_ticks() - ticks_before
            raise _SolverStopped("resource_limit" if spent >= self.resource_limit else "timeout")
        if "timeout" in reason:
            raise _SolverStopped("timeout")
        raise _SolverStopped("unsupported")


class _SolverStopped(Exception):
    pass


def prove(signature, premises, claim, bindings=None, *, timeout_ms=250, resource_limit=100_000):
    """Prove true or false over all models, preserving K3 UNKNOWN and solver diagnostics."""
    if not (1 <= timeout_ms <= 1000 and 1 <= resource_limit <= 250_000):
        raise ValueError("solver budget out of range")
    validate_expressions(signature, [*premises, claim])
    solver = _Solver(signature, timeout_ms, resource_limit)
    bindings = bindings or Bindings()
    if bindings.numbers.keys() - solver.numbers.keys() or bindings.booleans.keys() - solver.booleans.keys():
        raise ValueError("binding for an undeclared symbol")
    solver.solver.add(*(solver.numbers[name] == solver.real(value)
                        for name, value in bindings.numbers.items()))
    solver.solver.add(*(solver.booleans[name] == value for name, value in bindings.booleans.items()))
    encoded = [solver.encode(premise) for premise in premises]
    definite = [yes for yes, _ in encoded]
    try:
        if solver.check(*definite) is None:
            possible = solver.check(*(z3.Not(no) for _, no in encoded))
            return Result(diagnostic="contradiction" if possible is None else "insufficient")
        yes, no = solver.encode(claim)
        if solver.check(*definite, z3.Not(yes)) is None:
            return Result(truth="TRUE", diagnostic="entailed")
        counterexample = solver.check(*definite, no)
        if solver.check(*definite, z3.Not(no)) is None:
            return Result(truth="FALSE", diagnostic="refuted", counterexample=counterexample)
        return Result(diagnostic="insufficient", witness=solver.check(*definite, yes),
                      counterexample=counterexample)
    except _SolverStopped as exc:
        return Result(diagnostic=exc.args[0])
