"""Data-bound SVG diagram renderers for joint_next12_v1 and revised pilot families.

All diagrams use large, legible fonts (14-16px in viewBox) and generous padding
so labels remain clear even on narrow 320-360px mobile screens.
"""

from __future__ import annotations

from typing import Sequence, Tuple


def _svg_wrap(width: int, height: int, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{title}" '
        f'style="max-width:100%;height:auto;display:block;margin:8px auto;'
        f'background:#ffffff;border:1px solid #d1d5db;border-radius:6px;">\n'
        f'<style>'
        f'text{{font-family:"Noto Sans JP","Hiragino Kaku Gothic ProN",sans-serif;fill:#111827;}}'
        f'.lbl{{font-size:15px;font-weight:600;}}'
        f'.sub{{font-size:13.5px;fill:#374151;}}'
        f'.wire{{stroke:#111827;stroke-width:2.2;fill:none;stroke-linecap:round;stroke-linejoin:round;}}'
        f'.box{{fill:#f9fafb;stroke:#111827;stroke-width:2;}}'
        f'.dash{{stroke:#2563eb;stroke-width:2;stroke-dasharray:6,4;fill:none;}}'
        f'</style>\n'
        f'{body}\n'
        f'</svg>'
    )


def render_load_curve_svg_r2(
    intervals: Sequence[Tuple[int, int, int]],
    y_max: int,
) -> str:
    """High-readability daily load curve SVG for LW_FAC_DEMAND_TRF_B (r2)."""
    w, h = 560, 290
    x0, y0 = 78, 232
    plot_w, plot_h = 444, 184
    px_per_h = plot_w / 24.0
    px_per_kw = plot_h / float(y_max)

    parts = []
    # Horizontal grid lines & Y ticks
    step = 200 if y_max >= 600 else 100
    for kw in range(0, y_max + 1, step):
        y = y0 - kw * px_per_kw
        parts.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0+plot_w}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        parts.append(f'<text x="{x0-10}" y="{y+5:.1f}" text-anchor="end" class="sub">{kw}</text>')

    # Bars
    tick_hours = {0, 24}
    for t1, t2, p_kw in intervals:
        tick_hours.add(t1)
        tick_hours.add(t2)
        bx = x0 + t1 * px_per_h
        bw = (t2 - t1) * px_per_h
        bh = p_kw * px_per_kw
        by = y0 - bh
        parts.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
            f'fill="#dbeafe" stroke="#1d4ed8" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{bx + bw/2:.1f}" y="{by - 8:.1f}" text-anchor="middle" class="lbl">{p_kw} kW</text>'
        )

    # Axes
    parts.append(f'<line x1="{x0}" y1="{y0-plot_h-10}" x2="{x0}" y2="{y0}" class="wire"/>')
    parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0+plot_w+8}" y2="{y0}" class="wire"/>')

    # X ticks
    for hr in sorted(tick_hours):
        tx = x0 + hr * px_per_h
        parts.append(f'<line x1="{tx:.1f}" y1="{y0}" x2="{tx:.1f}" y2="{y0+6}" class="wire"/>')
        parts.append(f'<text x="{tx:.1f}" y="{y0+24}" text-anchor="middle" class="sub">{hr}</text>')

    # Axis labels
    parts.append(f'<text x="{x0-48}" y="{y0-plot_h-18}" class="lbl">負荷電力 [kW]</text>')
    parts.append(f'<text x="{x0+plot_w/2:.1f}" y="{h-12}" text-anchor="middle" class="lbl">時刻 [h]</text>')
    return _svg_wrap(w, h, "\n".join(parts), "日負荷曲線")


