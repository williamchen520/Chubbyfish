"""Tiny dependency-free SVG charts (no matplotlib required).

Used by the harness to put the emotion decay curve and the branch-frequency
comparison next to the numbers, inside the same Markdown report.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


def _esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _scale(value: float, lo: float, hi: float, a: float, b: float) -> float:
    if hi - lo < 1e-12:
        return (a + b) / 2
    return a + (value - lo) / (hi - lo) * (b - a)


def _header(width: int, height: int, title: str) -> List[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Noto Sans SC, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{width/2:.1f}" y="26" text-anchor="middle" font-size="15" '
        f'font-weight="600" fill="#1f2933">{_esc(title)}</text>',
    ]


def line_chart(
    series: Sequence[Dict],
    path: str | Path,
    title: str = "",
    xlabel: str = "",
    ylabel: str = "",
    y_range: Optional[Tuple[float, float]] = None,
    guides: Sequence[Tuple[float, str]] = (),
    width: int = 780,
    height: int = 360,
) -> Path:
    """``series`` = [{"label", "xs", "ys", "color"}...]"""
    left, right, top, bottom = 70, 28, 48, 58
    pw, ph = width - left - right, height - top - bottom

    xs_all = [x for s in series for x in s["xs"]] or [0.0, 1.0]
    ys_all = [y for s in series for y in s["ys"]] + [g[0] for g in guides]
    x_lo, x_hi = min(xs_all), max(xs_all)
    if y_range:
        y_lo, y_hi = y_range
    else:
        y_lo, y_hi = min(ys_all), max(ys_all)
    pad = (y_hi - y_lo) * 0.12 or 0.5
    y_lo, y_hi = y_lo - pad, y_hi + pad

    def px(x: float) -> float:
        return _scale(x, x_lo, x_hi, left, left + pw)

    def py(y: float) -> float:
        return _scale(y, y_lo, y_hi, top + ph, top)

    out = _header(width, height, title)
    out.append(f'<rect x="{left}" y="{top}" width="{pw}" height="{ph}" fill="#fbfcfd" stroke="#e4e7eb"/>')

    for i in range(6):
        yv = y_lo + (y_hi - y_lo) * i / 5
        y = py(yv)
        out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+pw}" y2="{y:.1f}" stroke="#eceff1"/>')
        out.append(
            f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="10" '
            f'fill="#7b8794">{yv:.2f}</text>'
        )
    for i in range(5):
        xv = x_lo + (x_hi - x_lo) * i / 4
        x = px(xv)
        out.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top+ph}" stroke="#f2f4f5"/>')
        out.append(
            f'<text x="{x:.1f}" y="{top+ph+18}" text-anchor="middle" font-size="10" '
            f'fill="#7b8794">{xv:.0f}</text>'
        )

    for gvalue, glabel in guides:
        y = py(gvalue)
        out.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{left+pw}" y2="{y:.1f}" stroke="#cbd2d9" '
            f'stroke-dasharray="5,4"/>'
        )
        out.append(
            f'<text x="{left+pw-4}" y="{y-5:.1f}" text-anchor="end" font-size="10" '
            f'fill="#7b8794">{_esc(glabel)}</text>'
        )

    for s in series:
        color = s.get("color", "#2f6fed")
        pts = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(s["xs"], s["ys"]))
        if s.get("fill"):
            area = f"{px(s['xs'][0]):.1f},{top+ph} " + pts + f" {px(s['xs'][-1]):.1f},{top+ph}"
            out.append(f'<polygon points="{area}" fill="{color}" opacity="0.08"/>')
        out.append(
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.2" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
        )

    lx = left + 8
    for s in series:
        out.append(f'<line x1="{lx}" y1="{top+ph+38}" x2="{lx+22}" y2="{top+ph+38}" stroke="{s.get("color","#2f6fed")}" stroke-width="3"/>')
        out.append(f'<text x="{lx+28}" y="{top+ph+42}" font-size="11" fill="#3e4c59">{_esc(s["label"])}</text>')
        lx += 34 + 7 * len(s["label"])

    out.append(f'<text x="{left+pw/2:.1f}" y="{height-8}" text-anchor="middle" font-size="11" fill="#52606d">{_esc(xlabel)}</text>')
    out.append(f'<text x="16" y="{top+ph/2:.1f}" transform="rotate(-90 16 {top+ph/2:.1f})" text-anchor="middle" font-size="11" fill="#52606d">{_esc(ylabel)}</text>')
    out.append("</svg>")

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(out), encoding="utf-8")
    return p


def bar_chart(
    labels: Sequence[str],
    values: Sequence[float],
    path: str | Path,
    title: str = "",
    ylabel: str = "",
    width: int = 780,
    height: int = 360,
    fmt: str = "{:.3f}",
    color: str = "#2f6fed",
) -> Path:
    return grouped_bar_chart(
        labels,
        [{"label": "", "values": values, "color": color}],
        path,
        title=title,
        ylabel=ylabel,
        width=width,
        height=height,
        fmt=fmt,
        show_legend=False,
    )


def grouped_bar_chart(
    labels: Sequence[str],
    series: Sequence[Dict],
    path: str | Path,
    title: str = "",
    ylabel: str = "",
    width: int = 780,
    height: int = 380,
    fmt: str = "{:.2f}",
    show_legend: bool = True,
) -> Path:
    """``series`` = [{"label", "values", "color"}...] (values aligned to labels)."""
    left, right, top, bottom = 70, 28, 54, 74
    pw, ph = width - left - right, height - top - bottom
    flat = [v for s in series for v in s["values"]]
    v_hi = max(max(flat) * 1.18, 1e-6)
    v_lo = min(0.0, min(flat))

    def py(v: float) -> float:
        return _scale(v, v_lo, v_hi, top + ph, top)

    out = _header(width, height, title)
    out.append(f'<rect x="{left}" y="{top}" width="{pw}" height="{ph}" fill="#fbfcfd" stroke="#e4e7eb"/>')
    for i in range(5):
        v = v_lo + (v_hi - v_lo) * i / 4
        y = py(v)
        out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+pw}" y2="{y:.1f}" stroke="#eceff1"/>')
        out.append(f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="10" fill="#7b8794">{v:.2f}</text>')

    slot = pw / max(1, len(labels))
    group_w = slot * 0.78
    bar_w = group_w / max(1, len(series))
    for i, label in enumerate(labels):
        gx = left + slot * i + (slot - group_w) / 2
        for j, s in enumerate(series):
            value = s["values"][i]
            x = gx + bar_w * j
            y0, y1 = py(0.0), py(value)
            out.append(
                f'<rect x="{x:.1f}" y="{min(y0,y1):.1f}" width="{bar_w*0.92:.1f}" '
                f'height="{abs(y1-y0):.1f}" fill="{s.get("color","#2f6fed")}" rx="2"/>'
            )
            out.append(
                f'<text x="{x+bar_w*0.46:.1f}" y="{min(y0,y1)-4:.1f}" text-anchor="middle" '
                f'font-size="8.5" fill="#52606d">{fmt.format(value)}</text>'
            )
        out.append(
            f'<text x="{left+slot*i+slot/2:.1f}" y="{top+ph+18:.1f}" text-anchor="middle" '
            f'font-size="10" fill="#3e4c59">{_esc(label)}</text>'
        )

    if show_legend and any(s.get("label") for s in series):
        lx = left
        for s in series:
            out.append(f'<rect x="{lx}" y="{top+ph+34}" width="12" height="12" fill="{s.get("color","#2f6fed")}"/>')
            out.append(f'<text x="{lx+17}" y="{top+ph+44}" font-size="11" fill="#3e4c59">{_esc(s["label"])}</text>')
            lx += 30 + 7 * len(s["label"])

    out.append(f'<text x="16" y="{top+ph/2:.1f}" transform="rotate(-90 16 {top+ph/2:.1f})" text-anchor="middle" font-size="11" fill="#52606d">{_esc(ylabel)}</text>')
    out.append("</svg>")

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(out), encoding="utf-8")
    return p
