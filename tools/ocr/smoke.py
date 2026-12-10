#!/usr/bin/env python3
"""Benchmark local OCR on one generated, image-only engineering exam page."""

import argparse
from difflib import SequenceMatcher
from hashlib import sha256
from io import BytesIO
import json
import re
from pathlib import Path
from resource import RUSAGE_CHILDREN, RUSAGE_SELF, getrusage
import subprocess
from tempfile import TemporaryDirectory
from time import gmtime, perf_counter

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
import pymupdf
from rapid_latex_ocr import LaTeXOCR

from fetch_models import install

JP = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
TEXT = ("電験三種 画像認識試験", "交流回路の抵抗と電流を求めよ。")
TARGETS = (r"x=\frac{1}{2}", r"y=\sqrt{R^2+X^2}", "Z=3+4j", r"I_1^2=9")
FIGURE_BOX = (180, 1260, 1030, 1550)
FIGURE_AND_LABELS_BOX = (100, 1190, 1035, 1555)
DPI = 200
FORMULA_HEIGHTS = (40, 96)


def synthesize(path, degraded):
    image = Image.new("RGB", (1500, 1730), "white")
    draw = ImageDraw.Draw(image)
    for i, text in enumerate(TEXT):
        draw.text((110, 90 + 135*i), text, font=ImageFont.truetype(JP, 49, index=0), fill="black")

    for y, formula in zip((425, 620, 815, 1010), render_formulas(), strict=True):
        image.paste(formula, (125, y - formula.height // 2))

    left, top, right, bottom = FIGURE_BOX
    left_upper, left_lower = 1355, 1455
    draw.line([(left, left_upper), (left, top), (510, top)], fill="black", width=6)
    draw.rectangle((510, top - 25, 685, top + 25), outline="black", width=5)
    draw.line([(685, top), (right, top), (right, bottom), (left, bottom), (left, left_lower)], fill="black", width=6)
    draw.ellipse((left - 50, left_upper, left + 50, left_lower), outline="black", width=5)
    draw.text((545, top - 70), "R1", font=ImageFont.truetype(SERIF, 41), fill="black")
    draw.text((100, 1490), "V1", font=ImageFont.truetype(SERIF, 36), fill="black")
    if degraded:
        image = image.filter(ImageFilter.GaussianBlur(.7))
    image.save(path, "PDF", resolution=DPI, quality=65 if degraded else 90,
               creationDate=gmtime(0), modDate=gmtime(0))


def render_formulas():
    """Typeset only the fixed, trusted fixture formulas. OCR output never enters TeX."""
    with TemporaryDirectory(prefix="ocr-formulas-") as temporary:
        directory = Path(temporary)
        source = directory / "formula.tex"
        pages = "\n\\newpage\n".join(
            r"\noindent{\Huge $\displaystyle " + expression + "$}" for expression in TARGETS)
        source.write_text("\n".join((r"\documentclass{article}", r"\pagestyle{empty}",
                                     r"\begin{document}", pages, r"\end{document}")))
        subprocess.run(["pdflatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", source.name],
                       cwd=directory, capture_output=True, check=True, timeout=30)
        with pymupdf.open(directory / "formula.pdf") as document:
            images = []
            for page in document:
                pm = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
                raster = Image.frombytes("L", (pm.width, pm.height), pm.samples)
                images.append(raster.crop(ImageChops.invert(raster).getbbox()))
        return images


def split_rows(ink, gap=45):
    used = np.flatnonzero(np.count_nonzero(ink, axis=1) > 5)
    chunks = np.split(used, np.flatnonzero(np.diff(used) > gap) + 1)
    boxes = []
    for chunk in chunks:
        if not chunk.size:
            continue
        top, bottom = int(chunk[0]), int(chunk[-1]) + 1
        x = np.flatnonzero(np.any(ink[top:bottom], axis=0))
        boxes.append((int(x[0]), top, int(x[-1]) + 1, bottom))
    return boxes


def find_diagram(ink):
    # Isolate long orthogonal strokes and reconnect short gaps before finding components.
    width = ink.shape[1]
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, width // 14), np.uint8))
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((width // 18, 1), np.uint8))
    connected = cv2.morphologyEx(horizontal | vertical, cv2.MORPH_CLOSE, np.ones((13, 13), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(connected)
    candidates = [tuple(map(int, row[:4])) for row in stats[1:] if row[2] > width // 4 and row[3] > width // 12]
    if not candidates:
        raise ValueError("no circuit-like region found")
    x, y, w, h = max(candidates, key=lambda box: box[2] * box[3])
    return x, y, x + w, y + h


def diagram_crop(figure, width, height):
    left, top, right, bottom = figure
    # Allow room for labels that do not touch the detected wiring.
    margin = round(max(right - left, bottom - top) * .12)
    return max(0, left - margin), max(0, top - margin), min(width, right + margin), min(height, bottom + margin)


def overlap(a, b):
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    areas = sum((r - l) * (b - t) for l, t, r, b in (a, b))
    return intersection / (areas - intersection)


def as_pdf_points(page, box, width, height):
    return [round(x * page.rect.width / width if n % 2 == 0
                  else x * page.rect.height / height, 2) for n, x in enumerate(box)]


def padded_crop(image, box):
    x1, y1, x2, y2 = box
    return Image.fromarray(cv2.copyMakeBorder(
        image[y1:y2, x1:x2], 18, 18, 18, 18, cv2.BORDER_CONSTANT, value=255))


def read_japanese(image, models):
    png = BytesIO()
    image.save(png, format="PNG")
    process = subprocess.run(["tesseract", "stdin", "stdout", "--tessdata-dir", str(models),
                              "--psm", "7", "-l", "jpn", "-c", "tessedit_create_tsv=1"],
                             input=png.getvalue(), capture_output=True, check=True, timeout=30)
    words = [line.split("\t", 11) for line in process.stdout.decode().splitlines()[1:]]
    tokens = [(float(row[10]), row[11]) for row in words if len(row) == 12 and row[11] and row[10] != "-1"]
    return "".join(word for _, word in tokens), [score for score, _ in tokens]


def canonical_math(expression):
    return "".join(expression.replace(r"\left", "").replace(r"\right", "").split()).replace(
        r"\mathrm{j}", "j").replace(r"\mathit{j}", "j").replace(r"\,","")


def equivalent_math(actual, expected):
    # Compare the fixture's known spellings without weakening radical/fraction scope.
    actual = canonical_math(actual)
    if expected == TARGETS[0]:
        return actual in (expected, r"x={\frac{1}{2}}")
    if expected == TARGETS[1]:
        return actual in (expected, r"y=\sqrt{R^{2}+X^{2}}", r"y=\textstyle{\sqrt{R^{2}+X^{2}}}")
    if expected == TARGETS[3]:
        actual = re.sub(r"([_^])\{([12])\}", r"\1\2", actual)
        return actual in (expected, r"I^2_1=9")
    return actual == expected


def formula_candidates(pixels, box, engine):
    x1, y1, x2, y2 = box
    cropped = Image.fromarray(pixels[y1:y2, x1:x2])
    candidates = []
    for height in FORMULA_HEIGHTS:
        phase = perf_counter()
        scaled = cropped.resize((round(cropped.width * height / cropped.height), height), Image.Resampling.LANCZOS)
        padded = cv2.copyMakeBorder(np.asarray(scaled), 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
        np.random.seed(0)  # The upstream decoder samples via NumPy's global RNG.
        predicted, _ = engine(padded)
        candidates.append({"height": height, "text": predicted, "seconds": round(perf_counter() - phase, 3)})
    return candidates


def analyze(pdf, models, output):
    start = perf_counter()
    with pymupdf.open(pdf) as document:
        assert len(document) == 1
        page = document[0]
        assert not page.get_text().strip() and page.get_images()
        pixmap = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
        pixels = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width)
        ink = cv2.threshold(pixels, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
        figure = find_diagram(ink)
        bands = [box for box in split_rows(ink) if box[3] < figure[1] - 75]
        if len(bands) != len(TEXT) + len(TARGETS):
            raise ValueError(f"detected {len(bands)} pre-figure regions, expected six in the fixture")
        timings = {"render_and_regions_s": round(perf_counter() - start, 3)}
        phase = perf_counter()
        text = [read_japanese(padded_crop(pixels, box), models) for box in bands[:len(TEXT)]]
        timings["japanese_s"] = round(perf_counter() - phase, 3)
        phase = perf_counter()
        engine = LaTeXOCR(encoder_path=models / "encoder.onnx", decoder_path=models / "decoder.onnx",
                          image_resizer_path=models / "image_resizer.onnx", tokenizer_json=models / "tokenizer.json")
        timings["formula_model_load_s"] = round(perf_counter() - phase, 3)
        formula = []
        for box, target in zip(bands[len(TEXT):], TARGETS, strict=True):
            candidates = formula_candidates(pixels, box, engine)
            formula.append({"expected": target, "candidates": candidates,
                            "candidate_match": any(equivalent_math(c["text"], target) for c in candidates),
                            "first_candidate_match": equivalent_math(candidates[0]["text"], target)})
        crop = diagram_crop(figure, pixmap.width, pixmap.height)
        padded_crop(pixels, crop).save(output / "circuit.png")
        label_box = FIGURE_AND_LABELS_BOX
        contains_labels = (crop[0] <= label_box[0] and crop[1] <= label_box[1]
                           and crop[2] >= label_box[2] and crop[3] >= label_box[3])
        rates = [SequenceMatcher(None, "".join(expected.split()), "".join(got.split())).ratio()
                 for expected, (got, _) in zip(TEXT, text, strict=True)]
        return {
            "synthetic": True, "sha256": sha256(pdf.read_bytes()).hexdigest(), "page": 1, "dpi": DPI,
            "status": "needs_human_review", "image_only": True,
            "blocks_pdf_points": [as_pdf_points(page, box, pixmap.width, pixmap.height) for box in bands],
            "figure_pdf_points": as_pdf_points(page, figure, pixmap.width, pixmap.height),
            "figure_crop_pdf_points": as_pdf_points(page, crop, pixmap.width, pixmap.height),
            "crop_contains_fixture_labels": contains_labels,
            "circuit_wire_bbox_iou": round(overlap(figure, FIGURE_BOX), 3),
            "japanese": [{"text": s, "confidence": conf, "character_similarity": round(rate, 3)}
                         for (s, conf), rate in zip(text, rates, strict=True)],
            "formulas": formula,
            "timings": timings,
            "peak_rss_kib": {"python": getrusage(RUSAGE_SELF).ru_maxrss,
                             "largest_child": getrusage(RUSAGE_CHILDREN).ru_maxrss},
            "total_s": round(perf_counter() - start, 3),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--degraded", action="store_true", help="apply JPEG compression and slight blur")
    args = parser.parse_args()
    install(args.models, check_only=True)
    args.output.mkdir(parents=True, exist_ok=True)
    pdf = args.output / "synthetic-scan.pdf"
    cv2.setNumThreads(2)
    synthesize(pdf, args.degraded)
    result = analyze(pdf, args.models, args.output)
    result["variant"] = "blur-jpeg" if args.degraded else "clean"
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    (args.output / "result.json").write_text(encoded)
    print(encoded, end="")
    return int(not result["crop_contains_fixture_labels"] or result["circuit_wire_bbox_iou"] < .75
               or any(j["character_similarity"] < .90 for j in result["japanese"])
               or not all(f["candidate_match"] for f in result["formulas"]))


if __name__ == "__main__":
    raise SystemExit(main())