def render_rc_switch_svg(E: float, R1_k: float, R2_k: float, C_uF: float) -> str:
    """RC transient circuit with switch S before R1, and parallel R2 || C."""
    w, h = 580, 250
    body = f"""
    <!-- Main loop wires -->
    <line x1="70" y1="60" x2="130" y2="60" class="wire"/>
    <!-- Switch S -->
    <circle cx="130" cy="60" r="4" fill="#111827"/>
    <line x1="130" y1="60" x2="174" y2="42" class="wire"/>
    <circle cx="180" cy="60" r="4" fill="#111827"/>
    <text x="155" y="28" text-anchor="middle" class="lbl">S (t=0で開)</text>
    <!-- Wire to R1 -->
    <line x1="180" y1="60" x2="215" y2="60" class="wire"/>
    <!-- Resistor R1 -->
    <rect x="215" y="46" width="80" height="28" class="box"/>
    <text x="255" y="36" text-anchor="middle" class="lbl">R₁ = {R1_k:g} kΩ</text>
    <!-- Top bus to R2 and C -->
    <line x1="295" y1="60" x2="455" y2="60" class="wire"/>
    <!-- Bottom bus -->
    <line x1="70" y1="200" x2="455" y2="200" class="wire"/>
    <!-- DC Voltage source E -->
    <line x1="70" y1="60" x2="70" y2="112" class="wire"/>
    <line x1="50" y1="112" x2="90" y2="112" stroke="#111827" stroke-width="2.6"/>
    <line x1="58" y1="128" x2="82" y2="128" stroke="#111827" stroke-width="4.2"/>
    <line x1="70" y1="128" x2="70" y2="200" class="wire"/>
    <text x="42" y="106" text-anchor="end" class="lbl">+</text>
    <text x="42" y="144" text-anchor="end" class="lbl">−</text>
    <text x="78" y="176" class="lbl">E = {E:g} V</text>
    <!-- Shunt R2 -->
    <circle cx="345" cy="60" r="3.5" fill="#111827"/>
    <circle cx="345" cy="200" r="3.5" fill="#111827"/>
    <line x1="345" y1="60" x2="345" y2="92" class="wire"/>
    <rect x="331" y="92" width="28" height="76" class="box"/>
    <line x1="345" y1="168" x2="345" y2="200" class="wire"/>
    <text x="322" y="135" text-anchor="end" class="lbl">R₂ = {R2_k:g} kΩ</text>
    <!-- Shunt C -->
    <line x1="455" y1="60" x2="455" y2="118" class="wire"/>
    <line x1="432" y1="118" x2="478" y2="118" stroke="#111827" stroke-width="3"/>
    <line x1="432" y1="134" x2="478" y2="134" stroke="#111827" stroke-width="3"/>
    <line x1="455" y1="134" x2="455" y2="200" class="wire"/>
    <text x="486" y="132" class="lbl">C = {C_uF:g} μF</text>
    <!-- v_C polarity -->
    <text x="398" y="92" class="lbl" fill="#1d4ed8">+</text>
    <text x="388" y="135" class="lbl" fill="#1d4ed8">v_C</text>
    <text x="398" y="180" class="lbl" fill="#1d4ed8">−</text>
    """
    return _svg_wrap(w, h, body, "RCスイッチ過渡回路図")


