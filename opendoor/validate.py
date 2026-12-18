"""Structural checks on a well-formed packet: can each assertion be followed to a page?

Eight kinds of finding, and nothing else:

* can't be traced: an assertion gives no pointer at all;
* points somewhere that doesn't exist: a document that is not in the manifest,
  a page beyond its page count, or (with the papers to hand) a file that is
  missing or is not the file the manifest describes;
* quote not found on that page: the quoted words are not on the cited page;
* internally inconsistent: one named amount or date is given two values;
* outside the mandate: an agent-filed packet with no mandate, or one that
  steps outside the mandate it carries (principal, dates, forum, ceiling);
* declared check contradicted: the packet says a check was run and passed (or
  failed), and the same check run here gives the other answer;
* mandate signature: the mandate was changed after it was signed, or was
  signed by a key the forum has not been told about;
* packet seal: the packet was changed after it was sealed, or was sealed by a
  key other than the agent key its mandate names.

None of this says whether an assertion is true, and none of it is a ground for
turning a filing away automatically. Findings are for a person to look at.
"""

import hashlib
import os

from . import __version__
from . import signing
from .canonical import canonical
from .packet import AGENT_MODE, amount_of, money
from .text import count_unsafe, squash, visible

CANT_TRACE = "cant_be_traced"
NOWHERE = "points_nowhere"
QUOTE = "quote_not_found"
INCONSISTENT = "inconsistent"
MANDATE = "outside_mandate"
CONTRADICTED = "declared_check_contradicted"
SIGNATURE = "mandate_signature"
SEAL = "packet_seal"
HEADINGS = [
    (CANT_TRACE, "Can't be traced"),
    (NOWHERE, "Points somewhere that doesn't exist"),
    (QUOTE, "Quote not found on that page"),
    (INCONSISTENT, "Internally inconsistent"),
    (MANDATE, "Outside the mandate"),
    (CONTRADICTED, "Declared check contradicted"),
    (SIGNATURE, "Mandate signature"),
    (SEAL, "Packet seal"),
]
# Checks a preparer may declare that can be run again here, and the findings that fail them.
RERUNNABLE = {
    "pointers_resolve": (CANT_TRACE, NOWHERE),
    "quotes_on_cited_pages": (QUOTE,),
    "named_values_consistent": (INCONSISTENT,),
}
DISCLAIMER = (
    "This is a check of structure only. It does not read the documents for meaning, "
    "does not apply the forum's rules, and does not say whether any assertion is true. "
    "A packet with no findings can still be wrong, late or in the wrong place; "
    "that is for the institution to decide. Every finding is something for a person "
    "to look at. None is a ground for turning a filing away automatically."
)


def split_pages(text):
    """Pages are separated by form feeds, as `pdftotext` writes them."""
    if text.endswith("\f"):
        text = text[:-1]
    return text.split("\f")


def _file_name(document):
    return document.get("file") or document["id"]


def _papers_in_hand(documents, pages, digests):
    """The same account of the papers as _look_at_papers, from page text held in memory.

    `pages` maps a document id to the text of its pages. A listed document that
    is not in it was not supplied. `digests` maps a document id to the SHA-256
    the caller worked out for the file it holds.
    """
    papers = {}
    for document in documents:
        doc_id = document["id"]
        state = {"present": doc_id in pages, "hash_ok": None, "pages": None}
        if state["present"]:
            state["pages"] = list(pages[doc_id])
            if document.get("sha256") and doc_id in (digests or {}):
                state["hash_ok"] = digests[doc_id].lower() == document["sha256"].lower()
        papers[doc_id] = state
    return papers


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


