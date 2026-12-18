"""Turn a CheckSlip sample bundle into documents with pages, and build a packet from them.

A bundle is one Markdown file. Its sections become documents:

* the cause title and filing sheet (`filing-sheet`, one page);
* the filer's index (`index`, one page);
* the pleading (`pleading`), split at its `<!-- page N -->` markers;
* one document for each row of "Annexures and other papers as filed", with as
  many pages as the row says. The sample describes each paper in a sentence
  or two instead of writing it out, so that description is page 1 and the
  remaining pages are placeholders.

The assertions come from a hand-written file. Nothing here reads a bundle for
meaning.
"""

import hashlib
import json
import os
import re

from . import PACKET_VERSION, signing
from .packet import PacketError, check

_FIXED = ("Filing sheet", "Index", "Annexures and other papers as filed")
_MARKER = re.compile(r"^<!-- page (\d+) -->\s*$", flags=re.M)
_BUNDLE_ID = re.compile(r"CS-\d{4}")


def _plain(text):
    return re.sub(r"\*+", "", text).strip().lstrip("#").strip()


def _rows(section):
    """Cells of each table row, skipping the header rule and empty header rows."""
    rows = []
    for line in section.splitlines():
        if line.startswith("|"):
            cells = [_plain(c) for c in line.strip().strip("|").split("|")]
            if any(cells) and not all(set(c) <= set("-: ") for c in cells):
                rows.append(cells)
    return rows


def _table_text(section):
    return "\n".join(
        f"{r[0]}: {r[1]}" if len(r) == 2 else " | ".join(r) for r in _rows(section)
    )


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def read_bundle(path):
    """Return {"id": ..., "documents": [{"id", "title", "bundle_pages", "pages": [text, ...]}]}."""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    found = _BUNDLE_ID.search(text.splitlines()[0])
    if not found:
        raise PacketError([f"{path} does not look like a CheckSlip bundle"])
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    cause_title = "\n".join(_plain(l) for l in parts[0].splitlines()[1:] if l.strip())
    sections = dict(zip(parts[1::2], parts[2::2]))
    pleading_titles = [t for t in sections if t not in _FIXED]
    if len(pleading_titles) != 1 or any(t not in sections for t in _FIXED):
        raise PacketError([f"{path}: expected a filing sheet, an index, one pleading and the papers as filed"])
    title = pleading_titles[0]

    documents = [
        {"id": "filing-sheet", "title": "Cause title and filing sheet", "bundle_pages": "unnumbered",
         "pages": [cause_title + "\n\n" + _table_text(sections["Filing sheet"])]},
        {"id": "index", "title": "Index", "bundle_pages": "unnumbered",
         "pages": [_table_text(sections["Index"])]},
    ]
    pieces = _MARKER.split(sections[title])
    numbers, texts = pieces[1::2], pieces[2::2]
    if not numbers:
        raise PacketError([f"{path}: the pleading has no <!-- page N --> markers"])
    documents.append({
        "id": "pleading", "title": title,
        "bundle_pages": numbers[0] if len(numbers) == 1 else f"{numbers[0]}–{numbers[-1]}",
        "pages": ["\n".join(_plain(l) for l in t.splitlines() if l.strip()) for t in texts],
    })
    for pages, paper, shows in _rows(sections[_FIXED[2]])[1:]:
        first, _, last = pages.partition("–")
        count = int(last or first) - int(first) + 1
        documents.append({
            "id": _slug(paper), "title": paper, "bundle_pages": pages,
            "pages": [f"{paper}\n\n{shows}"] + [
                f"[Page {n} of {paper}. Not written out in the CheckSlip sample.]"
                for n in range(2, count + 1)
            ],
        })
    return {"id": found.group(0), "documents": documents}


def document_text(bundle_id, document):
    """The text file for one document: a synthetic notice, then pages ended by form feeds."""
    notice = (
        f"SYNTHETIC. NOT A REAL FILING. CheckSlip sample bundle {bundle_id}: "
        f"{document['title']} (bundle pages as numbered: {document['bundle_pages']})."
    )
    pages = list(document["pages"])
    pages[0] = notice + "\n\n" + pages[0]
    return "".join(page.rstrip() + "\n\f" for page in pages)


def make_packet(bundle_path, assertions_path, out_dir, sign_key=None):
    """Write out_dir/packet.json and out_dir/docs/*.txt. Returns the packet.

    With `sign_key` (a base64 private key) a mandate that is not yet signed is signed.
    """
    bundle = read_bundle(bundle_path)
    with open(assertions_path, encoding="utf-8") as handle:
        written = json.load(handle)
    if not isinstance(written, dict):
        raise PacketError([f"{assertions_path} must hold a JSON object"])
    if written.get("bundle") != bundle["id"]:
        raise PacketError([
            f"{assertions_path} is written for bundle {written.get('bundle')}, not {bundle['id']}"
        ])
    docs_dir = os.path.join(out_dir, "docs")
    os.makedirs(docs_dir, exist_ok=True)
    manifest = []
    for document in bundle["documents"]:
        data = document_text(bundle["id"], document).encode("utf-8")
        name = document["id"] + ".txt"
        with open(os.path.join(docs_dir, name), "wb") as handle:
            handle.write(data)
        manifest.append({
            "id": document["id"], "title": document["title"], "file": name,
            "page_count": len(document["pages"]), "sha256": hashlib.sha256(data).hexdigest(),
        })
    packet = {
        "packet_version": PACKET_VERSION,
        "note": (
            f"SYNTHETIC. Built from CheckSlip sample bundle {bundle['id']}. "
            "The court, the parties and every fact are invented."
        ),
    }
    if "filed_on" in written:
        packet["filed_on"] = written["filed_on"]
    for field in ("filer", "prepared_by", "human_review"):
        packet[field] = written.get(field)
    if "mandate" in written:
        packet["mandate"] = written["mandate"]
    for field in ("forum", "relief_sought", "assertions"):
        packet[field] = written.get(field)
    packet["documents"] = manifest
    for field in ("checklist_claims", "checks_declared"):
        if field in written:
            packet[field] = written[field]
    check(packet)
    if sign_key and "mandate" in packet and "signature" not in packet["mandate"]:
        signing.sign_mandate(packet, sign_key)
    with open(os.path.join(out_dir, "packet.json"), "w", encoding="utf-8") as handle:
        json.dump(packet, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return packet