def render_short_circuit_sld_svg(
    Sbase_MVA: float,
    pZ_sys: float,
    S_trf_MVA: float,
    pZ_trf: float,
    Vn_kV: float,
    X_line_ohm: float,
) -> str:
    """Single-line diagram for PW_TRANS_PZ_SHORT_B."""
    w, h = 580, 220
    body = f"""
    <!-- Grid source -->
    <circle cx="62" cy="105" r="24" class="box"/>
    <text x="62" y="111" text-anchor="middle" class="lbl">系統</text>
    <text x="62" y="152" text-anchor="middle" class="sub">{pZ_sys:g}%</text>
    <text x="62" y="172" text-anchor="middle" class="sub">({Sbase_MVA:g} MVA基準)</text>

    <line x1="86" y1="105" x2="155" y2="105" class="wire"/>
    <!-- Transformer -->
    <circle cx="172" cy="105" r="18" fill="none" stroke="#111827" stroke-width="2.2"/>
    <circle cx="196" cy="105" r="18" fill="none" stroke="#111827" stroke-width="2.2"/>
    <text x="184" y="54" text-anchor="middle" class="lbl">変圧器 Tr</text>
    <text x="184" y="152" text-anchor="middle" class="sub">{S_trf_MVA:g} MVA</text>
    <text x="184" y="172" text-anchor="middle" class="sub">{pZ_trf:g}% (自己基準)</text>

    <!-- Secondary bus + CB + Reactor slot -->
    <line x1="214" y1="105" x2="262" y2="105" class="wire"/>
    <line x1="262" y1="74" x2="262" y2="136" stroke="#111827" stroke-width="4"/>
    <text x="262" y="64" text-anchor="middle" class="lbl">{Vn_kV:g} kV</text>

    <line x1="262" y1="105" x2="292" y2="105" class="wire"/>
    <rect x="292" y="91" width="28" height="28" class="box"/>
    <text x="306" y="110" text-anchor="middle" class="sub">CB</text>
    <line x1="320" y1="105" x2="345" y2="105" class="wire"/>
    <!-- Dashed reactor slot for (b) -->
    <rect x="345" y="88" width="52" height="34" class="dash"/>
    <text x="371" y="110" text-anchor="middle" class="sub" fill="#1d4ed8">X_r</text>
    <text x="371" y="146" text-anchor="middle" class="sub" fill="#1d4ed8">(b)挿入</text>

    <!-- Feeder impedance -->
    <line x1="397" y1="105" x2="424" y2="105" class="wire"/>
    <rect x="424" y="92" width="66" height="26" class="box"/>
    <text x="457" y="78" text-anchor="middle" class="lbl">線路</text>
    <text x="457" y="146" text-anchor="middle" class="sub">{X_line_ohm:g} Ω/線</text>

    <!-- Fault point F -->
    <line x1="490" y1="105" x2="538" y2="105" class="wire"/>
    <path d="M538,105 L524,132 L540,132 L526,162" stroke="#dc2626" stroke-width="2.6" fill="none"/>
    <text x="536" y="88" text-anchor="middle" class="lbl" fill="#dc2626">故障点 F</text>
    <text x="536" y="182" text-anchor="middle" class="sub" fill="#dc2626">三相短絡</text>
    """
    return _svg_wrap(w, h, body, "三相短絡計算単線結線図")


def render_3ph_dy_cap_svg(Vl: float, f: int, Ry: float, Xy: float, Rd: float) -> str:
    """Three-phase parallel Y-load + Delta-load + dashed Delta-capacitor bank diagram."""
    w, h = 580, 260
    body = f"""
    <!-- Three-phase source lines -->
    <text x="20" y="34" class="lbl">対称三相電源 {Vl:g} V, {f} Hz</text>
    <line x1="40" y1="65" x2="545" y2="65" class="wire"/>
    <line x1="40" y1="130" x2="545" y2="130" class="wire"/>
    <line x1="40" y1="195" x2="545" y2="195" class="wire"/>
    <text x="22" y="70" class="lbl">a</text>
    <text x="22" y="135" class="lbl">b</text>
    <text x="22" y="200" class="lbl">c</text>

    <!-- Line current arrow -->
    <line x1="60" y1="54" x2="105" y2="54" stroke="#1d4ed8" stroke-width="2.2"/>
    <polygon points="105,54 96,49 96,59" fill="#1d4ed8"/>
    <text x="82" y="48" text-anchor="middle" class="lbl" fill="#1d4ed8">I_l</text>

    <!-- Y-load block -->
    <rect x="135" y="52" width="124" height="156" rx="8" class="box"/>
    <text x="197" y="84" text-anchor="middle" class="lbl">平衡 Y 負荷</text>
    <!-- Y symbol -->
    <line x1="197" y1="132" x2="197" y2="102" class="wire"/>
    <line x1="197" y1="132" x2="171" y2="152" class="wire"/>
    <line x1="197" y1="132" x2="223" y2="152" class="wire"/>
    <text x="197" y="176" text-anchor="middle" class="sub">1相あたり</text>
    <text x="197" y="196" text-anchor="middle" class="sub">R_Y={Ry:g}Ω, X_Y={Xy:g}Ω</text>

    <!-- Delta-load block -->
    <rect x="285" y="52" width="116" height="156" rx="8" class="box"/>
    <text x="343" y="84" text-anchor="middle" class="lbl">平衡 Δ 負荷</text>
    <!-- Delta symbol -->
    <polygon points="343,102 317,150 369,150" fill="none" stroke="#111827" stroke-width="2.2"/>
    <text x="343" y="176" text-anchor="middle" class="sub">1相あたり</text>
    <text x="343" y="196" text-anchor="middle" class="sub">R_Δ = {Rd:g} Ω</text>

    <!-- Dashed Delta-Cap block -->
    <rect x="425" y="52" width="114" height="156" rx="8" class="dash"/>
    <text x="482" y="84" text-anchor="middle" class="lbl" fill="#1d4ed8">Δ コンデンサ</text>
    <polygon points="482,102 458,148 506,148" fill="none" stroke="#2563eb" stroke-width="2" stroke-dasharray="5,3"/>
    <text x="482" y="176" text-anchor="middle" class="sub" fill="#1d4ed8">1相あたり C_Δ</text>
    <text x="482" y="196" text-anchor="middle" class="sub" fill="#1d4ed8">(設問 b 接続)</text>
    """
    return _svg_wrap(w, h, body, "三相Y-Δ並列負荷とΔコンデンサ接続図")


