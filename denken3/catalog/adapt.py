"""Read structured extracts as data. Adapters preserve claims without approving them."""

import ast
import json
import re
import unicodedata

from pydantic import TypeAdapter

from ..sources import CODE
from .schema import CatalogDocument, Finding, SubjectFields

SUBJECTS = {"理論": "theory", "電力": "power", "法規": "law",
            "theory": "theory", "power": "power", "law": "law"}
HISTORY_KEYS = {"raw_code", "era_year", "western_year", "exam_session", "question_type",
                "original_question_number", "is_reappearance", "reappearance_equivalence_status"}
OUTPUT_KEYS = {"answer", "answer_number", "matched", "matched_choice", "matched_choices", "choice",
               "closest_choice", "correct_choice", "incorrect_choice", "false_choice", "computed_choice",
               "recommended_choice_number", "correct_option"}
CODE_PARTS = re.compile(r"([HSR])(\d{1,2})([上下]?)-([AB])(\d{1,2})(?:-([ab]))?")
NODE_FIELDS = {"from_node", "to_node", "positive_node", "negative_node", "reference_node",
               "ground_node", "start_node", "end_node", "connected_nodes", "between_nodes",
               "terminal_nodes", "terminal_map", "node_id"}
AUTHORING_FIELDS = (
    "core_knowledge_tested", "required_thought_process", "validity_conditions_and_constraints",
    "modifiable_parameters", "physical_constraints_on_modification", "typical_error_causes",
    "non_numerical_transformations", "reverse_problem_conversion", "topology_change_precautions",
    "structural_similarity_to_other_problems",
)


def strict_loads(data):
    def pairs(values):
        obj = dict(values)
        if len(obj) != len(values):
            raise ValueError("duplicate JSON key")
        return obj

    def invalid(value):
        raise ValueError(f"non-finite JSON number: {value}")

    obj = json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)
    if not isinstance(obj, dict):
        raise ValueError("JSON root must be an object")
    # Reject overflow accepted by the standard number parser, too.
    json.dumps(obj, allow_nan=False)
    return obj


def category(value):
    if value in ("A", "A問題", "Ａ問題"):
        return "A"
    if value in ("B", "B問題", "Ｂ問題"):
        return "B"
    raise ValueError("unknown question category")


def answer_list(value):
    return [] if value is None else value if isinstance(value, list) else [value]


def target_id(value):
    return str(value).strip().lower().removeprefix("(").removesuffix(")")


def topic_name(value):
    return re.sub(r"^Chapter\s*[0-9]+\s*", "", value, flags=re.IGNORECASE).strip()


def occurrence(raw, fallback_category, findings, position):
    if isinstance(raw, str):
        raw = {"raw_code": raw}
    code = raw.get("raw_code") or raw.get("exam_code") or raw.get("code")
    source_year = raw.get("western_year", raw.get("year_western"))
    if code is None:
        year = raw.get("year_code")
        term = raw.get("session", raw.get("term"))
        if year and raw.get("question_number"):
            period = ("上" if term and "上" in term else "下" if term and "下" in term else "")
            if str(year).endswith(("上", "下")):
                period = ""
            code = f"{year}{period}-{category(raw.get('category', fallback_category))}{raw['question_number']}"
    if not isinstance(code, str) or not code.strip():
        raise ValueError("missing occurrence code and reconstructable fields")
    code = re.sub(r"\s+", "", unicodedata.normalize("NFKC", code)).translate(str.maketrans("−‐–", "---"))
    fields = dict(code=code, reported=raw)
    match = CODE_PARTS.fullmatch(code)
    path = f"occurrences/{position}"
    if not CODE.fullmatch(code) or match is None:
        findings.append(Finding(code="occurrence_code_unparsed", path=path))
        return fields
    era, year, period, group, number, part = match.groups()
    western = {"H": 1988, "S": 1925, "R": 2018}[era] + int(year)
    label = raw.get("exam_session", raw.get("term", raw.get("session"))) or ""
    session = {"上": "first", "下": "second"}.get(period)
    if not session:
        session = ("first" if "上期" in label else "second" if "下期" in label else
                   "annual" if era != "R" or western <= 2021 or "通年" in label or "年1回" in label else "unknown")
    if source_year not in (None, western):
        code_issue = ("occurrence_year_basis_ambiguous" if session == "second" and source_year == western + 1
                      else "occurrence_field_conflict")
        findings.append(Finding(code=code_issue, path=path))
    if group != fallback_category:
        findings.append(Finding(code="occurrence_category_disagrees", path=path))
    fields.update(year=western, session=session, category=group, original_number=int(number), part=part)
    return fields


