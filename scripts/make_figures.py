"""Draw the two figures used in docs/statistics.md.

The figures are SVG written out by hand, with no plotting library, so they are
small, come out the same byte for byte on every machine, and can be checked by
a test. Each has a light and a dark variant; the note picks one with a
<picture> element. The background is transparent.

    python scripts/make_figures.py

Every value plotted comes from canary/stats.py: the bounds from
miss_rate_upper_bound, the sequential paths from sprt.
"""

import hashlib
import math
import os
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from canary.stats import HOLDING, KEEP_GOING, SLIPPED, miss_rate_upper_bound, sprt  # noqa: E402

OUT = os.path.join(ROOT, "docs", "figures")
WIDTH = 720
FONT = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"

# Ink and grid are neutral greys. "ramp" is one blue in four steps, strongest
# for no misses; "paths" are three hues chosen to stay apart for colour-blind
# readers. Each list is stepped separately for a light and a dark page.
THEMES = {
    "light": {
        "ink": "#191919", "muted": "#666666", "grid": "#e7e7e7", "axis": "#c2c2c2",
        "ramp": ["#0f4a96", "#2370cd", "#519ced", "#84b9f3"],
        "paths": ["#257de0", "#f47230", "#00b894"],
    },
    "dark": {
        "ink": "#efefef", "muted": "#9c9c9c", "grid": "#303030", "axis": "#474747",
        "ramp": ["#9dc8f7", "#519ced", "#2370cd", "#1757ac"],
        "paths": ["#338ced", "#e76624", "#00a888"],
    },
}

# The sequential-test figure shows three made-up audits. Outcomes are drawn
# from SHA-256, as seeding plans are, so they do not depend on the Python
# version. The seed was picked so that the three paths end in three different
# ways and do not lie on top of one another: they illustrate, they do not prove.
SEED = "statistics-note-153"
AUDITS = (0.05, 0.20, 0.10)  # the true miss rate in each
CANARIES_SHOWN = 60


def _n(value):
    return f"{value:.1f}"


class Canvas:
    """Just enough SVG for a line chart."""

    def __init__(self, height, title, description, theme):
        self.height = height
        self.theme = theme
        self.parts = [
            f"<title>{escape(title)}</title>",
            f"<desc>{escape(description)}</desc>",
        ]

    def line(self, x1, y1, x2, y2, colour, width=1, dashed=False):
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        self.parts.append(
            f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" '
            f'stroke="{colour}" stroke-width="{width:g}"{dash}/>'
        )

    def curve(self, points, colour):
        path = " ".join(f"{_n(x)},{_n(y)}" for x, y in points)
        self.parts.append(
            f'<polyline points="{path}" fill="none" stroke="{colour}" stroke-width="2" '
            'stroke-linejoin="round" stroke-linecap="round"/>'
        )

    def dot(self, x, y, colour):
        self.parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="4.5" fill="{colour}"/>')

    def text(self, x, y, words, colour=None, size=14, anchor="start"):
        colour = colour or self.theme["muted"]
        self.parts.append(
            f'<text x="{_n(x)}" y="{_n(y)}" fill="{colour}" font-size="{size}" '
            f'text-anchor="{anchor}">{escape(words)}</text>'
        )

    def render(self):
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {self.height}" '
            f'width="{WIDTH}" height="{self.height}" role="img" font-family="{FONT}">\n'
            + "\n".join(self.parts)
            + "\n</svg>\n"
        )


def _scale(low, high, start, end, log=False):
    """Map a value in [low, high] to a position in [start, end]."""
    f = math.log10 if log else float
    return lambda value: start + (f(value) - f(low)) / (f(high) - f(low)) * (end - start)


def _percent(value):
    return f"{100 * value:g}%"