def render_wheatstone_bridge_svg(
    R1: float, e1: float, R2: float, e2: float, R3: float, e3: float
) -> str:
    """Wheatstone bridge where R1 and R3 are opposite arms, R2 and Rx are opposite arms (R1*R3 = R2*Rx)."""
    w, h = 540, 290
    body = f"""
    <!-- Diamond vertices: Top(270,38), Left(140,145), Right(400,145), Bottom(270,252) -->
    <!-- Top-Left arm: R1 -->
    <line x1="270" y1="38" x2="140" y2="145" class="wire"/>
    <rect x="180" y="76" width="52" height="24" transform="rotate(-39.5 206 88)" class="box"/>
    <text x="150" y="64" text-anchor="end" class="lbl">R₁ = {R1:g} Ω</text>
    <text x="150" y="84" text-anchor="end" class="sub">(±{e1:g} %)</text>

    <!-- Top-Right arm: R2 -->
    <line x1="270" y1="38" x2="400" y2="145" class="wire"/>
    <rect x="308" y="76" width="52" height="24" transform="rotate(39.5 334 88)" class="box"/>
    <text x="390" y="64" class="lbl">R₂ = {R2:g} Ω</text>
    <text x="390" y="84" class="sub">(±{e2:g} %)</text>

    <!-- Bottom-Left arm: Rx (opposite R2) -->
    <line x1="140" y1="145" x2="270" y2="252" class="wire"/>
    <rect x="180" y="186" width="52" height="24" transform="rotate(39.5 206 198)" class="box"/>
    <text x="150" y="218" text-anchor="end" class="lbl">R_x (未知)</text>

    <!-- Bottom-Right arm: R3 (opposite R1) -->
    <line x1="400" y1="145" x2="270" y2="252" class="wire"/>
    <rect x="308" y="186" width="52" height="24" transform="rotate(-39.5 334 198)" class="box"/>
    <text x="390" y="218" class="lbl">R₃ = {R3:g} Ω</text>
    <text x="390" y="238" class="sub">(±{e3:g} %)</text>

    <!-- Galvanometer G across Left-Right -->
    <line x1="140" y1="145" x2="248" y2="145" class="wire"/>
    <line x1="292" y1="145" x2="400" y2="145" class="wire"/>
    <circle cx="270" cy="145" r="22" class="box"/>
    <text x="270" y="151" text-anchor="middle" class="lbl">G</text>

    <!-- DC source connecting Top and Bottom via outer left loop -->
    <line x1="270" y1="38" x2="270" y2="18" class="wire"/>
    <line x1="270" y1="18" x2="46" y2="18" class="wire"/>
    <line x1="46" y1="18" x2="46" y2="132" class="wire"/>
    <line x1="30" y1="132" x2="62" y2="132" stroke="#111827" stroke-width="2.6"/>
    <line x1="37" y1="146" x2="55" y2="146" stroke="#111827" stroke-width="4.2"/>
    <line x1="46" y1="146" x2="46" y2="272" class="wire"/>
    <line x1="46" y1="272" x2="270" y2="272" class="wire"/>
    <line x1="270" y1="272" x2="270" y2="252" class="wire"/>
    <text x="24" y="144" text-anchor="middle" class="lbl">E</text>

    <!-- Nodes -->
    <circle cx="270" cy="38" r="4" fill="#111827"/>
    <circle cx="140" cy="145" r="4" fill="#111827"/>
    <circle cx="400" cy="145" r="4" fill="#111827"/>
    <circle cx="270" cy="252" r="4" fill="#111827"/>
    """
    return _svg_wrap(w, h, body, "ホイートストンブリッジ回路図")


