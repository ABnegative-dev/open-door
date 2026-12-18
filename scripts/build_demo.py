"""Build docs/index.html: one static page showing the example packets and what the checker found.

Everything on the page comes from the committed packets and from running the
validator on them. No scripts, no fonts and no network requests are used. The
type is set in whatever serif and monospace faces the reader's machine has.

    python scripts/build_demo.py
"""

import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from opendoor.packet import PREPARED_BY, load_packet  # noqa: E402
from opendoor.summary import mandate_sentences  # noqa: E402
from opendoor.text import visible  # noqa: E402
from opendoor.validate import DISCLAIMER, HEADINGS, SEAL, SIGNATURE, signatures, validate  # noqa: E402

PACKETS = os.path.join(ROOT, "examples", "packets")
OUT = os.path.join(ROOT, "docs", "index.html")
ORDER = ["M-03", "M-05", "M-06", "M-04", "M-02", "M-01"] + [f"CS-{n:04d}" for n in range(1, 13)]

CSS = """
:root { color-scheme: light dark;
  --paper: #fbfaf7; --sheet: #ffffff; --ink: #1d1c1a; --muted: #6c6862; --rule: #e2ded6; --wash: #f2efe8;
  --sign: #1f4fa8; --ok: #2f6b3c; --flag: #b4441a;
  --serif: "Newsreader", "Iowan Old Style", "Palatino Linotype", Georgia, serif;
  --mono: "IBM Plex Mono", ui-monospace, Menlo, Consolas, monospace; }
@media (prefers-color-scheme: dark) { :root {
  --paper: #161615; --sheet: #1d1c1b; --ink: #e9e6df; --muted: #a39e96; --rule: #33312e; --wash: #222120;
  --sign: #8fb2f0; --ok: #8fcf9d; --flag: #f08a5d; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 18px/1.55 var(--serif); }
.wrap { max-width: 46rem; margin: 0 auto; padding: 26px 18px 72px; }
a { color: var(--sign); text-underline-offset: 3px; text-decoration-thickness: 1px; }
a:focus-visible, summary:focus-visible { outline: 2px solid var(--sign); outline-offset: 2px; }
header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between;
  gap: 6px 20px; margin-bottom: 40px; }
.brand { font-weight: 500; font-size: 20px; color: var(--ink); text-decoration: none; }
nav { display: flex; flex-wrap: wrap; gap: 4px 18px; font: 13px var(--mono); }
nav a { color: var(--muted); text-decoration: none; } nav a:hover { color: var(--ink); }
h1 { font-size: 32px; font-weight: 500; line-height: 1.18; margin: 0 0 14px; text-wrap: balance; }
p { margin: 0 0 14px; }
.soft, footer { font: 12.5px/1.5 var(--mono); color: var(--muted); }
.tag { font: 11px var(--mono); letter-spacing: .08em; color: var(--muted); border: 1px solid var(--rule);
  padding: 1px 6px; white-space: nowrap; }
.set { font: 500 11.5px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--muted);
  margin: 36px 0 10px; }
details { background: var(--sheet); border: 1px solid var(--rule); margin-top: -1px; }
summary { display: grid; grid-template-columns: 1rem 5rem minmax(0, 1fr) auto; gap: 0 10px;
  align-items: baseline; padding: 11px 16px; cursor: pointer; list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "+"; font: 13px var(--mono); color: var(--muted); }
details[open] > summary::before { content: "\\2013"; }
details[open] > summary { background: var(--wash); border-bottom: 1px solid var(--rule); }
summary:hover { background: var(--wash); }
.id { font: 500 13px var(--mono); letter-spacing: .02em; }
.kind { font-size: 17px; }
.st { font: 12px var(--mono); white-space: nowrap; }
.st.good { color: var(--ok); } .st.bad { color: var(--flag); }
.body { padding: 16px 20px 18px 42px; }
h2 { font: 500 11.5px var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--muted);
  margin: 22px 0 8px; padding-top: 14px; border-top: 1px solid var(--rule); }
.body p { font-size: 17px; margin: 0 0 8px; }
.body p.soft { font-size: 12.5px; margin-bottom: 0; }
ol, ul { margin: 0; padding-left: 1.4rem; } li { margin: 8px 0; font-size: 17px; overflow-wrap: anywhere; }
ol li::marker { font: 12px var(--mono); color: var(--muted); }
.ptr { display: block; font: 11.5px/1.5 var(--mono); color: var(--sign); margin-top: 2px; }
.found { border-left: 3px solid var(--flag); padding: 1px 0 1px 11px; margin: 10px 0; font-size: 16.5px; }
.found strong { display: block; font: 500 11.5px var(--mono); letter-spacing: .04em; color: var(--flag); }
.clear { border-left: 3px solid var(--ok); padding: 1px 0 1px 11px; margin: 10px 0 0; color: var(--ok); }
ul.checks { list-style: none; padding: 0; } ul.checks li { font: 12.5px/1.5 var(--mono); margin: 4px 0; }
footer { margin-top: 56px; padding-top: 14px; border-top: 1px solid var(--rule); }
footer p { margin: 0 0 6px; }
@media (max-width: 520px) { body { font-size: 17px; } h1 { font-size: 27px; }
  summary { grid-template-columns: 1rem minmax(0, 1fr) auto; padding: 10px 12px; }
  .kind { grid-column: 2 / -1; grid-row: 2; } .body { padding: 14px 14px 16px; } }
"""