def literal_answer_code(code):
    """Detect direct answer literals and simple literal aliases. Never imports or runs extracts."""
    if not isinstance(code, str) or not code.strip():
        return "missing"
    if len(code) > 25000:
        return "unparsed"
    code = re.sub(r"\A\s*```(?:python|py)?\s*\n|\n```\s*\Z", "", code.strip())
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return "unparsed"
    aliases = {}
    assignments = [n for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.AnnAssign))]
    for n in assignments:
        names = n.targets if isinstance(n, ast.Assign) else [n.target]
        for name in names:
            if isinstance(name, ast.Name):
                aliases.setdefault(name.id, []).append(n.value)

    def is_literal(node):
        if isinstance(node, ast.Name) and len(values := aliases.get(node.id, [])) == 1:
            node = values[0]
        return (isinstance(node, ast.Constant) and type(node.value) is int and 1 <= node.value <= 5
                or isinstance(node, (ast.List, ast.Tuple)) and bool(node.elts)
                and all(isinstance(e, ast.Constant) and type(e.value) is int and 1 <= e.value <= 5
                        for e in node.elts))

    for n in ast.walk(tree):
        if isinstance(n, ast.Dict) and any(
            isinstance(k, ast.Constant) and k.value in OUTPUT_KEYS and is_literal(v)
            for k, v in zip(n.keys, n.values, strict=True)
        ):
            return "literal_choice"
        if isinstance(n, ast.Name) and n.id in OUTPUT_KEYS and len(values := aliases.get(n.id, [])) == 1:
            if is_literal(values[0]):
                return "literal_choice"
        if isinstance(n, ast.Return) and is_literal(n.value):
            return "literal_choice"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print":
            if len(n.args) == 1 and is_literal(n.args[0]):
                return "literal_choice"
    return "untrusted"


def circuit_blocks(topology):
    if not topology:
        return []
    if isinstance(topology, list):
        return [("original", x) for x in topology if isinstance(x, dict)]
    result = []
    for names, role in ((("original_circuit", "original", "problem_circuit"), "original"),
                        (("equivalent_circuit", "equivalent", "equivalent_circuits"), "equivalent"),
                        (("additional_circuits",), "additional")):
        for name in names:
            if name in topology:
                value = topology[name]
                if value:
                    result.extend((role, c) for c in (value if isinstance(value, list) else [value]))
                break
    if not result and "nodes" in topology:
        role = "additional" if topology.get("diagram_role") == "answer_diagram_only" else "original"
        result.append((role, topology))
    return result


def node_references(obj, path=""):
    if isinstance(obj, dict):
        for key, val in obj.items():
            new_path = f"{path}/{key}"
            if key == "nodes":
                continue
            if key in NODE_FIELDS:
                values = (val.items() if isinstance(val, dict) else enumerate(val)
                          if isinstance(val, list) else [(None, val)])
                for index, item in values:
                    if isinstance(item, str) and item.strip():
                        yield {"path": new_path if index is None else f"{new_path}/{index}", "reported_node": item}
                    elif isinstance(item, dict):
                        yield from node_references(item, new_path)
            elif isinstance(val, (list, dict)):
                yield from node_references(val, new_path)
    elif isinstance(obj, list):
        for i, val in enumerate(obj):
            yield from node_references(val, f"{path}/{i}")


