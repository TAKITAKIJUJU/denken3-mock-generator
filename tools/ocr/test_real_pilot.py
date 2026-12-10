"""Synthetic boundary checks for the OCR tools, independent of model downloads."""

import unittest

import cv2
import numpy as np

from page_layout import propose
from real_pilot import compare_regions, normalize_text, normalized_formula, text_distance


class RealPilotTest(unittest.TestCase):
    def test_utf8_reference_comparison(self):
        self.assertEqual(normalize_text("Ｈ２２－Ａ９ "), "H22-A9")
        self.assertEqual(text_distance("電流", "電力"), 1)
        self.assertEqual(text_distance("三相", "三三相"), 1)

    def test_formula_scope_and_complex_symbol(self):
        self.assertEqual(normalized_formula(r"I_{1}=2"), normalized_formula("I_1=2"))
        self.assertNotEqual(normalized_formula(r"\sqrt{3+4}"), normalized_formula(r"\sqrt{3}+4"))
        self.assertNotEqual(normalized_formula("3+4j"), normalized_formula("3+4i"))

    def test_one_figure_never_matched_twice(self):
        reference = [[5, 5, 70, 70]]
        result = compare_regions([[0, 0, 75, 75], [5, 5, 70, 70]], reference)
        self.assertEqual(result, {"predicted": 2, "ground_truth": 1, "tp": 1, "matches_iou": [1.0]})

    def test_diagonal_and_rectangular_wires_detected(self):
        page = np.full((950, 670), 255, dtype=np.uint8)
        cv2.line(page, (150, 270), (460, 270), 0, 3)
        cv2.line(page, (150, 270), (150, 440), 0, 3)
        cv2.line(page, (150, 440), (490, 440), 0, 3)
        cv2.line(page, (490, 440), (460, 270), 0, 3)
        candidates = propose(page)["figure_candidates"]
        self.assertEqual(compare_regions(candidates, [[145, 265, 495, 445]])["tp"], 1)


if __name__ == "__main__":
    unittest.main()
