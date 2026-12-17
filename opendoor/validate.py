"""Structural checks on a well-formed packet: can each assertion be followed to a page?

Four kinds of finding, and nothing else:

* can't be traced: an assertion gives no pointer at all;
* points somewhere that doesn't exist: a document that is not in the manifest,
  a page beyond its page count, or (with the papers to hand) a file that is
  missing or is not the file the manifest describes;
* quote not found on that page: the quoted words are not on the cited page;
* internally inconsistent: one named amount or date is given two values.

None of this says whether an assertion is true.
"""

import hashlib
import os

from . import PACKET_VERSION, __version__

CANT_TRACE = "cant_be_traced"
NOWHERE = "points_nowhere"
QUOTE = "quote_not_found"
INCONSISTENT = "inconsistent"
HEADINGS = [
    (CANT_TRACE, "Can't be traced"),
    (NOWHERE, "Points somewhere that doesn't exist"),
    (QUOTE, "Quote not found on that page"),
    (INCONSISTENT, "Internally inconsistent"),
]
DISCLAIMER = (
    "This is a check of structure only. It does not read the documents for meaning, "
    "does not apply the forum's rules, and does not say whether any assertion is true. "
    "A packet with no findings can still be wrong, late or in the wrong place; "
    "that is for the institution to decide."
)


def squash(text):
    """Collapse every run of whitespace to one space."""
    return " ".join(text.split())


def split_pages(text):
    """Pages are separated by form feeds, as `pdftotext` writes them."""
    if text.endswith("\f"):
        text = text[:-1]
    return text.split("\f")


def _file_name(document):
    return document.get("file") or document["id"]


def _look_at_papers(documents, docs_dir):
    """For each document: is its file there, does the hash match, and its text by page."""
    papers = {}
    for document in documents:
        name = _file_name(document)
        path = os.path.join(docs_dir, name)
        state = {"present": os.path.isfile(path), "hash_ok": None, "pages": None}
        if state["present"]:
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            if document.get("sha256"):
                state["hash_ok"] = digest == document["sha256"].lower()
        text_path = path if name.lower().endswith(".txt") else path + ".txt"
        if os.path.isfile(text_path):
            with open(text_path, encoding="utf-8", errors="replace") as handle:
                state["pages"] = split_pages(handle.read())
        papers[document["id"]] = state
    return papers


def _page_range(pointer):
    if "page" in pointer:
        return pointer["page"], pointer["page"]
    return pointer["pages"][0], pointer["pages"][1]


def _pages_text(pointer):
    first, last = _page_range(pointer)
    return f"page {first}" if first == last else f"pages {first} to {last}"


