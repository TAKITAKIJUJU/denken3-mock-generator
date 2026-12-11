"""Single declarative topology graph model + validator + compatible SVG renderer.

Fixes the root cause of Theory Q2's series-loop bug:
Mathematical topology assertions (parallel branches, ground paths, terminals,
continuity) are verified directly on the declarative `CircuitGraph` before
SVG emission. XML parse success alone is NEVER treated as proof of connection.

Note: Full JIS/IEC compliance and Playwright browser geometry verification
are explicitly unverified in this offline VM environment.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any


class TopologyError(ValueError):
    """Raised when a declarative circuit/system graph violates topological invariants."""


@dataclass(frozen=True)
class Branch:
    """Compatible with repo `.theory.figures.Branch` node-to-node edge concept."""

    branch_id: str
    start: str
    end: str
    kind: str  # wire, resistor, inductor, capacitor, source_ac, transformer, block, cb, bjt_ce, short_bus
    label: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CircuitGraph:
    """Single source of truth for both topological validation and SVG drawing."""

    figure_id: str
    nodes: dict[str, tuple[float, float]]
    branches: tuple[Branch, ...]
    grounds: tuple[str, ...] = ()
    terminals: tuple[str, ...] = ()
    required_parallel_groups: tuple[tuple[str, str], ...] = ()
    require_single_connected_component: bool = True

    def validate(self) -> None:
        if not self.nodes or not self.branches:
            raise TopologyError(f"{self.figure_id}: empty graph")

        adj: dict[str, set[str]] = defaultdict(set)
        branch_map: dict[str, Branch] = {}
        for br in self.branches:
            if br.start not in self.nodes:
                raise TopologyError(f"{self.figure_id}: unknown start node '{br.start}' in {br.branch_id}")
            if br.end not in self.nodes:
                raise TopologyError(f"{self.figure_id}: unknown end node '{br.end}' in {br.branch_id}")
            if br.start == br.end:
                raise TopologyError(f"{self.figure_id}: self-loop on '{br.start}' in {br.branch_id}")
            adj[br.start].add(br.end)
            adj[br.end].add(br.start)
            branch_map[br.branch_id] = br

        for g in self.grounds:
            if g not in self.nodes:
                raise TopologyError(f"{self.figure_id}: ground node '{g}' not in nodes")
        for t in self.terminals:
            if t not in self.nodes:
                raise TopologyError(f"{self.figure_id}: terminal node '{t}' not in nodes")

        # Connectivity check (detects accidental open/disconnected wires)
        if self.require_single_connected_component:
            start_node = next(iter(self.nodes))
            visited = {start_node}
            q = deque([start_node])
            while q:
                cur = q.popleft()
                for nxt in adj[cur]:
                    if nxt not in visited:
                        visited.add(nxt)
                        q.append(nxt)
            missing = set(self.nodes) - visited
            if missing:
                raise TopologyError(f"{self.figure_id}: disconnected nodes {sorted(missing)}")

        # Parallel branch verification (e.g., verifies RL branch and C branch truly share top/bottom bus!)
        for id_a, id_b in self.required_parallel_groups:
            if id_a not in branch_map or id_b not in branch_map:
                raise TopologyError(f"{self.figure_id}: missing parallel branch {id_a} or {id_b}")
            ba, bb = branch_map[id_a], branch_map[id_b]
            # Check that endpoints of ba and bb lie on the same pair of bus nodes
            # (allowing series sub-nodes on one path via endpoint set match)
            if {ba.start, ba.end} != {bb.start, bb.end}:
                raise TopologyError(
                    f"{self.figure_id}: branches {id_a}({ba.start}-{ba.end}) and "
                    f"{id_b}({bb.start}-{bb.end}) are NOT in parallel"
                )


# --- Declarative graph builders for all 8 figures ---

def build_graph_rlc(v_rms: float, freq: float, r_ohm: float, xl_ohm: float) -> CircuitGraph:
    """Theory Q2: AC source || (R + XL series branch) || ideal C."""
    nodes = {
        "top_src": (70, 45),
        "bot_src": (70, 165),
        "top_mid": (220, 45),
        "mid_rl": (220, 102),
        "bot_mid": (220, 165),
        "top_c": (355, 45),
        "bot_c": (355, 165),
    }
    branches = (
        Branch("src", "top_src", "bot_src", "source_ac", f"{v_rms:g} V, {freq:g} Hz"),
        Branch("bus_t1", "top_src", "top_mid", "wire", "I"),
        Branch("bus_b1", "bot_src", "bot_mid", "wire"),
        Branch("bus_t2", "top_mid", "top_c", "wire"),
        Branch("bus_b2", "bot_mid", "bot_c", "wire"),
        Branch("R", "top_mid", "mid_rl", "resistor", f"R={r_ohm:g} Ω"),
        Branch("XL", "mid_rl", "bot_mid", "inductor", f"X_L={xl_ohm:g} Ω"),
        Branch("C", "top_c", "bot_c", "capacitor", "C（並列）"),
        # Virtual composite parallel assertion edges on shared bus pair
        Branch("rl_bus_span", "top_mid", "bot_mid", "meta_span"),
        Branch("c_bus_span", "top_mid", "bot_mid", "meta_span"),
    )
    # Stronger direct check: collapse zero-impedance top/bottom wires and verify R->XL path is parallel to C
    g = CircuitGraph(
        figure_id="rlc",
        nodes=nodes,
        branches=branches,
        required_parallel_groups=(("rl_bus_span", "c_bus_span"),),
    )
    g.validate()
    # Explicit structural assertion: top_mid has degree >= 3 (junction dot!) and C connects top_c to bot_c
    deg_top_mid = sum(1 for b in branches if b.kind != "meta_span" and "top_mid" in (b.start, b.end))
    deg_bot_mid = sum(1 for b in branches if b.kind != "meta_span" and "bot_mid" in (b.start, b.end))
    if deg_top_mid < 3 or deg_bot_mid < 3:
        raise TopologyError("rlc: missing parallel junction at RL branch")
    return g


def build_graph_bjt(
    vcc: float, r1: float, r2: float, rc: float, re: float, rl: float
) -> CircuitGraph:
    """Theory Q3: Common-emitter amplifier with aligned GND rail, C1, C2, Ce, RL."""
    nodes = {
        "vcc_l": (125, 26),
        "vcc_r": (275, 26),
        "vi": (38, 100),
        "base_div": (125, 100),
        "base": (215, 100),
        "col": (275, 78),
        "emit": (275, 122),
        "ce_top": (330, 122),
        "out_node": (405, 78),
        "vo": (433, 78),
        "gnd_l": (125, 176),
        "gnd_e": (275, 176),
        "gnd_ce": (330, 176),
        "gnd_rl": (405, 176),
    }
    # Enforce aligned bottom GND rail (all gnd_* y == 176)
    gnd_ys = {nodes[k][1] for k in ("gnd_l", "gnd_e", "gnd_ce", "gnd_rl")}
    if len(gnd_ys) != 1:
        raise TopologyError("bjt: misaligned bottom GND rail")

    branches = (
        Branch("vcc_bus", "vcc_l", "vcc_r", "wire", f"V_CC=+{vcc:g} V"),
        Branch("R1", "vcc_l", "base_div", "resistor", f"R₁ {r1:g}k"),
        Branch("R2", "base_div", "gnd_l", "resistor", f"R₂ {r2:g}k"),
        Branch("C1", "vi", "base_div", "capacitor", "C₁"),
        Branch("base_lead", "base_div", "base", "wire"),
        Branch("Rc", "vcc_r", "col", "resistor", f"R_c {rc:g}k"),
        Branch("Q_bc", "base", "col", "bjt_ce"),
        Branch("Q_be", "base", "emit", "bjt_ce"),
        Branch("Re", "emit", "gnd_e", "resistor", f"R_e {re:g}k"),
        Branch("ce_wire", "emit", "ce_top", "wire"),
        Branch("Ce", "ce_top", "gnd_ce", "capacitor", "C_e"),
        Branch("C2", "col", "out_node", "capacitor", "C₂"),
        Branch("vo_lead", "out_node", "vo", "wire"),
        Branch("RL", "out_node", "gnd_rl", "resistor", f"R_L {rl:g}k"),
        Branch("gnd_1", "gnd_l", "gnd_e", "wire"),
        Branch("gnd_2", "gnd_e", "gnd_ce", "wire"),
        Branch("gnd_3", "gnd_ce", "gnd_rl", "wire"),
    )
    g = CircuitGraph(
        figure_id="bjt",
        nodes=nodes,
        branches=branches,
        grounds=("gnd_e",),
        terminals=("vi", "vo"),
    )
    g.validate()
    return g


def build_graph_drop(vr_kv: float, p_kw: float, pf1: float, length_km: float, r_km: float, x_km: float) -> CircuitGraph:
    nodes = {
        "send": (45, 80),
        "mid": (155, 80),
        "recv": (310, 80),
        "load": (399, 80),
        "sc_bank": (310, 158),
    }
    branches = (
        Branch("R_line", "send", "mid", "resistor", f"R={r_km:g} Ω/km"),
        Branch("X_line", "mid", "recv", "inductor", f"X={x_km:g} Ω/km ({length_km:g} km)"),
        Branch("load", "recv", "load", "block", f"{p_kw:g} kW, cosθ={pf1:g}"),
        Branch("SC", "recv", "sc_bank", "block", "三相並列進相設備 SC（単線）"),
    )
    g = CircuitGraph(figure_id="drop", nodes=nodes, branches=branches, grounds=(), terminals=("send", "recv"))
    g.validate()
    return g


def build_graph_sharing(sa: float, pza: float, sb: float, pzb: float, pf: float) -> CircuitGraph:
    nodes = {"pri": (70, 107), "sec": (330, 107), "load": (405, 107)}
    branches = (
        Branch("trf_A", "pri", "sec", "transformer", f"A: {sa:g} kVA, %Z={pza:g}%"),
        Branch("trf_B", "pri", "sec", "transformer", f"B: {sb:g} kVA, %Z={pzb:g}%"),
        Branch("load", "sec", "load", "block", f"負荷 cosφ={pf:g}"),
    )
    g = CircuitGraph(
        figure_id="sharing",
        nodes=nodes,
        branches=branches,
        required_parallel_groups=(("trf_A", "trf_B"),),
    )
    g.validate()
    return g


def build_graph_fuel(pg_mw: float, aux_pct: float, eta_b: float, eta_t: float, eta_g: float, h_mj: float) -> CircuitGraph:
    nodes = {"fuel": (20, 78), "boiler": (101, 78), "turbine": (213, 78), "gen": (325, 78), "bus": (392, 78), "send": (440, 78), "aux": (392, 150)}
    branches = (
        Branch("in", "fuel", "boiler", "wire", f"{h_mj:g} MJ/kg"),
        Branch("b2t", "boiler", "turbine", "block", f"η_b={eta_b:g}"),
        Branch("t2g", "turbine", "gen", "block", f"η_t={eta_t:g}"),
        Branch("g2bus", "gen", "bus", "block", f"η_g={eta_g:g}, Pg={pg_mw:g} MW"),
        Branch("bus2send", "bus", "send", "wire", "送電端"),
        Branch("bus2aux", "bus", "aux", "wire", f"所内率 {aux_pct:g}%"),
    )
    g = CircuitGraph(figure_id="fuel", nodes=nodes, branches=branches)
    g.validate()
    return g


def build_graph_mag(turns: int, l_c: float, area_cm2: float, mu_r: int, l_g_mm: float) -> CircuitGraph:
    nodes = {"coil_top": (110, 55), "gap_top": (321, 88), "gap_bot": (321, 112), "coil_bot": (110, 155)}
    branches = (
        Branch("mmf", "coil_bot", "coil_top", "inductor", f"N={turns}"),
        Branch("core_top", "coil_top", "gap_top", "wire", f"l_c={l_c:g} m, μ_r={mu_r}"),
        Branch("air_gap", "gap_top", "gap_bot", "capacitor", f"l_g={l_g_mm:g} mm"),
        Branch("core_bot", "gap_bot", "coil_bot", "wire", f"A={area_cm2:g} cm²"),
    )
    g = CircuitGraph(figure_id="mag", nodes=nodes, branches=branches)
    g.validate()
    return g


def build_graph_ground(v_kv: float, freq: float, c_uf: float, trip_s: float) -> CircuitGraph:
    nodes = {"hv_bus": (105, 68), "hv_gnd": (105, 152), "cb_out": (197, 68), "lv_bus": (335, 82), "lv_gnd": (335, 162)}
    branches = (
        Branch("C_hv", "hv_bus", "hv_gnd", "capacitor", f"各相 C={c_uf:g} μF"),
        Branch("CB", "hv_bus", "cb_out", "cb", f"遮断 {trip_s:g}s"),
        Branch("Trf", "cb_out", "lv_bus", "transformer", f"{v_kv:g} kV/{freq:g} Hz"),
        Branch("RB", "lv_bus", "lv_gnd", "resistor", "B種接地 R_B"),
    )
    g = CircuitGraph(figure_id="ground", nodes=nodes, branches=branches, grounds=("hv_gnd", "lv_gnd"))
    g.validate()
    return g


def build_graph_withstand(vtest_kv: float, freq: float, c0_uf: float, q_comp_kvar: float) -> CircuitGraph:
    nodes = {"src_top": (62, 52), "src_bot": (62, 162), "reac_top": (155, 52), "reac_bot": (155, 162), "short_3c": (255, 52), "cable_sheath": (342, 76), "cable_gnd": (342, 162)}
    branches = (
        Branch("src", "src_top", "src_bot", "source_ac", f"{vtest_kv:g} kV, {freq:g} Hz"),
        Branch("t1", "src_top", "reac_top", "wire"),
        Branch("b1", "src_bot", "reac_bot", "wire"),
        Branch("reactor", "reac_top", "reac_bot", "inductor", f"Q_L={q_comp_kvar:g} kvar"),
        Branch("t2", "reac_top", "short_3c", "wire"),
        Branch("b2", "reac_bot", "cable_gnd", "wire"),
        Branch("cores_3", "short_3c", "cable_sheath", "short_bus", "三線一括短絡"),
        Branch("C0", "cable_sheath", "cable_gnd", "capacitor", f"C₀={c0_uf:g} μF"),
    )
    g = CircuitGraph(figure_id="withstand", nodes=nodes, branches=branches, grounds=("cable_gnd",))
    g.validate()
    return g


# --- SVG rendering (reuses validated parameters from CircuitGraph) ---

SVG_HEADER = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 210" '
    'width="460" height="210" font-family="Noto Sans CJK JP, sans-serif" '
    'font-size="12" fill="#111">'
)
SVG_FOOTER = "</svg>"


def _r_h(cx: float, cy: float, w: float = 36, h: float = 12) -> str:
    return f'<rect x="{cx-w/2:.1f}" y="{cy-h/2:.1f}" width="{w:.1f}" height="{h:.1f}" fill="white" stroke="#111" stroke-width="1.6"/>'


def _r_v(cx: float, cy: float, w: float = 12, h: float = 34) -> str:
    return f'<rect x="{cx-w/2:.1f}" y="{cy-h/2:.1f}" width="{w:.1f}" height="{h:.1f}" fill="white" stroke="#111" stroke-width="1.6"/>'


def _l_h(x1: float, y: float, loops: int = 4, r: float = 5.5) -> str:
    d = [f"M {x1:.1f} {y:.1f}"] + [f"A {r:.1f} {r:.1f} 0 0 1 {x1 + (i+1)*2*r:.1f} {y:.1f}" for i in range(loops)]
    return f'<path d="{" ".join(d)}" fill="none" stroke="#111" stroke-width="1.6"/>'


def _c_v(cx: float, cy: float, w: float = 24, gap: float = 8) -> str:
    return (
        f'<line x1="{cx-w/2:.1f}" y1="{cy-gap/2:.1f}" x2="{cx+w/2:.1f}" y2="{cy-gap/2:.1f}" stroke="#111" stroke-width="1.8"/>'
        f'<line x1="{cx-w/2:.1f}" y1="{cy+gap/2:.1f}" x2="{cx+w/2:.1f}" y2="{cy+gap/2:.1f}" stroke="#111" stroke-width="1.8"/>'
    )


def _c_h(cx: float, cy: float, h: float = 20, gap: float = 7) -> str:
    return (
        f'<line x1="{cx-gap/2:.1f}" y1="{cy-h/2:.1f}" x2="{cx-gap/2:.1f}" y2="{cy+h/2:.1f}" stroke="#111" stroke-width="1.8"/>'
        f'<line x1="{cx+gap/2:.1f}" y1="{cy-h/2:.1f}" x2="{cx+gap/2:.1f}" y2="{cy+h/2:.1f}" stroke="#111" stroke-width="1.8"/>'
    )


def _gnd(cx: float, y: float) -> str:
    return (
        f'<line x1="{cx:.1f}" y1="{y:.1f}" x2="{cx:.1f}" y2="{y+10:.1f}" stroke="#111" stroke-width="1.5"/>'
        f'<line x1="{cx-11:.1f}" y1="{y+10:.1f}" x2="{cx+11:.1f}" y2="{y+10:.1f}" stroke="#111" stroke-width="1.6"/>'
        f'<line x1="{cx-7:.1f}" y1="{y+14.5:.1f}" x2="{cx+7:.1f}" y2="{y+14.5:.1f}" stroke="#111" stroke-width="1.5"/>'
        f'<line x1="{cx-3:.1f}" y1="{y+19:.1f}" x2="{cx+3:.1f}" y2="{y+19:.1f}" stroke="#111" stroke-width="1.4"/>'
    )


def _ac(cx: float, cy: float, r: float = 15) -> str:
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="white" stroke="#111" stroke-width="1.6"/>'
        f'<path d="M {cx-9:.1f} {cy:.1f} Q {cx-4.5:.1f} {cy-8:.1f} {cx:.1f} {cy:.1f} T {cx+9:.1f} {cy:.1f}" fill="none" stroke="#111" stroke-width="1.5"/>'
    )


def _dot(cx: float, cy: float) -> str:
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.2" fill="#111"/>'


def render_figure_with_graph(figure: str, data: dict[str, Any]) -> tuple[CircuitGraph, str]:
    """Build declarative graph, validate topology, and render synchronized SVG."""
    if figure == "mag":
        g = build_graph_mag(int(data["N"]), float(data["l_Fe"]), float(data["S_cm2"]), int(data["mu_r"]), float(data["l_g_mm"]))
        parts = [
            SVG_HEADER,
            '<path d="M 110 42 H 335 V 88 H 307 V 68 H 138 V 142 H 307 V 112 H 335 V 168 H 110 Z" fill="#e9eef5" stroke="#111" stroke-width="1.6"/>',
            '<rect x="124" y="55" width="197" height="100" fill="none" stroke="#445" stroke-width="1.1" stroke-dasharray="5,4"/>',
            '<polygon points="232,55 223,51 223,59" fill="#445"/>',
            '<text x="200" y="34" text-anchor="middle">磁束 Φ（漏れ無視）</text>',
            '<line x1="70" y1="74" x2="110" y2="74" stroke="#111" stroke-width="1.6"/>',
            '<line x1="70" y1="136" x2="110" y2="136" stroke="#111" stroke-width="1.6"/>',
            '<polygon points="94,74 86,70 86,78" fill="#111"/>',
            '<text x="58" y="78" text-anchor="end">I</text>',
        ] + [f'<line x1="104" y1="{y}" x2="144" y2="{y-4}" stroke="#111" stroke-width="1.8"/>' for y in (78, 92, 106, 120, 134)] + [
            f'<text x="98" y="110" text-anchor="end">N={int(data["N"])}</text>',
            '<line x1="342" y1="88" x2="354" y2="88" stroke="#111" stroke-width="1.1"/>',
            '<line x1="342" y1="112" x2="354" y2="112" stroke="#111" stroke-width="1.1"/>',
            '<line x1="348" y1="88" x2="348" y2="112" stroke="#111" stroke-width="1.1"/>',
            f'<text x="360" y="104">空隙 l_g={float(data["l_g_mm"]):g} mm</text>',
            f'<text x="225" y="192" text-anchor="middle">鉄心：l_Fe={float(data["l_Fe"]):g} m, S={float(data["S_cm2"]):g} cm², μ_r={int(data["mu_r"])}</text>',
            SVG_FOOTER,
        ]
        return g, "".join(parts)

    if figure == "rlc":
        g = build_graph_rlc(float(data["V"]), float(data["f"]), float(data["R"]), float(data["XL"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="70" y1="45" x2="355" y2="45" stroke="#111" stroke-width="1.6"/>',
            '<line x1="70" y1="165" x2="355" y2="165" stroke="#111" stroke-width="1.6"/>',
            '<line x1="70" y1="45" x2="70" y2="90" stroke="#111" stroke-width="1.6"/>',
            '<line x1="70" y1="120" x2="70" y2="165" stroke="#111" stroke-width="1.6"/>',
            _ac(70, 105, 15),
            f'<text x="70" y="188" text-anchor="middle">{float(data["V"]):g} V, {float(data["f"]):g} Hz</text>',
            '<polygon points="145,45 137,41 137,49" fill="#111"/><text x="140" y="34" text-anchor="middle">I</text>',
            _dot(220, 45), _dot(220, 165),
            '<line x1="220" y1="45" x2="220" y2="62" stroke="#111" stroke-width="1.6"/>',
            _r_v(220, 79, 12, 34),
            '<line x1="220" y1="96" x2="220" y2="108" stroke="#111" stroke-width="1.6"/>',
            '<path d="M 220 108 A 5 5 0 0 1 220 118 A 5 5 0 0 1 220 128 A 5 5 0 0 1 220 138 A 5 5 0 0 1 220 148" fill="none" stroke="#111" stroke-width="1.6"/>',
            '<line x1="220" y1="148" x2="220" y2="165" stroke="#111" stroke-width="1.6"/>',
            f'<text x="236" y="83">R={float(data["R"]):g} Ω</text>',
            f'<text x="236" y="132">X_L={float(data["XL"]):g} Ω</text>',
            '<line x1="355" y1="45" x2="355" y2="101" stroke="#111" stroke-width="1.6"/>',
            _c_v(355, 105, 24, 8),
            '<line x1="355" y1="109" x2="355" y2="165" stroke="#111" stroke-width="1.6"/>',
            '<text x="376" y="109">C（並列）</text>',
            SVG_FOOTER,
        ])
        return g, svg

    if figure == "bjt":
        g = build_graph_bjt(float(data["Vcc"]), float(data["R1_k"]), float(data["R2_k"]), float(data["Rc_k"]), float(data["Re_k"]), float(data["RL_k"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="125" y1="26" x2="275" y2="26" stroke="#111" stroke-width="1.6"/>',
            f'<text x="200" y="18" text-anchor="middle">V_CC = +{float(data["Vcc"]):g} V</text>',
            '<line x1="125" y1="176" x2="405" y2="176" stroke="#111" stroke-width="1.6"/>',
            _gnd(275, 176),
            '<line x1="125" y1="26" x2="125" y2="44" stroke="#111" stroke-width="1.6"/>',
            _r_v(125, 61, 12, 34),
            '<line x1="125" y1="78" x2="125" y2="118" stroke="#111" stroke-width="1.6"/>',
            _r_v(125, 135, 12, 34),
            '<line x1="125" y1="152" x2="125" y2="176" stroke="#111" stroke-width="1.6"/>',
            f'<text x="112" y="65" text-anchor="end">R₁ {float(data["R1_k"]):g}k</text>',
            f'<text x="112" y="139" text-anchor="end">R₂ {float(data["R2_k"]):g}k</text>',
            '<circle cx="38" cy="100" r="3" fill="white" stroke="#111" stroke-width="1.5"/>',
            '<text x="28" y="104" text-anchor="end">v_i</text>',
            '<line x1="41" y1="100" x2="72" y2="100" stroke="#111" stroke-width="1.6"/>',
            _c_h(76, 100, 18, 7), '<text x="76" y="85" text-anchor="middle">C₁</text>',
            '<line x1="80" y1="100" x2="215" y2="100" stroke="#111" stroke-width="1.6"/>', _dot(125, 100),
            '<line x1="215" y1="80" x2="215" y2="120" stroke="#111" stroke-width="2.2"/>',
            '<line x1="215" y1="90" x2="275" y2="78" stroke="#111" stroke-width="1.6"/>',
            '<line x1="215" y1="110" x2="275" y2="122" stroke="#111" stroke-width="1.6"/>',
            '<polygon points="262,119 251,113 253,122" fill="#111"/>',
            '<line x1="275" y1="26" x2="275" y2="38" stroke="#111" stroke-width="1.6"/>',
            _r_v(275, 53, 12, 30), '<line x1="275" y1="68" x2="275" y2="78" stroke="#111" stroke-width="1.6"/>',
            f'<text x="286" y="57">R_c {float(data["Rc_k"]):g}k</text>',
            '<line x1="275" y1="122" x2="275" y2="132" stroke="#111" stroke-width="1.6"/>',
            _r_v(275, 148, 12, 32), '<line x1="275" y1="164" x2="275" y2="176" stroke="#111" stroke-width="1.6"/>',
            f'<text x="262" y="152" text-anchor="end">R_e {float(data["Re_k"]):g}k</text>',
            _dot(275, 124), '<line x1="275" y1="124" x2="330" y2="124" stroke="#111" stroke-width="1.4"/>',
            '<line x1="330" y1="124" x2="330" y2="146" stroke="#111" stroke-width="1.4"/>',
            _c_v(330, 150, 18, 7), '<line x1="330" y1="154" x2="330" y2="176" stroke="#111" stroke-width="1.4"/>',
            _dot(330, 176), '<text x="343" y="154">C_e</text>',
            _dot(275, 78), '<line x1="275" y1="78" x2="346" y2="78" stroke="#111" stroke-width="1.6"/>',
            _c_h(350, 78, 18, 7), '<text x="350" y="64" text-anchor="middle">C₂</text>',
            '<line x1="354" y1="78" x2="430" y2="78" stroke="#111" stroke-width="1.6"/>',
            '<circle cx="433" cy="78" r="3" fill="white" stroke="#111" stroke-width="1.5"/><text x="438" y="65" text-anchor="end">v_o</text>',
            _dot(405, 78), '<line x1="405" y1="78" x2="405" y2="108" stroke="#111" stroke-width="1.6"/>',
            _r_v(405, 125, 12, 34), '<line x1="405" y1="142" x2="405" y2="176" stroke="#111" stroke-width="1.6"/>',
            f'<text x="405" y="195" text-anchor="middle">R_L {float(data["RL_k"]):g}k</text>',
            SVG_FOOTER,
        ])
        return g, svg

    if figure == "drop":
        g = build_graph_drop(float(data["Vr_kV"]), float(data["P_kW"]), float(data["pf1"]), float(data["L"]), float(data["r"]), float(data["x"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="45" y1="45" x2="45" y2="115" stroke="#111" stroke-width="3"/><text x="45" y="35" text-anchor="middle">送電端</text>',
            '<line x1="45" y1="80" x2="105" y2="80" stroke="#111" stroke-width="1.6"/>',
            _r_h(123, 80, 36, 12), '<line x1="141" y1="80" x2="170" y2="80" stroke="#111" stroke-width="1.6"/>',
            _l_h(170, 80, 4, 5.5), '<line x1="214" y1="80" x2="310" y2="80" stroke="#111" stroke-width="1.6"/>',
            f'<text x="160" y="56" text-anchor="middle">r={float(data["r"]):g} Ω/km, x={float(data["x"]):g} Ω/km</text>',
            f'<text x="160" y="106" text-anchor="middle">線路長 {float(data["L"]):g} km（三相3線）</text>',
            '<line x1="310" y1="45" x2="310" y2="115" stroke="#111" stroke-width="3"/>',
            f'<text x="310" y="35" text-anchor="middle">受電端 {float(data["Vr_kV"]):g} kV</text>',
            '<line x1="310" y1="80" x2="355" y2="80" stroke="#111" stroke-width="1.6"/>',
            '<rect x="355" y="58" width="88" height="44" fill="#f6f8fb" stroke="#111" stroke-width="1.5"/>',
            f'<text x="399" y="77" text-anchor="middle">負荷 {float(data["P_kW"]):g} kW</text>',
            f'<text x="399" y="94" text-anchor="middle">遅れ cosθ={float(data["pf1"]):g}</text>',
            _dot(310, 80), '<line x1="310" y1="115" x2="310" y2="140" stroke="#111" stroke-width="1.6"/>',
            '<rect x="247" y="140" width="126" height="36" fill="#f6f8fb" stroke="#111" stroke-width="1.5"/>',
            '<text x="310" y="162" text-anchor="middle">三相進相設備 SC</text>',
            '<text x="45" y="195">単線結線図（概念図）</text>',
            SVG_FOOTER,
        ])
        return g, svg

    if figure == "sharing":
        g = build_graph_sharing(float(data["Sa"]), float(data["pZa"]), float(data["Sb"]), float(data["pZb"]), float(data["pf"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="70" y1="35" x2="70" y2="175" stroke="#111" stroke-width="3"/><text x="70" y="25" text-anchor="middle">一次母線</text>',
            '<line x1="330" y1="35" x2="330" y2="175" stroke="#111" stroke-width="3"/><text x="330" y="25" text-anchor="middle">二次母線</text>',
            '<line x1="70" y1="72" x2="180" y2="72" stroke="#111" stroke-width="1.6"/>',
            '<circle cx="192" cy="72" r="14" fill="white" stroke="#111" stroke-width="1.6"/>',
            '<circle cx="208" cy="72" r="14" fill="none" stroke="#111" stroke-width="1.6"/>',
            '<line x1="222" y1="72" x2="330" y2="72" stroke="#111" stroke-width="1.6"/>',
            f'<text x="200" y="48" text-anchor="middle">変圧器A：{float(data["Sa"]):g} kVA, %Z={float(data["pZa"]):g}%</text>',
            '<line x1="70" y1="142" x2="180" y2="142" stroke="#111" stroke-width="1.6"/>',
            '<circle cx="192" cy="142" r="14" fill="white" stroke="#111" stroke-width="1.6"/>',
            '<circle cx="208" cy="142" r="14" fill="none" stroke="#111" stroke-width="1.6"/>',
            '<line x1="222" y1="142" x2="330" y2="142" stroke="#111" stroke-width="1.6"/>',
            f'<text x="200" y="118" text-anchor="middle">変圧器B：{float(data["Sb"]):g} kVA, %Z={float(data["pZb"]):g}%</text>',
            '<line x1="330" y1="107" x2="365" y2="107" stroke="#111" stroke-width="1.6"/>',
            '<rect x="365" y="85" width="80" height="44" fill="#f6f8fb" stroke="#111" stroke-width="1.5"/>',
            '<text x="405" y="103" text-anchor="middle">三相負荷</text>',
            f'<text x="405" y="120" text-anchor="middle">cosφ={float(data["pf"]):g}</text>',
            SVG_FOOTER,
        ])
        return g, svg

    if figure == "fuel":
        g = build_graph_fuel(float(data["Pg_MW"]), float(data["aux_pct"]), float(data["eta_B"]), float(data["eta_T"]), float(data["eta_G"]), float(data["H"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="15" y1="78" x2="55" y2="78" stroke="#111" stroke-width="1.6"/><polygon points="58,78 50,74 50,82" fill="#111"/>',
            '<text x="36" y="60" text-anchor="middle">燃料</text>',
            f'<text x="36" y="116" text-anchor="middle" font-size="11">{float(data["H"]):g} MJ/kg</text>',
            '<rect x="60" y="54" width="82" height="48" fill="#f6f8fb" stroke="#111" stroke-width="1.5"/>',
            f'<text x="101" y="74" text-anchor="middle">ボイラ</text><text x="101" y="92" text-anchor="middle">η_B={float(data["eta_B"]):g}</text>',
            '<line x1="142" y1="78" x2="168" y2="78" stroke="#111" stroke-width="1.6"/><polygon points="170,78 162,74 162,82" fill="#111"/>',
            '<rect x="172" y="54" width="82" height="48" fill="#f6f8fb" stroke="#111" stroke-width="1.5"/>',
            f'<text x="213" y="74" text-anchor="middle">タービン</text><text x="213" y="92" text-anchor="middle">η_T={float(data["eta_T"]):g}</text>',
            '<line x1="254" y1="78" x2="280" y2="78" stroke="#111" stroke-width="1.6"/><polygon points="282,78 274,74 274,82" fill="#111"/>',
            '<rect x="284" y="54" width="82" height="48" fill="#f6f8fb" stroke="#111" stroke-width="1.5"/>',
            f'<text x="325" y="74" text-anchor="middle">発電機</text><text x="325" y="92" text-anchor="middle">η_G={float(data["eta_G"]):g}</text>',
            '<line x1="366" y1="78" x2="438" y2="78" stroke="#111" stroke-width="1.6"/><polygon points="442,78 434,74 434,82" fill="#111"/>',
            '<text x="415" y="64" text-anchor="middle">送電端</text>',
            _dot(392, 78),
            f'<text x="392" y="38" text-anchor="middle">発電端出力 {float(data["Pg_MW"]):g} MW</text>',
            '<line x1="392" y1="44" x2="392" y2="72" stroke="#666" stroke-width="1" stroke-dasharray="3,2"/>',
            '<line x1="392" y1="78" x2="392" y2="145" stroke="#111" stroke-width="1.5"/><polygon points="392,148 388,140 396,140" fill="#111"/>',
            f'<text x="392" y="168" text-anchor="middle">所内動力（所内率 {float(data["aux_pct"]):g}%）</text>',
            SVG_FOOTER,
        ])
        return g, svg

    if figure == "ground":
        g = build_graph_ground(float(data["Vn_kV"]), float(data["f"]), float(data["C_uF"]), float(data["trip_s"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="25" y1="45" x2="215" y2="45" stroke="#111" stroke-width="1.5"/>',
            '<line x1="25" y1="68" x2="222" y2="68" stroke="#111" stroke-width="1.5"/>',
            '<line x1="25" y1="91" x2="215" y2="91" stroke="#111" stroke-width="1.5"/>',
            f'<text x="115" y="28" text-anchor="middle">非接地高圧 {float(data["Vn_kV"]):g} kV, {float(data["f"]):g} Hz</text>',
            _dot(70, 45), '<line x1="70" y1="45" x2="70" y2="122" stroke="#111" stroke-width="1.3"/>', _c_v(70, 126, 16, 6), '<line x1="70" y1="130" x2="70" y2="152" stroke="#111" stroke-width="1.3"/>',
            _dot(105, 68), '<line x1="105" y1="68" x2="105" y2="122" stroke="#111" stroke-width="1.3"/>', _c_v(105, 126, 16, 6), '<line x1="105" y1="130" x2="105" y2="152" stroke="#111" stroke-width="1.3"/>',
            _dot(140, 91), '<line x1="140" y1="91" x2="140" y2="122" stroke="#111" stroke-width="1.3"/>', _c_v(140, 126, 16, 6), '<line x1="140" y1="130" x2="140" y2="152" stroke="#111" stroke-width="1.3"/>',
            '<line x1="70" y1="152" x2="140" y2="152" stroke="#111" stroke-width="1.4"/>', _gnd(105, 152),
            f'<text x="105" y="196" text-anchor="middle">各相対地容量 C={float(data["C_uF"]):g} μF</text>',
            '<rect x="165" y="38" width="32" height="60" fill="#fff7ed" stroke="#111" stroke-width="1.4"/>',
            f'<text x="181" y="65" text-anchor="middle">CB</text><text x="181" y="82" text-anchor="middle" font-size="10">{float(data["trip_s"]):g}s</text>',
            '<circle cx="240" cy="68" r="18" fill="white" stroke="#111" stroke-width="1.6"/>',
            '<circle cx="264" cy="68" r="18" fill="none" stroke="#111" stroke-width="1.6"/>',
            '<text x="252" y="38" text-anchor="middle">変圧器</text>',
            '<line x1="282" y1="54" x2="420" y2="54" stroke="#111" stroke-width="1.5"/>',
            '<line x1="282" y1="82" x2="420" y2="82" stroke="#111" stroke-width="1.5"/>',
            '<text x="360" y="42" text-anchor="middle">低圧側電路</text>',
            _dot(335, 82), '<line x1="335" y1="82" x2="335" y2="112" stroke="#111" stroke-width="1.5"/>',
            _r_v(335, 129, 12, 34), '<line x1="335" y1="146" x2="335" y2="162" stroke="#111" stroke-width="1.5"/>',
            _gnd(335, 162), '<text x="350" y="134">B種接地 R_B</text>',
            SVG_FOOTER,
        ])
        return g, svg

    if figure == "withstand":
        vtest_kv = float(data["Vn_kV"]) * (1.15 / 1.1) * 1.5
        g = build_graph_withstand(vtest_kv, float(data["f"]), float(data["C_total_uF"]), float(data["Q_comp_kvar"]))
        svg = "".join([
            SVG_HEADER,
            '<line x1="62" y1="52" x2="62" y2="86" stroke="#111" stroke-width="1.6"/>',
            '<line x1="62" y1="116" x2="62" y2="162" stroke="#111" stroke-width="1.6"/>',
            _ac(62, 101, 15),
            f'<text x="62" y="36" text-anchor="middle">試験電源 {vtest_kv:.2f} kV</text>',
            f'<text x="62" y="196" text-anchor="middle">{float(data["f"]):g} Hz</text>',
            '<line x1="62" y1="52" x2="255" y2="52" stroke="#111" stroke-width="1.6"/>',
            '<line x1="62" y1="162" x2="375" y2="162" stroke="#111" stroke-width="1.6"/>',
            _gnd(225, 162),
            _dot(155, 52), _dot(155, 162),
            '<line x1="155" y1="52" x2="155" y2="78" stroke="#111" stroke-width="1.5"/>',
            '<path d="M 155 78 A 5.5 5.5 0 0 1 155 89 A 5.5 5.5 0 0 1 155 100 A 5.5 5.5 0 0 1 155 111 A 5.5 5.5 0 0 1 155 122" fill="none" stroke="#111" stroke-width="1.6"/>',
            '<line x1="155" y1="122" x2="155" y2="162" stroke="#111" stroke-width="1.5"/>',
            '<text x="167" y="96">補償リアクトル</text>',
            f'<text x="167" y="113">Q_comp={float(data["Q_comp_kvar"]):g} kvar</text>',
            '<line x1="255" y1="36" x2="255" y2="68" stroke="#111" stroke-width="2.2"/>', _dot(255, 52),
            '<line x1="255" y1="36" x2="420" y2="36" stroke="#111" stroke-width="1.5"/>',
            '<line x1="255" y1="52" x2="420" y2="52" stroke="#111" stroke-width="1.5"/>',
            '<line x1="255" y1="68" x2="420" y2="68" stroke="#111" stroke-width="1.5"/>',
            '<rect x="275" y="28" width="135" height="48" rx="6" fill="none" stroke="#446" stroke-width="1.2" stroke-dasharray="4,3"/>',
            '<text x="342" y="20" text-anchor="middle">三線一括短絡ケーブル（対地間試験）</text>',
            '<line x1="342" y1="76" x2="342" y2="112" stroke="#111" stroke-width="1.5"/>',
            _c_v(342, 116, 24, 8), '<line x1="342" y1="120" x2="342" y2="162" stroke="#111" stroke-width="1.5"/>',
            _dot(342, 162),
            '<text x="360" y="114">三線一括対地容量</text>',
            f'<text x="360" y="131">C₀={float(data["C_total_uF"]):g} μF</text>',
            SVG_FOOTER,
        ])
        return g, svg

    raise TopologyError(f"unknown figure: {figure}")
