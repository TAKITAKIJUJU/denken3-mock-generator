"""Normalize law v3 extraction claims for editorial use."""

from hashlib import sha256
import re
import unicodedata

from .adapt import adapt_circuits, answer_list, category, literal_answer_code, occurrence, target_id
from .law_options import compare_code_options, numeric_format
from .power_v3 import AUTHORING_ALIASES, by_target
from .schema import CatalogDocument, Finding

KNOWLEDGE_DIRECTIVES = {
    "select_correct": ("statement_selection", "true"),
    "select_incorrect": ("statement_selection", "false"),
    "fill_in_blanks": ("fill_blank", None),
    "combination_match": ("combination", None),
    "diagram_match": ("diagram_selection", None),
}
NOT_APPLICABLE = ("該当なし", "法令条文直接適用なし")
PRINTED_NUMBER = re.compile(r"(?:答え\s*)?(?:\([ab]\)\s*-\s*)?\(([1-5])\)")
PRINTED_PART = re.compile(r"\(([ab])\)\s*-\s*\(([1-5])\)")


def verify_law_manifest(manifest, inputs):
    """Compare the supplied bytes with the declared filenames, sizes and SHA-256."""
    if (manifest.get("subject") != "法規" or str(manifest.get("schema_version")).split(".")[0] != "3"
            or not isinstance(manifest.get("fields"), list)):
        raise ValueError("expected a law v3 manifest")
    entries = manifest["fields"]
    if any(not isinstance(entry, dict) or not isinstance(entry.get("file_name"), str) for entry in entries):
        raise ValueError("invalid source entry in law manifest")
    # Attachment filenames can replace the Japanese middle dot with an underscore.
    files = {entry["file_name"].replace("・", "_"): entry for entry in entries}
    upload_names = {name.replace("・", "_") for name in inputs}
    if len(files) != len(entries) or len(upload_names) != len(inputs) or files.keys() != upload_names or not files:
        raise ValueError("law manifest filenames do not match the supplied inputs")
    for name, data in inputs.items():
        entry = files[name.replace("・", "_")]
        if len(data) != entry.get("size_bytes") or sha256(data).hexdigest() != entry.get("sha256"):
            raise ValueError(f"law manifest byte count or SHA-256 mismatch: {name}")


def reported_boolean(value):
    if type(value) is bool:
        return value
    if isinstance(value, str):
        return {"true": True, "false": False}.get(value.strip().lower())
    return None


def law_versions(normalized):
    reported = normalized["legal_version_tracking"]
    examined, current = reported["as_examined"], reported["current"]
    historical_citations = examined["applicable_laws_and_articles"]
    current_citations = current["applicable_laws_and_articles"]
    return {
        "as_examined": dict(citations=historical_citations, reference_date_text=examined.get("effective_reference_date"),
                            verification_status=examined["verification_status"],
                            standards=examined.get("numerical_standards"), exam_year=examined.get("exam_year"),
                            answer_and_basis=examined.get("original_correct_answer_and_basis")),
        "current": dict(citations=current_citations, reference_date_text=current.get("verification_reference_date"),
                        verification_status=current["verification_status"], standards=current.get("numerical_standards"),
                        answer_and_basis=current.get("current_answer_candidate"),
                        official_sources=current.get("official_sources") or []),
        "amendment_history": reported["amendment_history"],
    }


def no_direct_law_reason(versions, targets):
    citations = [versions[key]["citations"] for key in ("as_examined", "current")]
    if all(t["kind"] == "numeric" for t in targets) and all(
        refs and all(ref.startswith(NOT_APPLICABLE) for ref in refs) for refs in citations
    ):
        return " / ".join(dict.fromkeys(citations[0] + citations[1]))
    return None


