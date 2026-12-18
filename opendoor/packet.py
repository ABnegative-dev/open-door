"""Read a claim packet and check that it is well formed (see SPEC.md).

"Well formed" is about shape only: the right fields of the right kind. Whether
the pointers lead anywhere is the business of validate.py, and whether the
claim is true is nobody's business here.
"""

import datetime
import decimal
import json
import re

from . import PACKET_VERSION, READABLE_VERSIONS, canonical
from .signing import is_public_key
from .text import has_text as _text
from .text import visible

PREPARED_BY = {
    "person": "a person",
    "person_with_ai_assistance": "a person with AI assistance",
    "agent_on_instruction": "an AI agent acting on the filer's instruction",
}
ASSERTION_TYPES = ("fact", "date", "amount", "legal_ground", "procedural")
AGENT_MODE = "agent_on_instruction"
ANSWERABLE = {
    "principal": "the person who gave the mandate",
    "operator": "the operator of the agent",
    "named_person": "a named person",
}
CHECK_RESULTS = ("pass", "fail")
# These are matched against the whole string with fullmatch(). `$` would also accept a
# line feed at the end, which another language's `$` does not.
_SHA256 = re.compile(r"[0-9a-fA-F]{64}")
_FILE_NAME = re.compile(r"[^/\\]+")
_DECIMAL = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?")
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
AMOUNT_RULE = 'a whole number, or a decimal written as text such as "1499.50"'


class PacketError(ValueError):
    """Raised when a packet is malformed. `problems` lists every fault found.

    A fault often quotes the packet (an id, a member name), so each is made
    safe to print here, once, for every way it may later be shown.
    """

    def __init__(self, problems):
        self.problems = [visible(problem) for problem in problems]
        super().__init__("; ".join(self.problems))


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _one_of(value, choices):
    """True if `value` is text and is one of `choices`.

    The kind is looked at first. A packet may hold a list or an object where a
    word is expected, and looking such a value up in a table is an error in
    Python, where it ought to be a fault in the packet.
    """
    return isinstance(value, str) and value in choices


def is_date(value):
    """True for a real day written YYYY-MM-DD, in ASCII digits, from year 0001 to 9999.

    Nothing else is a date here: no week dates ("2026-W01-1"), no other
    separators, no digits from other scripts. Dates written this way compare
    correctly as text, and that is how they are compared.
    """
    written = _DATE.fullmatch(value) if isinstance(value, str) else None
    if not written:
        return False
    try:
        datetime.date(*(int(part) for part in written.groups()))
    except ValueError:
        return False
    return True


def is_amount(value):
    """True for a whole number, or for text holding a decimal number such as "1499.50".

    A number with a fraction is let through here because problems_in() has
    already reported it, once, with the rule about numbers.
    """
    if isinstance(value, str):
        return bool(_DECIMAL.fullmatch(value))
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def amount_of(value):
    """An amount as an exact decimal, so that 1499, "1499" and "1499.00" compare as equal."""
    return decimal.Decimal(value)


def money(amount, currency=""):
    """An amount as it is shown to a reader: 357,000 INR."""
    return f"{amount_of(amount):,} {currency or ''}".strip()


def _free_text(holder, fields, where, problems):
    """An optional field of free text may be empty, but when it is given it must be a string."""
    if isinstance(holder, dict):
        for field in fields:
            if field in holder and not isinstance(holder[field], str):
                problems.append(f"{where}'{field}', when given, must be text")


