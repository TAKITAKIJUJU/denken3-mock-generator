"""Declarative topology/data models and SVG renderers for joint_next3_v1.

Guarantees:
- Diagram is generated from the exact same input dictionary as the solver.
- Polarity of E1 and E2 in TH_DC_THV_MAXP_A is strictly bound to signed voltage inputs.
- Daily load curve in LW_FAC_DEMAND_TRF_B is strictly bound to (start_h, end_h, P_kW) blocks summing to 24 h.
- Zero answer leakage in SVG text (never prints V_th, R_th, P_max, LF, or W_loss).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


class TopologyError(ValueError):
    """Raised when circuit topology or diagram data violates structural invariants."""


@dataclass(frozen=True)
class Branch:
    name: str
    kind: str
    node_a: str
    node_b: str
    value_label: str
    pos_node: str | None = None
    neg_node: str | None = None


@dataclass(frozen=True)
class CircuitGraph:
    figure_type: str
    nodes: tuple[str, ...]
    branches: tuple[Branch, ...]

    def validate(self) -> None:
        node_set = set(self.nodes)
        if len(node_set) != len(self.nodes):
            raise TopologyError("duplicate node names in CircuitGraph")
        for b in self.branches:
            if b.node_a not in node_set or b.node_b not in node_set:
                raise TopologyError(f"branch {b.name} references unknown node ({b.node_a}, {b.node_b})")
            if b.node_a == b.node_b:
                raise TopologyError(f"self-loop branch {b.name} on {b.node_a}")
            if b.kind == "dc_source":
                if b.pos_node not in (b.node_a, b.node_b) or b.neg_node not in (b.node_a, b.node_b):
                    raise TopologyError(f"dc_source {b.name} missing valid pos/neg polarity nodes")
                if b.pos_node == b.neg_node:
                    raise TopologyError(f"dc_source {b.name} has identical pos and neg nodes")


def _fmt_num(val: float | int) -> str:
    if isinstance(val, int) or float(val).is_integer():
        return str(int(val))
    return f"{float(val):g}"


def build_dc_thevenin_graph(data: dict[str, Any]) -> CircuitGraph:
    """Build declarative circuit graph for TH_DC_THV_MAXP_A."""
    e1 = float(data["E1"])
    e2 = float(data["E2"])
    r1 = float(data["R1"])
    r2 = float(data["R2"])
    r3 = float(data["R3"])
    if e1 <= 0 or e2 == 0 or r1 <= 0 or r2 <= 0 or r3 <= 0:
        raise TopologyError("invalid DC circuit parameters for topology")

    e2_pos = "n_e2_r2" if e2 > 0 else "bot_bus"
    e2_neg = "bot_bus" if e2 > 0 else "n_e2_r2"

    graph = CircuitGraph(
        figure_type="dc_two_source_shunt_thevenin",
        nodes=("top_bus", "bot_bus", "n_e1_r1", "n_e2_r2", "term_a", "term_b"),
        branches=(
            Branch("E1", "dc_source", "n_e1_r1", "bot_bus", f"E₁ = {_fmt_num(abs(e1))} V", "n_e1_r1", "bot_bus"),
            Branch("R1", "resistor", "top_bus", "n_e1_r1", f"R₁ = {_fmt_num(r1)} Ω"),
            Branch("E2", "dc_source", "n_e2_r2", "bot_bus", f"E₂ = {_fmt_num(abs(e2))} V", e2_pos, e2_neg),
            Branch("R2", "resistor", "top_bus", "n_e2_r2", f"R₂ = {_fmt_num(r2)} Ω"),
            Branch("R3", "resistor", "top_bus", "bot_bus", f"R₃ = {_fmt_num(r3)} Ω"),
            Branch("wire_a", "wire", "top_bus", "term_a", "a"),
            Branch("wire_b", "wire", "bot_bus", "term_b", "b"),
            Branch("RL", "var_resistor", "term_a", "term_b", "R_L"),
        ),
    )
    graph.validate()
    return graph


def _dc_source_svg(cx: float, cy: float, top_positive: bool, label: str) -> str:
    """Draw a clean IEC/JIS-style DC voltage source symbol centered at (cx, cy), spanning y=[cy-14, cy+14]."""
    # Upper plate at cy-5, lower plate at cy+5
    parts: list[str] = []
    parts.append(f'<line x1="{cx}" y1="{cy - 18}" x2="{cx}" y2="{cy - 5}" stroke="#111" stroke-width="1.6"/>')
    parts.append(f'<line x1="{cx}" y1="{cy + 5}" x2="{cx}" y2="{cy + 18}" stroke="#111" stroke-width="1.6"/>')
    if top_positive:
        # Long thin line on top (+), short thick line on bottom (-)
        parts.append(f'<line x1="{cx - 15}" y1="{cy - 5}" x2="{cx + 15}" y2="{cy - 5}" stroke="#111" stroke-width="1.6"/>')
        parts.append(f'<line x1="{cx - 8}" y1="{cy + 5}" x2="{cx + 8}" y2="{cy + 5}" stroke="#111" stroke-width="3.2"/>')
        parts.append(f'<text x="{cx + 17}" y="{cy - 7}" font-size="11" font-weight="700">+</text>')
        parts.append(f'<text x="{cx + 17}" y="{cy + 13}" font-size="12" font-weight="700">−</text>')
    else:
        # Short thick line on top (-), long thin line on bottom (+)
        parts.append(f'<line x1="{cx - 8}" y1="{cy - 5}" x2="{cx + 8}" y2="{cy - 5}" stroke="#111" stroke-width="3.2"/>')
        parts.append(f'<line x1="{cx - 15}" y1="{cy + 5}" x2="{cx + 15}" y2="{cy + 5}" stroke="#111" stroke-width="1.6"/>')
        parts.append(f'<text x="{cx + 17}" y="{cy - 6}" font-size="12" font-weight="700">−</text>')
        parts.append(f'<text x="{cx + 17}" y="{cy + 13}" font-size="11" font-weight="700">+</text>')
    parts.append(f'<text x="{cx - 20}" y="{cy + 4}" text-anchor="end" font-size="12">{label}</text>')
    return "".join(parts)


def render_dc_thevenin_svg(data: dict[str, Any]) -> tuple[CircuitGraph, str]:
    """Render SVG for TH_DC_THV_MAXP_A directly from CircuitGraph."""
    graph = build_dc_thevenin_graph(data)
    e1 = float(data["E1"])
    e2 = float(data["E2"])
    r1 = float(data["R1"])
    r2 = float(data["R2"])
    r3 = float(data["R3"])

    # Layout coordinates (viewBox 0 0 520 220)
    y_top = 34
    y_bot = 186
    x1 = 96
    x2 = 220
    x3 = 336
    x_term = 398
    x_rl = 456

    elems: list[str] = []
    # Top and bottom buses
    elems.append(f'<line x1="{x1}" y1="{y_top}" x2="{x_term - 4}" y2="{y_top}" stroke="#111" stroke-width="1.8"/>')
    elems.append(f'<line x1="{x1}" y1="{y_bot}" x2="{x_term - 4}" y2="{y_bot}" stroke="#111" stroke-width="1.8"/>')
    # Right side of terminals to RL
    elems.append(f'<line x1="{x_term + 4}" y1="{y_top}" x2="{x_rl}" y2="{y_top}" stroke="#111" stroke-width="1.8"/>')
    elems.append(f'<line x1="{x_term + 4}" y1="{y_bot}" x2="{x_rl}" y2="{y_bot}" stroke="#111" stroke-width="1.8"/>')

    # Branch 1: R1 (top) + E1 (bottom)
    elems.append(f'<line x1="{x1}" y1="{y_top}" x2="{x1}" y2="54" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<rect x="{x1 - 7}" y="54" width="14" height="38" fill="#fff" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<text x="{x1 - 13}" y="77" text-anchor="end">R₁ = {_fmt_num(r1)} Ω</text>')
    elems.append(f'<line x1="{x1}" y1="92" x2="{x1}" y2="122" stroke="#111" stroke-width="1.6"/>')
    elems.append(_dc_source_svg(x1, 140, top_positive=(e1 > 0), label=f"E₁ = {_fmt_num(abs(e1))} V"))
    elems.append(f'<line x1="{x1}" y1="158" x2="{x1}" y2="{y_bot}" stroke="#111" stroke-width="1.6"/>')

    # Branch 2: R2 (top) + E2 (bottom, polarity bound to sign of E2)
    elems.append(f'<circle cx="{x2}" cy="{y_top}" r="3.2" fill="#111"/>')
    elems.append(f'<circle cx="{x2}" cy="{y_bot}" r="3.2" fill="#111"/>')
    elems.append(f'<line x1="{x2}" y1="{y_top}" x2="{x2}" y2="54" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<rect x="{x2 - 7}" y="54" width="14" height="38" fill="#fff" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<text x="{x2 - 13}" y="77" text-anchor="end">R₂ = {_fmt_num(r2)} Ω</text>')
    elems.append(f'<line x1="{x2}" y1="92" x2="{x2}" y2="122" stroke="#111" stroke-width="1.6"/>')
    elems.append(_dc_source_svg(x2, 140, top_positive=(e2 > 0), label=f"E₂ = {_fmt_num(abs(e2))} V"))
    elems.append(f'<line x1="{x2}" y1="158" x2="{x2}" y2="{y_bot}" stroke="#111" stroke-width="1.6"/>')

    # Branch 3: Parallel fixed resistor R3
    elems.append(f'<circle cx="{x3}" cy="{y_top}" r="3.2" fill="#111"/>')
    elems.append(f'<circle cx="{x3}" cy="{y_bot}" r="3.2" fill="#111"/>')
    elems.append(f'<line x1="{x3}" y1="{y_top}" x2="{x3}" y2="86" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<rect x="{x3 - 7}" y="86" width="14" height="48" fill="#fff" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<line x1="{x3}" y1="134" x2="{x3}" y2="{y_bot}" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<text x="{x3 - 13}" y="114" text-anchor="end">R₃ = {_fmt_num(r3)} Ω</text>')

    # Terminals a and b
    elems.append(f'<circle cx="{x_term}" cy="{y_top}" r="4" fill="#fff" stroke="#111" stroke-width="1.8"/>')
    elems.append(f'<text x="{x_term}" y="{y_top - 10}" text-anchor="middle" font-weight="700">a</text>')
    elems.append(f'<circle cx="{x_term}" cy="{y_bot}" r="4" fill="#fff" stroke="#111" stroke-width="1.8"/>')
    elems.append(f'<text x="{x_term}" y="{y_bot + 18}" text-anchor="middle" font-weight="700">b</text>')

    # Branch 4: Variable load resistor R_L
    elems.append(f'<line x1="{x_rl}" y1="{y_top}" x2="{x_rl}" y2="86" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<rect x="{x_rl - 7}" y="86" width="14" height="48" fill="#fff" stroke="#111" stroke-width="1.6"/>')
    elems.append(f'<line x1="{x_rl}" y1="134" x2="{x_rl}" y2="{y_bot}" stroke="#111" stroke-width="1.6"/>')
    # Variable resistor diagonal arrow
    elems.append(f'<line x1="{x_rl - 16}" y1="126" x2="{x_rl + 16}" y2="94" stroke="#111" stroke-width="1.5"/>')
    elems.append(f'<polygon points="{x_rl + 17},{93} {x_rl + 9},{96} {x_rl + 14},{101}" fill="#111"/>')
    elems.append(f'<text x="{x_rl + 20}" y="114" text-anchor="start" font-weight="700">R_L</text>')

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 220" width="520" height="220" '
        'font-family="Noto Sans CJK JP, sans-serif" font-size="12" fill="#111">'
        + "".join(elems)
        + "</svg>"
    )
    return graph, svg


def validate_load_blocks(blocks: Sequence[tuple[int, int, int]]) -> None:
    """Validate step daily load curve blocks: contiguous 0..24h coverage, positive power."""
    if not blocks:
        raise TopologyError("empty load blocks")
    cursor = 0
    for start_h, end_h, p_kw in blocks:
        if start_h != cursor or end_h <= start_h or p_kw <= 0:
            raise TopologyError(f"invalid load block ({start_h}, {end_h}, {p_kw}) at cursor={cursor}")
        cursor = end_h
    if cursor != 24:
        raise TopologyError(f"load blocks must span 24 h exactly, ended at {cursor}")


def render_daily_load_curve_svg(data: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Render step daily load curve SVG for LW_FAC_DEMAND_TRF_B."""
    blocks: list[tuple[int, int, int]] = [tuple(b) for b in data["blocks"]]
    validate_load_blocks(blocks)

    p_max = max(b[2] for b in blocks)
    # Choose a clean y-axis top above p_max
    step_y = 100 if p_max <= 500 else 200
    y_max_axis = ((p_max + step_y - 1) // step_y) * step_y
    if y_max_axis - p_max < step_y * 0.25:
        y_max_axis += step_y

    # Plot box inside viewBox 0 0 540 265
    x0, y0 = 76.0, 212.0
    plot_w, plot_h = 432.0, 168.0  # 18 px per hour

    def map_x(h: float) -> float:
        return x0 + (h / 24.0) * plot_w

    def map_y(p: float) -> float:
        return y0 - (p / y_max_axis) * plot_h

    elems: list[str] = []
    # Background gridlines
    y_val = 0
    while y_val <= y_max_axis:
        yy = map_y(y_val)
        stroke = "#111" if y_val == 0 else "#d4d8df"
        sw = "1.6" if y_val == 0 else "1.0"
        elems.append(f'<line x1="{x0:.1f}" y1="{yy:.1f}" x2="{x0 + plot_w:.1f}" y2="{yy:.1f}" stroke="{stroke}" stroke-width="{sw}"/>')
        elems.append(f'<text x="{x0 - 8:.1f}" y="{yy + 4:.1f}" text-anchor="end" font-size="11">{y_val}</text>')
        y_val += step_y

    # Vertical ticks at block boundaries + 0, 24
    tick_hours = sorted({0, 24} | {b[0] for b in blocks} | {b[1] for b in blocks})
    for h in tick_hours:
        xx = map_x(h)
        if h > 0:
            elems.append(f'<line x1="{xx:.1f}" y1="{y0 - plot_h:.1f}" x2="{xx:.1f}" y2="{y0:.1f}" stroke="#e2e6ec" stroke-width="1.0" stroke-dasharray="3,3"/>')
        elems.append(f'<line x1="{xx:.1f}" y1="{y0:.1f}" x2="{xx:.1f}" y2="{y0 + 5:.1f}" stroke="#111" stroke-width="1.4"/>')
        elems.append(f'<text x="{xx:.1f}" y="{y0 + 20:.1f}" text-anchor="middle" font-size="11">{h}</text>')

    # Step bars + power value labels
    for start_h, end_h, p_kw in blocks:
        bx = map_x(start_h)
        bw = map_x(end_h) - bx
        by = map_y(p_kw)
        bh = y0 - by
        elems.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
            'fill="#dbe8f6" stroke="#1e4b7a" stroke-width="2.0"/>'
        )
        cx = bx + bw / 2.0
        # Place label above bar cleanly
        elems.append(
            f'<text x="{cx:.1f}" y="{by - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#111">'
            f'{p_kw} kW</text>'
        )

    # Axes
    elems.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x0:.1f}" y2="{y0 - plot_h - 12:.1f}" stroke="#111" stroke-width="1.8"/>')
    elems.append(f'<polygon points="{x0:.1f},{y0 - plot_h - 16:.1f} {x0 - 4:.1f},{y0 - plot_h - 8:.1f} {x0 + 4:.1f},{y0 - plot_h - 8:.1f}" fill="#111"/>')
    elems.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x0 + plot_w + 14:.1f}" y2="{y0:.1f}" stroke="#111" stroke-width="1.8"/>')
    elems.append(f'<polygon points="{x0 + plot_w + 18:.1f},{y0:.1f} {x0 + plot_w + 10:.1f},{y0 - 4:.1f} {x0 + plot_w + 10:.1f},{y0 + 4:.1f}" fill="#111"/>')

    # Axis titles
    elems.append(f'<text x="16" y="24" text-anchor="start" font-size="12" font-weight="700">負荷電力 P [kW]</text>')
    elems.append(f'<text x="{x0 + plot_w / 2:.1f}" y="254" text-anchor="middle" font-size="12" font-weight="700">時刻 [h]</text>')

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 540 265" width="540" height="265" '
        'font-family="Noto Sans CJK JP, sans-serif" font-size="12" fill="#111">'
        + "".join(elems)
        + "</svg>"
    )
    meta = {"figure_type": "step_daily_load_curve", "blocks": blocks, "y_max_axis": y_max_axis}
    return meta, svg
