"""Animated SVG cards for the GitHub README.

GitHub does not run scripts in a README, but it does play CSS animations inside
SVG images. These two images give the repository page some motion:

* ``readme_stats.svg``: headline results that count up.
* ``readme_chart.svg``: "who each sub-agent flagged" bars that grow into place.

The count-up is a set of pre-drawn frames shown one after another. The final
value is the resting state: with animations off (``prefers-reduced-motion``) or
in a viewer without CSS animation, readers see the final numbers straight away.
"""
from __future__ import annotations

import html
from pathlib import Path

INT, EXT = "#00796B", "#B7791F"
INK, MUTED, RULE, CARD = "#0B1B33", "#516073", "#D3DCE4", "#FFFFFF"
FONT = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'
FRAMES, STEP = 24, 0.05          # 24 frames x 50 ms = 1.2 s count-up

STYLE = f"""<style>
text{{font-family:{FONT}}}
.f{{opacity:0;animation:flash {STEP}s step-end 1}}
@keyframes flash{{0%{{opacity:1}}}}
.final{{animation:hide {FRAMES * STEP:.2f}s step-end 1}}
@keyframes hide{{0%{{opacity:0}}}}
.bar{{transform-box:fill-box;transform-origin:left center;animation:grow 1.1s cubic-bezier(.2,.7,.2,1) both}}
@keyframes grow{{from{{transform:scaleX(0)}}}}
.late{{animation:fade .4s ease-out both}}
@keyframes fade{{from{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.f{{display:none}} .final,.bar,.late{{animation:none}}}}
</style>"""


def _e(s) -> str:
    return html.escape(str(s))


def _count(x: float, y: float, value: float, fmt, size: int, color: str, delay: float = 0.0) -> str:
    """Frames that count from 0 to ``value`` (ease-out), then the final value."""
    out = []
    for i in range(FRAMES - 1):
        t = i / (FRAMES - 1)
        v = value * (1 - (1 - t) ** 3)
        out.append(f'<text class="f" x="{x}" y="{y}" font-size="{size}" font-weight="700" fill="{color}" '
                   f'style="animation-delay:{delay + i * STEP:.2f}s">{_e(fmt(v))}</text>')
    out.append(f'<text class="final" x="{x}" y="{y}" font-size="{size}" font-weight="700" fill="{color}" '
               f'style="animation-duration:{delay + (FRAMES - 1) * STEP:.2f}s">{_e(fmt(value))}</text>')
    return "".join(out)


def stats_svg(tiles: list[tuple[float, object, str, str]]) -> str:
    """tiles: (value, formatter, label, note). Four tiles in one row."""
    w, h, gap, pad = 880, 150, 14, 2
    tw = (w - 2 * pad - gap * (len(tiles) - 1)) / len(tiles)
    body = []
    for i, (value, fmt, label, note) in enumerate(tiles):
        x = pad + i * (tw + gap)
        body.append(f'<rect x="{x:.1f}" y="{pad}" width="{tw:.1f}" height="{h - 2 * pad}" rx="12" fill="{CARD}" stroke="{RULE}"/>'
                    f'<rect x="{x:.1f}" y="{pad}" width="5" height="{h - 2 * pad}" rx="2" fill="{INT if i % 2 == 0 else EXT}"/>'
                    + _count(x + 22, 64, value, fmt, 34, INK, delay=i * 0.15)
                    + f'<text x="{x + 22}" y="96" font-size="15" font-weight="600" fill="{INK}">{_e(label)}</text>'
                    f'<text x="{x + 22}" y="120" font-size="13" fill="{MUTED}">{_e(note)}</text>')
    title = "Headline results: " + "; ".join(f"{t[2]} {t[1](t[0])}" for t in tiles)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{_e(title)}"><title>{_e(title)}</title>{STYLE}{"".join(body)}</svg>')


def chart_svg(rows: list[tuple[int, str, str, str]]) -> str:
    """rows: (count, agent id, name, 'int'|'ext'), largest first."""
    w, label_w, row_h, top = 880, 300, 34, 78
    h = top + row_h * len(rows) + 22
    track = w - label_w - 70
    peak = max([r[0] for r in rows] + [1])
    body = [f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="12" fill="{CARD}" stroke="{RULE}"/>',
            f'<text x="24" y="36" font-size="18" font-weight="700" fill="{INK}">Who each sub-agent flagged</text>',
            f'<rect x="24" y="52" width="11" height="11" rx="2" fill="{INT}"/>'
            f'<text x="41" y="62" font-size="13" fill="{MUTED}">Internal (employees)</text>'
            f'<rect x="190" y="52" width="11" height="11" rx="2" fill="{EXT}"/>'
            f'<text x="207" y="62" font-size="13" fill="{MUTED}">External (customers)</text>']
    for i, (n, aid, name, kind) in enumerate(rows):
        y = top + i * row_h
        bw = max(n / peak * track, 3)
        d = 0.15 + i * 0.08
        label = "Linker" if aid == "LINK" else aid
        body.append(f'<text x="{label_w - 12}" y="{y + 21}" font-size="14" text-anchor="end" fill="{INK}">'
                    f'<tspan font-weight="700">{_e(label)}</tspan> {_e(name)}</text>'
                    f'<rect class="bar" x="{label_w}" y="{y + 7}" width="{bw:.1f}" height="20" rx="4" '
                    f'fill="{EXT if kind == "ext" else INT}" style="animation-delay:{d:.2f}s"/>'
                    f'<text class="late" x="{label_w + bw + 8:.1f}" y="{y + 22}" font-size="14" font-weight="600" '
                    f'fill="{INK}" style="animation-delay:{d + 0.9:.2f}s">{n}</text>')
    title = "Who each sub-agent flagged: " + "; ".join(f"{r[1]} {r[2]} {r[0]}" for r in rows)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{_e(title)}"><title>{_e(title)}</title>{STYLE}{"".join(body)}</svg>')


def write_readme_svgs(dest: Path, tiles, rows) -> list[Path]:
    dest = Path(dest)
    paths = [dest / "readme_stats.svg", dest / "readme_chart.svg"]
    paths[0].write_text(stats_svg(tiles), encoding="utf-8")
    paths[1].write_text(chart_svg(rows), encoding="utf-8")
    return paths
