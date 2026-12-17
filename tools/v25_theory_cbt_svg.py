"""Isolated CBT projection for the specific Schemdraw vocabulary (not an SVG importer)."""
import re
import sys
from xml.etree import ElementTree as ET

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
TAGS = {"svg", "g", "path", "circle", "polygon", "polyline", "line", "rect", "text", "tspan", "title", "desc", "ellipse"}
ATTR = set("viewBox width height role aria-label x y dx dy x1 y1 x2 y2 cx cy rx ry r d points transform text-anchor dominant-baseline font-family font-size font-weight fill stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray".split())
STYLE = set("stroke fill stroke-width stroke-linecap stroke-linejoin stroke-dasharray".split())
COL = re.compile(r"(?:#[\da-fA-F]{3,8}|black|white|none|currentColor)\Z")


def project(source):
    if len(source) > 524288 or "<!" in source or "<?" in source:
        raise ValueError("Unexpected SVG document")
    root = ET.fromstring(source)
    if root.tag != "{%s}svg" % NS:
        raise ValueError("Expected SVG")
    for node in root.iter():
        if node.tag not in {"{%s}%s" % (NS, tag) for tag in TAGS}:
            raise ValueError("Unexpected SVG node")
        attrs = {}
        for k, v in node.attrib.items():
            if k in {"data-quantity", "data-si", "data-topology", "lang"}:
                continue
            if k == "style":
                for item in v.split(";"):
                    if not item.strip():
                        continue
                    prop, val = (s.strip() for s in item.split(":", 1))
                    if prop not in STYLE or prop in attrs:
                        raise ValueError("Unexpected SVG paint")
                    if (prop, val) != ("stroke-dasharray", "-"):
                        attrs[prop] = val
            elif k in ATTR and k not in attrs:
                attrs[k] = v
            else:
                raise ValueError("Unexpected SVG attribute")
        for k, v in attrs.items():
            if k in {"fill","stroke"} and not COL.fullmatch(v):
                raise ValueError("Unexpected SVG paint")
            if re.search(r"(?:url\s*\(|[&<>{};\\]|://)", v, re.I):
                raise ValueError("Unexpected SVG value")
        node.attrib.clear()
        node.attrib.update(attrs)
    return ET.tostring(root, encoding="unicode")


if __name__ == "__main__":
    import json
    print(json.dumps([project(s) for s in json.load(sys.stdin)], ensure_ascii=False))