def _check_mandate(packet, as_of, add, not_checked):
    """Compare the packet with the mandate it carries. Nothing here asks whether the mandate is genuine."""
    mandate = packet.get("mandate")
    if mandate is None:
        if packet["prepared_by"]["mode"] == AGENT_MODE:
            add(MANDATE, "The packet says an agent prepared it on instruction, but it carries no "
                "mandate saying what the agent was authorised to do.")
        return
    if mandate["principal"] != packet["filer"]["id"]:
        add(MANDATE, f"The mandate was given by '{mandate['principal']}', but the packet is filed "
            f"for '{packet['filer']['id']}'.")
    days = [("The packet was filed on", packet.get("filed_on")), ("As of", as_of)]
    for words, day in days:
        if day and day < mandate["issued"]:
            add(MANDATE, f"{words} {day}, before the mandate was issued ({mandate['issued']}).")
        elif day and day > mandate["expires"]:
            add(MANDATE, f"{words} {day}, after the mandate expired ({mandate['expires']}).")
    if not any(day for _, day in days):
        not_checked["mandate_dates"] = 1
    scope = mandate["scope"]
    if packet["forum"]["id"] not in scope["forums"]:
        add(MANDATE, f"The packet is addressed to '{packet['forum']['id']}'. The mandate covers "
            "only: " + ", ".join(scope["forums"]) + ".")
    ceiling = scope.get("ceiling")
    if ceiling:
        claimed, left_out = {}, False
        for assertion in packet["assertions"]:
            value = assertion.get("value") or {}
            if value.get("name") == ceiling["of"] and "amount" in value:
                if ceiling.get("currency") and value.get("currency") not in (None, ceiling["currency"]):
                    left_out = True  # an amount in another currency is not compared
                    continue
                claimed.setdefault(amount_of(value["amount"]), []).append(assertion["id"])
        if left_out or not claimed:
            not_checked["ceiling"] = 1
        for amount, ids in sorted(claimed.items()):
            if amount > amount_of(ceiling["amount"]):
                add(MANDATE, f"The packet claims {money(amount, ceiling.get('currency'))} as "
                    f"'{ceiling['of']}' (in {', '.join(ids)}). The mandate allows no more than "
                    f"{money(ceiling['amount'], ceiling.get('currency'))}.")


def _rerun_declared(packet, findings, papers_supplied, quotes_skipped, add):
    """Run again the declared checks that can be run here, and say where the answer differs."""
    outcomes = []
    for entry in packet.get("checks_declared", []):
        name, declared = entry["check"], entry["result"]
        outcome = {"check": name, "declared": declared, "by": entry.get("by", ""), "rerun": None}
        if name in RERUNNABLE:
            failures = sum(1 for f in findings if f["kind"] in RERUNNABLE[name])
            if failures:
                outcome["rerun"] = "fail"
            elif name != "quotes_on_cited_pages" or (papers_supplied and not quotes_skipped):
                outcome["rerun"] = "pass"
        if outcome["rerun"] and outcome["rerun"] != declared:
            by = f" by {entry['by']}" if entry.get("by") else ""
            detail = (f"{failures} finding{'s' if failures != 1 else ''} above"
                      if failures else "no findings")
            add(CONTRADICTED, f"The packet declares that the check '{name}' was run{by} with the "
                f"result '{declared}'. Run again here, the result is '{outcome['rerun']}' ({detail}).")
        outcomes.append(outcome)
    return outcomes


