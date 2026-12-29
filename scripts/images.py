"""Draw the images in assets/. The hero and the social preview come from a committed run, so they cannot differ from it.

    PYTHONPATH=src python scripts/images.py

The social preview on GitHub has to be a PNG:

    chrome --headless --window-size=1280,640 --screenshot=social-preview.png assets/social-preview.svg
"""
import json
import pathlib
from xml.sax.saxutils import escape

from kmgym import check

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUN = ROOT / "results" / "2026-12-21_run50784414100"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
LIGHT = {"text": "#1f2328", "muted": "#59636e", "line": "#d1d9e0", "card": "#f6f8fa", "page": "#ffffff",
         "good": "#1a7f37", "bad": "#d1242f", "first": "#0969da", "second": "#8250df"}
DARK = {"text": "#f0f6fc", "muted": "#9198a1", "line": "#3d444d", "card": "#151b23", "page": "#0d1117",
        "good": "#3fb950", "bad": "#ff7b72", "first": "#58a6ff", "second": "#d2a8ff"}
SHOWN = 3


def load():
    """The runs of the original and of the migration whose nested loop values change places."""
    old, new = (json.loads((RUN / f"{v}.json").read_text(encoding="utf-8")) for v in ("v1", "v2"))
    return old["nested_parents/v1"], new["nested_parents/v2_bad_skill_mapping"]


def text(x, y, size, fill, content, font=SANS, extra=""):
    return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{fill}"{extra}>{content}</text>'


def call(effect, colors):
    """`A-m1-x` as the request that `kmgym check` prints. The values of the two outer loops keep their colour."""
    parts = [(value, colors["first"] if value in "AB" else colors["second"] if value.startswith("m") else None)
             for value in effect.split("-")]
    return "GET /e?m=" + "-".join(
        f'<tspan fill="{fill}" font-weight="700">{escape(value)}</tspan>' if fill else escape(value)
        for value, fill in parts)


def card(x, title, version, record, colors):
    if record["save_status"] != 200:
        raise ValueError(f"{title}: the image says 'saved', the record says {record['save_status']}")
    rows = [
        f'<rect x="{x}" y="1" width="387" height="296" rx="12" fill="{colors["card"]}" stroke="{colors["line"]}" stroke-width="2"/>',
        text(x + 24, 46, 26, colors["text"], title, extra=' font-weight="600"'),
        text(x + 363, 46, 22, colors["muted"], version, extra=' text-anchor="end"'),
        text(x + 24, 92, 24, colors["good"], f"✓ saved &#160; ✓ {escape(record['outcome'])}", extra=' font-weight="600"'),
        f'<path d="M{x + 1} 116h385" stroke="{colors["line"]}" stroke-width="2"/>']
    for i, effect in enumerate(record["effects"][:SHOWN]):
        rows.append(text(x + 24, 158 + 40 * i, 26, colors["text"], call(effect, colors), MONO))
    rows.append(text(x + 24, 276, 22, colors["muted"], f"and {len(record['effects']) - SHOWN} more calls"))
    return rows


def panels(old, new, colors):
    same, _ = check.verdict(old, new)
    verdict = f'<tspan fill="{colors["good" if same else "bad"]}" font-weight="700">{"same" if same else "different"}</tspan>'
    return [*card(1, "Original", "Kestra 1.3.52", old[0], colors),
            *card(412, "Migrated", "Kestra 2.1.1", new[0], colors),
            text(400, 346, 30, colors["text"], f"verdict: {verdict}", MONO, ' text-anchor="middle"')]


def box(x, y, width, height, lines, colors):
    """A box with centred lines of (size, colour, text, font)."""
    rows = [f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="12" fill="{colors["card"]}" stroke="{colors["line"]}" stroke-width="2"/>']
    for i, (size, fill, content, font) in enumerate(lines):
        rows.append(text(x + width // 2, y + 40 + 34 * i, size, colors[fill], content, font, ' text-anchor="middle"'))
    return rows


def how(colors):
    def arrow(x, y, to_x, to_y):
        return (f'<path d="M{x} {y}C{x + 30} {y} {to_x - 40} {to_y} {to_x - 8} {to_y}M{to_x - 18} {to_y - 8}l12 8l-12 8" '
                f'fill="none" stroke="{colors["muted"]}" stroke-width="3" stroke-linejoin="round"/>')
    return [*box(1, 1, 232, 92, [(24, "text", "original.yaml", MONO), (22, "muted", "on Kestra 1.3.52", SANS)], colors),
            *box(1, 119, 232, 92, [(24, "text", "migrated.yaml", MONO), (22, "muted", "on Kestra 2.1.1", SANS)], colors),
            arrow(233, 47, 306, 90), arrow(233, 165, 306, 122),
            *box(306, 43, 218, 126, [(26, "text", "compare", MONO), (22, "muted", "calls, order", SANS),
                                     (22, "muted", "and end state", SANS)], colors),
            arrow(524, 106, 597, 106),
            *box(597, 43, 202, 126, [(26, "good", "same", MONO), (26, "bad", "different", MONO),
                                     (26, "muted", "no verdict", MONO)], colors)]


def svg(width, height, rows):
    return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
                      *rows, "</svg>", ""])


def images():
    old, new = load()
    middle = ' text-anchor="middle"'
    social = [f'<rect width="1280" height="640" fill="{DARK["page"]}"/>',
              text(640, 66, 24, DARK["muted"], "kestra-migration-gym", MONO, middle),
              text(640, 124, 50, DARK["text"], "Your migrated Kestra flow is green.", extra=middle + ' font-weight="700"'),
              text(640, 172, 34, DARK["muted"], "Does it still do the same thing?", extra=middle),
              '<g transform="translate(200 204) scale(1.1)">', *panels(old, new, DARK), "</g>"]
    return {"hero-light.svg": svg(800, 362, panels(old, new, LIGHT)),
            "hero-dark.svg": svg(800, 362, panels(old, new, DARK)),
            "how-light.svg": svg(800, 212, how(LIGHT)),
            "how-dark.svg": svg(800, 212, how(DARK)),
            "social-preview.svg": svg(1280, 640, social)}


if __name__ == "__main__":
    for name, content in images().items():
        (ROOT / "assets" / name).write_text(content, encoding="utf-8", newline="\n")