def validate(packet, docs_dir=None):
    """Return the findings and the traceability score for a well-formed packet."""
    documents = {d["id"]: d for d in packet["documents"]}
    papers = _look_at_papers(packet["documents"], docs_dir) if docs_dir else {}
    findings = []
    not_checked = {"quotes": 0, "hashes": 0}

    def add(kind, message, assertion=None, checklist_item=None, document_id=None):
        findings.append({
            "kind": kind, "assertion": assertion, "checklist_item": checklist_item,
            "document_id": document_id, "message": message,
        })

    bad_documents = set()
    for doc_id, state in papers.items():
        document = documents[doc_id]
        label = f"Document '{doc_id}' ({document['title']})"
        if not state["present"]:
            bad_documents.add(doc_id)
            add(NOWHERE, f"{label} is listed in the packet, but its file "
                f"'{_file_name(document)}' is not among the papers supplied.", document_id=doc_id)
        elif state["hash_ok"] is False:
            bad_documents.add(doc_id)
            add(NOWHERE, f"{label}: the file '{_file_name(document)}' supplied is not the file "
                "the packet lists (its SHA-256 differs).", document_id=doc_id)
        elif state["hash_ok"] is None:
            not_checked["hashes"] += 1
    if not docs_dir:
        not_checked["hashes"] = len(documents)

    def follow(pointer, who, **ids):
        """Check one pointer. Returns True if it resolves."""
        doc_id = pointer["document_id"]
        document = documents.get(doc_id)
        if document is None:
            add(NOWHERE, f"{who} points to document '{doc_id}', which is not in the packet's "
                "list of documents.", document_id=doc_id, **ids)
            return False
        first, last = _page_range(pointer)
        where = f"{_pages_text(pointer)} of '{doc_id}' ({document['title']})"
        if last > document["page_count"]:
            count = document["page_count"]
            add(NOWHERE, f"{who} points to {where}, which has only {count} "
                f"page{'s' if count != 1 else ''}.", document_id=doc_id, **ids)
            return False
        if doc_id in bad_documents:
            return False
        quote = pointer.get("quote")
        if quote:
            pages = papers.get(doc_id, {}).get("pages")
            if pages is None or last > len(pages):
                not_checked["quotes"] += 1
            elif squash(quote) not in squash(" ".join(pages[first - 1:last])):
                add(QUOTE, f"{who} cites {where} for the words \"{squash(quote)}\". "
                    "Those words are not there.", document_id=doc_id, **ids)
                return False
        return True

    untraceable = []
    for assertion in packet["assertions"]:
        who = f"Assertion {assertion['id']}"
        evidence = assertion.get("evidence") or []
        if not evidence:
            add(CANT_TRACE, f"{who} gives no pointer to any document: "
                f"\"{assertion['statement']}\"", assertion=assertion["id"])
            untraceable.append(assertion["id"])
            continue
        results = [follow(p, who, assertion=assertion["id"]) for p in evidence]
        if not all(results):
            untraceable.append(assertion["id"])
    for claim in packet.get("checklist_claims", []):
        for pointer in claim.get("evidence") or []:
            follow(pointer, f"Checklist item {claim['item']}", checklist_item=claim["item"])

    for doc_id in sorted(bad_documents):
        relying = [a["id"] for a in packet["assertions"]
                   if any(p["document_id"] == doc_id for p in a.get("evidence") or [])]
        for finding in findings:
            if finding["document_id"] == doc_id and finding["assertion"] is None \
                    and finding["checklist_item"] is None and relying:
                finding["message"] += " Assertions that rely on it: " + ", ".join(relying) + "."

    named = {}
    for assertion in packet["assertions"]:
        value = assertion.get("value") or {}
        if value.get("name"):
            for field in ("amount", "currency", "date", "text"):
                if field in value:
                    named.setdefault((value["name"], field), []).append(
                        (assertion["id"], value[field]))
    for (name, field), uses in sorted(named.items()):
        if len({repr(v) for _, v in uses}) > 1:
            given = "; ".join(f"{value} in {aid}" for aid, value in uses)
            add(INCONSISTENT, f"The {field} called '{name}' is not the same everywhere: {given}.")

    total = len(packet["assertions"])
    traceable = total - len(untraceable)
    return {
        "tool": "opendoor",
        "version": __version__,
        "packet_version": PACKET_VERSION,
        "papers_supplied": bool(docs_dir),
        "assertions": total,
        "traceable": traceable,
        "traceability": traceable / total if total else None,
        "untraceable": untraceable,
        "findings": findings,
        "counts": {kind: sum(1 for f in findings if f["kind"] == kind) for kind, _ in HEADINGS},
        "not_checked": not_checked,
    }


def render(packet, result):
    """Plain-language result for a registry officer or a filer."""
    forum = packet["forum"]
    lines = [
        f"Open Door packet check (claim packet draft {result['packet_version']})",
        f"Packet: {forum['case_type']} for {forum['id']}, filer {packet['filer']['id']}, "
        f"{result['assertions']} assertions, {len(packet['documents'])} documents.",
        "",
    ]
    if result["traceability"] is None:
        lines.append("Traceability: the packet makes no assertions, so there is nothing to trace.")
    else:
        lines.append(
            f"Traceability: {result['traceable']} of {result['assertions']} assertions can be "
            f"followed to the page they cite ({100 * result['traceability']:.0f}%)."
        )
    lines.append("")
    clear = []
    for kind, heading in HEADINGS:
        found = [f for f in result["findings"] if f["kind"] == kind]
        if not found:
            clear.append(heading.lower())
            continue
        lines.append(f"{heading}: {len(found)}")
        lines += [f"  - {f['message']}" for f in found]
        lines.append("")
    if clear:
        lines += ["Nothing found under: " + "; ".join(clear) + ".", ""]
    skipped = []
    if not result["papers_supplied"]:
        skipped.append("the papers themselves were not supplied (use --docs), so file hashes "
                       "and quoted words were not checked")
    else:
        if result["not_checked"]["hashes"]:
            skipped.append(f"{result['not_checked']['hashes']} document(s) carry no SHA-256 "
                           "in the packet, so their files were not compared")
        if result["not_checked"]["quotes"]:
            skipped.append(f"{result['not_checked']['quotes']} quote(s) could not be looked for "
                           "because no text of the page was available")
    if skipped:
        lines += ["Not checked: " + "; ".join(skipped) + ".", ""]
    lines.append(DISCLAIMER)
    return "\n".join(lines) + "\n"
