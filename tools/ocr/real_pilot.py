#!/usr/bin/env python3
"""Local, sample-only OCR pilot. Image annotations and raw results stay outside Git."""

import argparse
from contextlib import redirect_stdout
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from time import perf_counter
import unicodedata

import cv2
import numpy as np
import pymupdf
from rapid_latex_ocr import LaTeXOCR

from fetch_models import install
from page_layout import propose
from smoke import formula_candidates, overlap, padded_crop, read_japanese

ZOOM = 2
ALGORITHM = "image-pilot-2"


def digest_file(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def normalize_text(value):
    normalized = unicodedata.normalize("NFKC", value).translate(str.maketrans("，．−‐–―", "、。----"))
    return "".join(normalized.split())


def text_distance(source, candidate):
    row = list(range(len(candidate) + 1))
    for i, a in enumerate(source, 1):
        update = [i]
        for j, b in enumerate(candidate, 1):
            update.append(min(update[-1] + 1, row[j] + 1, row[j-1] + (a != b)))
        row = update
    return row[-1]


def normalized_formula(value):
    # Remove spacing and grouping around single subscripts/exponents only.
    value = re.sub(r"\\(?:left|right|,|!|quad|;| )|\s", "", value)
    value = re.sub(r"([_^])\{([A-Za-z0-9])\}", r"\1\2", value)
    return value.replace(r"\ell", "l")


def compare_regions(predicted, reference):
    pairs = sorted(((overlap(a, b), i, j) for i, a in enumerate(predicted)
                    for j, b in enumerate(reference)), reverse=True)
    used_p, used_r, scores = set(), set(), []
    for score, i, j in pairs:
        if score < .50:
            break
        if i not in used_p and j not in used_r:
            used_p.add(i)
            used_r.add(j)
            scores.append(round(score, 4))
    return {"predicted": len(predicted), "ground_truth": len(reference), "tp": len(scores),
            "matches_iou": scores}


def atomic_json(path, payload):
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".incomplete-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def analyze(page, review, engine, models):
    start = perf_counter()
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), colorspace=pymupdf.csGRAY)
    gray = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width)
    layout = propose(gray)
    regions = compare_regions(layout["figure_candidates"], review["figures"])
    elapsed_layout = perf_counter() - start
    samples = []
    for ref in review["text"]:
        box = ref["box"]
        phase = perf_counter()
        actual, confidence = read_japanese(padded_crop(gray, box), models)
        embedded = page.get_textbox(pymupdf.Rect(*(x / ZOOM for x in box))).strip()
        expected = normalize_text(ref["reference"])
        samples.append(dict(kind=ref["kind"], box=box, ocr=actual, embedded=embedded,
                            chars=len(expected), ocr_errors=text_distance(expected, normalize_text(actual)),
                            embedded_errors=text_distance(expected, normalize_text(embedded)),
                            confidence=confidence, seconds=perf_counter()-phase))
    formulas = []
    for ref in review["formulas"]:
        outputs = formula_candidates(gray, ref["box"], engine)
        expected = {normalized_formula(v) for v in ref["accepted"]}
        hits = [normalized_formula(output["text"]) in expected for output in outputs]
        formulas.append({"box": ref["box"], "feature": ref["feature"], "candidates": outputs,
                         "first_match": hits[0], "candidate_match": any(hits)})
    return {"status": "needs_human_review", "layout": layout, "region_score": regions,
            "text": samples, "formulas": formulas, "layout_s": elapsed_layout,
            "processing_s": perf_counter()-start}


def summarize(records):
    pages = []
    for n, result, cached in records:
        by_kind = {}
        for item in result["text"]:
            summary = by_kind.setdefault(item["kind"], {"samples": 0, "chars": 0, "ocr_errors": 0,
                                                       "embedded_errors": 0, "ocr_exact": 0, "embedded_exact": 0})
            summary["samples"] += 1
            for key in ("chars", "ocr_errors", "embedded_errors"):
                summary[key] += item[key]
            summary["ocr_exact"] += item["ocr_errors"] == 0
            summary["embedded_exact"] += item["embedded_errors"] == 0
        pages.append({"page": n, "columns_detected": result["layout"]["columns"],
                      "region_score": result["region_score"], "text": by_kind,
                      "formula": [{"feature": f["feature"], "first_match": f["first_match"],
                                   "candidate_match": f["candidate_match"]} for f in result["formulas"]],
                      "layout_s": round(result["layout_s"], 3), "processing_s": round(result["processing_s"], 3),
                      "cache_hit": cached})
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--reference", type=Path, required=True, help="private visual reference JSON in 2x raster coordinates")
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text())
    source_hash = digest_file(args.pdf)
    if reference["pdf_sha256"] != source_hash:
        parser.error("reference source hash differs")
    args.cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cv2.setNumThreads(2)
    with redirect_stdout(sys.stderr):
        install(args.models, check_only=True)
    code_dir = Path(__file__).parent
    basis = [ALGORITHM, source_hash,
             [digest_file(code_dir / f) for f in ("page_layout.py", "real_pilot.py", "smoke.py",
                                                  "models.lock.json", "requirements.lock")]]
    engine, load_s = None, None
    results = []
    start = perf_counter()
    with pymupdf.open(args.pdf) as doc:
        for sample in reference["pages"]:
            n = sample["page"]
            if not 1 <= n <= len(doc):
                parser.error(f"invalid sample page: {n}")
            key = sha256(json.dumps([basis, sample], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            path = args.cache / f"p{n:03}-{key}.json"
            cached = path.is_file()
            if cached:
                result = json.loads(path.read_text())
            else:
                if engine is None:
                    phase = perf_counter()
                    engine = LaTeXOCR(encoder_path=args.models / "encoder.onnx", decoder_path=args.models / "decoder.onnx",
                                      image_resizer_path=args.models / "image_resizer.onnx",
                                      tokenizer_json=args.models / "tokenizer.json")
                    load_s = perf_counter() - phase
                result = analyze(doc[n-1], sample, engine, args.models)
                atomic_json(path, result)
            results.append((n, result, cached))
    print(json.dumps({"source_sha256": source_hash, "model_load_s": load_s,
                      "elapsed_s": round(perf_counter() - start, 3), "pages": summarize(results)}, indent=2))


if __name__ == "__main__":
    main()
