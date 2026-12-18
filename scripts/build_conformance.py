"""Rebuild the conformance vectors in conformance/vectors.

    python scripts/build_conformance.py

Each vector is one small packet about the same invented matter (a subscriber
charged Rs. 1,499 twice), changed in one respect, with the result a conforming
checker must reach. The expected results below are written by hand from
SPEC.md. They are not taken from the reference checker's output, and a test
then requires the reference checker to agree with every one of them.

Signed vectors are signed with the RFC 8032 test keys (see example_keys.py).
Ed25519 signatures are deterministic, so a rebuild writes the same files.
Signing needs the optional `cryptography` library.
"""

import copy
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from opendoor import signing  # noqa: E402
from scripts import example_keys  # noqa: E402

VECTORS = os.path.join(ROOT, "conformance", "vectors")

PRINCIPAL = example_keys.public("principal")
AGENT = example_keys.public("agent-operator")
UNLISTED = example_keys.public("unlisted")

CHARGE = "03.11.2026 QUICKMART SUBSCRIPTION 1,499.00"
REQUEST = "Please refund the second charge of Rs. 1,499 made on 03.11.2026."
STATEMENT = [f"Card statement (synthetic)\n{CHARGE}\n{CHARGE}", "Closing balance 20,312.00"]
LETTER = [f"04.11.2026\n{REQUEST}"]


def papers(**changed):
    """The page text of the two documents, with any document replaced by what is given."""
    pages = {"statement": list(STATEMENT), "letter": list(LETTER)}
    pages.update(changed)
    return pages


def digest(pages):
    """A SHA-256 to stand for a document's file. The vectors carry page text and no files."""
    return hashlib.sha256("\f".join(pages).encode("utf-8")).hexdigest()


def packet():
    """A person's own filing: two assertions, each with one pointer and a quote."""
    return {
        "packet_version": "0.2",
        "filer": {"id": "filer-vector", "jurisdiction": "Navapura (fictional)"},
        "prepared_by": {"mode": "person"},
        "human_review": {"reviewed": True},
        "forum": {"id": "consumer-forum/navapura", "case_type": "consumer_complaint"},
        "relief_sought": ["Refund the second charge of Rs. 1,499."],
        "assertions": [
            {"id": "a1", "type": "amount",
             "statement": "The merchant took Rs. 1,499 a second time on 03.11.2026.",
             "value": {"name": "refund_claimed", "amount": 1499, "currency": "INR"},
             "evidence": [{"document_id": "statement", "page": 1, "quote": CHARGE}]},
            {"id": "a2", "type": "date",
             "statement": "The filer asked the merchant for a refund on 04.11.2026.",
             "value": {"name": "refund_requested", "date": "2026-11-04"},
             "evidence": [{"document_id": "letter", "page": 1, "quote": REQUEST}]},
        ],
        "documents": [
            {"id": "statement", "title": "Card statement", "page_count": 2},
            {"id": "letter", "title": "Letter to the merchant", "page_count": 1},
        ],
    }


def mandate(key=None):
    agent = {"name": "a filing agent", "operator": "an invented agent operator"}
    if key:
        agent["key"] = key
    return {
        "principal": "filer-vector",
        "agent": agent,
        "scope": {
            "forums": ["consumer-forum/navapura"],
            "respondent": "Quickmart",
            "matter": "Recover the second charge of Rs. 1,499 made on 03.11.2026.",
            "ceiling": {"amount": 1499, "currency": "INR", "of": "refund_claimed"},
        },
        "may_settle": {"allowed": True, "floor": {"amount": 1499, "currency": "INR"},
                       "may_release_other_claims": False},
        "issued": "2026-11-05",
        "expires": "2027-02-05",
        "revocation": "Ask the principal. This vector has no register of withdrawn mandates.",
        "answerable": {"who": "principal"},
    }


def agent_packet(key=None):
    """The same filing made by an agent, with a mandate. `key` is the agent key the mandate names."""
    filing = packet()
    filing["prepared_by"] = {"mode": "agent_on_instruction", "tool": "a filing agent"}
    filing["filed_on"] = "2026-11-09"
    filing["mandate"] = mandate(key)
    return filing


def sign(filing, role="principal"):
    signing.sign_mandate(filing, example_keys.private(role))
    return filing


def seal(filing, role="agent-operator"):
    signing.seal_packet(filing, example_keys.private(role))
    return filing


def signed_and_sealed():
    return seal(sign(agent_packet(AGENT)))


def another_spelling(key):
    """The same 32 bytes in base64, with a spare bit of the last character set.

    44 characters of base64 hold 258 bits and a key is 256, so the last
    character before the padding carries two bits that mean nothing.
    """
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    return key[:-2] + alphabet[alphabet.index(key[-2]) + 1] + "="


def text_of(filing):
    """A packet as JSON text, for the vectors whose point is how the text is written."""
    return json.dumps(filing, ensure_ascii=False)