def render_hall_3d_svg(
    w_mm: float, d_mm: float, I_mA: float, B_T: float, carrier_type: str
) -> str:
    """Right-handed 3D Hall-effect bar diagram (+x right, +y back-up-right, +z up)."""
    w, h = 560, 290
    body = f"""
    <!-- Right-handed coordinate axes at left: +x right, +z up, +y into/up-right -->
    <line x1="64" y1="225" x2="124" y2="225" stroke="#111827" stroke-width="2.2"/>
    <polygon points="124,225 115,220 115,230" fill="#111827"/>
    <text x="132" y="230" class="lbl">+x</text>

    <line x1="64" y1="225" x2="64" y2="162" stroke="#111827" stroke-width="2.2"/>
    <polygon points="64,162 59,171 69,171" fill="#111827"/>
    <text x="58" y="152" text-anchor="middle" class="lbl">+z</text>

    <line x1="64" y1="225" x2="104" y2="195" stroke="#111827" stroke-width="2.2"/>
    <polygon points="104,195 94,197 100,205" fill="#111827"/>
    <text x="112" y="192" class="lbl">+y</text>

    <!-- 3D Semiconductor block: front face (-y, Q side), back face (+y, P side), height = d (z), depth = w (y) -->
    <!-- Back face (P side, +y) -->
    <polygon points="235,105 445,105 445,155 235,155" fill="#eff6ff" stroke="#93c5fd" stroke-width="1.5"/>
    <!-- Top face -->
    <polygon points="175,150 385,150 445,105 235,105" fill="#dbeafe" stroke="#111827" stroke-width="2"/>
    <!-- Front face (Q side, -y) -->
    <polygon points="175,150 385,150 385,200 175,200" fill="#bfdbfe" stroke="#111827" stroke-width="2"/>
    <!-- Right face -->
    <polygon points="385,150 445,105 445,155 385,200" fill="#93c5fd" stroke="#111827" stroke-width="2"/>

    <!-- Semiconductor label -->
    <text x="280" y="180" text-anchor="middle" class="lbl">{carrier_type} 形半導体</text>

    <!-- Current arrow I (+x) -->
    <line x1="108" y1="175" x2="168" y2="175" stroke="#dc2626" stroke-width="3"/>
    <polygon points="168,175 157,169 157,181" fill="#dc2626"/>
    <text x="128" y="162" text-anchor="middle" class="lbl" fill="#dc2626">I = {I_mA:g} mA</text>

    <!-- Magnetic field arrows B (+z) -->
    <line x1="255" y1="86" x2="255" y2="28" stroke="#1d4ed8" stroke-width="2.8"/>
    <polygon points="255,28 249,39 261,39" fill="#1d4ed8"/>
    <line x1="295" y1="86" x2="295" y2="28" stroke="#1d4ed8" stroke-width="2.8"/>
    <polygon points="295,28 289,39 301,39" fill="#1d4ed8"/>
    <text x="312" y="48" class="lbl" fill="#1d4ed8">B = {B_T:g} T (+z)</text>

    <!-- Electrodes P (+y side) and Q (-y side) -->
    <circle cx="375" cy="105" r="5" fill="#111827"/>
    <text x="375" y="94" text-anchor="middle" class="lbl">電極 P (+y側)</text>

    <circle cx="280" cy="200" r="5" fill="#111827"/>
    <text x="280" y="224" text-anchor="middle" class="lbl">電極 Q (−y側)</text>

    <!-- Dimension d (z thickness) -->
    <line x1="458" y1="105" x2="458" y2="155" stroke="#374151" stroke-width="1.8"/>
    <line x1="452" y1="105" x2="464" y2="105" stroke="#374151" stroke-width="1.8"/>
    <line x1="452" y1="155" x2="464" y2="155" stroke="#374151" stroke-width="1.8"/>
    <text x="470" y="135" class="lbl">d = {d_mm:g} mm</text>

    <!-- Dimension w (y width) -->
    <line x1="395" y1="210" x2="455" y2="165" stroke="#374151" stroke-width="1.8"/>
    <text x="448" y="210" class="lbl">w = {w_mm:g} mm</text>
    """
    return _svg_wrap(w, h, body, "ホール効果半導体素子と座標軸")


