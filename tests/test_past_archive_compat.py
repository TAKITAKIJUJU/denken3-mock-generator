import unittest

from tools.production_cbt import prepare_compatibility

PIN = "a" * 64


def paper(i, year, digest, **kw):
    row = dict(catalog=PIN, index=i, kind="past", subject="law", term="annual",
               year=year, title=f"mock {year}", archive=digest * 64,
               numbers=["1"], choices=[], count=1, partCounts=[1],
               maximum=6, listed=1, graded=1, seconds=3900, optional=0)
    return row | kw


class ArchiveCompatibilityTest(unittest.TestCase):
    def test_stable_indices_and_resume_only(self):
        old = [paper(10000, 2001, "b"), paper(10001, 2003, "c")]
        new = [paper(10000, 2001, "d"), paper(10001, 2002, "e"), paper(10002, 2003, "c")]
        active, retained = prepare_compatibility(new, old)
        self.assertEqual([r["index"] for r in active], [10000, 10003, 10001])
        self.assertEqual(retained, old[:1])
        self.assertEqual([r["index"] for r in new], [10000, 10001, 10002])
        self.assertEqual([r["archive"] for r in active], [r["archive"] for r in new])

    def test_legacy_implicit_part_counts_are_equivalent(self):
        active = paper(10000, 2001, "b")
        old = dict(active)
        del old["partCounts"]
        self.assertEqual(prepare_compatibility([active], [old]), ([active], []))

    def test_same_digest_cannot_change_math_or_original_positions(self):
        old = paper(10000, 2001, "b")
        for change in (dict(numbers=["2"]), dict(renderedMath=["<math/>"])):
            with self.assertRaisesRegex(ValueError, "metadata"):
                prepare_compatibility([old | change], [old])

    def test_previous_unrelated_catalog_and_bad_identity_rejected(self):
        active = paper(10000, 2001, "b")
        with self.assertRaisesRegex(ValueError, "catalog"):
            prepare_compatibility([active], [active | dict(catalog="f"*64)])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            prepare_compatibility([active], [active, active | dict(index=10001, title="other")])

    def test_previous_not_an_active_offer_even_when_sitting_removed(self):
        old = paper(10000, 2001, "b")
        current = paper(10000, 2002, "c")
        active, retained = prepare_compatibility([current], [old])
        self.assertEqual(active[0]["index"], 10001)
        self.assertEqual(retained, [old])
