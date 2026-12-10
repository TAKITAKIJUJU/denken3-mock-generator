"""Convert the power extraction envelope to catalog-1 without trusting its claims."""

import re
import unicodedata

from .adapt import adapt_circuits, answer_list, category, literal_answer_code, occurrence, target_id, topic_name
from .schema import CatalogDocument, Finding

AUTHORING_ALIASES = {
    "core_knowledge_tested": "essential_knowledge",
    "required_thought_process": "solution_thought_process",
    "validity_conditions_and_constraints": "problem_validity_conditions",
    "modifiable_parameters": "modifiable_parameters",
    "physical_constraints_on_modification": "physical_constraints_on_modification",
    "typical_error_causes": "typical_wrong_answer_causes",
    "non_numerical_transformations": "non_numerical_transformation_methods",
    "reverse_problem_conversion": "reverse_calculation_feasibility",
    "topology_change_precautions": "structural_modification_notes",
    "structural_similarity_to_other_problems": "structural_similarity_to_other_problems",
}
KINDS = {"knowledge_evidence_verification": "knowledge", "numerical_computation": "numeric"}
ERA = re.compile(r"[HSR]\d{1,2}[上下]?")
SLOT = re.compile(r"問\s*([1-9]\d*)")
NUMBERED_CHOICE = re.compile(r"^\s*[（(]\s*([1-5])\s*[）)]\s*")
PUBLISHED_PART = re.compile(r"\(([ab])\)\s*\(([1-5])\)")
COMBINATION = re.compile(r"組(?:み)?合(?:わ)?せ(?:を|は|として|のうち|[。？?]|$)")
TRUE_DIRECTIVE = re.compile(r"正しい(?:もの|記述|説明|文|のは|のを|[。？?]|$)")
FALSE_DIRECTIVE = re.compile(
    r"(?:誤っている|誤った|正しくない)(?:もの|記述|説明|文|のは|のを|[。？?]|$)"
    r"|誤り(?:のある|を選|はどれ|の選択|[。？?]|$)"
)


def power_occurrence(raw, group, findings, index):
    path = f"occurrences/{index}"
    code = unicodedata.normalize("NFKC", raw["exam_year_code"]).strip()
    slot = SLOT.fullmatch(unicodedata.normalize("NFKC", raw.get("problem_slot", "")))
    label = raw.get("question_type")
    reported_group = category(label) if label else None
    if ERA.fullmatch(code) and slot and reported_group:
        code = f"{code}-{reported_group}{slot[1]}"
        findings.append(Finding(code="power_occurrence_code_reconstructed", path=path, blocking=False))
    result = occurrence({**raw, "raw_code": code}, group, findings, index)
    result["reported"] = raw
    if result.get("original_number") is not None and (
        slot and int(slot[1]) != result["original_number"]
        or reported_group and reported_group != result["category"]
    ):
        findings.append(Finding(code="power_occurrence_fields_disagree", path=path))
    return result


def by_target(rows):
    items = {target_id(row["target_id"]): row for row in rows}
    if len(items) != len(rows):
        raise ValueError("duplicate extraction target IDs")
    return items


def choice_pairs(rows):
    for index, row in enumerate(rows, 1):
        if isinstance(row, str):
            prefix = NUMBERED_CHOICE.match(row)
            yield (int(prefix[1]), row[prefix.end():]) if prefix else (index, row)
        else:
            yield row["choice_number"], row.get("text", row.get("choice_text"))


def published_answers(source):
    header = source.get("printed_answer_header")
    if header is not None:
        return {target_id(key): value for key, value in header.items()}
    text = unicodedata.normalize("NFKC", source.get("published_answer") or "").strip()
    single = re.fullmatch(r"\(([1-5])\)", text)
    if single:
        return {"main": int(single[1])}
    parts = re.split(r"\s*,\s*", text)
    paired = [PUBLISHED_PART.fullmatch(part) for part in parts]
    if all(paired) and len({match[1] for match in paired}) == len(parts):
        return {match[1]: int(match[2]) for match in paired}
    return {}


def knowledge_question(prompt, stem):
    for wording_source, wording in (("prompt", prompt), ("stem", stem)):
        wording = unicodedata.normalize("NFKC", wording or "")
        if any(marker in wording for marker in ("空欄", "空所", "穴埋め")):
            return dict(format="fill_blank", wording_source=wording_source)
        if COMBINATION.search(wording):
            return dict(format="combination", wording_source=wording_source)
        true_directive, false_directive = bool(TRUE_DIRECTIVE.search(wording)), bool(FALSE_DIRECTIVE.search(wording))
        if true_directive and false_directive:
            break
        if true_directive or false_directive:
            return dict(format="statement_selection", statement_polarity="true" if true_directive else "false",
                        wording_source=wording_source)
    return dict(format="undetermined")