def adapt_circuits(layout):
    circuits = []
    for i, (role, raw) in enumerate(circuit_blocks(layout), 1):
        if not isinstance(raw, dict):
            raise ValueError("circuit must be an object")
        nodes = [node.get("node_id", node.get("id")) if isinstance(node, dict) else node
                 for node in raw.get("nodes", [])]
        circuits.append(dict(role=role, name=f"{role}-{i}", nodes=nodes,
                             references=list(node_references(raw)), evidence=raw))
    return circuits


def target(raw, verbatim_by_id, index):
    tid = target_id(raw.get("target_id", raw.get("id", "main" if index == 0 else f"part-{index+1}")))
    verbatim = verbatim_by_id.get(tid, {})
    items = raw.get("choices", verbatim.get("choices"))
    if not isinstance(items, list):
        raise ValueError("missing choices list")
    formulas = raw.get("formulas_used_latex", raw.get("formulas", [])) or []
    return dict(id=tid, prompt=raw.get("question_text") or raw.get("prompt") or verbatim.get("question_text"),
                kind=raw.get("kind", "unknown"),
                choices=[{"number": c.get("number", c.get("choice_number")), "text": c["text"],
                          "quantity": c.get("quantity"), "unit": c.get("unit"),
                          "rationale": c.get("rationale"), "truth": c.get("truth")} if isinstance(c, dict) else {"number": i, "text": c}
                         for i, c in enumerate(items, 1)],
                printed_answer=answer_list(raw.get("printed_answer_header_choice", verbatim.get("printed_answer_header_choice"))),
                explanation_answer=answer_list(raw.get("printed_solution_derived_choice", verbatim.get("printed_solution_derived_choice"))),
                suggested_answer=answer_list(raw.get("recommended_choice_number", raw.get("computed_choice"))),
                formulas=[formulas] if isinstance(formulas, str) else formulas,
                solution=raw.get("solution_structure"), pages=raw.get("formula_source_pdf_pages") or [])


def adapt_problem(row, subject, version):
    source = row["source_verbatim"]
    norm = row["normalized"]
    group = category(row.get("question_category", norm.get("question_type")))
    pages = row["source_pdf_pages"]
    findings = []
    histories = norm.get("exam_history", norm.get("exam_occurrences"))
    if histories is None:
        raise ValueError("missing occurrence array")
    occurrences = [occurrence(r, group, findings, i) for i, r in enumerate(histories)]
    if not occurrences:
        findings.append(Finding(code="missing_occurrence", path="occurrences"))
    originals = source.get("answer_targets_verbatim", source.get("answer_targets", []))
    by_id = {target_id(t.get("target_id", t.get("id", "main"))): t for t in originals}
    targets = norm.get("answer_targets", norm.get("subquestions"))
    if targets is None and version == "2":
        targets = originals
    if not isinstance(targets, list) or not targets:
        raise ValueError("missing answer_targets")
    converted = [target(v, by_id, i) for i, v in enumerate(targets)]
    if version == "2":
        for selection in converted:
            tid = selection["id"]
            transcribed = by_id.get(tid, {}).get("choices")
            if transcribed is not None:
                original_choices = target({"target_id": tid, "choices": transcribed}, by_id, 0)["choices"]
                if [(c["number"], c["text"]) for c in original_choices] != [
                    (c["number"], c["text"]) for c in selection["choices"]
                ]:
                    findings.append(Finding(code="source_choice_text_disagrees", path=f"targets/{tid}"))
    layout = norm.get("structured_circuit_topology", norm.get("circuit_topology", norm.get("circuits")))
    circuits = adapt_circuits(layout)
    raw_calc = row.get("independent_calculation") or {}
    calculations = raw_calc if isinstance(raw_calc, list) else raw_calc.get("targets", [])
    claims = [dict(x, code_review=literal_answer_code(x.get("python_code", x.get("code"))))
              for x in calculations]
    if version == "2":
        findings.extend(Finding(code="external_calculation_summary_only", path=f"independent_calculation/{i}")
                        for i, claim in enumerate(claims) if claim["code_review"] == "missing")
    conditions = []
    reported_conditions = norm.get("conditions_and_parameters", norm.get("conditions", [])) or []
    if isinstance(reported_conditions, dict):
        reported_conditions = [dict(symbol=key, value=value) for key, value in reported_conditions.items()]
    for item in reported_conditions:
        conditions.append(dict(symbol=item["symbol"], meaning=item.get("meaning", item.get("description")),
                               value=item.get("numeric_value", item.get("value")),
                               exact_expression=item.get("exact_expression"), unit=item.get("unit")))
    raw_analysis = row.get("ai_analysis") or {}
    analysis = {}
    for key in ("themes", "prerequisite_knowledge", "structural_features"):
        val = raw_analysis.get(key)
        if isinstance(val, list) and all(isinstance(x, str) for x in val):
            analysis[key] = val
    generation = raw_analysis.get("original_question_generation")
    if isinstance(generation, dict):
        analysis["original_question_generation"] = {key: generation[key] for key in AUTHORING_FIELDS if key in generation}
    analysis["extensions"] = {k: v for k, v in raw_analysis.items() if k not in analysis}
    subject_fields = TypeAdapter(SubjectFields).validate_json(
        json.dumps({"kind": subject, **(norm.get("subject_fields") or {})}))
    return dict(local_id=row["problem_id"], category=group, problem_pages=pages["problem"],
                answer_pages=pages.get("answer", []), source_verbatim=source,
                stem=source.get("problem_statement", norm.get("problem_statement", "")),
                occurrences=occurrences, targets=converted, conditions=conditions, circuits=circuits,
                independent_calculation=claims, ai_analysis=analysis,
                unconfirmed_items=row.get("unconfirmed_items") or [],
                subject_fields=subject_fields,
                findings=findings, input_trace=row)


