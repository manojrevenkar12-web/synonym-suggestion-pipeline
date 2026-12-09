"""Small, dependency-free SVG charts for the README."""

from __future__ import annotations

from html import escape
from typing import Any

INK = "#1b1d2b"
MUTED = "#626679"
GRID = "#e3e4ec"
ACCENT = "#3b3fd8"  # the pipeline
OTHER = "#b3b6c8"
BASE = "#b5651d"  # the status quo
WRONG = "#c2410c"
FONT = "font-family='Inter, Helvetica, Arial, sans-serif'"


def _svg(w: int, h: int, body: str, title: str) -> str:
    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' width='{w}' height='{h}' role='img' "
        f"aria-label='{escape(title)}'><rect width='{w}' height='{h}' fill='white'/>{body}</svg>"
    )


def revenue_bars(designs: list[dict[str, Any]], proposed: str, baseline: str, title: str) -> str:
    """A dot-and-interval plot: the designs differ by a few percent, which bars from zero would hide."""
    rows = sorted(designs, key=lambda d: -d["revenue_per_1k"]["mean"])
    w, row_h, left, right = 760, 30, 300, 80
    top = 84
    h = top + row_h * len(rows) + 16
    lo_all = min(d["revenue_per_1k"]["lo"] for d in rows)
    hi_all = max(d["revenue_per_1k"]["hi"] for d in rows)
    step = 2000 if hi_all - lo_all < 30000 else 5000
    lo_all, hi_all = step * (lo_all // step), step * (hi_all // step + 1)
    x = lambda v: left + (w - left - right) * (v - lo_all) / (hi_all - lo_all)  # noqa: E731
    out = [
        f"<text x='16' y='28' {FONT} font-size='15' font-weight='600' fill='{INK}'>{escape(title)}</text>",
        f"<text x='16' y='48' {FONT} font-size='12' fill='{MUTED}'>Dots are means over stores, lines are 95% "
        f"intervals. The axis does not start at zero.</text>",
    ]
    t = lo_all
    while t <= hi_all + 1:
        out.append(f"<line x1='{x(t):.1f}' x2='{x(t):.1f}' y1='{top - 6}' y2='{h - 12}' stroke='{GRID}'/>")
        out.append(
            f"<text x='{x(t):.1f}' y='{top - 12}' {FONT} font-size='11' fill='{MUTED}' text-anchor='middle'>"
            f"€{t / 1000:.0f}k</text>"
        )
        t += step
    for i, d in enumerate(rows):
        y = top + i * row_h + 15
        r = d["revenue_per_1k"]
        color = ACCENT if d["name"] == proposed else BASE if d["name"] == baseline else OTHER
        weight = "600" if d["name"] == proposed else "400"
        out.append(
            f"<text x='{left - 14}' y='{y + 4}' {FONT} font-size='12.5' font-weight='{weight}' fill='{INK}' "
            f"text-anchor='end'>{escape(d['label'])}</text>"
        )
        out.append(
            f"<line x1='{x(r['lo']):.1f}' x2='{x(r['hi']):.1f}' y1='{y}' y2='{y}' stroke='{color}' stroke-width='2' "
            f"stroke-linecap='round'/>"
        )
        out.append(f"<circle cx='{x(r['mean']):.1f}' cy='{y}' r='6' fill='{color}' stroke='white' stroke-width='2'/>")
        out.append(
            f"<text x='{x(r['hi']) + 10:.1f}' y='{y + 4}' {FONT} font-size='12' fill='{INK}'>"
            f"€{r['mean'] / 1000:.1f}k</text>"
        )
    return _svg(w, h, "".join(out), title)


def wrong_vs_revenue(designs: list[dict[str, Any]], proposed: str, baseline: str, title: str) -> str:
    w, h, left, bottom, top = 760, 380, 80, 60, 60
    xs = [d["wrong"] for d in designs]
    ys = [d["revenue_per_1k"]["mean"] for d in designs]
    xmax = max(xs) * 1.15 + 1
    ylo, yhi = min(ys) * 0.98, max(ys) * 1.01
    px = lambda v: left + (w - left - 30) * v / xmax  # noqa: E731
    py = lambda v: h - bottom - (h - bottom - top) * (v - ylo) / (yhi - ylo)  # noqa: E731
    out = [
        f"<text x='16' y='28' {FONT} font-size='15' font-weight='600' fill='{INK}'>{escape(title)}</text>",
        f"<text x='16' y='48' {FONT} font-size='12' fill='{MUTED}'>Upper left is better: more revenue, fewer rules "
        f"that show shoppers what they did not ask for</text>",
    ]
    step = 20 if xmax > 60 else 5
    for t in range(0, int(xmax) + 1, step):
        out.append(
            f"<text x='{px(t):.1f}' y='{h - bottom + 18}' {FONT} font-size='11' fill='{MUTED}' "
            f"text-anchor='middle'>{t}</text>"
        )
    out.append(
        f"<text x='{(left + w) / 2:.0f}' y='{h - 16}' {FONT} font-size='12' fill='{INK}' text-anchor='middle'>"
        f"Wrong rules shipped, all stores</text>"
    )
    for v in (ylo, (ylo + yhi) / 2, yhi):
        out.append(f"<line x1='{left}' x2='{w - 30}' y1='{py(v):.1f}' y2='{py(v):.1f}' stroke='{GRID}'/>")
        out.append(
            f"<text x='{left - 8}' y='{py(v) + 4:.1f}' {FONT} font-size='11' fill='{MUTED}' "
            f"text-anchor='end'>€{v / 1000:.0f}k</text>"
        )
    placed: list[tuple[float, float, float]] = []  # label boxes and dots: x0, x1, baseline y
    for d in designs:
        dx, dy = px(d["wrong"]), py(d["revenue_per_1k"]["mean"])
        placed.append((dx - 8, dx + 8, dy + 4))
    order = sorted(designs, key=lambda d: (-d["revenue_per_1k"]["mean"], d["wrong"]))
    for d in sorted(designs, key=lambda d: d["name"] == proposed):
        color = ACCENT if d["name"] == proposed else BASE if d["name"] == baseline else OTHER
        cx, cy = px(d["wrong"]), py(d["revenue_per_1k"]["mean"])
        out.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='6' fill='{color}' stroke='white' stroke-width='2'/>")
    for d in order:
        cx, cy = px(d["wrong"]), py(d["revenue_per_1k"]["mean"])
        width = 7.0 * len(d["label"])
        right = cx + 10 + width > w - 10
        x0 = cx - 14 - width if right else cx + 14
        ly = cy + 4
        while any(x0 < b1 and x0 + width > b0 and abs(ly - by) < 15 for b0, b1, by in placed):
            ly += 15
        placed.append((x0, x0 + width, ly))
        if abs(ly - (cy + 4)) > 1:
            out.append(f"<line x1='{cx + 6:.1f}' y1='{cy:.1f}' x2='{x0 - 2:.1f}' y2='{ly - 4:.1f}' stroke='{GRID}'/>")
        weight = "600" if d["name"] == proposed else "400"
        out.append(
            f"<text x='{x0:.1f}' y='{ly:.1f}' {FONT} font-size='12' font-weight='{weight}' fill='{INK}'>"
            f"{escape(d['label'])}</text>"
        )
    return _svg(w, h, "".join(out), title)
