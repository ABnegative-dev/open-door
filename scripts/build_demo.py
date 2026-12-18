"""Build docs/index.html: one static page showing the example packets and what the checker found.

Everything on the page comes from the committed packets and from running the
validator on them. No scripts, no fonts and no network requests are used.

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
:root { color-scheme: light dark; --bg: #fbfaf7; --fg: #1d1d1b; --soft: #5c5b57; --line: #d9d6cd;
  --card: #ffffff; --warn: #8a4b00; --warnbg: #fff4e0; --ok: #1f5f3a; --okbg: #e8f4ec; }
@media (prefers-color-scheme: dark) { :root { --bg: #16161a; --fg: #ecebe7; --soft: #a9a8a3;
  --line: #34343a; --card: #1e1e23; --warn: #f0c27a; --warnbg: #33260f; --ok: #9fd6b3; --okbg: #14291d; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 46rem; margin: 0 auto; padding: 1.5rem 1rem 3rem; }
h1 { font-size: 1.6rem; margin: 0 0 .25rem; } h2 { font-size: 1rem; margin: 1.25rem 0 .4rem; }
p { margin: .5rem 0; } .soft { color: var(--soft); } .tag { font-size: .75rem; letter-spacing: .06em;
  border: 1px solid var(--line); border-radius: 3px; padding: .05rem .35rem; white-space: nowrap; }
details { background: var(--card); border: 1px solid var(--line); border-radius: 6px; margin: .75rem 0; }
summary { cursor: pointer; padding: .7rem .9rem; font-weight: 600; }
summary span { font-weight: 400; } .body { padding: 0 .9rem 1rem; border-top: 1px solid var(--line); }
ol, ul { padding-left: 1.2rem; margin: .4rem 0; } li { margin: .45rem 0; overflow-wrap: anywhere; }
.ptr { display: block; color: var(--soft); font-size: .88rem; }
.found { background: var(--warnbg); color: var(--warn); border-radius: 4px; padding: .5rem .7rem; margin: .4rem 0; }
.found strong { display: block; } .clear { background: var(--okbg); color: var(--ok);
  border-radius: 4px; padding: .5rem .7rem; }
"""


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
    count = len(result["findings"])
    found = f"{count} finding{'s' if count != 1 else ''}" if count else "nothing found"
    out = [
        f"<details{' open' if name == ORDER[0] else ''}><summary>{esc(name)} "
        f"<span>· {esc(packet['forum']['case_type'].replace('_', ' '))} · {found}</span></summary>",
        '<div class="body">',
        f'<p class="soft"><span class="tag">SYNTHETIC</span> {esc(packet["note"])}</p>',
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
        out.append("<h2>Checks the filer's side says it ran</h2><ul>")
        for check in result["declared_checks"]:
            again = f"run again here: {check['rerun']}" if check["rerun"] else "declared, not re-run"
            out.append(f"<li>{esc(check['check'])}: declared {esc(check['declared'])}; {esc(again)}</li>")
        out.append("</ul>")
    out.append("</div></details>")
    return "\n".join(out)


def build():
    parts = [
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Open Door: example claim packets</title>",
        f"<style>{CSS}</style></head><body><main>",
        "<h1>Open Door</h1>",
        '<p class="soft">Public rails for claims filed by AI agents. Example claim packets and '
        "what the checker reports for each.</p>",
        '<p><span class="tag">SYNTHETIC</span> Every court, party, agent, date and amount on this '
        "page is invented. Nothing here is a real filing.</p>",
        "<p>Open an example to see the authority the agent was given, the assertions with their "
        "page pointers, and what the checker found.</p>",
    ]
    parts += [example(name) for name in ORDER]
    parts += [
        f'<p class="soft">{esc(DISCLAIMER)}</p>',
        '<p class="soft">Generated by scripts/build_demo.py from examples/packets. '
        "Early prototype, December 2026.</p>",
        "</main></body></html>",
    ]
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(build())
    print(f"Wrote {OUT}")
