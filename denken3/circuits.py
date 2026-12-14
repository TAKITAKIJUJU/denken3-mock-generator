"""Independent phasor MNA and diagrams for the bounded circuit contract."""

from collections import Counter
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
    nodes = sorted({node for e in circuit.components for node in (e.plus, e.minus)} - {circuit.ground})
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


def quantity_label(component):
    unit = {"source": "V", "resistor": "Ω", "inductor": "H", "capacitor": "F"}[component.kind]
    return f"{component.id.upper()} = {component.value} {unit}"


def bounds(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def intersection(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (x1, y1, x2, y2) if x1 <= x2 and y1 <= y2 else None


def circuit_geometry(circuit):
    """Plan orthogonal routes and page-relative labels before calling Schemdraw."""
    nodes = {key: (p.x, p.y) for key, p in circuit.layout.items()}
    plans = []
    segments = []
    labels = []
    symbols = []
    for e in circuit.components:
        route = circuit.routes.get(e.id)
        points = [nodes[e.plus], *((p.x, p.y) for p in route.bends)] if route else [nodes[e.plus]]
        points.append(nodes[e.minus])
        symbol = route.symbol_segment if route else 0
        if symbol >= len(points) - 1:
            raise ValueError("invalid symbol segment")
        for n, (a, b) in enumerate(zip(points, points[1:])):
            if (a[0] == b[0]) == (a[1] == b[1]):
                raise ValueError("circuit routes require nonzero orthogonal segments")
            terminals = {p for p in (nodes[e.plus], nodes[e.minus]) if p in (a, b)}
            segments.append((e.id, n, bounds(a, b), terminals))
        a, b = points[symbol:symbol + 2]
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) < 2:
            raise ValueError("symbol segment is too short")
        x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        symbols.append((x - .57, y - .57, x + .57, y + .57))
        side = circuit.label_locations[e.id]
        label = quantity_label(e)
        # Conservative text bounds in drawing units. Browser tests verify the rendered bounds.
        width, height = len(label) * .25, .54
        if a[1] == b[1] and side in ("top", "bottom"):
            y += .85 if side == "top" else -.85
            align = "center"
            left = x - width / 2
        elif a[0] == b[0] and side in ("left", "right"):
            x += .85 if side == "right" else -.85
            align = "left" if side == "right" else "right"
            left = x if side == "right" else x - width
        else:
            raise ValueError("label must sit beside its symbol segment")
        labels.append((left, y - height / 2, left + width, y + height / 2))
        plans.append((e, points, symbol, label, (x, y), align))

    for (id_a, n_a, a, terminals_a), (id_b, n_b, b, terminals_b) in combinations(segments, 2):
        overlap = intersection(a, b)
        if overlap is None:
            continue
        point = overlap[:2]
        if point == overlap[2:] and (point in terminals_a & terminals_b
                                     or (id_a == id_b and n_b == n_a + 1)):
            continue
        raise ValueError("wires cross or overlap without a shared terminal")
    if (any(intersection(label, segment) for label in labels for _, _, segment, _ in segments)
            or any(intersection(label, symbol) for label in labels for symbol in symbols)
            or any(intersection(a, b) for a, b in combinations(labels, 2))):
        raise ValueError("circuit label overlaps wiring, a symbol or another label")
    return nodes, plans


def diagram(circuit: Circuit, *, solution=False):
    """Render explicit electrical symbols, using the internal zero node only in MNA."""
    nodes, plans = circuit_geometry(circuit)
    source_class = elements.SourceSin if circuit.voltage_basis == "rms" else elements.SourceV
    element_type = {"source": source_class, "resistor": elements.ResistorIEC,
                    "inductor": elements.Inductor, "capacitor": elements.Capacitor}
    with schemdraw.Drawing(show=False, canvas="svg") as drawing:
        for component, points, symbol, label, position, align in plans:
            for n, (start, end) in enumerate(zip(points, points[1:])):
                kind = component.kind
                if n == symbol:
                    # SourceV places its positive mark toward the end of the element.
                    if kind == "source":
                        start, end = end, start
                    element = element_type[kind]()
                    if solution and kind != "source":
                        element.color("navy")
                else:
                    element = elements.Line()
                drawing += element.at(start).to(end)
            drawing += elements.Label().at(position).theta(0).label(
                label, halign=align, valign="center", fontsize=17, ofst=0)
        degree = Counter(node for e in circuit.components for node in (e.plus, e.minus))
        for node, count in degree.items():
            if count >= 3:
                drawing += elements.Dot().at(nodes[node])
        if circuit.ground_symbol:
            drawing += elements.Ground().at(nodes[circuit.ground_symbol])
    root = ET.fromstring(drawing.get_imagedata("svg"))
    # Schemdraw estimates text width before the browser resolves its fonts.
    # Reserve one label em on each edge, including in the blind review SVG.
    left, top, width, height = map(float, root.attrib["viewBox"].split())
    root.set("viewBox", f"{left - 17:g} {top:g} {width + 34:g} {height:g}")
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
    MATH: {"math", "mrow", "mi", "mn", "mo", "mfrac", "msqrt", "msup", "msub", "msubsup", "mspace", "mtext", "mover"},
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
            if namespace == MATH and kind == "mspace" and key == "width" and re.fullmatch(r"[0-9](?:\.[0-9]{1,4})?em", value):
                continue
            if namespace == MATH and kind == "mo" and key == "form" and value in ("prefix", "infix", "postfix"):
                continue
            if key not in ATTRIBUTES[namespace] or "url" in value.lower() or "\\" in value:
                raise ValueError(f"unsupported attribute: {key}")
    return root