def load_document(raw):
    if raw.get("schema_version") == "catalog-1":
        doc = CatalogDocument.model_validate_json(json.dumps(raw, ensure_ascii=False))
        if doc.source.pdf_hash_verified:
            raise ValueError("local PDF verification cannot be declared by imported data")
        if doc.subject == "power" and doc.source.input_version == "3" and any(
            isinstance(p.input_trace.get("independent_calculation"), dict)
            and "answer_targets" in p.input_trace["independent_calculation"]
            and t.kind == "knowledge" and t.knowledge is None and any(c.truth is not None for c in t.choices)
            for p in doc.problems for t in p.targets
        ):
            raise ValueError("legacy power choice truth may represent answer matching; reimport the original v3 extract")
        return doc
    if "metadata" not in raw and str(raw.get("schema_version")).split(".")[0] == "3":
        subject = SUBJECTS.get(raw.get("subject"))
        if subject == "law":
            from .law_v3 import load_law_v3

            return load_law_v3(raw)
        if subject == "power":
            from .power_v3 import load_power_v3

            return load_power_v3(raw)
    meta = raw["metadata"]
    version = str(meta["schema_version"]).split(".")[0]
    if version not in {"2", "3"}:
        raise ValueError("unsupported extraction schema version")
    subject = SUBJECTS.get(meta["subject"])
    if subject is None:
        raise ValueError("supported subjects: theory, power, law")
    src = dict(filename=meta["source_pdf"], pdf_sha256=meta.get("source_pdf_sha256"),
               reported_pages=meta.get("total_pdf_pages", meta.get("total_pages")), input_version=version)
    items = []
    for page in raw["problems"]:
        try:
            items.append(adapt_problem(page, subject, version))
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            raise ValueError(f"problem {page.get('problem_id', '?')}: {type(exc).__name__}") from exc
    return CatalogDocument.model_validate({"schema_version": "catalog-1", "subject": subject,
        "topic": topic_name(meta.get("chapter", meta.get("document_title"))), "source": src, "problems": items})