def bound_figure(theme):
    """Upper bound on the miss rate against canaries reviewed, for 0 to 3 misses."""
    colours = THEMES[theme]
    left, right, top, bottom = 60, 584, 40, 398
    x = _scale(5, 1000, left, right, log=True)
    y = _scale(0.002, 1.0, bottom, top, log=True)
    labelled = {n: miss_rate_upper_bound(n, 0) for n in (60, 300)}
    canvas = Canvas(
        450,
        "Upper bound on the miss rate against the number of canaries reviewed",
        "Four falling lines on logarithmic axes, for none, one, two and three canaries "
        "missed, at 95% confidence. With none missed the bound is "
        + " and ".join(f"{100 * bound:.2f}% at {n} canaries" for n, bound in labelled.items())
        + ".",
        colours,
    )

    canvas.text(left - 52, 20, "Upper bound on the miss rate, at 95% confidence")
    marked = {0.05: "5% target", 0.01: "1% target"}
    for level in (0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0):
        if level in marked:
            canvas.line(left, y(level), right, y(level), colours["muted"], 1.5, dashed=True)
            canvas.text(left + 8, y(level) - 7, marked[level])
        elif level > 0.002:
            canvas.line(left, y(level), right, y(level), colours["grid"])
        canvas.text(left - 8, y(level) + 5, _percent(level), anchor="end")
    canvas.line(left, bottom, right, bottom, colours["axis"])
    for n in (5, 10, 20, 50, 100, 200, 500, 1000):
        canvas.line(x(n), bottom, x(n), bottom + 5, colours["axis"])
        canvas.text(x(n), bottom + 22, f"{n:,}", anchor="middle")
    canvas.text((left + right) / 2, bottom + 44, "Canaries reviewed (log scale)", anchor="middle")

    counts = list(range(5, 40))  # every count at first, then steps of about 5%
    while counts[-1] < 1000:
        counts.append(min(1000, counts[-1] + counts[-1] // 20))
    label_y = None
    for misses in (0, 1, 2, 3):
        points = [(x(n), y(miss_rate_upper_bound(n, misses))) for n in counts]
        canvas.curve(points, colours["ramp"][misses])
        # Name each line at its right-hand end. The lines draw together there,
        # so a label is lifted clear of the one below and joined by a short rule.
        end_x, end_y = points[-1]
        label_y = end_y if label_y is None else min(end_y, label_y - 18)
        canvas.line(end_x + 5, end_y, end_x + 16, label_y, colours["axis"])
        canvas.text(end_x + 21, label_y + 5, f"{misses or 'none'} missed", colours["ink"], 15)

    for n, bound in labelled.items():
        canvas.dot(x(n), y(bound), colours["ramp"][0])
        canvas.text(x(n) - 10, y(bound) + 20, f"{n} canaries: {100 * bound:.2f}%",
                    colours["ink"], 15, anchor="end")
    return canvas.render()


def _uniform(stream, i):
    digest = hashlib.sha256(f"{SEED}|{stream}|{i}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64


def simulated_audit(miss_rate, limit=CANARIES_SHOWN):
    """One made-up audit: the score after each canary, and where `watch` stood at the end."""
    stream = f"miss rate {100 * miss_rate:g}%"
    outcomes, scores = [], [0.0]
    result = sprt(outcomes)
    while result["decision"] == KEEP_GOING and len(outcomes) < limit:
        outcomes.append(_uniform(stream, len(outcomes) + 1) >= miss_rate)
        result = sprt(outcomes)
        scores.append(result["score"])
    return scores, result


def _ending(result):
    words = {
        HOLDING: "crosses the lower threshold (oversight holding) after",
        SLIPPED: "crosses the upper threshold (catch rate has slipped) after",
        KEEP_GOING: "is still between the thresholds (keep going) after",
    }
    return words[result["decision"]]


def sprt_figure(theme):
    """The sequential test as a picture: three simulated audits between two thresholds."""
    colours = THEMES[theme]
    left, right, top, bottom = 44, 700, 40, 348
    x = _scale(0, CANARIES_SHOWN, left, right)
    y = _scale(-4, 4.5, bottom, top)
    thresholds = sprt([])
    upper, lower = thresholds["upper_threshold"], thresholds["lower_threshold"]
    audits = [(miss_rate,) + simulated_audit(miss_rate) for miss_rate in AUDITS]
    canvas = Canvas(
        400,
        "The sequential test on three simulated audits",
        "The evidence score starts at zero, falls a little with each canary caught and "
        "jumps with each one missed. "
        + " ".join(
            f"The audit simulated with a {100 * miss_rate:g}% miss rate "
            f"{_ending(result)} {result['canaries_counted']} canaries."
            for miss_rate, _, result in audits
        ),
        colours,
    )

    canvas.text(left - 36, 20, "Evidence score (log-likelihood ratio) in three simulated audits")
    for level in (-4, -2, 0, 2, 4):
        canvas.line(left, y(level), right, y(level), colours["axis" if level == 0 else "grid"])
        canvas.text(left - 8, y(level) + 5, f"{level:+d}".replace("-", "\u2212").replace("+0", "0"),
                    anchor="end")
    for n in range(0, CANARIES_SHOWN + 1, 10):
        canvas.line(x(n), bottom, x(n), bottom + 5, colours["axis"])
        canvas.text(x(n), bottom + 22, str(n), anchor="middle")
    canvas.text((left + right) / 2, bottom + 44, "Canaries reviewed", anchor="middle")

    canvas.line(left, y(upper), right, y(upper), colours["muted"], 1.5, dashed=True)
    canvas.line(left, y(lower), right, y(lower), colours["muted"], 1.5, dashed=True)
    canvas.text(right, y(upper) - 8,
                f"{SLIPPED.split(':')[0]} ({upper:+.2f} or above)", anchor="end")
    canvas.text(right, y(upper) + 19, KEEP_GOING, anchor="end")
    canvas.text(right, y(lower) + 19,
                f"{HOLDING} ({lower:.2f} or below)".replace("-", "\u2212"), anchor="end")

    for colour, (miss_rate, scores, result) in zip(colours["paths"], audits):
        points = [(x(n), y(score)) for n, score in enumerate(scores)]
        canvas.curve(points, colour)
        end_x, end_y = points[-1]
        name = f"true miss rate {100 * miss_rate:g}%"
        if result["decision"] == SLIPPED:
            canvas.dot(end_x, end_y, colour)
            canvas.text(end_x + 11, end_y + 5, name, colours["ink"], 15)
        elif result["decision"] == HOLDING:
            canvas.dot(end_x, end_y, colour)
            canvas.text(end_x + 11, y(lower) - 9, name, colours["ink"], 15)
        else:
            canvas.text(end_x - 6, end_y + 24, name, colours["ink"], 15, anchor="end")
    return canvas.render()


def build():
    """Return {file name: SVG text} for every figure and variant."""
    figures = {}
    for theme in THEMES:
        figures[f"bound-vs-n-{theme}.svg"] = bound_figure(theme)
        figures[f"sprt-{theme}.svg"] = sprt_figure(theme)
    return figures


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, svg in build().items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(svg)
        print(f"Wrote docs/figures/{name}")


if __name__ == "__main__":
    main()
