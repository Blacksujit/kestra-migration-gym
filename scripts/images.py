"""Draw the images in assets/. The banner, the hero and the social preview come from a committed run, so they cannot differ from it.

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



def architecture(colors):
    """The parts of `kmgym check` and what passes between them. Each box names the file that holds that part."""
    def part(x, y, width, title, lines, module):
        rows = [f'<rect x="{x}" y="{y}" width="{width}" height="130" rx="12" fill="{colors["card"]}" stroke="{colors["line"]}" stroke-width="2"/>',
                text(x + width // 2, y + 36, 24, colors["text"], title, MONO, ' text-anchor="middle" font-weight="600"')]
        for i, line in enumerate(lines):
            rows.append(text(x + width // 2, y + 66 + 26 * i, 19, colors["muted"], escape(line), SANS, ' text-anchor="middle"'))
        if module:
            rows.append(text(x + width // 2, y + 118, 16, colors["first"], module, MONO, ' text-anchor="middle"'))
        return rows

    def arrow(points, label=None, at=None):
        path = " ".join(f"{'M' if i == 0 else 'L'}{x} {y}" for i, (x, y) in enumerate(points))
        (x0, y0), (x1, y1) = points[-2:]
        dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
        head = (f"M{x1 - 12 * dx - 8 * dy} {y1 - 12 * dy - 8 * dx}L{x1} {y1}"
                f"L{x1 - 12 * dx + 8 * dy} {y1 - 12 * dy + 8 * dx}")
        rows = [f'<path d="{path}{head}" fill="none" stroke="{colors["muted"]}" stroke-width="3" stroke-linejoin="round"/>']
        if label:
            rows.append(text(*at, 16, colors["muted"], label, SANS))
        return rows

    return [*part(1, 1, 200, "your flows", ["original.yaml", "migrated.yaml", "--fires, --from"], None),
            *part(241, 1, 210, "load", ["checks every task", "--record: stand-ins"], "record.py"),
            *part(491, 1, 210, "run", ["once per version,", "2 runs or more"], "check.py"),
            *part(751, 1, 208, "verdict", ["calls, order and", "end state compared"], "compare.py"),
            *part(471, 201, 250, "Kestra in Docker", ["1.3.52, then 2.1.1,", "removed at the end"], "check.py Server"),
            *part(761, 201, 198, "recorder", ["every HTTP call", "of the flow"], "check.py Recorder"),
            *arrow([(201, 66), (239, 66)]), *arrow([(451, 66), (489, 66)]), *arrow([(701, 66), (749, 66)]),
            *arrow([(596, 131), (596, 199)], "REST API: save, start, wait", (606, 172)),
            *arrow([(721, 266), (759, 266)]),
            *arrow([(860, 201), (860, 133)], "calls", (870, 172))]


# Each loop value is a wagon: colour, and a load with its own shape, so the order can be read without colour.
WAGONS = {"A": ("#58a6ff", "M40 0a19 19 0 0 1 38 0zM76 0a19 19 0 0 1 38 0zM112 0a19 19 0 0 1 38 0z"),
          "m1": ("#c297ff", "M42 0v-30h34v30zM80 0v-30h34v30zM118 0v-30h34v30z"),
          "x": ("#f2cc60", "M36 0l22-32l22 32zM73 0l22-32l22 32zM110 0l22-32l22 32z")}
# Moves only once, and the last frame is the whole picture. Nothing moves for people who ask for less motion.
MOTION = """<style>@media (prefers-reduced-motion: no-preference) {
.train { animation: arrive 2.4s cubic-bezier(.15,.7,.3,1) backwards }
.lens { animation: appear .5s 2.3s ease-out backwards }
@keyframes arrive { from { transform: translateX(1100px) } }
@keyframes appear { from { opacity: 0; transform: translateY(40px) } } }</style>"""


def wheels(*centres):
    return "".join(f'<circle cx="{x}" cy="-15" r="15" fill="#0b1220" stroke="#8b98ad" stroke-width="5"/>' for x in centres)


def train(y, version, record):
    """The first call of a run as a train: `A-m1-x` is an engine and the wagons A, m1 and x."""
    if record["outcome"] != "SUCCESS":
        raise ValueError(f"the image shows a green signal, the record says {record['outcome']}")
    rows = [f'<path d="M0 {y}h1200" stroke="#64748b" stroke-width="5"/>',
            f'<path d="M8 {y + 9}h1200" stroke="#3b4a63" stroke-width="10" stroke-dasharray="16 22"/>',
            f'<g transform="translate(96 {y})"><path d="M0 0v-70" stroke="#64748b" stroke-width="8"/>'
            '<rect x="-24" y="-142" width="48" height="84" rx="16" fill="#0b1220" stroke="#64748b" stroke-width="4"/>'
            '<circle cy="-119" r="30" fill="#3fb950" opacity=".25"/><circle cy="-119" r="14" fill="#56d364"/>'
            '<circle cy="-81" r="14" fill="#3a2228"/></g>',
            f'<g transform="translate(0 {y})"><g class="train">',
            '<path d="M410 -30h500" stroke="#8b98ad" stroke-width="7"/>',
            '<g fill="#dbe4f0"><circle cx="236" cy="-120" r="9" opacity=".8"/><circle cx="256" cy="-136" r="12" opacity=".5"/>'
            '<circle cx="282" cy="-146" r="15" opacity=".25"/></g>',
            '<path d="M222 -80v-26h28v26z" fill="#94a3b8"/><path d="M200 -22v-40q0 -20 20 -20h104v-34h92v94z" fill="#e2e8f0"/>'
            '<path d="M314 -124h112v12h-112z" fill="#94a3b8"/><path d="M344 -104h48v26h-48z" fill="#ffd866"/>'
            '<path d="M200 -22l-22 14h22z" fill="#94a3b8"/>',
            text(308, -36, 26, "#0b1220", version, extra=' text-anchor="middle" font-weight="700"'), wheels(234, 292, 384)]
    for i, value in enumerate(record["effects"][0].split("-")):
        color, load = WAGONS[value]
        rows += [f'<g transform="translate({440 + 212 * i} 0)"><path d="{load}" transform="translate(0 -74)" fill="{color}" opacity=".65"/>',
                 f'<rect y="-76" width="190" height="56" rx="8" fill="{color}"/>',
                 text(95, -36, 36, "#0b1220", escape(value), MONO, ' text-anchor="middle" font-weight="700"'), wheels(40, 150), "</g>"]
    return [*rows, "</g></g>"]


def banner(old, new):
    """1200 x 560. The magnifier is on the first wagon that is not the same."""
    first = next(i for i, (a, b) in enumerate(zip(*(r[0]["effects"][0].split("-") for r in (old, new)))) if a != b)
    stars = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in (
        (640, 30, 2), (772, 84, 3), (806, 36, 2), (860, 118, 2), (930, 58, 3), (1152, 52, 2), (1168, 138, 3), (780, 150, 2), (40, 170, 2)))
    return [MOTION, '<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#0b1026"/><stop offset="1" stop-color="#23406b"/>'
            '</linearGradient><clipPath id="frame"><rect width="1200" height="560" rx="20"/></clipPath></defs>',
            '<g clip-path="url(#frame)"><rect width="1200" height="560" fill="url(#sky)"/>',
            f'<g fill="#dbe4f0" opacity=".7">{stars}</g>',
            '<path d="M1062 50a44 44 0 1 0 32 58a42 42 0 0 1 -32 -58z" fill="#f5e6b8"/>',
            '<path d="M0 300l150 -90l130 70l190 -120l210 130l180 -100l340 130v240h-1200z" fill="#16294a"/>',
            '<path d="M0 330h1200v230h-1200z" fill="#101d36"/>',
            text(60, 88, 60, "#f0f6fc", "kestra-migration-gym", extra=' font-weight="800"'),
            text(60, 138, 34, "#a9b8cf", "Both runs are green. Is it still the same flow?"),
            *train(318, "1.3", old[0]), *train(492, "2.x", new[0]),
            f'<g transform="translate({535 + 212 * first} 444)"><g class="lens">',
            '<path d="M74 74l42 42" stroke="#0b1220" stroke-width="30" stroke-linecap="round"/>'
            '<path d="M74 74l42 42" stroke="#ff7b72" stroke-width="20" stroke-linecap="round"/>'
            '<circle r="104" fill="#fff" fill-opacity=".1" stroke="#0b1220" stroke-width="20"/>'
            '<circle r="104" fill="none" stroke="#ff7b72" stroke-width="11"/>'
            '<path d="M-72 -44a84 84 0 0 1 40 -34" stroke="#fff" stroke-width="7" stroke-linecap="round" fill="none" opacity=".7"/>',
            "</g></g></g>"]


def svg(width, height, rows):
    return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
                      *rows, "</svg>", ""])


def images():
    old, new = load()
    social = ['<rect width="1280" height="640" fill="#0b1026"/>', '<g transform="translate(40 40)">', *banner(old, new), "</g>"]
    return {"banner.svg": svg(1200, 560, banner(old, new)),
            "hero-light.svg": svg(800, 362, panels(old, new, LIGHT)),
            "hero-dark.svg": svg(800, 362, panels(old, new, DARK)),
            "how-light.svg": svg(800, 212, how(LIGHT)),
            "how-dark.svg": svg(800, 212, how(DARK)),
            "architecture-light.svg": svg(960, 333, architecture(LIGHT)),
            "architecture-dark.svg": svg(960, 333, architecture(DARK)),
            "social-preview.svg": svg(1280, 640, social)}


if __name__ == "__main__":
    for name, content in images().items():
        (ROOT / "assets" / name).write_text(content, encoding="utf-8", newline="\n")