def printed_choice(original, parent):
    recorded = original.get("recorded_correct_choice_number")
    if recorded is not None:
        return answer_list(recorded)
    text = unicodedata.normalize("NFKC", original.get("printed_answer_raw") or parent or "").strip()
    single = PRINTED_NUMBER.fullmatch(text)
    if single:
        return [int(single[1])]
    parts = [PRINTED_PART.fullmatch(part.strip()) for part in text.split(",")]
    if all(parts) and len({match[1] for match in parts}) == len(parts):
        label = target_id(original.get("sub_label") or "")
        return [int(match[2]) for match in parts if match[1] == label]
    return []


def knowledge_choices(raw_choices, claim, path, findings):
    rationales = claim.get("choice_rationales") or []
    explanations = {item["choice_number"]: item for item in rationales}
    if len(explanations) != len(rationales):
        raise ValueError("duplicate legal choice rationale")
    for choice in raw_choices:
        number = choice["number"]
        evidence = explanations.get(number, {})
        truth_claim = reported_boolean(evidence.get("statement_truth"))
        answer_claim = reported_boolean(evidence.get("matches_question_target"))
        if truth_claim is None or answer_claim is None:
            findings.append(Finding(code="law_choice_claim_unconfirmed", path=f"{path}/choices/{number}"))
        yield dict(number=number, text=choice["text"], answer_match=answer_claim,
                   rationale=evidence.get("legal_or_technical_basis"), knowledge_evidence=dict(
                       reported_statement_truth=truth_claim,
                       key_principle_or_error=evidence.get("typical_misconception"),
                       conditions=evidence.get("validity_conditions_and_exceptions"),
                       correction_candidate=evidence.get("correction_proposal"),
                   ))


def legal_target(raw, original, claim, source, stem, findings):
    ident = target_id(raw["target_id"])
    path = f"targets/{ident}"
    choices = raw["choices"]
    if [(c["number"], c["text"]) for c in original["choices"]] != [(c["number"], c["text"]) for c in choices]:
        findings.append(Finding(code="source_choice_text_disagrees", path=path))
    prompt = next((value for value in (raw.get("normalized_question_text"), raw.get("question_text"),
                  original.get("sub_question_text"), original.get("raw_question_text"),
                  original.get("question_text"), stem) if value), None)
    printed = printed_choice(original, source.get("printed_answer") or source.get("printed_answer_raw"))
    suggestion = answer_list(raw.get("correct_choice_number"))
    result = dict(id=ident, prompt=prompt, printed_answer=printed, suggested_answer=suggestion)
    if claim["verification_mode"] == "numerical_computation":
        kind = numeric_format(choices, raw["question_polarity"])
        if kind != "scalar":
            findings.append(Finding(code="law_numeric_choice_requires_specialized_check", path=path))
        result.update(kind="numeric", numeric_format=kind, formulas=answer_list(claim.get("formula")))
        result["choices"] = []
        for choice in choices:
            reported = choice.get("numeric_value")
            unit = choice.get("unit")
            scalar_with_unit = kind == "scalar" and isinstance(unit, str) and bool(unit.strip())
            result["choices"].append(dict(number=choice["number"], text=choice["text"],
                                          reported_numeric_value=reported,
                                          quantity=str(reported) if scalar_with_unit else None,
                                          unit=unit if scalar_with_unit else None))
    elif claim["verification_mode"] == "internal_consistency_check":
        kind, polarity = KNOWLEDGE_DIRECTIVES.get(raw["question_polarity"], ("undetermined", None))
        mapped = list(knowledge_choices(choices, claim, path, findings))
        answer_claims = [choice["number"] for choice in mapped if choice["answer_match"] is True]
        if suggestion and answer_claims and suggestion != answer_claims:
            findings.append(Finding(code="law_reported_answer_claims_disagree", path=path))
        if claim.get("known_source_answer_conflict") is True:
            findings.append(Finding(code="law_reported_source_answer_conflict", path=path))
        result.update(kind="knowledge", knowledge=dict(format=kind, statement_polarity=polarity),
                      choices=mapped, suggested_answer=answer_claims or suggestion)
    else:
        raise ValueError("unsupported legal verification mode")
    return result


