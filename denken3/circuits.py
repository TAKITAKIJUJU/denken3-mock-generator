"""Independent phasor MNA and diagrams for the bounded circuit contract."""

from itertools import combinations
import re
from xml.etree import ElementTree as ET

import schemdraw
import schemdraw.elements as elements
import sympy as sp

from .models import Circuit


class UnsupportedCircuit(ValueError):
    pass


def solve(circuit: Circuit):
    """Return oriented branch currents and real powers using KCL and a source constraint."""
    source = next(e for e in circuit.components if e.kind == "source")
    omega = 2 * sp.pi * sp.Rational(circuit.frequency_hz)
    if (omega < 0 or (circuit.voltage_basis == "dc") != (omega == 0)
            or any(sp.Rational(e.value) <= 0 for e in circuit.components)):
        raise ValueError("invalid frequency, voltage basis or component value")
    nodes = sorted(set(circuit.layout) - {circuit.ground})
    index = {node: i for i, node in enumerate(nodes)}
    size = len(nodes)
    matrix = sp.zeros(size + 1)
    rhs = sp.zeros(size + 1, 1)
    conductance = {}
    vectors = {}
    for e in circuit.components:
        vector = sp.zeros(size, 1)
        for node, sign in ((e.plus, 1), (e.minus, -1)):
            if node in index:
                vector[index[node]] = sign
        vectors[e.id] = vector
        value = sp.Rational(e.value)
        if e == source:
            matrix[:size, size] = vector
            matrix[size, :size] = vector.T
            rhs[size] = value
            continue
        if e.kind == "resistor":
            impedance = value
        elif e.kind == "inductor" and omega != 0:
            impedance = sp.I * omega * value
        else:
            raise UnsupportedCircuit("unsupported element or frequency")
        conductance[e.id] = 1 / impedance
        matrix[:size, :size] += conductance[e.id] * vector * vector.T
    try:
        solved = matrix.inv() * rhs
    except sp.matrices.exceptions.NonInvertibleMatrixError as exc:
        raise UnsupportedCircuit("floating or singular circuit") from exc
    measurements = {}
    for e in circuit.components:
        if e == source:
            continue
        drop = (vectors[e.id].T * solved[:size, :])[0]
        current = drop * conductance[e.id]
        measurements[e.id] = {
            "current": abs(complex(current.evalf(30))),
            "power": float(sp.re(drop * sp.conjugate(current)).evalf(30)),
        }
    return measurements


def quantity_label(e, circuit):
    unit = {"source": "V", "resistor": "Ω", "inductor": "H", "capacitor": "F"}[e.kind]
    basis = " rms" if e.kind == "source" and circuit.voltage_basis == "rms" else ""
    return f"{e.id.upper()} {e.value} {unit}{basis}"


def diagram(circuit: Circuit, *, solution=False):
    """Render only structured values. Mark source polarity explicitly."""
    def area(a, b, c):
        return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)

    segments = [(circuit.layout[e.plus], circuit.layout[e.minus]) for e in circuit.components]
    for a, b in segments:
        for node in circuit.layout.values():
            if node not in (a, b) and area(a, b, node) == 0 and (
                min(a.x, b.x) <= node.x <= max(a.x, b.x)
                and min(a.y, b.y) <= node.y <= max(a.y, b.y)
            ):
                raise ValueError("layout places a node on an unrelated edge")
    for (a, b), (c, d) in combinations(segments, 2):
        if area(a, b, c) * area(a, b, d) < 0 and area(c, d, a) * area(c, d, b) < 0:
            raise ValueError("unsupported crossing edges")

    source_class = elements.SourceSin if circuit.voltage_basis == "rms" else elements.SourceV
    element_type = {"source": source_class, "resistor": elements.Resistor,
                    "inductor": elements.Inductor, "capacitor": elements.Capacitor}
    with schemdraw.Drawing(show=False, canvas="svg") as drawing:
        for e in circuit.components:
            a, b = circuit.layout[e.plus], circuit.layout[e.minus]
            start, end = (b, a) if e.kind == "source" else (a, b)
            label = quantity_label(e, circuit)
            if solution and e.kind != "source":
                label += "（枝）"
            element = element_type[e.kind]().at((start.x, start.y)).to((end.x, end.y))
            if e.kind == "source":
                drawing += element
                middle = (start.y + end.y) / 2
                drawing += elements.Label().at((min(start.x, end.x) - .75, middle)).label(
                    label, halign="right", valign="center")
            else:
                drawing += element.label(label, loc=circuit.label_locations[e.id])
        for node, loc in circuit.layout.items():
            drawing += elements.Dot().at((loc.x, loc.y))
            if node == circuit.ground:
                drawing += elements.Ground().at((loc.x, loc.y))
        supply = next(e for e in circuit.components if e.kind == "source")
        for key, mark in ((supply.plus, "+"), (supply.minus, "−")):
            p = circuit.layout[key]
            drawing += elements.Label().at((p.x - .28, p.y)).label(mark)
    root = ET.fromstring(drawing.get_imagedata("svg"))
    for element in root.iter():
        for pair in element.attrib.pop("style", "").rstrip(";").split(";"):
            if not pair or pair == "stroke-dasharray:-":
                continue
            key, value = pair.split(":", 1)
            if key not in {"stroke", "fill", "stroke-width", "stroke-linecap",
                           "stroke-linejoin", "stroke-dasharray"} or not re.fullmatch(
                               r"[a-z]+|[0-9., ]+", value
                           ):
                raise ValueError("unexpected Schemdraw presentation value")
            element.set(key, value)
    ET.register_namespace("", SVG)
    return ET.tostring(root, encoding="unicode")


SVG = "http://www.w3.org/2000/svg"
MATH = "http://www.w3.org/1998/Math/MathML"
TAGS = {
    SVG: {"svg", "g", "path", "circle", "text", "tspan", "polygon", "polyline", "line", "rect"},
    MATH: {"math", "mrow", "mi", "mn", "mo", "mfrac", "msqrt", "msup", "msub", "mtext"},
}
ATTRIBUTES = {
    SVG: {"width", "height", "viewBox", "d", "x", "y", "cx", "cy", "r", "points",
          "dx", "dy", "x1", "x2", "y1", "y2", "transform", "stroke", "fill", "stroke-width",
          "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "text-anchor",
          "dominant-baseline", "font-size", "font-family", "font-style",
          "font-weight", "alignment-baseline", "{http://www.w3.org/XML/1998/namespace}lang"},
    MATH: {"display", "stretchy", "mathvariant", "fence", "separator"},
}


def validate_markup(markup, namespace, root_tag):
    if "<!" in markup or "<?" in markup:
        raise ValueError("declarations are not supported")
    root = ET.fromstring(markup)
    if root.tag != f"{{{namespace}}}{root_tag}":
        raise ValueError("unexpected markup root")
    for element in root.iter():
        kind = element.tag.removeprefix(f"{{{namespace}}}")
        if kind not in TAGS[namespace]:
            raise ValueError(f"unsupported element: {element.tag}")
        for key, value in element.attrib.items():
            if key not in ATTRIBUTES[namespace] or "url" in value.lower() or "\\" in value:
                raise ValueError(f"unsupported attribute: {key}")
    return root