def validate(packet, docs_dir=None, as_of=None, trusted_keys=None, pages=None, digests=None):
    """Return the findings and the traceability score for a well-formed packet.

    The papers are given either as `docs_dir`, a folder of files, or as `pages`,
    a mapping from document id to the text of its pages (with `digests`, the
    SHA-256 of each file, if the caller has them). With neither, hashes and
    quoted words are not checked.

    `as_of` (YYYY-MM-DD) asks whether the mandate is in force on that day, in
    addition to the day the packet says it was filed. `trusted_keys` is a set
    of base64 public keys the forum accepts for signing mandates. The seal is
    compared with the agent key the mandate names, not with that list.
    """
    documents = {d["id"]: d for d in packet["documents"]}
    if pages is not None:
        papers = _papers_in_hand(packet["documents"], pages, digests)
    else:
        papers = _look_at_papers(packet["documents"], docs_dir) if docs_dir else {}
    supplied = bool(docs_dir) or pages is not None
    findings = []
    # What could not be checked here. `quotes` and `hashes` count pointers and documents;
    # `mandate_dates` and `ceiling` are 1 when the mandate has one and it was not compared.
    not_checked = {"quotes": 0, "hashes": 0, "mandate_dates": 0, "ceiling": 0}

    def add(kind, message, assertion=None, checklist_item=None, document_id=None):
        # The identifiers are kept exactly as the packet wrote them, for a program to match.
        # The sentence is for a person, so nothing in it is left that a screen would act on.
        findings.append({
            "kind": kind, "assertion": assertion, "checklist_item": checklist_item,
            "document_id": document_id, "message": visible(message),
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
    if not supplied:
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
        # Amounts are the same when they are the same exact decimal, so 1499 and "1499.00" agree.
        # Anything else is the same when its canonical form (RFC 8785) is the same.
        same = amount_of if field == "amount" else canonical
        if len({same(v) for _, v in uses}) > 1:
            given = "; ".join(f"{value} in {aid}" for aid, value in uses)
            add(INCONSISTENT, f"The {field} called '{name}' is not the same everywhere: {given}.")

    _check_mandate(packet, as_of, add, not_checked)
    declared = _rerun_declared(packet, list(findings), supplied, not_checked["quotes"], add)
    signature = None
    if "mandate" in packet:
        status, sentence = signing.check_signature(packet["mandate"], trusted_keys)
        signature = {"status": status, "message": visible(sentence)}
        if status in (signing.NO_MATCH, signing.UNLISTED):
            add(SIGNATURE, sentence)
    status, sentence = signing.check_seal(packet)
    seal = {"status": status, "message": visible(sentence)}
    if status in (signing.NO_MATCH, signing.NOT_NAMED):
        add(SEAL, sentence)

    total = len(packet["assertions"])
    traceable = total - len(untraceable)
    return {
        "tool": "opendoor",
        "version": __version__,
        "packet_version": packet["packet_version"],
        "well_formed": True,
        "papers_supplied": supplied,
        "as_of": as_of,
        "assertions": total,
        "traceable": traceable,
        "traceability": traceable / total if total else None,
        "untraceable": untraceable,
        "findings": findings,
        "counts": {kind: sum(1 for f in findings if f["kind"] == kind) for kind, _ in HEADINGS},
        "mandate_signature": signature,
        "seal": seal,
        "declared_checks": declared,
        "not_checked": not_checked,
    }


def signatures(result):
    """The mandate signature and the packet seal as (heading, status in words, sentence, kind).

    The seal of an unsealed packet is left out unless the packet has a mandate:
    a person filing for themselves is not told that something is missing.
    """
    shown = []
    if result["mandate_signature"]:
        shown.append(("Mandate signature", result["mandate_signature"], SIGNATURE))
    if result["seal"]["status"] != signing.UNSEALED or result["mandate_signature"]:
        shown.append(("Packet seal", result["seal"], SEAL))
    return [(heading, signing.STATUS_WORDS[entry["status"]], entry["message"], kind)
            for heading, entry, kind in shown]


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
        if kind in (SIGNATURE, SEAL):
            continue
        found = [f for f in result["findings"] if f["kind"] == kind]
        if not found:
            clear.append(heading.lower())
            continue
        lines.append(f"{heading}: {len(found)}")
        lines += [f"  - {f['message']}" for f in found]
        lines.append("")
    for heading, words, sentence, _ in signatures(result):
        lines += [f"{heading}: {words}", f"  - {sentence}", ""]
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
    if result["not_checked"]["mandate_dates"]:
        skipped.append("the packet gives no filing date and none was given with --as-of, so the "
                       "mandate's dates were not compared")
    if result["not_checked"]["ceiling"]:
        skipped.append("no assertion states an amount, in the ceiling's currency, under the name "
                       "the mandate's ceiling refers to, so the ceiling was not compared")
    if result["declared_checks"]:
        lines.append("Checks the filer's side says it ran (declarations, not findings):")
        for check in result["declared_checks"]:
            by = f" by {check['by']}" if check["by"] else ""
            again = (f"run again here: {check['rerun']}" if check["rerun"]
                     else "declared, not re-run")
            lines.append(f"  - {check['check']}: declared {check['declared']}{by}; {again}")
        lines.append("")
    if skipped:
        lines += ["Not checked: " + "; ".join(skipped) + ".", ""]
    unsafe = count_unsafe(packet)
    if unsafe:
        lines += [
            f"Characters not shown as written: {unsafe}. They are control characters, or "
            "characters that change the direction of text or cannot be seen. Where one appears "
            "above it is written in this form: <U+202E>.",
            "",
        ]
    lines.append(DISCLAIMER)
    # Each line is made safe on its own, so that nothing from the packet can start a new line.
    return "\n".join(visible(line) for line in lines) + "\n"