def law_occurrences(normalized, provisional, findings):
    main = normalized["exam_history"]
    group = category(main["question_type"])
    recorded = {**main, "raw_code": main["exam_year_code"], "occurrence_role": "primary"}
    if provisional:
        recorded["status"] = "provisional_missing_source_page"
    out = [occurrence(recorded, group, findings, 0)]
    for pos, code in enumerate(normalized.get("additional_exam_years") or [], 1):
        out.append(occurrence({"raw_code": code, "occurrence_role": "additional"}, group, findings, pos))
    return group, out


def adapt_law_problem(row, textbook):
    source, normalized = row["source_verbatim"], row["normalized"]
    warnings = []
    unconfirmed = row["unconfirmed_items"]
    missing_pages = [item for item in unconfirmed
                     if isinstance(item, dict) and item.get("category") == "missing_source_page"]
    if missing_pages:
        warnings.append(Finding(code="law_source_page_missing", path="source_verbatim/pdf_pages"))
    provisional = any("暫定" in item.get("detail", "") for item in missing_pages)
    group, occurrences = law_occurrences(normalized, provisional, warnings)
    original = by_target(source["answer_targets"])
    verifications = by_target(row["independent_calculation"]["target_verifications"])
    stem = next((source[k] for k in ("raw_problem_text", "question_raw_text", "problem_text", "stem_text")
                 if source.get(k)), "")
    targets, claims = [], []
    for target in normalized["answer_targets"]:
        ident = target_id(target["target_id"])
        claim = verifications[ident]
        targets.append(legal_target(target, original[ident], claim, source, stem, warnings))
        code = claim.get("python_verification_code")
        comparisons = compare_code_options(code, target["choices"])
        if any(compare["status"] != "matched" for compare in comparisons):
            warnings.append(Finding(code="law_code_options_need_review", path=f"targets/{ident}"))
        claims.append(dict(claim, code_review=literal_answer_code(code), option_table_comparisons=comparisons))
    if len(original) != len(targets) or len(verifications) != len(targets):
        raise ValueError("legal answer layers have different target counts")
    if group == "B" and len(targets) == 1:
        warnings.append(Finding(code="law_single_target_b_source_check", path="targets"))
    versions = law_versions(normalized)
    analysis = row["ai_analysis"]
    generation = analysis["original_question_generation"]
    return dict(
        local_id=row["problem_id"], category=group, problem_pages=source.get("problem_pages", source["pdf_pages"]),
        answer_pages=source.get("answer_pages", []), source_verbatim=source, stem=stem, occurrences=occurrences,
        targets=targets, circuits=adapt_circuits(normalized.get("structured_circuit_topology")),
        independent_calculation=claims, subject_fields=dict(
            kind="law", reported_versions=versions, non_applicability_reason=no_direct_law_reason(versions, targets),
            domain_metadata=normalized["law_domain_metadata"],
        ), ai_analysis=dict(original_question_generation={
            key: generation.get(key, generation.get(alias)) for key, alias in AUTHORING_ALIASES.items()
        }, extensions={**analysis, "reference_textbook": textbook}), unconfirmed_items=unconfirmed,
        findings=warnings, input_trace=row,
    )


def load_law_v3(raw):
    pdf = raw["source_pdf"]
    items = []
    for row in raw["problems"]:
        try:
            items.append(adapt_law_problem(row, raw.get("textbook_pdf")))
        except (ValueError, TypeError, AttributeError, KeyError) as exc:
            raise ValueError(f"law v3 problem at position {len(items) + 1}: {type(exc).__name__}") from exc
    return CatalogDocument.model_validate(dict(
        schema_version="catalog-1", subject="law", topic=raw["field"], problems=items,
        source=dict(filename=pdf["file_name"], pdf_sha256=pdf.get("sha256"),
                    reported_pages=pdf["total_pages"], input_version="3"),
    ))