def swap(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def nest(levels):
    """Arrays inside arrays, so that the innermost is `levels` levels down. The packet is level 1."""
    return "[" * (levels - 1) + '"the innermost value"' + "]" * (levels - 1)


def finding(kind, assertion=None, checklist_item=None, document_id=None):
    return {"kind": kind, "assertion": assertion, "checklist_item": checklist_item,
            "document_id": document_id}


def result(assertions=2, untraceable=(), findings=(), signature=None, seal="unsealed",
           declared=(), quotes=0, hashes=2, mandate_dates=0, ceiling=0):
    """An expected result. Papers supplied without digests is the usual case, hence hashes=2."""
    return {
        "well_formed": True,
        "assertions": assertions,
        "traceable": assertions - len(untraceable),
        "untraceable": list(untraceable),
        "findings": list(findings),
        "mandate_signature": signature if signature is None else {"status": signature},
        "seal": {"status": seal},
        "declared_checks": [{"check": check, "rerun": rerun} for check, rerun in declared],
        "not_checked": {"quotes": quotes, "hashes": hashes,
                        "mandate_dates": mandate_dates, "ceiling": ceiling},
    }


MALFORMED = {"well_formed": False}
VALID, NO_MATCH = "valid", "does_not_match"

built = []


def vector(name, description, filing, expected, documents=None, digests=None, options=None,
           signed_text=None):
    entry = {"name": name, "description": description}
    entry["packet_text" if isinstance(filing, str) else "packet"] = filing
    if documents is not None:
        entry["documents"] = documents
    if digests is not None:
        entry["digests"] = digests
    if options:
        entry["options"] = options
    if signed_text:
        entry["signed_text"] = signed_text
    entry["expected"] = expected
    built.append(entry)


def signed_text_of(filing):
    return {"mandate": signing.mandate_bytes(filing["mandate"]).decode("utf-8"),
            "seal": signing.seal_bytes(filing).decode("utf-8")}


def build():
    """Fill `built` with every vector, in the order the files sort."""
    del built[:]

    # ------------------------------------------------------------ following pointers

    vector("trace-01-every-pointer-resolves",
           "Two assertions, each with one pointer and a quote that is on the cited page.",
           packet(), result(), papers())

    vector("trace-02-papers-not-supplied",
           "The same packet with no papers. Pointers are still followed against the list of "
           "documents. The two quotes and the two files are counted as not checked.",
           packet(), result(quotes=2))

    filing = packet()
    filing["assertions"][1]["evidence"] = []
    filing["assertions"].append({"id": "a3", "type": "fact",
                                 "statement": "The merchant has not replied."})
    vector("trace-03-no-pointer",
           "One assertion has an empty list of pointers and one has no 'evidence' member. Both "
           "come to the same thing.",
           filing, result(assertions=3, untraceable=["a2", "a3"],
                          findings=[finding("cant_be_traced", "a2"),
                                    finding("cant_be_traced", "a3")]),
           papers())

    filing = packet()
    filing["assertions"][1]["evidence"] = [{"document_id": "receipt", "page": 1}]
    vector("trace-04-document-not-listed",
           "A pointer names a document that is not in the packet's list of documents.",
           filing, result(untraceable=["a2"],
                          findings=[finding("points_nowhere", "a2", None, "receipt")]),
           papers())

    filing = packet()
    filing["assertions"][0]["evidence"] = [{"document_id": "statement", "pages": [2, 3]}]
    filing["assertions"][1]["evidence"] = [{"document_id": "letter", "page": 2}]
    vector("trace-05-page-beyond-the-count",
           "One pointer cites pages 2 to 3 of a two-page document and one cites page 2 of a "
           "one-page document.",
           filing, result(untraceable=["a1", "a2"],
                          findings=[finding("points_nowhere", "a1", None, "statement"),
                                    finding("points_nowhere", "a2", None, "letter")]),
           papers())

    filing = packet()
    filing["assertions"][0]["evidence"].append({"document_id": "letter", "page": 4})
    vector("trace-06-one-bad-pointer-of-two",
           "An assertion with one pointer that resolves and one that does not. It counts as "
           "traceable only if every pointer resolves.",
           filing, result(untraceable=["a1"],
                          findings=[finding("points_nowhere", "a1", None, "letter")]),
           papers())

    filing = packet()
    filing["checklist_claims"] = [
        {"item": 4, "answer": "in_order", "evidence": [{"document_id": "letter", "page": 2}]},
        {"item": "7(b)", "answer": "in_order",
         "evidence": [{"document_id": "letter", "page": 1, "quote": "Refund received with thanks."}]},
    ]
    vector("trace-07-checklist-pointers",
           "Pointers given with checklist claims are followed like any other, and a finding "
           "names the checklist item as the packet wrote it, a number or text. They do not "
           "count in the traceability figures, which are about assertions.",
           filing, result(findings=[finding("points_nowhere", None, 4, "letter"),
                                    finding("quote_not_found", None, "7(b)", "letter")]),
           papers())

    vector("trace-08-document-not-supplied",
           "Papers are supplied, but the letter is not among them. There is one finding, about "
           "the document. The assertion that points into it cannot be traced, and no second "
           "finding is made for its pointer.",
           packet(), result(untraceable=["a2"], hashes=1,
                            findings=[finding("points_nowhere", None, None, "letter")]),
           {"statement": list(STATEMENT)})

    filing = packet()
    filing["documents"][0]["sha256"] = digest(STATEMENT)
    filing["documents"][1]["sha256"] = digest(LETTER)
    vector("trace-09-file-is-not-the-one-listed",
           "The packet lists a SHA-256 for each document. The receiving system's digest of the "
           "letter differs, so the letter is not the document the packet describes.",
           filing, result(untraceable=["a2"], hashes=0,
                          findings=[finding("points_nowhere", None, None, "letter")]),
           papers(), {"statement": digest(STATEMENT), "letter": digest(["Some other letter."])})

    filing = copy.deepcopy(filing)
    filing["documents"][0]["sha256"] = digest(STATEMENT).upper()
    vector("trace-10-digests-compare-without-regard-to-case",
           "The packet writes one SHA-256 in capital letters and the receiving system writes it "
           "in small letters. They are the same digest. The letter's digest was not supplied, "
           "so one file was not compared.",
           filing, result(hashes=1), papers(), {"statement": digest(STATEMENT)})

    filing = packet()
    filing["assertions"] = []
    vector("trace-11-no-assertions",
           "A packet that asserts nothing is well formed. There is nothing to trace.",
           filing, result(assertions=0), papers())

    # ------------------------------------------------------------ quoted words

    vector("quote-01-across-a-line-break",
           "On the page the quoted sentence is broken over two lines and indented. A run of "
           "white space matches a single space.",
           packet(), result(),
           papers(letter=["04.11.2026\nPlease refund the second charge\r\n\t   of Rs. 1,499 "
                          "made on 03.11.2026."]))

    vector("quote-02-no-break-space",
           "The page has U+00A0 NO-BREAK SPACE where the quote has a space. U+00A0 is white "
           "space.",
           packet(), result(), papers(letter=[LETTER[0].replace("Rs. 1,499", "Rs.\u00a01,499")]))

    vector("quote-03-unit-separator-is-not-white-space",
           "The page has U+001F where the quote has a space. U+001F is not white space, so the "
           "words are not on the page.",
           packet(), result(untraceable=["a2"],
                            findings=[finding("quote_not_found", "a2", None, "letter")]),
           papers(letter=[LETTER[0].replace("Rs. 1,499", "Rs.\u001f1,499")]))

    vector("quote-04-zero-width-no-break-space-is-not-white-space",
           "The page has U+FEFF where the quote has a space. U+FEFF is not white space.",
           packet(), result(untraceable=["a2"],
                            findings=[finding("quote_not_found", "a2", None, "letter")]),
           papers(letter=[LETTER[0].replace("Rs. 1,499", "Rs.\ufeff1,499")]))

    filing = packet()
    filing["assertions"][1]["evidence"][0]["quote"] = "please refund the second charge"
    vector("quote-05-capital-letters-matter",
           "The quote begins with a small letter where the page has a capital. Apart from white "
           "space the match is exact.",
           filing, result(untraceable=["a2"],
                          findings=[finding("quote_not_found", "a2", None, "letter")]),
           papers())

    filing = packet()
    filing["assertions"][0]["evidence"][0]["page"] = 2
    vector("quote-06-words-are-on-another-page",
           "The quoted words are on page 1 of the statement and the pointer cites page 2.",
           filing, result(untraceable=["a1"],
                          findings=[finding("quote_not_found", "a1", None, "statement")]),
           papers())

    filing = packet()
    filing["assertions"][0]["evidence"] = [
        {"document_id": "statement", "pages": [1, 2], "quote": "1,499.00 Closing balance"}]
    vector("quote-07-across-two-pages",
           "A pointer to pages 1 to 2 quotes words that end page 1 and begin page 2. The cited "
           "pages are joined with a space before the words are looked for.",
           filing, result(), papers())

    filing = packet()
    filing["assertions"][1]["evidence"][0]["quote"] = "Cafe\u0301 Quickmart"
    vector("quote-08-no-unicode-normalisation",
           "The page writes the last letter of 'Cafe' as one character, U+00E9. The quote "
           "writes it as e followed by U+0301. No normalisation is applied, so the words are "
           "not found.",
           filing, result(untraceable=["a2"],
                          findings=[finding("quote_not_found", "a2", None, "letter")]),
           papers(letter=["04.11.2026\nTo Caf\u00e9 Quickmart. " + REQUEST]))

    filing = packet()
    filing["assertions"][0]["evidence"] = [{"document_id": "statement", "page": 2,
                                            "quote": "Closing balance 20,312.00"}]
    vector("quote-09-no-text-for-the-cited-page",
           "The statement has two pages and text was supplied for the first only. The pointer "
           "to page 2 resolves, and its quote is counted as not checked.",
           filing, result(quotes=1), papers(statement=STATEMENT[:1]))

    # ------------------------------------------------------------ named values

    filing = packet()
    filing["assertions"] += [
        {"id": "a3", "type": "amount", "statement": "The refund sought is Rs. 1,499.",
         "value": {"name": "refund_claimed", "amount": "1499", "currency": "INR"},
         "evidence": [{"document_id": "letter", "page": 1}]},
        {"id": "a4", "type": "amount", "statement": "The second charge was Rs. 1,499.00.",
         "value": {"name": "refund_claimed", "amount": "1499.00", "currency": "INR"},
         "evidence": [{"document_id": "statement", "page": 1}]},
    ]
    vector("value-01-one-amount-written-three-ways",
           "The amount named refund_claimed is given as 1499, \"1499\" and \"1499.00\". These "
           "are the same decimal number.",
           filing, result(assertions=4), papers())

    filing = copy.deepcopy(filing)
    filing["assertions"][3]["value"]["amount"] = "1499.50"
    vector("value-02-one-name-two-amounts",
           "The amount named refund_claimed is 1499 in two assertions and \"1499.50\" in a "
           "third. There is one finding for the name, and it names no assertion.",
           filing, result(assertions=4, findings=[finding("inconsistent")]), papers())

    filing = copy.deepcopy(filing)
    filing["assertions"][3]["value"] = {"name": "refund_claimed", "amount": 1499, "currency": "inr"}
    vector("value-03-currency-is-compared-as-written",
           "The currency under one name is \"INR\" in three assertions and \"inr\" in a fourth. "
           "Anything that is not an amount is the same only when it is written the same.",
           filing, result(assertions=4, findings=[finding("inconsistent")]), papers())

    filing = packet()
    filing["assertions"][1]["value"] = {"name": "refund_claimed", "date": "2026-11-04"}
    vector("value-04-fields-are-compared-one-by-one",
           "One name carries an amount in one assertion and a date in another. Amounts are "
           "compared with amounts and dates with dates, so nothing disagrees.",
           filing, result(), papers())

    # ------------------------------------------------------------ the mandate

    vector("mandate-01-within-the-mandate",
           "An agent's filing that stays within its mandate. The mandate is not signed and the "
           "packet is not sealed. Neither is a finding.",
           agent_packet(), result(signature="unsigned"), papers())

    filing = agent_packet()
    del filing["mandate"]
    vector("mandate-02-agent-without-a-mandate",
           "The packet says an agent prepared it on instruction and carries no mandate.",
           filing, result(findings=[finding("outside_mandate")]), papers())

    filing = agent_packet()
    filing["mandate"]["principal"] = "filer-someone-else"
    vector("mandate-03-principal-is-not-the-filer",
           "The mandate was given by someone other than the filer.",
           filing, result(signature="unsigned", findings=[finding("outside_mandate")]), papers())

    filing = agent_packet()
    filing["mandate"]["scope"]["forums"] = ["consumer-forum/another-district"]
    vector("mandate-04-forum-not-covered",
           "The packet is addressed to a forum the mandate does not list.",
           filing, result(signature="unsigned", findings=[finding("outside_mandate")]), papers())

    filing = agent_packet()
    filing["filed_on"] = "2026-11-05"
    vector("mandate-05-first-and-last-day",
           "The packet was filed on the day the mandate was issued, and the receiving system "
           "asks about the day it expires. A mandate is in force on both days.",
           filing, result(signature="unsigned"), papers(), options={"as_of": "2027-02-05"})

    filing = agent_packet()
    filing["filed_on"] = "2027-02-06"
    vector("mandate-06-filed-after-expiry",
           "The packet was filed the day after the mandate expired.",
           filing, result(signature="unsigned", findings=[finding("outside_mandate")]), papers())

    filing = agent_packet()
    filing["filed_on"] = "2026-11-04"
    vector("mandate-07-two-days-outside",
           "The packet was filed the day before the mandate was issued, and the receiving "
           "system asks about a day after it expired. Each day gives its own finding.",
           filing, result(signature="unsigned",
                          findings=[finding("outside_mandate"), finding("outside_mandate")]),
           papers(), options={"as_of": "2027-03-01"})

    filing = agent_packet()
    del filing["filed_on"]
    vector("mandate-08-no-day-to-compare",
           "The packet gives no filing day and the receiving system asks about none, so the "
           "mandate's dates are not compared.",
           filing, result(signature="unsigned", mandate_dates=1), papers())

    filing = agent_packet()
    filing["assertions"][0]["value"]["amount"] = "1499.00"
    vector("mandate-09-amount-equal-to-the-ceiling",
           "The amount claimed is \"1499.00\" and the ceiling is 1499. An amount equal to the "
           "ceiling is within it.",
           filing, result(signature="unsigned"), papers())

    filing = agent_packet()
    filing["assertions"][0]["value"]["amount"] = "1499.01"
    vector("mandate-10-amount-above-the-ceiling",
           "The amount claimed is \"1499.01\" and the ceiling is 1499.",
           filing, result(signature="unsigned", findings=[finding("outside_mandate")]), papers())

    filing = agent_packet()
    filing["assertions"][0]["value"]["amount"] = 1500
    filing["assertions"] += [
        {"id": "a3", "type": "amount", "statement": "The refund sought is Rs. 1,500.",
         "value": {"name": "refund_claimed", "amount": "1500.0", "currency": "INR"},
         "evidence": [{"document_id": "letter", "page": 1}]},
        {"id": "a4", "type": "amount", "statement": "With costs the refund sought is Rs. 1,600.",
         "value": {"name": "refund_claimed", "amount": 1600},
         "evidence": [{"document_id": "letter", "page": 1}]},
    ]
    vector("mandate-11-one-finding-for-each-amount",
           "Three assertions claim under the ceiling's name: 1500, \"1500.0\" and 1600. That is "
           "two different amounts above the ceiling, so two findings, and one more because the "
           "name carries two amounts. An amount that states no currency is compared with the "
           "ceiling.",
           filing, result(assertions=4, signature="unsigned",
                          findings=[finding("outside_mandate"), finding("outside_mandate"),
                                    finding("inconsistent")]),
           papers())

    filing = agent_packet()
    filing["assertions"][0]["value"]["name"] = "second_charge"
    vector("mandate-12-ceiling-on-a-name-nobody-uses",
           "No assertion states an amount under the name the ceiling refers to, so the ceiling "
           "is not compared.",
           filing, result(signature="unsigned", ceiling=1), papers())

    filing = agent_packet()
    filing["assertions"][0]["value"] = {"name": "refund_claimed", "amount": 20, "currency": "USD"}
    vector("mandate-13-ceiling-in-another-currency",
           "The amount under the ceiling's name is in another currency. Currencies are not "
           "converted, so the ceiling is not compared.",
           filing, result(signature="unsigned", ceiling=1), papers())

    # ------------------------------------------------------------ declared checks

    filing = packet()
    filing["checks_declared"] = [
        {"check": "pointers_resolve", "result": "pass", "by": "the filer"},
        {"check": "quotes_on_cited_pages", "result": "pass"},
        {"check": "named_values_consistent", "result": "pass"},
        {"check": "limitation_computed", "result": "pass", "by": "the filer"},
    ]
    vector("declared-01-declarations-that-hold",
           "Three declared checks can be run again here and give the answer declared. The "
           "fourth is a check this draft does not define, so it is listed and not run again.",
           filing, result(declared=[("pointers_resolve", "pass"), ("quotes_on_cited_pages", "pass"),
                                    ("named_values_consistent", "pass"),
                                    ("limitation_computed", None)]),
           papers())

    vector("declared-02-quote-check-needs-the-papers",
           "The same declarations with no papers. The check of quoted words cannot be run "
           "again, and that is not a finding.",
           filing, result(quotes=2, declared=[("pointers_resolve", "pass"),
                                              ("quotes_on_cited_pages", None),
                                              ("named_values_consistent", "pass"),
                                              ("limitation_computed", None)]))

    filing = packet()
    filing["assertions"][1]["evidence"] = []
    filing["checks_declared"] = [{"check": "pointers_resolve", "result": "pass"}]
    vector("declared-03-declared-pass-fails-here",
           "The packet declares that every pointer resolves, and one assertion has no pointer.",
           filing, result(untraceable=["a2"], declared=[("pointers_resolve", "fail")],
                          findings=[finding("cant_be_traced", "a2"),
                                    finding("declared_check_contradicted")]),
           papers())

    filing = packet()
    filing["checks_declared"] = [{"check": "named_values_consistent", "result": "fail"}]
    vector("declared-04-declared-fail-passes-here",
           "The packet declares that its named values disagree, and here they agree. A "
           "declaration that differs from the result here is reported either way.",
           filing, result(declared=[("named_values_consistent", "pass")],
                          findings=[finding("declared_check_contradicted")]),
           papers())

    filing = packet()
    filing["assertions"][1]["evidence"][0]["quote"] = "Refund received with thanks."
    filing["checks_declared"] = [{"check": "pointers_resolve", "result": "pass"},
                                 {"check": "quotes_on_cited_pages", "result": "pass"}]
    vector("declared-05-a-missing-quote-fails-only-the-quote-check",
           "A quote is not on the cited page. The pointer still leads to a listed document and "
           "page, so 'pointers_resolve' passes and 'quotes_on_cited_pages' fails.",
           filing, result(untraceable=["a2"],
                          declared=[("pointers_resolve", "pass"), ("quotes_on_cited_pages", "fail")],
                          findings=[finding("quote_not_found", "a2", None, "letter"),
                                    finding("declared_check_contradicted")]),
           papers())

    filing = packet()
    filing["checks_declared"] = [{"check": "constructor", "result": "pass"},
                                 {"check": "toString", "result": "fail"},
                                 {"check": "__proto__", "result": "pass"}]
    vector("declared-06-a-check-named-like-part-of-a-language",
           "Three declared checks whose names mean something to a programming language and "
           "nothing to this draft. Each is listed and none is run again. A checker that keeps "
           "its checks in a table must look only at what it put there.",
           filing, result(declared=[("constructor", None), ("toString", None), ("__proto__", None)]),
           papers())

    # ------------------------------------------------------------ the mandate signature and the seal

    filing = signed_and_sealed()
    vector("signed-01-signed-and-sealed",
           "The principal signed the mandate and the agent's operator sealed the packet with "
           "the key the mandate names. The forum has been told about the principal's key. "
           "'signed_text' gives the exact text each signature was made over.",
           filing, result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [PRINCIPAL]}, signed_text=signed_text_of(filing))

    vector("signed-02-no-list-of-keys",
           "The same packet, and the forum gives no list of keys. The signature is reported as "
           "valid: the mandate is the mandate that was signed. Whose key it is, nobody has said.",
           filing, result(signature=VALID, seal=VALID), papers())

    vector("signed-03-key-the-forum-has-not-been-told-about",
           "The same packet, and the forum's list holds another key only.",
           filing, result(signature="key_not_listed", seal=VALID,
                          findings=[finding("mandate_signature")]),
           papers(), options={"trusted_keys": [UNLISTED]})

    filing = sign(agent_packet(AGENT))
    filing["mandate"]["scope"]["ceiling"]["amount"] = 5000
    seal(filing)
    vector("signed-04-mandate-changed-after-signing",
           "The ceiling was raised after the principal signed, and the packet was sealed "
           "afterwards. The seal holds and the mandate signature does not.",
           filing, result(signature=NO_MATCH, seal=VALID, findings=[finding("mandate_signature")]),
           papers(), options={"trusted_keys": [PRINCIPAL]})

    filing = signed_and_sealed()
    filing["relief_sought"].append("Compensation of Rs. 50,000.")
    vector("signed-05-packet-changed-after-sealing",
           "A second relief was added after the packet was sealed. The mandate signature holds "
           "and the seal does not.",
           filing, result(signature=VALID, seal=NO_MATCH, findings=[finding("packet_seal")]),
           papers(), options={"trusted_keys": [PRINCIPAL]})

    filing = seal(sign(agent_packet(AGENT)), "unlisted")
    vector("signed-06-sealed-with-a-key-the-mandate-does-not-name",
           "The packet has not been changed since it was sealed, but the key that sealed it is "
           "not the agent key in the mandate.",
           filing, result(signature=VALID, seal="key_not_named", findings=[finding("packet_seal")]),
           papers(), options={"trusted_keys": [PRINCIPAL]})

    vector("signed-07-sealed-without-a-mandate",
           "A person's own filing, sealed. There is no mandate, so there is no agent key to "
           "compare the seal with.",
           seal(packet()), result(seal=VALID), papers())

    vector("signed-08-mandate-names-no-agent-key",
           "The mandate is signed and names no agent key. A seal by any key is then reported "
           "as valid.",
           seal(sign(agent_packet()), "unlisted"), result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [PRINCIPAL]})

    filing = sign(agent_packet(AGENT))
    filing["mandate"]["signature"]["value"] = filing["mandate"]["signature"]["value"].rstrip("=")
    seal(filing)
    vector("signed-09-signature-without-padding",
           "The mandate signature's base64 has lost its padding. That is not a signature. The "
           "packet is still well formed, and the signature is reported as not matching.",
           filing, result(signature=NO_MATCH, seal=VALID, findings=[finding("mandate_signature")]),
           papers())

    filing = signed_and_sealed()
    filing["seal"]["alg"] = "ed25519"
    vector("signed-10-algorithm-name-is-exact",
           "The seal gives its algorithm as \"ed25519\". This draft knows \"Ed25519\" and "
           "nothing else, so the seal is reported as not matching.",
           filing, result(signature=VALID, seal=NO_MATCH, findings=[finding("packet_seal")]),
           papers())

    filing = seal(sign(agent_packet(another_spelling(AGENT))))
    vector("signed-11-keys-are-compared-as-bytes",
           "The mandate and the forum's list each write a key with a different last base64 "
           "character from the one the signature and the seal use. Each pair decodes to the "
           "same 32 bytes, so each is one key.",
           filing, result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [another_spelling(PRINCIPAL)]})

    filing = agent_packet(AGENT)
    filing["mandate"]["instructions_reference"] = "A member this draft does not define."
    filing["reference_number"] = {"given_by": "the filer", "value": "QM/2026/0042"}
    seal(sign(filing))
    vector("signed-12-unknown-members-are-signed",
           "The mandate and the packet each carry a member this draft does not define. A "
           "reader ignores what it does not know, but both signatures cover every member.",
           filing, result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [PRINCIPAL]})

    filing = agent_packet(AGENT)
    filing["mandate"]["__proto__"] = {"toString": "A member like any other."}
    sign(filing)
    filing["__proto__"] = ["A member like any other."]
    filing["constructor"] = "A member like any other."
    seal(filing)
    vector("signed-13-a-member-named-like-part-of-a-language",
           "The mandate and the packet each carry a member called '__proto__', and the packet "
           "one called 'constructor'. They are members like any other, so both signatures "
           "cover them. A reader that loses or misplaces such a member reports a signature "
           "that does not match.",
           filing, result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [PRINCIPAL]}, signed_text=signed_text_of(filing))

    # ------------------------------------------------------------ the canonical form

    filing = agent_packet(AGENT)
    filing["mandate"]["order_of_members"] = {
        "": 1, "1": 2, "10": 3, "9": 4, "A": 5, "B": 6, "a": 7,
        "\u00e9": 8, "\u20ac": 9, "\U00010400": 10, "\ufb33": 11,
    }
    seal(sign(filing))
    vector("canonical-01-order-of-members",
           "The mandate carries an object whose member names sort differently under different "
           "rules. RFC 8785 sorts names as UTF-16 code units, which puts U+10400 (written as "
           "the pair D801 DC00) before U+FB33. 'signed_text' shows the order.",
           filing, result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [PRINCIPAL]}, signed_text=signed_text_of(filing))

    filing = agent_packet(AGENT)
    filing["mandate"]["awkward_text"] = (
        "\u0000\u0001\b\t\n\f\r\u001f \"\\/\u007f\u0080\u00e9\u2028\u2029\U00010400<>&")
    seal(sign(filing))
    vector("canonical-02-how-strings-are-written",
           "The mandate carries a string of awkward characters. RFC 8785 escapes the double "
           "quote, the backslash and the characters below U+0020, and writes everything else "
           "as itself, U+007F, U+2028 and the solidus included. 'signed_text' shows the result.",
           filing, result(signature=VALID, seal=VALID), papers(),
           options={"trusted_keys": [PRINCIPAL]}, signed_text=signed_text_of(filing))

    filing = agent_packet(AGENT)
    filing["mandate"]["whole_numbers"] = {"zero": 0, "largest": 9007199254740991,
                                          "smallest": -9007199254740991}
    seal(sign(filing))
    vector("canonical-03-whole-numbers-at-the-limits",
           "The packet text writes a zero as -0 and uses the largest and smallest whole numbers "
           "allowed. All three are accepted. -0 is the number 0 and is written 0 in the "
           "canonical form, so both signatures hold.",
           swap(text_of(filing), '"zero": 0', '"zero": -0'), result(signature=VALID, seal=VALID),
           papers(), options={"trusted_keys": [PRINCIPAL]}, signed_text=signed_text_of(filing))

    # ------------------------------------------------------------ dates

    filing = agent_packet()
    filing["filed_on"] = "2026-W46-1"
    vector("date-01-week-date",
           "'filed_on' is an ISO 8601 week date. It is ten characters long and is not a date "
           "written YYYY-MM-DD.",
           filing, MALFORMED)

    filing = agent_packet()
    filing["mandate"]["expires"] = "2027-02-30"
    vector("date-02-day-that-does-not-exist",
           "The mandate expires on 30 February.",
           filing, MALFORMED)

    filing = agent_packet()
    filing["mandate"]["expires"] = "2028-02-29"
    vector("date-03-leap-day",
           "The mandate expires on 29 February 2028, which is a real day.",
           filing, result(signature="unsigned"), papers())

    filing = packet()
    filing["assertions"][1]["value"]["date"] = "2026-11-04\n"
    vector("date-04-line-feed-after-the-date",
           "A date followed by a line feed is eleven characters and is not a date.",
           filing, MALFORMED)

    # ------------------------------------------------------------ numbers, judged as written

    text = text_of(packet())

    vector("number-01-fraction",
           "An amount written as the number 1499.5. A number with a fraction is refused "
           "anywhere in a packet. As text, \"1499.5\" would be an amount.",
           swap(text, '"amount": 1499', '"amount": 1499.5'), MALFORMED)

    vector("number-02-fraction-of-nothing",
           "An amount written 1499.0. It equals a whole number and is still refused, because "
           "the rule is about how the number is written.",
           swap(text, '"amount": 1499', '"amount": 1499.0'), MALFORMED)

    vector("number-03-exponent",
           "A member this draft does not define holds 15e2. The rule covers every number in a "
           "packet, wherever it is.",
           swap(text, '{"packet_version"', '{"weight_in_grams": 15e2, "packet_version"'), MALFORMED)

    vector("number-04-capital-exponent",
           "An amount written 1499E0.",
           swap(text, '"amount": 1499', '"amount": 1499E0'), MALFORMED)

    vector("number-05-beyond-the-largest-whole-number",
           "An amount of 9007199254740992, one more than the largest whole number allowed.",
           swap(text, '"amount": 1499', '"amount": 9007199254740992'), MALFORMED)

    vector("number-06-beyond-the-smallest-whole-number",
           "A member this draft does not define holds -9007199254740992.",
           swap(text, '{"packet_version"', '{"balance": -9007199254740992, "packet_version"'),
           MALFORMED)

    # ------------------------------------------------------------ reading the JSON text

    vector("json-01-member-name-given-twice",
           "The packet gives 'filed_on' twice, with the same value both times. No object may "
           "give a name twice.",
           swap(text, '{"packet_version"',
                '{"filed_on": "2026-11-09", "filed_on": "2026-11-09", "packet_version"'),
           MALFORMED)

    vector("json-02-same-name-written-with-an-escape",
           "The packet gives 'filer' and then '\\u0066iler'. After the escape is read these "
           "are one name, given twice.",
           text[:-1] + ', "\\u0066iler": {"id": "filer-vector", '
           '"jurisdiction": "Navapura (fictional)"}}',
           MALFORMED)

    vector("json-03-byte-order-mark",
           "The text begins with U+FEFF. A packet is UTF-8 without a byte order mark.",
           "\ufeff" + text, MALFORMED)

    vector("json-04-comma-before-the-closing-brace",
           "A comma follows the last member.",
           text[:-1] + ",}", MALFORMED)

    vector("json-05-control-character-inside-a-string",
           "A statement holds a tab character written as itself. Inside a string a character "
           "below U+0020 must be escaped.",
           swap(text, "The merchant took", "The merchant\ttook"), MALFORMED)

    vector("json-06-half-a-surrogate-pair",
           "A statement holds the escape \\ud83d with no second half. That is not a character.",
           swap(text, "The merchant took", "The merchant \\ud83d took"), MALFORMED)

    vector("json-07-not-a-number",
           "An amount written NaN, which is not JSON.",
           swap(text, '"amount": 1499', '"amount": NaN'), MALFORMED)

    vector("json-08-something-after-the-packet",
           "A second value follows the packet. Only white space may follow it.",
           text + " []", MALFORMED)

    vector("json-09-nested-32-levels",
           "A member this draft does not define holds arrays nested until the innermost is 32 "
           "levels down, counting the packet as level 1. Every reader accepts this.",
           swap(text, '{"packet_version"', '{"nested": ' + nest(32) + ', "packet_version"'),
           result(quotes=2))

    vector("json-10-nested-10000-levels",
           "The same member nested 10,000 levels deep. A reader must refuse this as malformed "
           "and must not fail while doing so.",
           swap(text, '{"packet_version"', '{"nested": ' + nest(10000) + ', "packet_version"'),
           MALFORMED)

    # ------------------------------------------------------------ the shape of a packet

    filing = packet()
    del filing["documents"]
    vector("shape-01-no-list-of-documents",
           "A required member is missing.",
           filing, MALFORMED)

    filing = packet()
    filing["assertions"][0]["statement"] = " \u00a0\u2003\n"
    vector("shape-02-statement-of-white-space",
           "A statement made only of white space (a space, U+00A0, U+2003 and a line feed) is "
           "no statement.",
           filing, MALFORMED)

    filing = packet()
    filing["assertions"][0]["statement"] = "\u200b"
    vector("shape-03-zero-width-space-is-not-white-space",
           "A statement of one U+200B ZERO WIDTH SPACE. U+200B does not have the White_Space "
           "property, so this counts as some text. The rule is mechanical on purpose.",
           filing, result(), papers())

    filing = agent_packet(AGENT.rstrip("="))
    vector("shape-04-agent-key-without-padding",
           "The agent key in the mandate has lost its base64 padding. That is not a key.",
           filing, MALFORMED)

    filing = packet()
    filing["assertions"][0]["evidence"][0]["pages"] = [1, 2]
    vector("shape-05-page-and-pages",
           "A pointer gives both 'page' and 'pages'.",
           filing, MALFORMED)

    filing = packet()
    filing["assertions"][1]["id"] = "a1"
    vector("shape-06-assertion-id-used-twice",
           "Two assertions share an id.",
           filing, MALFORMED)

    filing = packet()
    filing["reference_number"] = "QM/2026/0042"
    filing["assertions"][0]["confidence"] = "high"
    filing["assertions"][0]["evidence"][0]["line"] = 2
    filing["documents"][0]["language"] = "en"
    vector("shape-07-unknown-members-are-ignored",
           "Members this draft does not define appear at four places. A reader ignores them.",
           filing, result(), papers())

    filing = packet()
    filing["packet_version"] = "0.3"
    vector("shape-08-a-draft-this-reader-does-not-know",
           "The packet says it follows draft 0.3. A reader of draft 0.2 cannot say what it "
           "means.",
           filing, MALFORMED)

    filing = agent_packet()
    filing["mandate"]["answerable"] = {"who": "principal", "name": 5}
    vector("shape-09-a-member-nobody-reads-is-still-checked",
           "The principal answers for the packet, so 'answerable.name' is not needed. It is "
           "given all the same, as a number. A member this draft defines must be of its kind "
           "wherever it is present.",
           filing, MALFORMED)

    filing = packet()
    filing["note"] = ""
    filing["prepared_by"]["tool"] = ""
    filing["human_review"]["statement"] = ""
    vector("shape-10-a-remark-may-be-empty",
           "Three members for remarks hold empty strings. That is allowed. Members that name "
           "or state something must hold some text, and these do neither.",
           filing, result(), papers())

    filing = packet()
    filing["prepared_by"]["mode"] = "toString"
    vector("shape-11-a-word-a-language-knows-is-not-a-mode",
           "The packet says it was prepared by 'toString'. That is not one of the three ways a "
           "packet may be prepared, whatever a programming language makes of the word.",
           filing, MALFORMED)

    filing = agent_packet()
    filing["mandate"]["answerable"] = {"who": ["principal"]}
    vector("shape-12-a-list-where-a-word-belongs",
           "'answerable.who' is a list holding the right word. A list is not a word. The "
           "packet is malformed, and a checker says so and does not stop.",
           filing, MALFORMED)

    names = [entry["name"] for entry in built]
    assert len(names) == len(set(names)), "two vectors share a name"
    return built


def written(entry):
    """A vector as it is written to its file. ASCII only, so that U+00A0 shows as \\u00a0."""
    return json.dumps(entry, indent=2) + "\n"


def main():
    if not signing.available():
        print(f"build_conformance: {signing.MISSING}", file=sys.stderr)
        return 1
    vectors = build()
    os.makedirs(VECTORS, exist_ok=True)
    for stale in sorted(set(os.listdir(VECTORS)) - {entry["name"] + ".json" for entry in vectors}):
        os.remove(os.path.join(VECTORS, stale))
    for entry in vectors:
        with open(os.path.join(VECTORS, entry["name"] + ".json"), "w", encoding="ascii") as handle:
            handle.write(written(entry))
    print(f"Wrote {len(vectors)} vectors to {os.path.relpath(VECTORS, ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
