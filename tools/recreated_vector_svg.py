"""Strict typed-tree Vanilla SVG builder & validator for Denken3 recreated figures.

Mirrors the exact security allowlist in online/past-presentation.mjs and
online/recreated-vector-supplement.mjs so every generated vector figure is
100% compatible with the native SVG rendering pipeline (no scripts, no
foreignObject, no external resources, no URLs, no CSS/JS injection).

This module contains ONLY geometry/electrical-symbol primitives and schema
validation logic — zero exam content, answers, or private textbook data.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Iterable, Sequence

SVG_NS = "http://www.w3.org/2000/svg"

NUM_RE = re.compile(r"^-?(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,5})?$")
CONTROL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]")
PATH_D_RE = re.compile(r"^[Mm][MmLlHhVvCcSsQqTtAaZz0-9., +\-]*$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$")

ALLOWED_COLORS = frozenset({
    "none", "black", "white", "gray", "grey", "red", "blue", "green",
    "orange", "purple", "brown", "navy", "currentColor",
})

GEOMETRY_ATTRS: dict[str, tuple[str, ...]] = {
    "svg": ("viewBox",),
    "g": (),
    "title": (),
    "line": ("x1", "y1", "x2", "y2"),
    "rect": ("x", "y", "width", "height", "rx", "ry"),
    "circle": ("cx", "cy", "r"),
    "ellipse": ("cx", "cy", "rx", "ry"),
    "polyline": ("points",),
    "polygon": ("points",),
    "path": ("d",),
    "text": ("x", "y", "font-size", "text-anchor"),
}

PAINT_ATTRS = frozenset({
    "stroke", "fill", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
})

NONNEG_NUM_ATTRS = frozenset({"width", "height", "r", "rx", "ry", "stroke-width", "font-size"})

MAX_NODES = 512
MAX_DEPTH = 12
MAX_CHILDREN = 360
MAX_MARKUP_BYTES = 49152


def fmt(v: float | int) -> str:
    """Format a coordinate/dimension to match strict numeric allowlist."""
    val = round(float(v), 2)
    if abs(val) < 1e-9:
        return "0"
    s = f"{val:.2f}".rstrip("0").rstrip(".")
    if s == "-0":
        s = "0"
    if not NUM_RE.match(s) or abs(float(s)) > 4096:
        raise ValueError(f"Numeric attribute out of strict bounds: {v!r} -> {s!r}")
    return s


def _is_safe_str(s: Any, max_len: int) -> bool:
    return isinstance(s, str) and len(s) <= max_len and not CONTROL_RE.search(s)


def _is_num(s: Any) -> bool:
    return _is_safe_str(s, 16) and bool(NUM_RE.match(s)) and abs(float(s)) <= 4096


def _coords(s: str) -> list[str]:
    if not _is_safe_str(s, 1536) or not s:
        return []
    return [tok for tok in re.split(r"[ ,]+", s.strip()) if tok]


def _is_color(s: str) -> bool:
    return s in ALLOWED_COLORS or bool(HEX_COLOR_RE.match(s))


def _escape_xml(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _safe_attr(k: str, v: Any) -> bool:
    if not _is_safe_str(v, 1536) or not v:
        return False
    if k == "viewBox":
        a = _coords(v)
        return len(a) == 4 and all(_is_num(x) for x in a) and float(a[2]) > 0 and float(a[3]) > 0
    if k == "points":
        a = _coords(v)
        return 4 <= len(a) <= 160 and len(a) % 2 == 0 and all(_is_num(x) for x in a)
    if k == "d":
        return len(v) <= 1024 and bool(PATH_D_RE.match(v))
    if k in ("stroke", "fill"):
        return _is_color(v)
    if k == "stroke-dasharray":
        a = _coords(v)
        return 1 <= len(a) <= 8 and all(_is_num(x) and float(x) >= 0 for x in a)
    if k == "stroke-linecap":
        return v in ("butt", "round", "square")
    if k == "stroke-linejoin":
        return v in ("bevel", "round", "miter")
    if k == "text-anchor":
        return v in ("start", "middle", "end")
    return _is_num(v) and (k not in NONNEG_NUM_ATTRS or float(v) >= 0)


def serialize_and_validate_svg_tree(root: dict[str, Any]) -> str:
    """Validate an SVG typed tree identically to online/past-presentation.mjs and serialize it."""
    nodes = 0

    def walk(node: Any, depth: int) -> str:
        nonlocal nodes
        nodes += 1
        if nodes > MAX_NODES:
            raise ValueError(f"SVG node limit exceeded: {nodes} > {MAX_NODES}")
        if depth > MAX_DEPTH:
            raise ValueError(f"SVG depth limit exceeded: {depth} > {MAX_DEPTH}")
        if not isinstance(node, dict) or set(node.keys()) != {"tag", "attrs", "children"}:
            raise ValueError(f"Invalid node structure at depth {depth}")
        tag = node["tag"]
        attrs = node["attrs"]
        children = node["children"]
        if not isinstance(tag, str) or tag not in GEOMETRY_ATTRS:
            raise ValueError(f"Forbidden SVG tag: {tag!r}")
        if (tag == "svg") != (depth == 0):
            raise ValueError(f"Misplaced <{tag}> at depth {depth}")
        if not isinstance(attrs, dict) or not isinstance(children, list) or len(children) > MAX_CHILDREN:
            raise ValueError(f"Invalid attrs or children length on <{tag}>")
        if depth == 0 and ("viewBox" not in attrs or not children):
            raise ValueError("Root <svg> requires viewBox and non-empty children")

        allowed_geom = GEOMETRY_ATTRS[tag]
        attr_parts = []
        for k, v in attrs.items():
            if not (k in allowed_geom or (tag != "title" and k in PAINT_ATTRS)):
                raise ValueError(f"Forbidden attribute {k!r} on <{tag}>")
            if not _safe_attr(k, v):
                raise ValueError(f"Unsafe attribute value {k}={v!r} on <{tag}>")
            attr_parts.append(f' {k}="{_escape_xml(v)}"')

        if tag in ("text", "title"):
            if len(children) != 1 or not _is_safe_str(children[0], 256) or not children[0].strip():
                raise ValueError(f"<{tag}> requires a single non-empty text child <= 256 chars")
            body = _escape_xml(children[0])
        elif tag in ("svg", "g"):
            body = "".join(walk(ch, depth + 1) for ch in children)
        else:
            if children:
                raise ValueError(f"Leaf tag <{tag}> must have empty children")
            body = ""

        ns = f' xmlns="{SVG_NS}"' if depth == 0 else ""
        return f"<{tag}{ns}{''.join(attr_parts)}>{body}</{tag}>"

    markup = walk(root, 0)
    raw = markup.encode("utf-8")
    if len(markup) > MAX_MARKUP_BYTES or len(raw) > MAX_MARKUP_BYTES:
        raise ValueError(f"Serialized SVG exceeds byte limit: {len(raw)} > {MAX_MARKUP_BYTES}")
    return markup


def canonical_json_bytes(obj: Any) -> bytes:
    """Deterministic UTF-8 JSON bytes for SHA-256 hashing."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class SvgDoc:
    """Ergonomic builder for crisp JIS/Denken3 vector diagrams using strict typed trees."""

    def __init__(self, width: float, height: float, title: str | None = None, bg: str = "white"):
        self.width = float(width)
        self.height = float(height)
        self.children: list[dict[str, Any]] = []
        if title:
            self.children.append({"tag": "title", "attrs": {}, "children": [title]})
        if bg:
            self.rect(0, 0, self.width, self.height, fill=bg, stroke="none")

    def _add(self, tag: str, attrs: dict[str, str], children: list[Any] | None = None) -> dict[str, Any]:
        node = {"tag": tag, "attrs": attrs, "children": [] if children is None else children}
        self.children.append(node)
        return node

    def _paint(
        self,
        stroke: str | None = None,
        fill: str | None = None,
        width: float | None = None,
        linecap: str | None = None,
        linejoin: str | None = None,
        dashed: str | None = None,
    ) -> dict[str, str]:
        a: dict[str, str] = {}
        if stroke is not None:
            a["stroke"] = stroke
        if fill is not None:
            a["fill"] = fill
        if width is not None:
            a["stroke-width"] = fmt(width)
        if linecap is not None:
            a["stroke-linecap"] = linecap
        if linejoin is not None:
            a["stroke-linejoin"] = linejoin
        if dashed is not None:
            a["stroke-dasharray"] = dashed
        return a

    # --- Basic geometric primitives ---

    def line(
        self, x1: float, y1: float, x2: float, y2: float, *,
        stroke: str = "black", width: float = 1.8, dashed: str | None = None, linecap: str = "round",
    ) -> dict[str, Any]:
        attrs = {"x1": fmt(x1), "y1": fmt(y1), "x2": fmt(x2), "y2": fmt(y2)}
        attrs.update(self._paint(stroke=stroke, width=width, dashed=dashed, linecap=linecap))
        return self._add("line", attrs)

    def rect(
        self, x: float, y: float, w: float, h: float, *,
        stroke: str = "black", fill: str = "none", width: float = 1.8,
        rx: float | None = None, ry: float | None = None, dashed: str | None = None,
    ) -> dict[str, Any]:
        attrs = {"x": fmt(x), "y": fmt(y), "width": fmt(w), "height": fmt(h)}
        if rx is not None:
            attrs["rx"] = fmt(rx)
        if ry is not None:
            attrs["ry"] = fmt(ry)
        attrs.update(self._paint(stroke=stroke, fill=fill, width=width if stroke != "none" else None, dashed=dashed))
        return self._add("rect", attrs)

    def circle(
        self, cx: float, cy: float, r: float, *,
        stroke: str = "black", fill: str = "white", width: float = 1.8, dashed: str | None = None,
    ) -> dict[str, Any]:
        attrs = {"cx": fmt(cx), "cy": fmt(cy), "r": fmt(r)}
        attrs.update(self._paint(stroke=stroke, fill=fill, width=width if stroke != "none" else None, dashed=dashed))
        return self._add("circle", attrs)

    def ellipse(
        self, cx: float, cy: float, rx: float, ry: float, *,
        stroke: str = "black", fill: str = "none", width: float = 1.8, dashed: str | None = None,
    ) -> dict[str, Any]:
        attrs = {"cx": fmt(cx), "cy": fmt(cy), "rx": fmt(rx), "ry": fmt(ry)}
        attrs.update(self._paint(stroke=stroke, fill=fill, width=width if stroke != "none" else None, dashed=dashed))
        return self._add("ellipse", attrs)

    def polyline(
        self, pts: Sequence[tuple[float, float]], *,
        stroke: str = "black", fill: str = "none", width: float = 1.8,
        dashed: str | None = None, linecap: str = "round", linejoin: str = "round",
    ) -> dict[str, Any]:
        pts_str = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in pts)
        attrs = {"points": pts_str}
        attrs.update(self._paint(stroke=stroke, fill=fill, width=width, dashed=dashed, linecap=linecap, linejoin=linejoin))
        return self._add("polyline", attrs)

    def polygon(
        self, pts: Sequence[tuple[float, float]], *,
        stroke: str = "black", fill: str = "none", width: float = 1.6,
        dashed: str | None = None, linejoin: str = "round",
    ) -> dict[str, Any]:
        pts_str = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in pts)
        attrs = {"points": pts_str}
        attrs.update(self._paint(stroke=stroke, fill=fill, width=width if stroke != "none" else None, dashed=dashed, linejoin=linejoin))
        return self._add("polygon", attrs)

    def path(
        self, d: str, *,
        stroke: str = "black", fill: str = "none", width: float = 1.8,
        dashed: str | None = None, linecap: str = "round", linejoin: str = "round",
    ) -> dict[str, Any]:
        attrs = {"d": d}
        attrs.update(self._paint(stroke=stroke, fill=fill, width=width if stroke != "none" else None, dashed=dashed, linecap=linecap, linejoin=linejoin))
        return self._add("path", attrs)

    def text(
        self, x: float, y: float, content: str, *,
        size: float = 15, anchor: str = "middle", fill: str = "black",
    ) -> dict[str, Any]:
        attrs = {"x": fmt(x), "y": fmt(y), "font-size": fmt(size), "text-anchor": anchor, "fill": fill}
        return self._add("text", attrs, [content])

    # --- Typography helpers (no <tspan> needed; 100% portable across Android/Linux fonts) ---

    def label_sub(
        self, x: float, y: float, base: str, sub: str = "", sup: str = "", *,
        size: float = 15, anchor: str = "middle", fill: str = "black",
    ) -> None:
        """Render base text with optional subscript and/or superscript cleanly."""
        if not sub and not sup:
            self.text(x, y, base, size=size, anchor=anchor, fill=fill)
            return
        sub_sz = round(size * 0.72, 1)
        base_w = len(base) * size * 0.62
        extra_w = max(len(sub), len(sup)) * sub_sz * 0.62
        total_w = base_w + extra_w
        if anchor == "middle":
            x0 = x - total_w / 2.0
        elif anchor == "end":
            x0 = x - total_w
        else:
            x0 = x
        self.text(x0, y, base, size=size, anchor="start", fill=fill)
        sx = x0 + base_w + 0.5
        if sub:
            self.text(sx, y + size * 0.28, sub, size=sub_sz, anchor="start", fill=fill)
        if sup:
            self.text(sx, y - size * 0.36, sup, size=sub_sz, anchor="start", fill=fill)

    def label_frac(
        self, cx: float, cy: float, num: str, den: str, *,
        size: float = 13, fill: str = "black", bar_pad: float = 4.0,
    ) -> None:
        """Render a crisp stacked mathematical fraction centered at (cx, cy)."""
        w = max(len(num), len(den)) * size * 0.62 + bar_pad * 2
        self.text(cx, cy - 3.5, num, size=size, anchor="middle", fill=fill)
        self.line(cx - w / 2, cy, cx + w / 2, cy, stroke=fill, width=1.2)
        self.text(cx, cy + size + 1.0, den, size=size, anchor="middle", fill=fill)

    # --- Wire, Nodes, Arrows ---

    def wire(
        self, pts: Sequence[tuple[float, float]], *,
        width: float = 1.8, stroke: str = "black", dashed: str | None = None,
    ) -> None:
        if len(pts) == 2:
            self.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], stroke=stroke, width=width, dashed=dashed)
        elif len(pts) > 2:
            self.polyline(pts, stroke=stroke, fill="none", width=width, dashed=dashed)

    def junction(self, x: float, y: float, r: float = 3.2, color: str = "black") -> None:
        self.circle(x, y, r, stroke="none", fill=color)

    def terminal(
        self, x: float, y: float, *, r: float = 3.8, width: float = 1.7,
        label: str | None = None, dx: float = 0, dy: float = -10,
        anchor: str = "middle", size: float = 14,
    ) -> None:
        self.circle(x, y, r, stroke="black", fill="white", width=width)
        if label:
            self.text(x + dx, y + dy, label, size=size, anchor=anchor)

    def arrowhead(self, x: float, y: float, angle_rad: float, size: float = 7.5, color: str = "black") -> None:
        ca, sa = math.cos(angle_rad), math.sin(angle_rad)
        bx, by = x - ca * size, y - sa * size
        px, py = -sa * (size * 0.42), ca * (size * 0.42)
        self.polygon([(x, y), (bx + px, by + py), (bx - px, by - py)], stroke="none", fill=color)

    def arrow(
        self, x1: float, y1: float, x2: float, y2: float, *,
        head: float = 7.5, width: float = 1.5, stroke: str = "black",
        dashed: str | None = None, both: bool = False,
    ) -> None:
        ang = math.atan2(y2 - y1, x2 - x1)
        ca, sa = math.cos(ang), math.sin(ang)
        sx = x1 + (ca * head * 0.7 if both else 0.0)
        sy = y1 + (sa * head * 0.7 if both else 0.0)
        ex = x2 - ca * head * 0.7
        ey = y2 - sa * head * 0.7
        self.line(sx, sy, ex, ey, stroke=stroke, width=width, dashed=dashed)
        self.arrowhead(x2, y2, ang, size=head, color=stroke)
        if both:
            self.arrowhead(x1, y1, ang + math.pi, size=head, color=stroke)

    def current_arrow(self, x: float, y: float, angle_deg: float = 0.0, size: float = 7.5, color: str = "black") -> None:
        rad = math.radians(angle_deg)
        tx = x + math.cos(rad) * size * 0.5
        ty = y + math.sin(rad) * size * 0.5
        self.arrowhead(tx, ty, rad, size=size, color=color)

    def dim_line(
        self, x1: float, y1: float, x2: float, y2: float, *,
        label: str | None = None, offset: float = 0.0, ext: float = 6.0,
        label_dx: float = 0.0, label_dy: float = -6.0, size: float = 14,
        both: bool = True, width: float = 1.2,
    ) -> None:
        ang = math.atan2(y2 - y1, x2 - x1)
        nx, ny = -math.sin(ang), math.cos(ang)
        ax1, ay1 = x1 + nx * offset, y1 + ny * offset
        ax2, ay2 = x2 + nx * offset, y2 + ny * offset
        if abs(offset) > 0.1:
            sign = 1.0 if offset > 0 else -1.0
            self.line(x1, y1, ax1 + nx * sign * ext * 0.5, ay1 + ny * sign * ext * 0.5, width=0.9)
            self.line(x2, y2, ax2 + nx * sign * ext * 0.5, ay2 + ny * sign * ext * 0.5, width=0.9)
        elif ext > 0:
            self.line(ax1 - nx * ext, ay1 - ny * ext, ax1 + nx * ext, ay1 + ny * ext, width=0.9)
            self.line(ax2 - nx * ext, ay2 - ny * ext, ax2 + nx * ext, ay2 + ny * ext, width=0.9)
        self.arrow(ax1, ay1, ax2, ay2, head=6.5, width=width, both=both)
        if label:
            mx, my = (ax1 + ax2) / 2.0 + label_dx, (ay1 + ay2) / 2.0 + label_dy
            self.text(mx, my, label, size=size, anchor="middle")

    # --- Electrical circuit primitives (arbitrary orientation) ---

    @staticmethod
    def _basis(x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float, float]:
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy)
        if dist < 1e-6:
            raise ValueError("Component endpoints coincide")
        ux, uy = dx / dist, dy / dist
        nx, ny = -uy, ux
        return dist, ux, uy, nx, ny

    def resistor_zigzag(
        self, x1: float, y1: float, x2: float, y2: float, *,
        body_len: float = 36.0, amp: float = 6.0, teeth: int = 6, width: float = 1.8,
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        bl = min(body_len, dist - 4.0)
        lead = (dist - bl) / 2.0
        pts: list[tuple[float, float]] = [(x1, y1), (x1 + ux * lead, y1 + uy * lead)]
        step = bl / (teeth * 2.0)
        for i in range(teeth * 2):
            s = lead + step * (i + 0.5)
            side = 1.0 if i % 2 == 0 else -1.0
            pts.append((x1 + ux * s + nx * amp * side, y1 + uy * s + ny * amp * side))
        pts.append((x1 + ux * (dist - lead), y1 + uy * (dist - lead)))
        pts.append((x2, y2))
        self.polyline(pts, width=width)

    def open_arrowhead(
        self, x: float, y: float, angle_deg: float, *,
        size: float = 7.5, spread_deg: float = 26.0, width: float = 1.5, stroke: str = "black",
    ) -> None:
        rad = math.radians(angle_deg)
        sp = math.radians(spread_deg)
        p1 = (x - size * math.cos(rad - sp), y - size * math.sin(rad - sp))
        p2 = (x - size * math.cos(rad + sp), y - size * math.sin(rad + sp))
        self.polyline([p1, (x, y), p2], stroke=stroke, width=width)

    def transformer_single_line(
        self, cx: float, cy: float, r: float = 14.0, *,
        vertical: bool = False, overlap: float = 0.55, width: float = 1.8,
    ) -> None:
        off = r * overlap
        if vertical:
            self.circle(cx, cy - off, r, fill="none", width=width)
            self.circle(cx, cy + off, r, fill="none", width=width)
        else:
            self.circle(cx - off, cy, r, fill="none", width=width)
            self.circle(cx + off, cy, r, fill="none", width=width)

    def fault_cross(self, x: float, y: float, half: float = 6.0, *, width: float = 1.8) -> None:
        self.line(x - half, y - half, x + half, y + half, width=width)
        self.line(x - half, y + half, x + half, y - half, width=width)

    def circuit_breaker_jis(
        self, x1: float, y1: float, x2: float, y2: float, *,
        body_len: float = 24.0, open_deg: float = 28.0, width: float = 1.8,
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        bl = min(body_len, dist - 8.0)
        lead = (dist - bl) / 2.0
        p1x, p1y = x1 + ux * lead, y1 + uy * lead
        p2x, p2y = x1 + ux * (dist - lead), y1 + uy * (dist - lead)
        self.line(x1, y1, p1x, p1y, width=width)
        self.line(p2x, p2y, x2, y2, width=width)
        self.fault_cross(p1x, p1y, half=4.5, width=1.6)
        ang = math.radians(open_deg)
        bx = p2x - (ux * math.cos(ang) + nx * math.sin(ang)) * bl
        by = p2y - (uy * math.cos(ang) + ny * math.sin(ang)) * bl
        self.line(p2x, p2y, bx, by, width=width)

    def ct_single_line(
        self, cx: float, cy: float, r: float = 9.0, *,
        tap_dx: float = 0.0, tap_dy: float = 16.0, width: float = 1.8,
    ) -> None:
        self.circle(cx, cy, r, fill="none", width=width)
        if abs(tap_dx) > 0.1 or abs(tap_dy) > 0.1:
            mag = math.hypot(tap_dx, tap_dy)
            ux, uy = tap_dx / mag, tap_dy / mag
            self.line(cx + ux * r, cy + uy * r, cx + tap_dx, cy + tap_dy, width=width)

    def vertical_text(
        self, x: float, y: float, items: Sequence[str], *,
        step: float = 16.0, size: float = 14.0, fill: str = "black",
    ) -> None:
        for idx, item in enumerate(items):
            if item.strip():
                self.text(x, y + idx * step, item, size=size, anchor="middle", fill=fill)

    def label_sci(
        self, x: float, y: float, mantissa: str, exp: str, unit: str = "", *,
        size: float = 15.0, anchor: str = "middle", fill: str = "black",
    ) -> None:
        """Render scientific notation like 3×10^-7 C cleanly with positioned <text>."""
        sup_sz = round(size * 0.72, 1)
        m_w = len(mantissa) * size * 0.60
        e_w = len(exp) * sup_sz * 0.62
        u_w = (len(unit) * size * 0.60 + 4.0) if unit else 0.0
        total_w = m_w + e_w + u_w
        x0 = x - total_w / 2.0 if anchor == "middle" else (x - total_w if anchor == "end" else x)
        self.text(x0, y, mantissa, size=size, anchor="start", fill=fill)
        self.text(x0 + m_w + 0.5, y - size * 0.38, exp, size=sup_sz, anchor="start", fill=fill)
        if unit:
            self.text(x0 + m_w + e_w + 4.0, y, unit, size=size, anchor="start", fill=fill)

    def monotone_cubic_path(
        self, pts: Sequence[tuple[float, float]], *,
        stroke: str = "black", width: float = 2.0, dashed: str | None = None,
    ) -> None:
        """Fritsch-Carlson monotone cubic spline passing identically through all data points."""
        n = len(pts)
        if n < 2:
            return
        if n == 2:
            self.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], stroke=stroke, width=width, dashed=dashed)
            return
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        h = [xs[i + 1] - xs[i] for i in range(n - 1)]
        d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
        m = [0.0] * n
        m[0] = d[0]
        m[-1] = d[-1]
        for i in range(1, n - 1):
            if d[i - 1] * d[i] <= 0:
                m[i] = 0.0
            else:
                w1 = 2 * h[i] + h[i - 1]
                w2 = h[i] + 2 * h[i - 1]
                m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
        for i in range(n - 1):
            if abs(d[i]) < 1e-9:
                m[i] = 0.0
                m[i + 1] = 0.0
            else:
                a, b = m[i] / d[i], m[i + 1] / d[i]
                s = a * a + b * b
                if s > 9.0:
                    tau = 3.0 / math.sqrt(s)
                    m[i] = tau * a * d[i]
                    m[i + 1] = tau * b * d[i]
        parts = [f"M{fmt(xs[0])} {fmt(ys[0])}"]
        for i in range(n - 1):
            c1x = xs[i] + h[i] / 3.0
            c1y = ys[i] + m[i] * h[i] / 3.0
            c2x = xs[i + 1] - h[i] / 3.0
            c2y = ys[i + 1] - m[i + 1] * h[i] / 3.0
            parts.append(f"C{fmt(c1x)} {fmt(c1y)} {fmt(c2x)} {fmt(c2y)} {fmt(xs[i + 1])} {fmt(ys[i + 1])}")
        self.path(" ".join(parts), stroke=stroke, width=width, dashed=dashed)

    def transistor_bjt(
        self, cx: float, cy: float, *,
        kind: str = "npn", flip_x: bool = False, r: float = 18.0, width: float = 1.8,
    ) -> dict[str, tuple[float, float]]:
        """Draw JIS BJT inside circle centered at (cx, cy) and return base/collector/emitter endpoints."""
        s = -1.0 if flip_x else 1.0
        self.circle(cx, cy, r, fill="white", width=width)
        bx_bar = cx - s * r * 0.28
        self.line(bx_bar, cy - r * 0.56, bx_bar, cy + r * 0.56, width=width + 0.6)
        b_pt = (cx - s * (r + 12.0), cy)
        self.line(b_pt[0], b_pt[1], bx_bar, cy, width=width)
        c_in = (cx + s * r * 0.45, cy - r * 0.65)
        e_in = (cx + s * r * 0.45, cy + r * 0.65)
        c_pt = (c_in[0], cy - r - 10.0)
        e_pt = (e_in[0], cy + r + 10.0)
        self.line(bx_bar, cy - r * 0.22, c_in[0], c_in[1], width=width)
        self.line(c_in[0], c_in[1], c_pt[0], c_pt[1], width=width)
        self.line(bx_bar, cy + r * 0.22, e_in[0], e_in[1], width=width)
        self.line(e_in[0], e_in[1], e_pt[0], e_pt[1], width=width)
        ang = math.atan2(e_in[1] - (cy + r * 0.22), e_in[0] - bx_bar)
        if kind.lower() == "npn":
            self.arrowhead(e_in[0], e_in[1], ang, size=6.8)
        else:
            mx = (bx_bar + e_in[0]) / 2.0
            my = (cy + r * 0.22 + e_in[1]) / 2.0
            self.arrowhead(mx, my, ang + math.pi, size=6.8)
        return {"base": b_pt, "collector": c_pt, "emitter": e_pt}

    def opamp(
        self, cx: float, cy: float, *,
        w: float = 46.0, h: float = 42.0, flip_inputs: bool = False, width: float = 1.8,
    ) -> dict[str, tuple[float, float]]:
        """Draw op-amp triangle centered at (cx, cy) and return inv/noninv/out endpoints."""
        lx, rx = cx - w / 2.0, cx + w / 2.0
        self.polygon([(lx, cy - h / 2.0), (lx, cy + h / 2.0), (rx, cy)], fill="white", width=width)
        top_y, bot_y = cy - h * 0.26, cy + h * 0.26
        top_sym, bot_sym = ("+", "−") if flip_inputs else ("−", "+")
        self.text(lx + 9.0, top_y + 4.5, top_sym, size=14, anchor="middle")
        self.text(lx + 9.0, bot_y + 4.5, bot_sym, size=14, anchor="middle")
        return {
            "noninv": (lx, top_y if flip_inputs else bot_y),
            "inv": (lx, bot_y if flip_inputs else top_y),
            "out": (rx, cy),
        }

    def resistor_box(
        self, x1: float, y1: float, x2: float, y2: float, *,
        body_len: float = 38.0, body_h: float = 13.0, width: float = 1.8, fill: str = "white",
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        bl = min(body_len, dist - 4.0)
        lead = (dist - bl) / 2.0
        p1 = (x1 + ux * lead, y1 + uy * lead)
        p2 = (x1 + ux * (dist - lead), y1 + uy * (dist - lead))
        self.line(x1, y1, p1[0], p1[1], width=width)
        self.line(p2[0], p2[1], x2, y2, width=width)
        hh = body_h / 2.0
        corners = [
            (p1[0] + nx * hh, p1[1] + ny * hh),
            (p2[0] + nx * hh, p2[1] + ny * hh),
            (p2[0] - nx * hh, p2[1] - ny * hh),
            (p1[0] - nx * hh, p1[1] - ny * hh),
        ]
        self.polygon(corners, fill=fill, width=width)

    def capacitor(
        self, x1: float, y1: float, x2: float, y2: float, *,
        gap: float = 6.5, plate_len: float = 20.0, width: float = 1.8,
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        mid = dist / 2.0
        p1x, p1y = x1 + ux * (mid - gap / 2.0), y1 + uy * (mid - gap / 2.0)
        p2x, p2y = x1 + ux * (mid + gap / 2.0), y1 + uy * (mid + gap / 2.0)
        self.line(x1, y1, p1x, p1y, width=width)
        self.line(p2x, p2y, x2, y2, width=width)
        hp = plate_len / 2.0
        self.line(p1x - nx * hp, p1y - ny * hp, p1x + nx * hp, p1y + ny * hp, width=width + 0.3)
        self.line(p2x - nx * hp, p2y - ny * hp, p2x + nx * hp, p2y + ny * hp, width=width + 0.3)

    def inductor(
        self, x1: float, y1: float, x2: float, y2: float, *,
        loops: int = 4, body_len: float = 40.0, side: int = 1, width: float = 1.8, core: int = 0,
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        bl = min(body_len, dist - 4.0)
        lead = (dist - bl) / 2.0
        r = bl / (2.0 * loops)
        sx, sy = x1 + ux * lead, y1 + uy * lead
        ex, ey = x1 + ux * (dist - lead), y1 + uy * (dist - lead)
        self.line(x1, y1, sx, sy, width=width)
        self.line(ex, ey, x2, y2, width=width)
        sweep = 1 if side >= 0 else 0
        d_parts = [f"M{fmt(sx)} {fmt(sy)}"]
        for i in range(loops):
            tx = sx + ux * (2 * r * (i + 1))
            ty = sy + uy * (2 * r * (i + 1))
            d_parts.append(f"A{fmt(r)} {fmt(r)} 0 0 {sweep} {fmt(tx)} {fmt(ty)}")
        self.path(" ".join(d_parts), width=width)
        for c in range(core):
            off = (r + 4.0 + c * 3.5) * (1.0 if side >= 0 else -1.0)
            self.line(sx + nx * off, sy + ny * off, ex + nx * off, ey + ny * off, width=1.4)

    def dc_source(
        self, x1: float, y1: float, x2: float, y2: float, *,
        long_len: float = 22.0, short_len: float = 11.0, gap: float = 6.5,
        pos_first: bool = True, width: float = 1.8,
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        mid = dist / 2.0
        p1x, p1y = x1 + ux * (mid - gap / 2.0), y1 + uy * (mid - gap / 2.0)
        p2x, p2y = x1 + ux * (mid + gap / 2.0), y1 + uy * (mid + gap / 2.0)
        self.line(x1, y1, p1x, p1y, width=width)
        self.line(p2x, p2y, x2, y2, width=width)
        l1, w1 = (long_len / 2.0, width) if pos_first else (short_len / 2.0, width + 1.4)
        l2, w2 = (short_len / 2.0, width + 1.4) if pos_first else (long_len / 2.0, width)
        self.line(p1x - nx * l1, p1y - ny * l1, p1x + nx * l1, p1y + ny * l1, width=w1)
        self.line(p2x - nx * l2, p2y - ny * l2, p2x + nx * l2, p2y + ny * l2, width=w2)

    def ac_source(self, cx: float, cy: float, r: float = 16.0, *, width: float = 1.8) -> None:
        self.circle(cx, cy, r, stroke="black", fill="white", width=width)
        w = r * 0.56
        h = r * 0.42
        d = (
            f"M{fmt(cx - w)} {fmt(cy)} "
            f"Q{fmt(cx - w * 0.5)} {fmt(cy - h)} {fmt(cx)} {fmt(cy)} "
            f"Q{fmt(cx + w * 0.5)} {fmt(cy + h)} {fmt(cx + w)} {fmt(cy)}"
        )
        self.path(d, width=1.6)

    def meter(self, cx: float, cy: float, sym: str, r: float = 15.0, *, width: float = 1.8, size: float = 15.0) -> None:
        self.circle(cx, cy, r, stroke="black", fill="white", width=width)
        self.text(cx, cy + size * 0.35, sym, size=size, anchor="middle")

    def ground(self, x: float, y: float, *, stem: float = 10.0, size: float = 18.0, width: float = 1.8) -> None:
        if stem > 0:
            self.line(x, y, x, y + stem, width=width)
        by = y + stem
        self.line(x - size / 2.0, by, x + size / 2.0, by, width=width)
        self.line(x - size * 0.32, by + 4.5, x + size * 0.32, by + 4.5, width=width)
        self.line(x - size * 0.14, by + 9.0, x + size * 0.14, by + 9.0, width=width)

    def switch(
        self, x1: float, y1: float, x2: float, y2: float, *,
        blade_len: float = 24.0, open_deg: float = 28.0, closed: bool = False, width: float = 1.8,
    ) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        bl = min(blade_len, dist - 8.0)
        lead = (dist - bl) / 2.0
        p1x, p1y = x1 + ux * lead, y1 + uy * lead
        p2x, p2y = x1 + ux * (dist - lead), y1 + uy * (dist - lead)
        self.line(x1, y1, p1x, p1y, width=width)
        self.line(p2x, p2y, x2, y2, width=width)
        ang = math.radians(0.0 if closed else open_deg)
        bx = p1x + (ux * math.cos(ang) - nx * math.sin(ang)) * bl
        by = p1y + (uy * math.cos(ang) - ny * math.sin(ang)) * bl
        self.line(p1x, p1y, bx, by, width=width)
        self.circle(p1x, p1y, 2.8, fill="white", width=1.6)
        self.circle(p2x, p2y, 2.8, fill="white", width=1.6)

    def diode(self, x1: float, y1: float, x2: float, y2: float, *, size: float = 12.0, width: float = 1.8) -> None:
        dist, ux, uy, nx, ny = self._basis(x1, y1, x2, y2)
        mid = dist / 2.0
        p1x, p1y = x1 + ux * (mid - size / 2.0), y1 + uy * (mid - size / 2.0)
        p2x, p2y = x1 + ux * (mid + size / 2.0), y1 + uy * (mid + size / 2.0)
        self.line(x1, y1, p1x, p1y, width=width)
        self.line(p2x, p2y, x2, y2, width=width)
        hs = size * 0.55
        self.polygon(
            [(p1x + nx * hs, p1y + ny * hs), (p1x - nx * hs, p1y - ny * hs), (p2x, p2y)],
            fill="white", width=width,
        )
        self.line(p2x + nx * hs, p2y + ny * hs, p2x - nx * hs, p2y - ny * hs, width=width + 0.3)

    def variable_arrow(self, cx: float, cy: float, *, length: float = 34.0, angle_deg: float = -40.0) -> None:
        rad = math.radians(angle_deg)
        dx, dy = math.cos(rad) * length / 2.0, math.sin(rad) * length / 2.0
        self.arrow(cx - dx, cy - dy, cx + dx, cy + dy, head=6.5, width=1.4)

    # --- Physical / Field / Hatching / Graph helpers ---

    def cross_mark(self, cx: float, cy: float, r: float = 6.0, *, width: float = 1.5) -> None:
        """Current/field into page (⊗)."""
        self.circle(cx, cy, r, fill="white", width=width)
        d = r * 0.68
        self.line(cx - d, cy - d, cx + d, cy + d, width=width)
        self.line(cx - d, cy + d, cx + d, cy - d, width=width)

    def dot_mark(self, cx: float, cy: float, r: float = 6.0, *, width: float = 1.5) -> None:
        """Current/field out of page (⊙)."""
        self.circle(cx, cy, r, fill="white", width=width)
        self.circle(cx, cy, max(1.8, r * 0.32), stroke="none", fill="black")

    def hatch_rect(
        self, x: float, y: float, w: float, h: float, *,
        step: float = 8.0, reverse: bool = False, stroke: str = "#444", width: float = 0.9,
    ) -> None:
        """Clipped 45-degree diagonal hatching lines inside [x, x+w] x [y, y+h]."""
        s = step
        while s < w + h:
            if not reverse:
                x1 = x + max(0.0, s - h)
                y1 = y + min(h, s)
                x2 = x + min(w, s)
                y2 = y + max(0.0, s - w)
            else:
                x1 = x + max(0.0, s - h)
                y1 = y + h - min(h, s)
                x2 = x + min(w, s)
                y2 = y + h - max(0.0, s - w)
            if math.hypot(x2 - x1, y2 - y1) > 1.0:
                self.line(x1, y1, x2, y2, stroke=stroke, width=width)
            s += step

    def arc_arrow(
        self, cx: float, cy: float, r: float, start_deg: float, end_deg: float, *,
        head: float = 7.0, width: float = 1.5, stroke: str = "black", dashed: str | None = None,
    ) -> None:
        a1, a2 = math.radians(start_deg), math.radians(end_deg)
        sx, sy = cx + r * math.cos(a1), cy + r * math.sin(a1)
        ex, ey = cx + r * math.cos(a2), cy + r * math.sin(a2)
        delta = end_deg - start_deg
        large = 1 if abs(delta) > 180 else 0
        sweep = 1 if delta >= 0 else 0
        self.path(f"M{fmt(sx)} {fmt(sy)} A{fmt(r)} {fmt(r)} 0 {large} {sweep} {fmt(ex)} {fmt(ey)}", stroke=stroke, width=width, dashed=dashed)
        tan_ang = a2 + (math.pi / 2.0 if delta >= 0 else -math.pi / 2.0)
        self.arrowhead(ex, ey, tan_ang, size=head, color=stroke)

    def to_tree(self) -> dict[str, Any]:
        return {
            "tag": "svg",
            "attrs": {"viewBox": f"0 0 {fmt(self.width)} {fmt(self.height)}"},
            "children": self.children,
        }

    def to_svg(self) -> str:
        return serialize_and_validate_svg_tree(self.to_tree())

    def build(self) -> tuple[dict[str, Any], str]:
        tree = self.to_tree()
        svg = serialize_and_validate_svg_tree(tree)
        return tree, svg


def build_candidate_record(
    *,
    figure_id: str,
    major_id: str,
    choice_group: str | None,
    input_paper_sha256: str,
    old_svg_sha256: str,
    source_refs: list[dict[str, Any]],
    source_disagreements: list[str],
    meaning_record_rel: str,
    meaning_sha256: str | None,
    candidate_svg_rel: str | None,
    candidate_svg_sha256: str | None,
    candidate_tree_rel: str | None,
    candidate_tree_sha256: str | None,
    mechanical_validation: str,
    independent_meaning_review: str,
    reviewer_evidence: str | None,
    visual_validation: dict[str, str],
    decision: str,
    hold_reason: str | None = None,
) -> dict[str, Any]:
    """Construct a schema-consistent candidate ledger record."""
    return {
        "figure_id": figure_id,
        "major_id": major_id,
        "choice_group": choice_group,
        "input_paper_sha256": input_paper_sha256,
        "old_svg_sha256": old_svg_sha256,
        "source_refs": source_refs,
        "source_disagreements": source_disagreements,
        "meaning_record": meaning_record_rel,
        "meaning_sha256": meaning_sha256,
        "candidate_kind": "RECREATED_VECTOR",
        "candidate_svg": candidate_svg_rel,
        "candidate_svg_sha256": candidate_svg_sha256,
        "candidate_delivery": candidate_tree_rel,
        "delivery_sha256": candidate_tree_sha256,
        "mechanical_validation": mechanical_validation,
        "independent_meaning_review": independent_meaning_review,
        "reviewer_evidence": reviewer_evidence,
        "visual_validation": visual_validation,
        "decision": decision,
        "hold_reason": hold_reason,
        "rollback": "KEEP_EXISTING_ORIGINAL_FIGURE",
        "production_approval": "NONE",
    }