def _check_mandate(mandate, problems):
    if not isinstance(mandate, dict):
        problems.append("'mandate', when given, must be an object")
        return
    if not _text(mandate.get("principal")):
        problems.append("'mandate.principal' is missing")
    agent = mandate.get("agent")
    if not isinstance(agent, dict) or not _text(agent.get("name")) or not _text(agent.get("operator")):
        problems.append("'mandate.agent' needs a 'name' and an 'operator'")
    elif "key" in agent and not is_public_key(agent["key"]):
        problems.append("'mandate.agent.key', when given, must be an Ed25519 public key "
                        "(32 bytes in base64)")
    scope = mandate.get("scope")
    if not isinstance(scope, dict):
        problems.append("'mandate.scope' is missing or is not an object")
    else:
        forums = scope.get("forums")
        if not (isinstance(forums, list) and forums and all(_text(f) for f in forums)):
            problems.append("'mandate.scope.forums' must list at least one forum id")
        for field in ("respondent", "matter"):
            if not _text(scope.get(field)):
                problems.append(f"'mandate.scope.{field}' is missing")
        if "ceiling" in scope:
            ceiling = scope["ceiling"]
            if not (isinstance(ceiling, dict) and is_amount(ceiling.get("amount"))
                    and _text(ceiling.get("of"))
                    and ("currency" not in ceiling or _text(ceiling["currency"]))):
                problems.append(
                    f"'mandate.scope.ceiling' needs an 'amount' ({AMOUNT_RULE}) and 'of' "
                    "(the name of the amount it limits)"
                )
    settle = mandate.get("may_settle")
    if not isinstance(settle, dict) or not isinstance(settle.get("allowed"), bool):
        problems.append("'mandate.may_settle.allowed' is missing or is not true/false")
    else:
        release = settle.get("may_release_other_claims", False)
        if not isinstance(release, bool):
            problems.append("'mandate.may_settle.may_release_other_claims' must be true/false")
        elif release and not settle["allowed"]:
            problems.append("'mandate.may_settle' cannot release other claims when settling is not allowed")
        if "floor" in settle and not (
                isinstance(settle["floor"], dict) and is_amount(settle["floor"].get("amount"))
                and ("currency" not in settle["floor"] or _text(settle["floor"]["currency"]))):
            problems.append(f"'mandate.may_settle.floor' needs an 'amount' ({AMOUNT_RULE})")
        _free_text(settle, ("note",), "'mandate.may_settle': ", problems)
    dates_ok = True
    for field in ("issued", "expires"):
        if not is_date(mandate.get(field)):
            problems.append(f"'mandate.{field}' must be a date written YYYY-MM-DD")
            dates_ok = False
    if dates_ok and mandate["issued"] > mandate["expires"]:
        problems.append("'mandate.expires' is earlier than 'mandate.issued'")
    if not _text(mandate.get("revocation")):
        problems.append("'mandate.revocation' is missing (say how to check the mandate is still in force)")
    if "signature" in mandate:
        _check_signature(mandate["signature"], "mandate.signature", problems)
    answerable = mandate.get("answerable")
    if not isinstance(answerable, dict) or not _one_of(answerable.get("who"), ANSWERABLE):
        problems.append("'mandate.answerable.who' must be one of: " + ", ".join(ANSWERABLE))
    elif "name" in answerable and not _text(answerable["name"]):
        problems.append("'mandate.answerable.name', when given, must be some text")
    elif answerable["who"] == "named_person" and "name" not in answerable:
        problems.append("'mandate.answerable.name' is needed when a named person answers")
    _free_text(answerable, ("statement",), "'mandate.answerable': ", problems)


