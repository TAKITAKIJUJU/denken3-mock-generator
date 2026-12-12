"""Presentation and SVG validation for the frozen collaborative instances."""

from hashlib import sha256
import re
from xml.etree import ElementTree as ET

from markupsafe import Markup

from ..circuits import SVG
from ..joint9_v2_bridge import checked_svg

_ROOT_STYLE = "5a7cc32b0f3744bdcf93baa177786399d2de231f1e6bad04cc036f101efaa9b0"
_STYLESHEET = "304b241d27165b5201e9077a6603ba66c46f1c6f52813dafb5f78b39c94ef288"


def joint_svg(value):
    if not value:
        return Markup("")
    # The vendor SVGs use a single constant stylesheet and inline root style.
    # Validate those exact bytes, then apply the ordinary SVG allowlist.
    value = re.sub(r"<!--(?:(?!--)[\s\S])*-->", "", value)
    root = ET.fromstring(value) if "<!" not in value and "<?" not in value else None
    if root is None:
        raise ValueError("declarations are prohibited in joint diagrams")
    if root.get("style") is None:
        return checked_svg(value)
    if (sha256(root.attrib.pop("style").encode()).hexdigest() != _ROOT_STYLE
            or root.attrib.pop("role", "") != "img"
            or not root.attrib.pop("aria-label", "").strip()):
        raise ValueError("unexpected joint SVG root attributes")
    styles = root.findall(f"{{{SVG}}}style")
    if (len(styles) != 1 or styles[0].attrib or len(styles[0])
            or sha256((styles[0].text or "").encode()).hexdigest() != _STYLESHEET):
        raise ValueError("unexpected joint SVG stylesheet")
    root.remove(styles[0])
    for element in root.iter():
        classes = element.attrib.pop("class", None)
        if classes is not None and classes not in {"lbl", "sub", "wire", "box", "dash"}:
            raise ValueError("unexpected joint SVG class")
    checked_svg(ET.tostring(root, encoding="unicode"))
    return Markup(value)


def normalized_parts(item):
    """Return ordered display parts, including the frozen legacy wording."""
    if "parts" in item:
        return item["parts"]
    if item.get("choices_table"):
        table = item["choices_table"]
        return [{"number": 1, "prompt": "", "columns": table["headers"][1:],
                 "choices": [{"cells": row[1:]} for row in table["rows"]]}]
    choices = item["choices"]
    groups = choices.values() if isinstance(choices, dict) else [choices]
    return [{"number": i, "prompt": "", "columns": [], "choices": [{"text": c} for c in group]}
            for i, group in enumerate(groups, 1)]
