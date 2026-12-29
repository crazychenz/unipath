"""More helpers for draw.py, on top of kit.py. Copied from yannt-ws (docs/notes/rust-plans/diagrams/scripts/rpkit.py)."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Sequence

HERE = Path(__file__).resolve().parent

from kit import *  # noqa: E402,F401,F403
from kit import (  # noqa: E402
    DERIVED_FILL, DERIVED_STROKE, INK, INK_SOFT, LINK_FILL, LINK_STROKE, LOST_FILL, LOST_STROKE,
    MACHINE_FILL, MACHINE_STROKE, OK_FILL, OK_STROKE, RAW_FILL, RAW_STROKE, WINDOW_FILL, WINDOW_STROKE,
    Doc, mono, rect, text,
)

W = 960

KINDS = {
    "machine": (MACHINE_FILL, MACHINE_STROKE, None),
    "ok": (OK_FILL, OK_STROKE, None),
    "raw": (RAW_FILL, RAW_STROKE, None),
    "derived": (DERIVED_FILL, DERIVED_STROKE, None),
    "lost": (LOST_FILL, LOST_STROKE, "6 4"),
    "window": (WINDOW_FILL, WINDOW_STROKE, None),
    "plain": ("#ffffff", INK_SOFT, None),
    "band": ("#fafafa", LINK_STROKE, None),
}


def out(name: str) -> str:
    return str(HERE.parent / name)


def layers(doc: Doc):
    """background, bytes (shapes), arrows, labels, callouts: bottom to top."""
    return [doc.layer(n) for n in ("background", "bytes", "arrows", "labels", "callouts")]


def frame(doc: Doc, bg: List[str], lb: List[str], title: str, subtitle: str) -> None:
    bg.append(rect(0, 0, doc.w, doc.h, "#ffffff", "none", sw=0))
    lb.append(text(40, 46, title, size=24, weight="bold", anchor="start"))
    lb.append(text(40, 74, subtitle, size=16, fill=INK_SOFT, anchor="start"))


def box(
    shapes: List[str],
    labels: List[str],
    x: float,
    y: float,
    w: float,
    h: float,
    kind: str = "machine",
    title: Optional[str] = None,
    rows: Sequence[str] = (),
    *,
    align: str = "middle",
    title_size: int = 16,
    row_size: int = 14,
    mono_rows: bool = False,
    rx: int = 8,
    top: float = 26,
    lead: float = 19,
    italic_rows: bool = False,
    ident: Optional[str] = None,
) -> float:
    """A box with an optional bold title and gray rows. Returns the baseline y after the last row."""
    fill, stroke, dash = KINDS[kind]
    shapes.append(rect(x, y, w, h, fill, stroke, sw=2, rx=rx, dash=dash, ident=ident))
    tx = x + w / 2 if align == "middle" else x + 14
    anchor = "middle" if align == "middle" else "start"
    ty = y + top
    if title:
        labels.append(text(tx, ty, title, size=title_size, weight="bold", anchor=anchor))
        ty += lead + 4
    for r in rows:
        if mono_rows:
            labels.append(mono(tx, ty, r, size=row_size, fill=INK, anchor=anchor))
        else:
            labels.append(text(tx, ty, r, size=row_size, fill=INK_SOFT, anchor=anchor, italic=italic_rows))
        ty += lead
    return ty


def node_card(shapes, labels, x, y, w, h, kind, top_line, value, ident=None) -> None:
    """A rounded result card: gray first line, bold value line (the concept diagrams' node style)."""
    fill, stroke, dash = KINDS[kind]
    shapes.append(rect(x, y, w, h, fill, stroke, sw=2, rx=12, dash=dash, ident=ident))
    labels.append(text(x + 14, y + 22, top_line, size=14, fill=INK_SOFT, anchor="start"))
    italic = kind == "lost"
    labels.append(
        text(x + 14, y + 44, value, size=16, weight="normal" if italic else "600", anchor="start",
             fill=INK_SOFT if italic else INK, italic=italic)
    )