def power_target(raw, original, printed, claim, stem, findings):
    tid = target_id(raw["target_id"])
    path = f"targets/{tid}"
    choices = list(choice_pairs(raw["choices"]))
    if not original:
        findings.append(Finding(code="source_choices_not_transcribed", path=path))
    elif list(choice_pairs(original)) != choices:
        findings.append(Finding(code="source_choice_text_disagrees", path=path))
    kind = KINDS.get(claim.get("verification_mode"), "unknown")
    rationales = claim.get("choice_rationales") or []
    by_number = {item["choice_number"]: item for item in rationales}
    if len(by_number) != len(rationales):
        raise ValueError("duplicate extraction choice rationale")
    computed = answer_list(claim.get("computed_choice"))
    if kind == "knowledge":
        findings.append(Finding(code="power_knowledge_claim_requires_review", path=path, blocking=False))
        selected = [number for number, item in by_number.items() if item["is_correct"] is True]
        if set(by_number) != {number for number, _ in choices} or set(selected) != set(computed):
            findings.append(Finding(code="power_knowledge_claim_inconsistent", path=path))
    answer_claims = [printed, raw.get("printed_answer_choice"), raw.get("book_stated_answer"),
                     raw.get("verified_choice"), raw.get("correct_choice"), claim.get("computed_choice")]
    if len({tuple(answer_list(value)) for value in answer_claims if value is not None}) > 1:
        findings.append(Finding(code="power_answer_claims_disagree", path=path))
    prompt = next((raw[key] for key in ("question_text", "sub_question_text", "question_prompt", "question_stem",
                                       "prompt_summary", "prompt") if raw.get(key)), None)
    choices_with_evidence = []
    for number, text in choices:
        reported = by_number.get(number, {})
        evidence = {key: reported[key] for key in ("key_principle_or_error", "conditions", "exceptions",
                                                    "correction_candidate", "references") if key in reported}
        choices_with_evidence.append(dict(
            number=number, text=text, rationale=reported.get("technical_basis"),
            answer_match=reported.get("is_correct"), knowledge_evidence=evidence or None,
        ))
    return dict(id=tid, prompt=prompt, kind=kind, printed_answer=answer_list(printed),
                suggested_answer=computed, formulas=answer_list(claim.get("formula_latex")),
                knowledge=knowledge_question(prompt, stem) if kind == "knowledge" else None,
                choices=choices_with_evidence)


def flag_coincident_endpoints(circuits, findings):
    for circuit in circuits:
        for field in ("elements", "components", "sources"):
            for index, element in enumerate(circuit["evidence"].get(field) or []):
                start = element.get("from_node")
                endpoints = [start, element.get("to_node")] if start else element.get("connected_nodes")
                if isinstance(endpoints, list) and len(endpoints) == 2 and endpoints[0] and endpoints[0] == endpoints[1]:
                    path = f"{circuit['name']}/{field}/{index}"
                    findings.append(Finding(code="power_circuit_coincident_endpoints", path=path))


def adapt_power_problem(row, reference_textbook):
    source, normalized = row["source_verbatim"], row["normalized"]
    group = category(source["question_type"])
    findings = []
    occurrences = [power_occurrence(raw, group, findings, i)
                   for i, raw in enumerate(normalized["exam_history"])]
    raw_claims = by_target(row["independent_calculation"]["answer_targets"])
    originals = by_target(source.get("answer_targets_verbatim", []))
    printed = published_answers(source)
    targets = []
    for raw in normalized["answer_targets"]:
        tid = target_id(raw["target_id"])
        role = "main" if group == "A" else tid.removeprefix(f"{target_id(source['problem_id'])}_")
        original = originals.get(tid, originals.get(role, {}))
        transcribed = original.get("choices_verbatim", source.get("choices_verbatim") if role == "main" else None)
        book_choice = source.get("book_answer_choice") if role == "main" else None
        book_choice = printed.get(tid, printed.get(role, original.get("book_stated_answer", book_choice)))
        targets.append(power_target(raw, transcribed, book_choice, raw_claims.get(tid, {}),
                                   source["problem_statement"] if role == "main" else None, findings))
    claims = [dict(raw, code_review=literal_answer_code(raw.get("python_code", raw.get("code"))))
              for raw in raw_claims.values()]
    domain = normalized["power_domain_metadata"]
    circuits = adapt_circuits(domain.get("structured_circuit_topology"))
    flag_coincident_endpoints(circuits, findings)
    analysis = row["ai_analysis"]
    generation = analysis["original_question_generation"]
    equipment = domain["equipment_and_components"]
    if reference_textbook is None:
        reference_textbook = analysis.get("textbook_cross_reference")
    return dict(local_id=source["problem_id"], category=group, problem_pages=source["pdf_pages"],
                source_verbatim=source, stem=source["problem_statement"], occurrences=occurrences,
                targets=targets, circuits=circuits, independent_calculation=claims,
                subject_fields={"kind": "power", "equipment": equipment,
                                "operating_conditions": domain.get("operating_conditions", [])},
                ai_analysis={"original_question_generation": {
                    key: generation.get(key, generation.get(alias)) for key, alias in AUTHORING_ALIASES.items()
                }, "extensions": {**analysis, "power_domain_metadata": domain,
                                  "reference_textbook": reference_textbook}},
                unconfirmed_items=row["unconfirmed_items"], findings=findings, input_trace=row)


def load_power_v3(raw):
    pdf = raw["source_pdf"]
    reference_textbook = raw.get("reference_textbook") or pdf.get("reference_textbook")
    problems = []
    for item in raw["problems"]:
        try:
            problems.append(adapt_power_problem(item, reference_textbook))
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            index = len(problems) + 1
            raise ValueError(f"power v3 problem at position {index}: {type(exc).__name__}") from exc
    return CatalogDocument.model_validate(dict(
        schema_version="catalog-1", subject="power", topic=topic_name(raw["chapter"]),
        source={"filename": pdf.get("filename", pdf.get("file_name")), "pdf_sha256": pdf.get("sha256"),
                "reported_pages": pdf["total_pages"], "input_version": "3"},
        problems=problems,
    ))