def _check_signature(signature, where, problems):
    """Shape only. Whether the signature holds is for validate.py, and is never a malformation."""
    if not (isinstance(signature, dict) and all(
            _text(signature.get(field)) for field in ("alg", "public_key", "value"))):
        problems.append(f"'{where}' needs 'alg', 'public_key' and 'value'")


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
    if "amount" in value and not is_amount(value["amount"]):
        problems.append(f"{where}: 'value.amount' must be {AMOUNT_RULE}")
    if "date" in value and not is_date(value["date"]):
        problems.append(f"{where}: 'value.date' must be a date written YYYY-MM-DD")
    _free_text(value, ("currency", "text"), f"{where}, 'value': ", problems)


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
    # Numbers with a fraction, numbers too large to carry exactly, and text that is not Unicode:
    # none of these has a canonical form, so none can be signed or sealed. See canonical.py.
    try:
        problems = canonical.faults(packet)
    except RecursionError:
        return ["the packet is nested too deeply to read"]
    if not _one_of(packet.get("packet_version"), READABLE_VERSIONS):
        problems.append(
            f"'packet_version' must be \"{PACKET_VERSION}\" (this tool reads drafts "
            + " and ".join(READABLE_VERSIONS) + ")"
        )
    if "filed_on" in packet and not is_date(packet["filed_on"]):
        problems.append("'filed_on', when given, must be a date written YYYY-MM-DD")
    if "mandate" in packet:
        _check_mandate(packet["mandate"], problems)
    if "seal" in packet:
        _check_signature(packet["seal"], "seal", problems)
    declared = packet.get("checks_declared", [])
    if not isinstance(declared, list):
        problems.append("'checks_declared', when given, must be a list")
    else:
        for number, entry in enumerate(declared, start=1):
            if not (isinstance(entry, dict) and _text(entry.get("check"))
                    and _one_of(entry.get("result"), CHECK_RESULTS)
                    and ("by" not in entry or _text(entry["by"]))):
                problems.append(
                    f"declared check {number} needs a 'check' name and a 'result' of "
                    + " or ".join(CHECK_RESULTS)
                )
    _free_text(packet, ("note",), "", problems)
    _check_section(packet, "filer", ("id", "jurisdiction"), problems)
    forum = _check_section(packet, "forum", ("id", "case_type"), problems)
    _free_text(forum, ("checklist",), "'forum': ", problems)
    prepared = _check_section(packet, "prepared_by", ("mode",), problems)
    if prepared and _text(prepared.get("mode")) and not _one_of(prepared["mode"], PREPARED_BY):
        problems.append("'prepared_by.mode' must be one of: " + ", ".join(PREPARED_BY))
    _free_text(prepared, ("tool",), "'prepared_by': ", problems)
    review = packet.get("human_review")
    if not isinstance(review, dict) or not isinstance(review.get("reviewed"), bool):
        problems.append("'human_review.reviewed' is missing or is not true/false")
    _free_text(review, ("statement",), "'human_review': ", problems)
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
            if not _one_of(assertion.get("type"), ASSERTION_TYPES):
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
                    isinstance(document["sha256"], str) and _SHA256.fullmatch(document["sha256"])):
                problems.append(f"{where}: 'sha256' must be 64 hexadecimal characters")
            if "file" in document and not (
                    _text(document["file"]) and _FILE_NAME.fullmatch(document["file"])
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
            _free_text(claim, ("note",), f"{where}: ", problems)
            _check_evidence(claim, where, problems)
    return problems


def check(packet):
    problems = problems_in(packet)
    if problems:
        raise PacketError(problems)
    return packet


def _no_repeated_keys(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"the key '{key}' is given twice in one object")
        seen[key] = value
    return seen


def _not_json(name):
    raise ValueError(f"{name} is not a JSON value")


def read_json(text):
    """Parse JSON strictly: no key twice in one object, and no NaN or Infinity.

    Python's own reader accepts both. A second reader might keep the first of
    two values where this one keeps the last, and the two would then be
    checking different packets.
    """
    try:
        return json.loads(text, object_pairs_hook=_no_repeated_keys, parse_constant=_not_json)
    except ValueError as error:  # json.JSONDecodeError is a ValueError
        raise PacketError([f"the file is not valid JSON ({error})"]) from None
    except RecursionError:
        raise PacketError(["the file is nested too deeply to read"]) from None


def load_packet(path):
    """Read and shape-check a packet. Raises PacketError if it is malformed."""
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except UnicodeDecodeError as error:
        raise PacketError([f"the file is not valid JSON ({error})"]) from None
    return check(read_json(text))
