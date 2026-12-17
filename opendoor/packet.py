"""Read a claim packet and check that it is well formed (see SPEC.md).

"Well formed" is about shape only: the right fields of the right kind. Whether
the pointers lead anywhere is the business of validate.py, and whether the
claim is true is nobody's business here.
"""

import datetime
import json
import re

from . import PACKET_VERSION

PREPARED_BY = {
    "person": "a person",
    "person_with_ai_assistance": "a person with AI assistance",
    "agent_on_instruction": "an AI agent acting on the filer's instruction",
}
ASSERTION_TYPES = ("fact", "date", "amount", "legal_ground", "procedural")
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
_FILE_NAME = re.compile(r"^[^/\\]+$")


class PacketError(ValueError):
    """Raised when a packet is malformed. `problems` lists every fault found."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check_pointer(pointer, where, problems):
    if not isinstance(pointer, dict):
        problems.append(f"{where}: an evidence pointer must be an object")
        return
    if not _text(pointer.get("document_id")):
        problems.append(f"{where}: an evidence pointer has no 'document_id'")
    has_page, has_pages = "page" in pointer, "pages" in pointer
    if has_page == has_pages:
        problems.append(f"{where}: an evidence pointer needs either 'page' or 'pages', not both")
    elif has_page and not (_whole(pointer["page"]) and pointer["page"] >= 1):
        problems.append(f"{where}: 'page' must be a whole number, 1 or more")
    elif has_pages:
        pages = pointer["pages"]
        if not (isinstance(pages, list) and len(pages) == 2 and all(_whole(p) for p in pages)
                and 1 <= pages[0] <= pages[1]):
            problems.append(f"{where}: 'pages' must be [first, last] with first no greater than last")
    if "quote" in pointer and not _text(pointer["quote"]):
        problems.append(f"{where}: 'quote', when given, must be some text")
    if "paragraph" in pointer and not (_text(pointer["paragraph"]) or _whole(pointer["paragraph"])):
        problems.append(f"{where}: 'paragraph', when given, must be a number or text")


def _check_evidence(item, where, problems):
    evidence = item.get("evidence", [])
    if not isinstance(evidence, list):
        problems.append(f"{where}: 'evidence' must be a list of pointers")
        return
    for pointer in evidence:
        _check_pointer(pointer, where, problems)


def _check_value(value, where, problems):
    if not isinstance(value, dict):
        problems.append(f"{where}: 'value' must be an object")
        return
    if "name" in value and not _text(value["name"]):
        problems.append(f"{where}: 'value.name' must be some text")
    if "amount" in value and (isinstance(value["amount"], bool)
                              or not isinstance(value["amount"], (int, float))):
        problems.append(f"{where}: 'value.amount' must be a number")
    if "date" in value:
        try:
            if not isinstance(value["date"], str) or len(value["date"]) != 10:
                raise ValueError
            datetime.date.fromisoformat(value["date"])
        except ValueError:
            problems.append(f"{where}: 'value.date' must be a date written YYYY-MM-DD")


def _check_section(packet, name, fields, problems):
    section = packet.get(name)
    if not isinstance(section, dict):
        problems.append(f"'{name}' is missing or is not an object")
        return None
    for field in fields:
        if not _text(section.get(field)):
            problems.append(f"'{name}.{field}' is missing")
    return section


def _unique(items, what, problems):
    seen = set()
    for item in items:
        if isinstance(item, dict) and _text(item.get("id")):
            if item["id"] in seen:
                problems.append(f"{what} id '{item['id']}' is used twice")
            seen.add(item["id"])


def problems_in(packet):
    """Return a list of plain-language faults; empty when the packet is well formed."""
    if not isinstance(packet, dict):
        return ["the packet must be a JSON object"]
    problems = []
    if packet.get("packet_version") != PACKET_VERSION:
        problems.append(f"'packet_version' must be \"{PACKET_VERSION}\" (this tool reads draft {PACKET_VERSION} only)")
    _check_section(packet, "filer", ("id", "jurisdiction"), problems)
    _check_section(packet, "forum", ("id", "case_type"), problems)
    prepared = _check_section(packet, "prepared_by", ("mode",), problems)
    if prepared and _text(prepared.get("mode")) and prepared["mode"] not in PREPARED_BY:
        problems.append("'prepared_by.mode' must be one of: " + ", ".join(PREPARED_BY))
    review = packet.get("human_review")
    if not isinstance(review, dict) or not isinstance(review.get("reviewed"), bool):
        problems.append("'human_review.reviewed' is missing or is not true/false")
    relief = packet.get("relief_sought")
    if not isinstance(relief, list) or not all(_text(r) for r in relief):
        problems.append("'relief_sought' is missing or is not a list of plain sentences")

    assertions = packet.get("assertions")
    if not isinstance(assertions, list):
        problems.append("'assertions' is missing or is not a list")
    else:
        _unique(assertions, "assertion", problems)
        for number, assertion in enumerate(assertions, start=1):
            if not isinstance(assertion, dict):
                problems.append(f"assertion {number} must be an object")
                continue
            where = f"assertion {assertion.get('id') or number}"
            if not _text(assertion.get("id")):
                problems.append(f"assertion {number} has no 'id'")
            if not _text(assertion.get("statement")):
                problems.append(f"{where} has no 'statement'")
            if assertion.get("type") not in ASSERTION_TYPES:
                problems.append(f"{where}: 'type' must be one of: " + ", ".join(ASSERTION_TYPES))
            if "value" in assertion:
                _check_value(assertion["value"], where, problems)
            _check_evidence(assertion, where, problems)

    documents = packet.get("documents")
    if not isinstance(documents, list):
        problems.append("'documents' is missing or is not a list")
    else:
        _unique(documents, "document", problems)
        for number, document in enumerate(documents, start=1):
            if not isinstance(document, dict):
                problems.append(f"document {number} must be an object")
                continue
            where = f"document {document.get('id') or number}"
            if not _text(document.get("id")):
                problems.append(f"document {number} has no 'id'")
            if not _text(document.get("title")):
                problems.append(f"{where} has no 'title'")
            if not (_whole(document.get("page_count")) and document["page_count"] >= 1):
                problems.append(f"{where}: 'page_count' must be a whole number, 1 or more")
            if document.get("sha256") is not None and not (
                    isinstance(document["sha256"], str) and _SHA256.match(document["sha256"])):
                problems.append(f"{where}: 'sha256' must be 64 hexadecimal characters")
            if "file" in document and not (
                    _text(document["file"]) and _FILE_NAME.match(document["file"])
                    and document["file"] not in (".", "..")):
                problems.append(f"{where}: 'file' must be a plain file name, with no folder")

    claims = packet.get("checklist_claims", [])
    if not isinstance(claims, list):
        problems.append("'checklist_claims', when given, must be a list")
    else:
        for number, claim in enumerate(claims, start=1):
            if not isinstance(claim, dict):
                problems.append(f"checklist claim {number} must be an object")
                continue
            where = f"checklist claim {claim.get('item', number)}"
            if not (_text(claim.get("item")) or _whole(claim.get("item"))):
                problems.append(f"checklist claim {number} has no 'item'")
            if not _text(claim.get("answer")):
                problems.append(f"{where} has no 'answer'")
            _check_evidence(claim, where, problems)
    return problems


def check(packet):
    problems = problems_in(packet)
    if problems:
        raise PacketError(problems)
    return packet


def load_packet(path):
    """Read and shape-check a packet. Raises PacketError if it is malformed."""
    try:
        with open(path, encoding="utf-8") as handle:
            packet = json.load(handle)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise PacketError([f"the file is not valid JSON ({error})"]) from None
    return check(packet)
