"""Draw the README diagram: what travels in a claim packet and what the counter checks.

    python3 scripts/make_diagram.py            # writes docs/figures/packet-flow-{light,dark}.svg

Standard library only, and the output is the same on every run, so a test can
compare the files on disk with what this script produces.
"""
import os
import sys

W, H = 880, 378
THEMES = {
    "light": {"ink": "#1d1c1a", "muted": "#6c6862", "rule": "#cbc6bb", "card": "#fbfaf7",
              "sign": "#1f4fa8", "seal": "#b4441a"},
    "dark": {"ink": "#e9e6df", "muted": "#a39e96", "rule": "#45433f", "card": "#1b1b1a",
             "sign": "#8fb2f0", "seal": "#f08a5d"},
}
SANS = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def text(x, y, s, fill, size=13, anchor="start", weight=400, family=SANS):
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">{s}</text>')


def actor(x, y, w, name, role, c):
    return "".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="54" rx="4" fill="none" stroke="{c["ink"]}" stroke-width="1.3"/>',
        text(x + w / 2, y + 23, name, c["ink"], 14, "middle", 600),
        text(x + w / 2, y + 41, role, c["muted"], 11.5, "middle", family=MONO),
    ])


def arrow(x1, y1, x2, y2, colour, marker):
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{colour}" stroke-width="1.4" '
            f'marker-end="url(#{marker})"/>')


def draw(theme):
    c = THEMES[theme]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
         'aria-label="A person signs a mandate. Their agent puts it in a claim packet, points every assertion '
         'at a page, and seals the packet. The receiving counter checks the signature, the seal, each pointer '
         'and the limits of the mandate, and lists what it finds for an officer.">']
    o.append("<defs>")
    for name, key in (("a-ink", "ink"), ("a-sign", "sign"), ("a-seal", "seal")):
        o.append(f'<marker id="{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                 f'orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="{c[key]}"/></marker>')
    o.append("</defs>")

    # the four parties, left to right
    o.append(actor(16, 18, 130, "A person", "has a claim", c))
    o.append(actor(276, 18, 130, "Their agent", "prepares, files", c))
    o.append(actor(536, 18, 130, "The counter", "court, regulator", c))
    o.append(actor(750, 18, 114, "An officer", "decides", c))
    o.append(arrow(146, 45, 272, 45, c["sign"], "a-sign"))
    o.append(text(209, 36, "signs a mandate", c["sign"], 11.5, "middle", family=MONO))
    o.append(arrow(406, 45, 532, 45, c["seal"], "a-seal"))
    o.append(text(469, 36, "seals a packet", c["seal"], 11.5, "middle", family=MONO))
    o.append(arrow(666, 45, 746, 45, c["ink"], "a-ink"))
    o.append(text(706, 36, "findings", c["ink"], 11.5, "middle", family=MONO))

    # the packet: what travels
    px, py, pw, ph = 16, 112, 420, 250
    o.append(f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="4" fill="{c["card"]}" stroke="{c["rule"]}" stroke-width="1.2"/>')
    o.append(text(px + 16, py + 24, "CLAIM PACKET", c["muted"], 11, family=MONO, weight=600))
    o.append(text(px + pw - 16, py + 24, "what travels with the filing", c["muted"], 11, "end", family=MONO))
    rows = [
        ("mandate", "what the person authorised", "forum · ceiling · expiry · agent's key", "sign"),
        ("assertions", "each thing the claim says, one by one", "statement → document, page, words", "ink"),
        ("checks declared", "what the filer's side says it ran", "by whom, with what result", "ink"),
        ("answerable", "who answers if the packet is wrong", "a named person or organisation", "ink"),
        ("seal", "the agent side's signature on all of it", "any later change breaks it", "seal"),
    ]
    y = py + 44
    row_y = {}
    for name, what, detail, key in rows:
        row_y[name] = y + 16
        o.append(f'<line x1="{px + 16}" y1="{y}" x2="{px + pw - 16}" y2="{y}" stroke="{c["rule"]}" stroke-width="1"/>')
        o.append(f'<rect x="{px + 16}" y="{y + 9}" width="3" height="24" fill="{c[key]}"/>')
        o.append(text(px + 28, y + 19, name, c[key], 13, weight=600))
        o.append(text(px + 150, y + 19, what, c["ink"], 12.5))
        o.append(text(px + 150, y + 34, detail, c["muted"], 10.8, family=MONO))
        y += 40

    # the checks: what the counter reads each part against
    cx = 536
    o.append(text(cx, py + 24, "THE COUNTER ASKS", c["muted"], 11, family=MONO, weight=600))
    checks = [
        ("mandate", "Was the mandate changed after it was signed?", "sign"),
        ("mandate", "Is the claim within its forum, dates and ceiling?", "sign"),
        ("assertions", "Are the quoted words on the page each one cites?", "ink"),
        ("checks declared", "Do the declared checks hold when run again here?", "ink"),
        ("seal", "Was anything changed after the packet was sealed?", "seal"),
        ("seal", "Is the sealing key the one the mandate names?", "seal"),
    ]
    cy = py + 54
    for part, question, key in checks:
        o.append(f'<path d="M{px + pw} {row_y[part]} C {px + pw + 50} {row_y[part]}, {cx - 62} {cy - 4}, {cx - 12} {cy - 4}" '
                 f'fill="none" stroke="{c[key]}" stroke-width="1.1" opacity="0.75"/>')
        o.append(f'<circle cx="{cx - 10}" cy="{cy - 4}" r="2.6" fill="{c[key]}"/>')
        o.append(text(cx, cy, question, c["ink"], 12.5))
        cy += 32
    o.append(text(cx, cy + 4, "None of this asks whether the claim is true.", c["muted"], 11.2, family=MONO))
    o.append("</svg>")
    return "\n".join(o) + "\n"


def main(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for theme in THEMES:
        with open(os.path.join(out_dir, f"packet-flow-{theme}.svg"), "w", encoding="utf-8") as handle:
            handle.write(draw(theme))


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "docs", "figures"))