SOURCE = "https://github.com/ABnegative-dev/open-door"
LABEL = "SYNTHETIC. "
SETS = (
    ("M-", "Filed by an agent, under a mandate"),
    ("CS-", "From the CheckSlip set"),
)


def esc(text):
    return html.escape(visible(text))


def pointer_words(pointer):
    pages = f"page {pointer['page']}" if "page" in pointer else "pages {}–{}".format(*pointer["pages"])
    words = f"{pointer['document_id']}, {pages}"
    if "paragraph" in pointer:
        words += f", paragraph {pointer['paragraph']}"
    if "quote" in pointer:
        words += f": “{pointer['quote']}”"
    return words


def example(name):
    folder = os.path.join(PACKETS, name)
    packet = load_packet(os.path.join(folder, "packet.json"))
    result = validate(packet, os.path.join(folder, "docs"))
    note = packet["note"]
    if note.startswith(LABEL):  # the tag beside it already says so
        note = note[len(LABEL):]
    count = len(result["findings"])
    found = f"{count} finding{'s' if count != 1 else ''}" if count else "nothing found"
    out = [
        f"<details{' open' if name == ORDER[0] else ''}><summary>"
        f'<span class="id">{esc(name)}</span>'
        f'<span class="kind">{esc(packet["forum"]["case_type"].replace("_", " "))}</span>'
        f'<span class="st {"bad" if count else "good"}">{found}</span></summary>',
        '<div class="body">',
        f'<p class="soft"><span class="tag">SYNTHETIC</span> {esc(note)}</p>',
        "<h2>Who prepared it, and on what authority</h2>",
        f"<p>Prepared by {esc(PREPARED_BY[packet['prepared_by']['mode']])}, for {esc(packet['filer']['id'])}.</p>",
    ]
    sentences = mandate_sentences(packet)
    out.append("".join(f"<p>{esc(s)}</p>" for s in sentences) if sentences
               else '<p class="soft">No mandate: none is needed unless an agent files.</p>')
    out.append("<h2>What it asserts, and where each assertion points</h2><ol>")
    for assertion in packet["assertions"]:
        pointers = "".join(
            f'<span class="ptr">→ {esc(pointer_words(p))}</span>' for p in assertion.get("evidence") or []
        )
        out.append(f"<li>{esc(assertion['statement'])}{pointers}</li>")
    out.append("</ol><h2>What the checker found</h2>")
    out.append(
        f"<p>{result['traceable']} of {result['assertions']} assertions can be followed to the page they cite.</p>"
    )
    for kind, heading in HEADINGS:
        if kind in (SIGNATURE, SEAL):
            continue
        for finding in (f for f in result["findings"] if f["kind"] == kind):
            out.append(f'<div class="found"><strong>{esc(heading)}</strong>{esc(finding["message"])}</div>')
    # The mandate signature and the packet seal are always shown, as a finding or as a plain line.
    for heading, words, sentence, kind in signatures(result):
        if result["counts"][kind]:
            out.append(f'<div class="found"><strong>{esc(heading)}: {esc(words)}</strong>{esc(sentence)}</div>')
        else:
            out.append(f"<p>{esc(heading)}: {esc(words)}. {esc(sentence)}</p>")
    if not count:
        out.append('<p class="clear">Nothing found. That means the packet is easy to check, '
                   "not that anyone has checked the claim.</p>")
    if result["declared_checks"]:
        out.append('<h2>Checks the filer\'s side says it ran</h2><ul class="checks">')
        for check in result["declared_checks"]:
            again = f"run again here: {check['rerun']}" if check["rerun"] else "declared, not re-run"
            out.append(f"<li>{esc(check['check'])}: declared {esc(check['declared'])}; {esc(again)}</li>")
        out.append("</ul>")
    out.append("</div></details>")
    return "\n".join(out)


def build(on_site=False):
    """The page as text. `on_site` adds the links it carries when it is served beside the other pages.

    The committed docs/index.html is built without them: it makes no network
    request and leads nowhere, so it can be opened from a copy of the repository
    with no connection.
    """
    nav = ""
    if on_site:
        nav = (f'<nav><a href="./">A claim at the counter</a><a href="{SOURCE}/blob/main/SPEC.md">Specification</a>'
               f'<a href="{SOURCE}/tree/main/conformance">Conformance</a><a href="{SOURCE}">Source</a></nav>')
    brand = f'<a class="brand" href="{SOURCE}">Open Door</a>' if on_site else '<span class="brand">Open Door</span>'
    parts = [
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Open Door: example claim packets</title>",
        f'<style>{CSS}</style></head><body><div class="wrap">',
        f"<header>{brand}{nav}</header>",
        "<main>",
        "<h1>The example filings</h1>",
        f"<p>Each of the {len(ORDER)} claim packets below has been put through the checker. Open one to "
        "see the authority the agent was given, what the filing asserts and where each assertion "
        "points, and what the checker found.</p>",
        '<p class="soft"><span class="tag">SYNTHETIC</span> Every court, party, agent, date and amount on this '
        "page is invented. Nothing here is a real filing.</p>",
    ]
    for prefix, heading in SETS:
        parts.append(f'<p class="set">{esc(heading)}</p>')
        parts += [example(name) for name in ORDER if name.startswith(prefix)]
    parts += [
        "</main>",
        f"<footer><p>{esc(DISCLAIMER)}</p>",
        "<p>Built by scripts/build_demo.py from examples/packets and the checker's own output. "
        "Nothing on this page is written by hand.</p></footer>",
        "</div></body></html>",
    ]
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(build())
    print(f"Wrote {OUT}")
