# Copied from the first pparse (scripts/diagrams/kit.py), so that this manual needs no other repository.
"""Shared pieces for the pparse concept diagrams: palette, SVG scaffolding, small shapes.

Emits plain SVG 1.1 with Inkscape layers, inline styles only (no <style> block, no classes).
See yannt/docs/notes/PLAN-diagrams.md.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple
from xml.sax.saxutils import escape

FONT = "Inter, 'DejaVu Sans', Arial, sans-serif"

# Palette: each role has a fill, a stroke, and a second cue (pattern, icon or dashes).
INK = "#1c1c1c"
INK_SOFT = "#5a5a5a"
RAW_FILL, RAW_STROKE = "#cfe0f5", "#2b5c9e"  # blue: raw bytes of the original file
OK_FILL, OK_STROKE = "#c9ebd2", "#2e7d45"  # green: recovered
PART_STROKE = "#2e7d45"  # green hatched: partly recovered
LOST_FILL, LOST_STROKE = "#f3f3f3", "#8a8a8a"  # gray dashed: missing
DERIVED_FILL, DERIVED_STROKE = "#fde6c8", "#b85c00"  # orange: computed from other bytes
CUT = "#c0392b"  # red: damage
LINK_FILL, LINK_STROKE = "#f6f6f6", "#c4c4c4"

NS = (
    'xmlns="http://www.w3.org/2000/svg" '
    'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
    'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"'
)


def esc(s: str) -> str:
    return escape(s, {'"': "&quot;"})


class Doc:
    def __init__(self, width: int, height: int, title: str, desc: str, ident: str):
        self.w, self.h = width, height
        self.title, self.desc, self.ident = title, desc, ident
        self.layers: List[Tuple[str, List[str]]] = []

    def layer(self, name: str) -> List[str]:
        out: List[str] = []
        self.layers.append((name, out))
        return out

    def render(self) -> str:
        defs = f"""<defs>
    <pattern id="hatch-part" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="9" height="9" fill="{OK_FILL}"/>
      <line x1="0" y1="0" x2="0" y2="9" stroke="{OK_STROKE}" stroke-width="3" stroke-opacity="0.55"/>
    </pattern>
    <pattern id="hatch-derived" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="9" height="9" fill="#fde6c8"/>
      <line x1="0" y1="0" x2="0" y2="9" stroke="#b85c00" stroke-width="3" stroke-opacity="0.5"/>
    </pattern>
    <pattern id="hatch-opaque" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="8" height="8" fill="#e6e6e6"/>
      <line x1="0" y1="0" x2="0" y2="8" stroke="#8a8a8a" stroke-width="2.2" stroke-opacity="0.6"/>
    </pattern>
    <pattern id="dots-index" width="10" height="10" patternUnits="userSpaceOnUse">
      <rect width="10" height="10" fill="#e6ddf6"/>
      <circle cx="5" cy="5" r="1.4" fill="#5b3e9e" fill-opacity="0.45"/>
    </pattern>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#5a5a5a"/>
    </marker>
    <marker id="arrow-ink" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#1c1c1c"/>
    </marker>
    <marker id="arrow-red" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#c0392b"/>
    </marker>
  </defs>"""
        parts = [
            f'<svg {NS} viewBox="0 0 {self.w} {self.h}" font-family="{esc(FONT)}" fill="{INK}">',
            f"  <title>{esc(self.title)}</title>",
            f"  <desc>{esc(self.desc)}</desc>",
            f'  <sodipodi:namedview pagecolor="#ffffff" bordercolor="#666666" borderopacity="1" inkscape:pageopacity="0" inkscape:pageshadow="2" inkscape:document-units="px"/>',
            "  " + defs,
        ]
        for name, items in self.layers:
            parts.append(f'  <g id="layer-{name}" inkscape:groupmode="layer" inkscape:label="{name}">')
            parts.extend("    " + i for i in items)
            parts.append("  </g>")
        parts.append("</svg>")
        return "\n".join(parts) + "\n"


def text(x, y, s, size=16, weight="normal", fill=INK, anchor="middle", italic=False, ident=None) -> str:
    style = f' font-style="italic"' if italic else ""
    i = f' id="{ident}"' if ident else ""
    return (
        f'<text{i} x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}"{style}>{esc(s)}</text>'
    )


def lines(x, y, rows: Sequence[str], size=16, lead=None, **kw) -> List[str]:
    """Several text lines, first baseline at y."""
    lead = lead or size * 1.25
    return [text(x, y + i * lead, r, size=size, **kw) for i, r in enumerate(rows)]


def rect(x, y, w, h, fill, stroke, sw=2, rx=0, dash=None, ident=None) -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    i = f' id="{ident}"' if ident else ""
    return (
        f'<rect{i} x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
    )


def poly(points: Sequence[Tuple[float, float]], fill, stroke, sw=2, dash=None, ident=None, close=True) -> str:
    pts = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
    d = f' stroke-dasharray="{dash}"' if dash else ""
    i = f' id="{ident}"' if ident else ""
    tag = "polygon" if close else "polyline"
    return f'<{tag}{i} points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"{d}/>'


def line(x1, y1, x2, y2, stroke, sw=2, dash=None) -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}"{d}/>'


# ---- icons (drawn as paths so they do not depend on font glyphs) -------------------------------

def icon_check(cx, cy, r=11) -> str:
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{OK_STROKE}"/>'
        f'<polyline points="{cx-r*0.5:.1f},{cy+r*0.05:.1f} {cx-r*0.12:.1f},{cy+r*0.42:.1f} {cx+r*0.55:.1f},{cy-r*0.4:.1f}" '
        f'fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def icon_part(cx, cy, r=11) -> str:
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#fff" stroke="{OK_STROKE}" stroke-width="2"/>'
        f'<path d="M{cx},{cy-r} A{r},{r} 0 0 0 {cx},{cy+r} z" fill="{OK_STROKE}"/>'
    )


def icon_cross(cx, cy, r=11) -> str:
    d = r * 0.4
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{CUT}"/>'
        f'<path d="M{cx-d:.1f},{cy-d:.1f} L{cx+d:.1f},{cy+d:.1f} M{cx+d:.1f},{cy-d:.1f} L{cx-d:.1f},{cy+d:.1f}" '
        f'stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>'
    )


def icon_gear(cx, cy, r=7, color=DERIVED_STROKE) -> str:
    import math

    ticks = []
    for k in range(8):
        a = k * math.pi / 4
        ticks.append(
            f"M{cx + (r+0.5)*math.cos(a):.1f},{cy + (r+0.5)*math.sin(a):.1f} "
            f"L{cx + (r+3.5)*math.cos(a):.1f},{cy + (r+3.5)*math.sin(a):.1f}"
        )
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" stroke-width="2.2"/>'
        f'<circle cx="{cx}" cy="{cy}" r="2" fill="{color}"/>'
        f'<path d="{" ".join(ticks)}" stroke="{color}" stroke-width="2.4" stroke-linecap="round"/>'
    )


def icon_slice(cx, cy, color=RAW_STROKE) -> str:
    """A bar with a highlighted window: 'a section of the bytes above'."""
    return (
        f'<rect x="{cx-10}" y="{cy-5}" width="20" height="10" fill="#fff" stroke="{color}" stroke-width="1.8"/>'
        f'<rect x="{cx-3}" y="{cy-5}" width="9" height="10" fill="{color}"/>'
    )


def torn_edge(x: float, y: float, h: float, amp: float = 6, teeth: int = 5) -> List[Tuple[float, float]]:
    """Points of a jagged vertical edge at x from y down to y+h (shared by both sides of a tear)."""
    return [(x + (amp if i % 2 else 0), y + h * i / teeth) for i in range(teeth + 1)]


# ---- more shapes and icons ----------------------------------------------------------------------

WINDOW_FILL, WINDOW_STROKE = "#fff0b0", "#a67c00"  # yellow: a window / selection into bytes
MACHINE_FILL, MACHINE_STROKE = "#eceff3", "#3d4856"  # cool gray: a machine that does work

_MARKERS = {"soft": "arrow", "ink": "arrow-ink", "red": "arrow-red"}


def arrow(x1, y1, x2, y2, stroke=INK_SOFT, sw=2.2, dash=None, head="soft") -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
        f'stroke-width="{sw}"{d} marker-end="url(#{_MARKERS[head]})"/>'
    )


def path(d, stroke=INK_SOFT, fill="none", sw=2.2, dash=None, head=None) -> str:
    dd = f' stroke-dasharray="{dash}"' if dash else ""
    m = f' marker-end="url(#{_MARKERS[head]})"' if head else ""
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"{dd}{m}/>'


def card(x, y, w, h, fill="#ffffff", stroke=INK, sw=2, rx=12, dash=None, ident=None) -> str:
    return rect(x, y, w, h, fill, stroke, sw=sw, rx=rx, dash=dash, ident=ident)


def icon_envelope(cx, cy, w=24, h=16, color=INK_SOFT) -> str:
    x, y = cx - w / 2, cy - h / 2
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" rx="2" fill="#fff" stroke="{color}" stroke-width="1.8"/>'
        f'<polyline points="{x:.1f},{y:.1f} {cx:.1f},{cy+1:.1f} {x+w:.1f},{y:.1f}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
    )


def icon_tree(cx, cy, color=OK_STROKE) -> str:
    return (
        f'<path d="M{cx},{cy-8} L{cx-9},{cy+8} M{cx},{cy-8} L{cx+9},{cy+8}" stroke="{color}" stroke-width="2" fill="none"/>'
        f'<rect x="{cx-5}" y="{cy-13}" width="10" height="8" rx="2" fill="{OK_FILL}" stroke="{color}" stroke-width="1.8"/>'
        f'<rect x="{cx-14}" y="{cy+5}" width="10" height="8" rx="2" fill="{OK_FILL}" stroke="{color}" stroke-width="1.8"/>'
        f'<rect x="{cx+4}" y="{cy+5}" width="10" height="8" rx="2" fill="{OK_FILL}" stroke="{color}" stroke-width="1.8"/>'
    )


def icon_box(cx, cy, color=MACHINE_STROKE) -> str:
    """A box with items coming out: a container."""
    return (
        f'<rect x="{cx-12}" y="{cy-4}" width="24" height="14" rx="2" fill="#fff" stroke="{color}" stroke-width="2"/>'
        f'<path d="M{cx-12},{cy+1} h24" stroke="{color}" stroke-width="2"/>'
        f'<rect x="{cx-7}" y="{cy-12}" width="14" height="9" rx="1.5" fill="{RAW_FILL}" stroke="{RAW_STROKE}" stroke-width="1.6"/>'
    )


def icon_link(cx, cy, color=MACHINE_STROKE) -> str:
    return (
        f'<rect x="{cx-12}" y="{cy-5}" width="14" height="10" rx="5" fill="none" stroke="{color}" stroke-width="2.2"/>'
        f'<rect x="{cx-2}" y="{cy-5}" width="14" height="10" rx="5" fill="none" stroke="{color}" stroke-width="2.2"/>'
    )


def icon_root(cx, cy, color=RAW_STROKE) -> str:
    """A page with a folded corner: a file handed to us."""
    return (
        f'<path d="M{cx-7},{cy-10} h9 l6,6 v14 h-15 z" fill="#fff" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>'
        f'<path d="M{cx+2},{cy-10} v6 h6" fill="none" stroke="{color}" stroke-width="1.8"/>'
    )


def badge(cx, cy, n, r=13, fill=INK, color="#ffffff") -> str:
    """A small numbered disc: ties a note to a place in the picture."""
    return (
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{fill}"/>'
        f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" font-size="16" font-weight="700" fill="{color}" text-anchor="middle">{n}</text>'
    )


def chevron(cx, cy, is_open: bool, color=INK_SOFT, r=6) -> str:
    """A small triangle: pointing down = branch open, pointing right = branch closed."""
    pts = [(cx - r, cy - r * 0.6), (cx + r, cy - r * 0.6), (cx, cy + r * 0.8)] if is_open else [(cx - r * 0.6, cy - r), (cx - r * 0.6, cy + r), (cx + r * 0.8, cy)]
    return poly(pts, color, color, sw=1)


def mono(x, y, s, size=14, fill=INK_SOFT, anchor="middle") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-family="\'DejaVu Sans Mono\', monospace" '
        f'fill="{fill}" text-anchor="{anchor}">{esc(s)}</text>'
    )


def write(doc: "Doc", out: str) -> None:
    from pathlib import Path

    Path(out).write_text(doc.render())
    print(f"wrote {out}")


def default_out(name: str) -> str:
    from pathlib import Path

    return str(Path(__file__).resolve().parents[2] / "docs" / "diagrams" / name)


# ---- a row of bytes made of pieces, torn where data is missing ---------------------------------

STRIP_STYLE = {
    "raw": (RAW_FILL, RAW_STROKE, None),
    "ok": (OK_FILL, OK_STROKE, None),
    "part": ("url(#hatch-part)", OK_STROKE, None),
    "lost": (LOST_FILL, LOST_STROKE, "6 4"),
    "derived": (DERIVED_FILL, DERIVED_STROKE, None),
    "work": ("url(#hatch-derived)", DERIVED_STROKE, None),
    "window": (WINDOW_FILL, WINDOW_STROKE, None),
}


def strip_row(out_bytes, out_labels, x0, x1, y, h, pieces, ident, amp=6.0, label_size=16):
    """Draw pieces ``(a, b, kind, [label lines])`` (fractions of x0..x1). A non-lost piece followed by
    a lost piece gets a torn edge there (both sides). Returns the x of the tear, or None."""
    tear = None
    for n, (a, b, kind, label) in enumerate(pieces):
        fill, stroke, dash = STRIP_STYLE[kind]
        xa, xb = x0 + a * (x1 - x0), x0 + b * (x1 - x0)
        prev_kind = pieces[n - 1][2] if n else None
        next_kind = pieces[n + 1][2] if n + 1 < len(pieces) else None
        right = [(xb, y), (xb, y + h)]
        left = [(xa, y), (xa, y + h)]
        torn_l = kind == "lost" and prev_kind not in (None, "lost")
        if kind != "lost" and next_kind == "lost":
            right = torn_edge(xb, y, h, amp)
            tear = xb + amp / 2
        if torn_l:
            left = torn_edge(xa, y, h, amp)
        pts = [left[0]] + right + list(reversed(left[1:]))
        out_bytes.append(poly(pts, fill, stroke, sw=2, dash=dash, ident=f"{ident}-{n}-{kind}"))
        if not label:
            continue
        cx, cy = (xa + xb) / 2 + (amp / 2 if torn_l else 0), y + h / 2
        col = INK_SOFT if kind == "lost" else INK
        it = kind == "lost"
        if kind in ("part", "work"):
            bw = max(len(t) for t in label) * 8.6 + 20
            bh = 22 * len(label) + 6
            out_labels.append(rect(cx - bw / 2, cy - bh / 2, bw, bh, "#ffffff", "none", sw=0, rx=6))
        if len(label) == 1:
            out_labels.append(text(cx, cy + 5, label[0], size=label_size, weight="600" if not it else "normal", fill=col, italic=it))
        else:
            out_labels.append(text(cx, cy - 3, label[0], size=label_size, weight="600" if not it else "normal", fill=col, italic=it))
            out_labels.append(text(cx, cy + 15, label[1], size=14, fill=INK_SOFT, italic=it))
    return tear


# ---- format layout roles (docs/diagrams/formats): what a region of a file holds ------------------
# Each role has a fill, a stroke and a second cue (pattern, dash, icon or its name in the legend).
INDEX_FILL, INDEX_STROKE = "#e6ddf6", "#5b3e9e"  # purple dotted: table of contents, offsets, directory
META_FILL, META_STROKE = "#d5eef0", "#1f6f78"  # teal: description (graph, names, settings, text)
MAGIC_FILL = "#a9c8ee"  # darker blue: the signature bytes that identify the format
CODE_FILL, CODE_STROKE = "#eee3cf", "#7a5c2e"  # brown: compiled machine code for a processor

LAYOUT_STYLE = {
    # kind: (fill, stroke, dash, legend name)
    "magic": (MAGIC_FILL, RAW_STROKE, None, "signature (magic bytes)"),
    "header": (RAW_FILL, RAW_STROKE, None, "header: fixed fields"),
    "index": ("url(#dots-index)", INDEX_STROKE, None, "table of contents, offsets"),
    "meta": (META_FILL, META_STROKE, None, "description: graph, names, settings"),
    "data": (OK_FILL, OK_STROKE, None, "weights and other bulk values"),
    "compressed": (DERIVED_FILL, DERIVED_STROKE, None, "compressed (decoded on demand)"),
    "code": (CODE_FILL, CODE_STROKE, None, "compiled machine code"),
    "nested": ("#ffffff", INK_SOFT, None, "a complete file inside"),
    "pad": (LOST_FILL, LOST_STROKE, "6 4", "padding or unused space"),
    "opaque": ("url(#hatch-opaque)", LOST_STROKE, None, "not decoded (kept as raw bytes)"),
    "more": ("#ffffff", INK_SOFT, "2 4", "more of the same"),
}
