"""Inspect external option declarations without evaluating their Python."""

import ast
from decimal import Decimal
import re
import unicodedata

NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?")


class CanonicalNumbers(ast.NodeTransformer):
    def visit_Constant(self, node):
        if type(node.value) is float and node.value.is_integer():
            return ast.Constant(value=int(node.value))
        return node


def option_numbers(text):
    return [Decimal(value.replace(",", "")) for value in NUMBER.findall(unicodedata.normalize("NFKC", text))]


def numeric_format(choices, polarity):
    reported = [choice.get("numeric_value") for choice in choices]
    if all(type(value) in (int, float) for value in reported) and len(set(reported)) == len(choices):
        return "scalar"
    if all(re.search(r"sqrt\(|√", option["text"]) for option in choices):
        return "expression"
    if all(len(option_numbers(option["text"])) >= 2 for option in choices):
        return "multiple_values"
    if polarity == "combination_match" or all(value is not None for value in reported):
        return "combination"
    return "unresolved"


def number_literal(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = number_literal(node.operand)
        if value is not None:
            return -value if isinstance(node.op, ast.USub) else value
    return None


def option_entries(node):
    if isinstance(node, ast.Dict):
        if not all(isinstance(key, ast.Constant) and type(key.value) is int for key in node.keys):
            return []
        return [(key.value, value) for key, value in zip(node.keys, node.values, strict=True)]
    if isinstance(node, (ast.List, ast.Tuple)):
        return list(enumerate(node.elts, 1))
    return []


def math_structure(text):
    text = re.sub(r"\bmath\.(sqrt|pi)\b", r"\1", unicodedata.normalize("NFKC", text)).replace("^", "**")
    try:
        canonical = CanonicalNumbers().visit(ast.parse(text.strip(), mode="eval"))
        return ast.dump(canonical, include_attributes=False)
    except (SyntaxError, ValueError, RecursionError):
        return None


def option_match(value, choice, expression_table):
    shown = choice["text"]
    if expression_table:
        expression = math_structure(shown)
        return None if expression is None else math_structure(ast.unparse(value)) == expression
    shown_numbers = option_numbers(shown)
    if isinstance(value, ast.Tuple) and len(value.elts) >= 3:
        number, label, *components = value.elts
        measures = [number_literal(node) for node in components]
        if number_literal(number) is None or not isinstance(label, ast.Constant) or not isinstance(label.value, str):
            return None
        category = {"AC": "交流", "DC": "直流"}.get(label.value, label.value)
        if any(measure is None for measure in measures):
            return None
        return number_literal(number) == choice["number"] and category in shown and measures == shown_numbers
    expected = number_literal(value)
    return None if expected is None else shown_numbers == [expected]


def compare_code_options(code, choices):
    """Compare identified option tables with displayed text and numbering."""
    if not isinstance(code, str) or len(code) > 25000:
        return []
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return []
    by_number = {choice["number"]: choice for choice in choices}
    comparisons = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for variable in node.targets:
            if not isinstance(variable, ast.Name) or variable.id not in {"choices", "eval_choices"}:
                continue
            entries = option_entries(node.value)
            if not entries:
                status = "unresolved"
            elif len(entries) != len(by_number) or {n for n, _ in entries} != by_number.keys():
                status = "different"
            else:
                try:
                    matches = [option_match(value, by_number[n], variable.id == "eval_choices")
                               for n, value in entries]
                except RecursionError:
                    matches = [None]
                status = "different" if False in matches else "unresolved" if None in matches else "matched"
            comparisons.append({"variable": variable.id, "status": status})
    return comparisons