def render_1ph3w_svg(Vs: float, r_line: float, Ia: float, Ib: float) -> str:
    """Single-phase 3-wire unbalanced distribution circuit."""
    w, h = 580, 270
    body = f"""
    <!-- Three horizontal lines: Upper y=55, Neutral y=140, Lower y=225 -->
    <!-- Upper line + r -->
    <line x1="95" y1="55" x2="185" y2="55" class="wire"/>
    <rect x="185" y="43" width="68" height="24" class="box"/>
    <text x="219" y="34" text-anchor="middle" class="sub">r = {r_line:g} Ω</text>
    <line x1="253" y1="55" x2="445" y2="55" class="wire"/>

    <!-- Neutral line + r -->
    <line x1="95" y1="140" x2="185" y2="140" class="wire"/>
    <rect x="185" y="128" width="68" height="24" class="box"/>
    <text x="219" y="119" text-anchor="middle" class="sub">r = {r_line:g} Ω (中性線)</text>
    <line x1="253" y1="140" x2="445" y2="140" class="wire"/>

    <!-- Lower line + r -->
    <line x1="95" y1="225" x2="185" y2="225" class="wire"/>
    <rect x="185" y="213" width="68" height="24" class="box"/>
    <text x="219" y="204" text-anchor="middle" class="sub">r = {r_line:g} Ω</text>
    <line x1="253" y1="225" x2="445" y2="225" class="wire"/>

    <!-- Upper source Vs -->
    <line x1="95" y1="55" x2="95" y2="79" class="wire"/>
    <circle cx="95" cy="97" r="18" class="box"/>
    <text x="95" y="102" text-anchor="middle" class="sub">〜</text>
    <line x1="95" y1="115" x2="95" y2="140" class="wire"/>
    <text x="68" y="88" text-anchor="end" class="lbl">+</text>
    <text x="68" y="106" text-anchor="end" class="lbl">{Vs:g} V</text>

    <!-- Lower source Vs (series aiding) -->
    <line x1="95" y1="140" x2="95" y2="164" class="wire"/>
    <circle cx="95" cy="182" r="18" class="box"/>
    <text x="95" y="187" text-anchor="middle" class="sub">〜</text>
    <line x1="95" y1="200" x2="95" y2="225" class="wire"/>
    <text x="68" y="172" text-anchor="end" class="lbl">+</text>
    <text x="68" y="192" text-anchor="end" class="lbl">{Vs:g} V</text>

    <!-- Current arrows -->
    <line x1="285" y1="44" x2="345" y2="44" stroke="#1d4ed8" stroke-width="2.2"/>
    <polygon points="345,44 336,39 336,49" fill="#1d4ed8"/>
    <text x="315" y="36" text-anchor="middle" class="lbl" fill="#1d4ed8">I_A = {Ia:g} A</text>

    <line x1="345" y1="238" x2="285" y2="238" stroke="#1d4ed8" stroke-width="2.2"/>
    <polygon points="285,238 294,233 294,243" fill="#1d4ed8"/>
    <text x="315" y="258" text-anchor="middle" class="lbl" fill="#1d4ed8">I_B = {Ib:g} A</text>

    <!-- Load A (upper) -->
    <line x1="445" y1="55" x2="445" y2="75" class="wire"/>
    <rect x="415" y="75" width="60" height="44" class="box"/>
    <text x="445" y="102" text-anchor="middle" class="lbl">負荷 A</text>
    <line x1="445" y1="119" x2="445" y2="140" class="wire"/>
    <text x="488" y="102" class="lbl">V_A</text>

    <!-- Load B (lower) -->
    <line x1="445" y1="140" x2="445" y2="160" class="wire"/>
    <rect x="415" y="160" width="60" height="44" class="box"/>
    <text x="445" y="187" text-anchor="middle" class="lbl">負荷 B</text>
    <line x1="445" y1="204" x2="445" y2="225" class="wire"/>
    <text x="488" y="187" class="lbl" fill="#dc2626">V_B</text>

    <circle cx="95" cy="140" r="4" fill="#111827"/>
    <circle cx="445" cy="140" r="4" fill="#111827"/>
    """
    return _svg_wrap(w, h, body, "単相3線式不平衡負荷配電回路図")
