import unittest

from tools.recreated_vector_svg import (
    SvgDoc,
    canonical_json_bytes,
    serialize_and_validate_svg_tree,
    sha256_bytes,
)


class RecreatedVectorSvgTests(unittest.TestCase):
    def test_primitives_build_valid_strict_svg(self):
        doc = SvgDoc(400, 220, title="Sample circuit")
        doc.wire([(40, 60), (100, 60)])
        doc.resistor_zigzag(100, 60, 200, 60)
        doc.inductor(200, 60, 300, 60, loops=4, core=1)
        doc.capacitor(300, 60, 300, 160)
        doc.dc_source(40, 160, 40, 60, pos_first=False)
        doc.wire([(40, 160), (300, 160)])
        doc.junction(300, 60)
        doc.terminal(340, 60, label="a")
        doc.ground(170, 160)
        doc.switch(100, 160, 160, 160)
        doc.meter(240, 160, "A")
        doc.label_sub(150, 40, "R", sub="1")
        doc.label_frac(250, 40, "E", "R")
        doc.dim_line(40, 195, 300, 195, label="L")
        doc.hatch_rect(320, 110, 40, 30)
        tree, svg = doc.build()
        self.assertTrue(svg.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 220">'))
        self.assertTrue(svg.endswith("</svg>"))
        self.assertEqual(serialize_and_validate_svg_tree(tree), svg)
        self.assertEqual(len(sha256_bytes(canonical_json_bytes(tree))), 64)

    def test_extended_primitives(self):
        doc = SvgDoc(480, 260, title="Extended primitives")
        doc.transformer_single_line(80, 60)
        doc.fault_cross(130, 60)
        doc.circuit_breaker_jis(150, 60, 210, 60)
        doc.ct_single_line(240, 60)
        doc.open_arrowhead(280, 60, 0)
        doc.vertical_text(20, 40, ["電", "圧"])
        doc.label_sci(160, 120, "3×10", "-7", "C")
        doc.monotone_cubic_path([(40, 220), (100, 190), (160, 175), (220, 168)])
        bjt = doc.transistor_bjt(320, 120, kind="npn")
        self.assertIn("emitter", bjt)
        op = doc.opamp(410, 120)
        self.assertIn("out", op)
        # Verify zigzag alternates sides cleanly (no consecutive same-side vertices)
        zdoc = SvgDoc(200, 60)
        zdoc.resistor_zigzag(20, 30, 180, 30, teeth=4)
        pts = [tuple(map(float, p.split(","))) for p in zdoc.children[-1]["attrs"]["points"].split()]
        ys = [y - 30.0 for _, y in pts[2:-2]]
        self.assertEqual(len(ys), 8)
        for a, b in zip(ys, ys[1:]):
            self.assertLess(a * b, 0)
        tree, svg = doc.build()
        self.assertEqual(serialize_and_validate_svg_tree(tree), svg)

    def test_rejects_unsafe_tags_and_attrs(self):
        bad_trees = [
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100"}, "children": [{"tag": "script", "attrs": {}, "children": ["alert(1)"]}]},
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100"}, "children": [{"tag": "foreignObject", "attrs": {}, "children": []}]},
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100"}, "children": [{"tag": "image", "attrs": {"href": "https://evil.example/x.png"}, "children": []}]},
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100", "onload": "alert(1)"}, "children": [{"tag": "rect", "attrs": {"x": "0", "y": "0", "width": "10", "height": "10"}, "children": []}]},
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100"}, "children": [{"tag": "rect", "attrs": {"x": "0", "y": "0", "width": "10", "height": "10", "fill": "url(#evil)"}, "children": []}]},
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100"}, "children": [{"tag": "path", "attrs": {"d": "M0 0 javascript:alert(1)"}, "children": []}]},
            {"tag": "svg", "attrs": {"viewBox": "0 0 100 100"}, "children": [{"tag": "text", "attrs": {"x": "10", "y": "10", "font-size": "12", "text-anchor": "start"}, "children": ["   "]}]},
        ]
        for bad in bad_trees:
            with self.assertRaises(ValueError):
                serialize_and_validate_svg_tree(bad)


if __name__ == "__main__":
    unittest.main()
