"""Decorative motif generators. Each returns an inline SVG string, or '' for none.

The SVG is drawn at low opacity by the template's .motif layer (0.08-0.10), so the
shapes here should be sparse and mid-weight, not faint. Colours come from the theme
accent so a motif always belongs to its palette.
"""
import random

_W, _H = 1000, 1000


def _wrap(inner: str, accent: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" '
        f'viewBox="0 0 {_W} {_H}" preserveAspectRatio="xMidYMid slice">'
        f'<g fill="none" stroke="{accent}" stroke-width="2">{inner}</g></svg>'
    )


def binary(accent: str) -> str:
    """Rows of 0 (circle) and 1 (bar) — the machine/human boundary."""
    rnd = random.Random(7)
    parts = []
    for row in range(26):
        y = 40 + row * 38
        for col in range(30):
            x = 30 + col * 33
            if rnd.random() > 0.55:
                if rnd.random() > 0.5:
                    parts.append(f'<circle cx="{x}" cy="{y}" r="4"/>')
                else:
                    parts.append(f'<line x1="{x}" y1="{y-7}" x2="{x}" y2="{y+7}"/>')
    return _wrap("".join(parts), accent)


def nodes(accent: str) -> str:
    """Connected points — a network, a cloud, a model."""
    rnd = random.Random(11)
    pts = [(rnd.randint(60, _W - 60), rnd.randint(60, _H - 60)) for _ in range(26)]
    parts = []
    for i, (x, y) in enumerate(pts):
        for j in range(i + 1, len(pts)):
            x2, y2 = pts[j]
            if (x - x2) ** 2 + (y - y2) ** 2 < 210 ** 2:
                parts.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}"/>')
    for x, y in pts:
        parts.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{accent}"/>')
    return _wrap("".join(parts), accent)


def circuit(accent: str) -> str:
    """Orthogonal traces with pads — hardware, networking."""
    rnd = random.Random(3)
    parts = []
    for _ in range(34):
        x, y = rnd.randint(40, _W - 40), rnd.randint(40, _H - 40)
        d = []
        for _ in range(rnd.randint(2, 4)):
            if rnd.random() > 0.5:
                x += rnd.choice([-1, 1]) * rnd.randint(60, 160)
            else:
                y += rnd.choice([-1, 1]) * rnd.randint(60, 160)
            d.append(f"L{x} {y}")
        parts.append(f'<path d="M{rnd.randint(0, _W)} {rnd.randint(0, _H)} ' + " ".join(d) + '"/>')
        parts.append(f'<rect x="{x-5}" y="{y-5}" width="10" height="10" fill="{accent}"/>')
    return _wrap("".join(parts), accent)


def waves(accent: str) -> str:
    """Layered sine curves — signal, spectrum."""
    parts = []
    for i in range(12):
        y0 = 60 + i * 80
        d = [f"M0 {y0}"]
        for x in range(0, _W + 20, 20):
            d.append(f"L{x} {y0 + 26 * ((x / 90.0 + i) % 2 - 1)}")
        parts.append(f'<path d="{" ".join(d)}"/>')
    return _wrap("".join(parts), accent)


def grid(accent: str) -> str:
    """A ruled field — academic, formal."""
    parts = []
    for x in range(0, _W + 1, 50):
        parts.append(f'<line x1="{x}" y1="0" x2="{x}" y2="{_H}"/>')
    for y in range(0, _H + 1, 50):
        parts.append(f'<line x1="0" y1="{y}" x2="{_W}" y2="{y}"/>')
    return _wrap("".join(parts), accent)


def none(accent: str) -> str:
    return ""


MOTIFS = {
    "binary": binary,
    "nodes": nodes,
    "circuit": circuit,
    "waves": waves,
    "grid": grid,
    "none": none,
}


def get(name: str, accent: str) -> str:
    """Return the motif SVG for a name; unknown names fall back to none."""
    return MOTIFS.get((name or "none").lower(), none)(accent)


def frame(accent: str, ink: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" '
            f'viewBox="0 0 297 210"><path fill="{accent}" d="M0 0h297v3H0zM0 207h297v3H0z"/>'
            f'<rect x="9" y="9" width="279" height="192" fill="none" stroke="{accent}" stroke-width=".5"/>'
            f'<rect x="12" y="12" width="273" height="186" fill="none" stroke="{accent}" stroke-width=".15"/>'
            f'<path fill="{ink}" d="M0 0h18L0 18zM297 0h-18l18 18zM0 210h18L0 192zM297 210h-18l18-18z"/></svg>')


def rosette(accent: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="16mm" height="16mm" viewBox="0 0 16 16">'
            f'<path d="M5 10L3 16l5-3 5 3-2-6" fill="{accent}"/>'
            f'<circle cx="8" cy="7" r="5" fill="white" stroke="{accent}" stroke-width="1"/>'
            f'<circle cx="8" cy="7" r="3" fill="none" stroke="{accent}" stroke-width=".5"/></svg>')


def icon(name: str, colour: str) -> str:
    paths = {
        "calendar": '<rect x="2" y="4" width="20" height="18" rx="2"/><path d="M7 2v5M17 2v5M2 10h20"/>',
        "pin": '<path d="M12 23s8-7 8-13a8 8 0 1 0-16 0c0 6 8 13 8 13z"/><circle cx="12" cy="10" r="3"/>',
        "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 3"/>',
    }
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="9mm" height="9mm" viewBox="0 0 24 24" '
            f'fill="none" stroke="{colour}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            f'{paths.get(name, "")}</svg>')
