# Open Door claim packet, draft 0.2

*A working draft, revised December 2026. Expect it to change. Comments are the point.*

*Sections 1 to 6 are for anyone who files, receives or reads a packet. Sections
7 to 9 are for people who write software that reads one. The shape of a packet
is also given as a JSON Schema in
[`schema/claim-packet-0.2.schema.json`](schema/claim-packet-0.2.schema.json),
and [`conformance/`](conformance/README.md) holds test cases that a checker
written by someone else can be run against.*

## 1. Purpose and non-goals

A claim packet is a small JSON document that travels with a filing: a
complaint to a regulator, a petition, an appeal. It lists what the filer
asserts, and for each assertion it says exactly where in the filed papers the
support is to be found: which document, which page, and if the filer wishes,
which words.

It exists so that whoever receives the filing, a clerk or a program, can go
straight to the page instead of hunting for it. It makes a claim cheap to
check. Checking the claim, and deciding it, remain the institution's work.

When the filing is made by an AI agent for a person, the packet carries four
things in a form a machine can read:

1. **the authority the agent was given** (the `mandate`);
2. **the evidence for each assertion** (the pointers);
3. **the checks the filer's side says it ran** (`checks_declared`);
4. **who answers if the packet is wrong** (`mandate.answerable`).

A person filing for themselves needs only the second.

### Design principles

1. **Any vendor or no vendor.** The format is open and plain. Any software may
   write or read it, and nothing in it names or favours a product.
2. **A person filing by hand can produce one.** Every required field can be
   filled in from the papers with a pen, a form or a text editor. Nothing
   requires an account, a subscription, a key or an AI system.
3. **It makes claims cheap to check and leaves deciding them to the
   institution.** A packet whose pointers all resolve may still be wrong, late
   or in the wrong place. A packet with broken pointers may describe a
   perfectly good claim.
4. **A filing is never refused because of its packet.** A receiving
   institution must never reject, delay or deprioritise a filing merely
   because it has no packet, or an imperfect one. The filing is the papers.
   The packet is a convenience laid on top of them.
5. **Disclosure of AI assistance is recorded and never used to penalise.** The
   packet says how it was prepared so that institutions can learn what is
   arriving at their door. It is not a ground for objection, a risk score or
   a reason to look harder at one filer than another.

### What this draft does not do

- It does not say whether any assertion is true, or whether the cited page
  really supports it. A quote can be found on the page and still prove nothing.
- It does not apply any forum's rules: time limits, fees, jurisdiction, form.
- It does not see what is not written down: a missing signature on paper, an
  unattested affidavit, a page that is blank.
- It does not identify the filer, authenticate anyone or prevent a false
  packet being filed.
- It does not establish that a mandate is genuine, that the principal
  understood it, or that it has not been withdrawn. It compares the packet
  with the mandate the packet carries. A valid signature shows which key
  signed. It does not show whose key that is.
- It does not make anyone liable. `answerable` records who says they answer
  for errors. What follows from that is for the law of the place.
- It does not detect whether AI was used. It records what the filer says.
- It does not replace the papers. Where the packet and the papers differ, the
  papers govern.

## 2. Terms

| Term | Meaning here |
|---|---|
| Filing | The papers a person or body puts before a forum. |
| Forum | The court, tribunal or regulator that receives the filing. |
| Filer | The person or body the claim is for. |
| Packet | The JSON document this draft describes. |
| Assertion | One thing the filer says that could be right or wrong. |
| Pointer | A reference from an assertion to a document and a page, with or without quoted words. |
| List of documents | The packet's own list of every document filed, also called the manifest. |
| Agent | Software that prepares and files a claim on a person's instruction. |
| Operator | The person or body that runs the agent. |
| Principal | The person who gives the agent its authority. In a packet this is the filer. |
| Mandate | The principal's statement of what the agent may do. |
| Mandate signature | The principal's signature on the mandate. Optional. |
| Seal | The agent side's signature on the whole packet. Optional. |
| Checker | A program, run by or for the forum, that reads a packet and reports what it finds. The reference checker is the one in this repository. |
| Papers supplied | The checker has been given the documents, or their text, as well as the packet. |
| Well formed | The packet has the right fields of the right kind. A packet that does not is malformed, and a checker says so and goes no further. |
| Finding | Something a checker reports about a well-formed packet, for a person to look at. |

"Must" marks a rule. "Should" marks what is wise. "May" marks a choice.

## 3. The packet

```json
{
  "packet_version": "0.2",
  "filed_on":     "2026-11-09",
  "filer":        { "id": "filer-7f3a", "jurisdiction": "Navapura" },
  "prepared_by":  { "mode": "agent_on_instruction", "tool": "optional free text" },
  "human_review": { "reviewed": true,
                    "statement": "I have read this and it is true to the best of my knowledge" },
  "mandate":      { "see": "section 5" },
  "forum":        { "id": "hc-navapura/principal-seat", "case_type": "writ_petition" },
  "relief_sought": ["Quash the order dated 06.10.2026."],
  "assertions": [
    { "id": "a1", "type": "date",
      "statement": "By an order dated 06.10.2026 the respondent cancelled the licence.",
      "value": { "name": "impugned_order_date", "date": "2026-10-06" },
      "evidence": [
        { "document_id": "annexure-d", "page": 1, "quote": "Order dated 06.10.2026" },
        { "document_id": "pleading", "pages": [3, 4], "paragraph": 4 }
      ] }
  ],
  "documents": [
    { "id": "annexure-d", "title": "Annexure D", "file": "annexure-d.pdf",
      "page_count": 2, "sha256": "64 hexadecimal characters" }
  ],
  "checklist_claims": [
    { "item": 8, "answer": "in_order", "evidence": [{ "document_id": "affidavit", "page": 1 }] }
  ],
  "checks_declared": [
    { "check": "quotes_on_cited_pages", "result": "pass", "by": "agent" }
  ],
  "seal":         { "see": "section 7" }
}
```

| Field | Required | Meaning |
|---|---|---|
| `packet_version` | yes | `"0.2"` for this draft. |
| `filed_on` | no | The day the packet was filed, written YYYY-MM-DD. |
| `filer` | yes | Who the claim is for. `id` is a pseudonym chosen by the filer or given by the forum; `jurisdiction` is where the filer is. No name, address or other personal data is required by this draft. |
| `prepared_by` | yes | `mode` is one of `person`, `person_with_ai_assistance`, `agent_on_instruction`. `tool` is optional free text. |
| `human_review` | yes | `reviewed` is true or false: has the person the claim is for read the packet? `statement` is optional, in their own words or the forum's. |
| `mandate` | when an agent filed | Expected when `prepared_by.mode` is `agent_on_instruction`; optional otherwise. See section 5. |
| `forum` | yes | `id` of the court, tribunal or regulator, and `case_type`. Both are the forum's own labels. An optional `checklist` names the scrutiny checklist the claims below answer. |
| `relief_sought` | yes | A list of plain sentences, one for each thing asked for. |
| `assertions` | yes | See section 4. |
| `documents` | yes | The list of documents: every document filed. `id`, `title` and `page_count` are required. `sha256` is the SHA-256 of the file, and a person filing on paper leaves it out. `file` is the file's name, if it is not the same as the `id`; it is a plain name with no folder. |
| `checklist_claims` | no | The filer's own answers to the forum's scrutiny checklist: `item` (a number or text), `answer` (the forum's words, such as `in_order` or `not_applicable`), an optional `note`, and optional `evidence` pointers. They are claims made by the filer, and a checker treats them as claims. |
| `checks_declared` | no | Checks the preparer says it ran before filing. See section 6. |
| `seal` | no | The agent side's signature over the whole packet. See section 7. |

A free-text `note` may be added at the top level.

**Fields a reader does not know.** A packet may carry members this draft does
not define, anywhere. A reader ignores them. They are still part of the
packet: a signature or a seal covers them like everything else.

**A receiving office does not write into a packet.** An office that scans
paper and works out the hash of each file keeps those hashes in its own
record, next to the packet. Writing them into the packet would change it, and
a sealed packet that has been changed no longer matches its seal.

**Versions.** A reader of this draft also reads a packet marked `"0.1"`, which
has no mandate, declared checks or filing day. Any other version is malformed,
because a reader cannot say what a draft it does not know means.

This text is a revision of draft 0.2. It adds two optional members, `seal`
and `mandate.agent.key`, and lets an amount be written as text. It is stricter
than the first text of 0.2 in two ways. A number with a fraction is no longer
allowed: write `"1499.50"` as text. And a mandate signed under the first text
must be signed again, because what is signed has changed (section 7).

## 4. Assertions and pointers

Each assertion has:

- `id`, unique within the packet;
- `statement`, in plain language: one thing that could be right or wrong;
- `type`: `fact`, `date`, `amount`, `legal_ground` or `procedural`;
- `value`, optional: the assertion's content in a form a program can compare;
- `evidence`: one or more pointers.

**Values.** A value is `{ "name", "amount", "currency" }` for an amount,
`{ "name", "date" }` for a date, or `{ "name", "text" }` for anything else
that must be the same wherever it appears, such as an order number. The
`name` is a short label chosen by the filer. Wherever the same name appears
it must carry the same value. A checker reports it when it does not.

An amount is a whole number, or a decimal number written as text: `1499`,
`"1499"` and `"1499.50"` are all amounts, and the first two are the same
amount. An amount with a fraction is always written as text, never as a bare
number. `currency` is text chosen by the filer; the examples use codes such as
`"INR"`. A date is written YYYY-MM-DD.

**Pointers.** A pointer is `{ "document_id", "page" }` or
`{ "document_id", "pages": [first, last] }`, with an optional `paragraph` and
an optional `quote`. Pages are counted from 1 within the document. A `quote`
is a short excerpt copied from the cited page. It is looked for exactly as
written, except that line breaks and runs of spaces do not matter.

**The list of documents.** Every `document_id` in a pointer must be the `id`
of an entry in `documents`, and the page cited must not be beyond that entry's
`page_count`. Document ids are unique within the packet.

## 5. The mandate

A mandate is a power of attorney for an agent. It says what the agent may do
for the person, and it can be filled in by hand.

```json
"mandate": {
  "principal": "filer-7f3a",
  "agent":     { "name": "free text", "operator": "who runs the agent",
                 "key": "optional: the operator's public key, see section 7" },
  "scope": {
    "forums":     ["consumer-forum/navapura"],
    "respondent": "the merchant",
    "matter":     "Recover the second charge of Rs. 1,499 made on 03.11.2026.",
    "ceiling":    { "amount": 1499, "currency": "INR", "of": "refund_claimed" }
  },
  "may_settle": { "allowed": true,
                  "floor": { "amount": 1499, "currency": "INR" },
                  "may_release_other_claims": false },
  "issued": "2026-11-05", "expires": "2027-02-05",
  "revocation": "free text or a URL: how to check the mandate is still in force",
  "answerable": { "who": "principal", "statement": "optional" }
}
```

| Field | Meaning |
|---|---|
| `principal` | Who gave the authority. It must be the same as `filer.id`. |
| `agent` | `name` of the agent, in free text, and its `operator`: the person or body that runs it. `key` is optional: the public key the principal expects the packet to be sealed with. |
| `scope` | What the agent may claim: the `forums` (one or more forum ids), the `respondent`, and the `matter` in one plain sentence. `ceiling` is optional (see below). |
| `may_settle` | `allowed` is true or false. When true, an optional `floor` is the least the agent may accept, and `may_release_other_claims` says whether the agent may release or close any claim other than this one. It is false unless stated. An optional `note` is free text. |
| `issued`, `expires` | The first and last days the mandate is in force, written YYYY-MM-DD. |
| `revocation` | How the institution can find out whether the mandate has been withdrawn. Free text in this draft. |
| `answerable` | Who answers if the packet is wrong: `who` is `principal`, `operator` or `named_person` (then with a `name`). An optional `statement` in their words. |
| `signature` | Optional. The principal's signature on the mandate. See section 7. |

**The ceiling.** A ceiling limits one named amount. `of` is the `value.name`
of the assertion that states the amount claimed. A checker compares every
assertion carrying that name with the ceiling. It does not add amounts up,
convert currencies or work out interest. If no assertion carries the name, the
ceiling is reported as not compared.

**What a checker compares.** The principal with the filer; the filing day
with the mandate's dates; the forum with the forums listed; a named amount
with the ceiling. The respondent, the matter and the settlement terms are
written for people, and for the agent itself. No checker reads them.

**An example.** A subscriber is charged Rs. 1,499 twice. She tells her agent
to recover the second charge and to concede nothing else. The mandate above
says so: one respondent, one matter, a ceiling of Rs. 1,499, settlement
allowed at the full amount, and no authority to release any other claim. The
merchant replies with an offer: the refund, if she closes every other
complaint she has open. That offer asks the agent to release other claims.
It is outside the mandate, so the agent cannot accept it. It goes back to her.
The institution, the merchant and the agent can all read the same line and
reach the same answer.

## 6. Declared checks

`checks_declared` lists checks the preparer says it ran before filing:
`{ "check": name, "result": "pass" or "fail", "by": who ran it }`.

They are declarations made by the preparer. A checker can run three of them
again itself:

| Name | What it means |
|---|---|
| `pointers_resolve` | Every assertion gives a pointer, and every pointer leads to a listed document and a page it has. |
| `quotes_on_cited_pages` | Every quoted passage is on the page it cites. |
| `named_values_consistent` | No name carries two different values. |

If a checker gets a different answer from the one declared, it says so. Any
other name is listed as "declared, not re-run".

## 7. Canonical form, signatures and the seal

This section and the next two are for implementers. Their purpose is that two
checkers, written separately, read the same packet the same way and agree on
whether a signature holds.

### 7.1 Reading the text

A packet is one JSON object as RFC 8259 defines it, with these further rules.
A packet that breaks any of them is malformed.

1. The text is UTF-8, without a byte order mark.
2. No object gives the same member name twice. Names are compared after
   escapes are read, so `"filer"` and `"\u0066iler"` are one name.
3. Only white space may come before or after the object. Here white space
   means what JSON means by it: space, tab, line feed, carriage return.
4. Inside a string, a character below U+0020 is written as an escape. `NaN`
   and `Infinity` are not numbers. JSON already says both; they are repeated
   because many JSON readers let them through.
5. Every string is Unicode text. An escape for half of a surrogate pair with
   no other half, such as `\ud83d` alone, is refused.
6. Nesting is limited. The packet is level 1, and an object or array directly
   inside a level n object or array is level n + 1. A reader must accept a
   packet nested 32 levels deep. It may refuse a deeper one, and it must
   refuse one nested more than 1,000 levels deep. The reference checker
   refuses more than 64. A writer should stay within 32.

A reader that refuses a packet reports it as malformed. It must not fail in
any other way, whatever the text holds.

### 7.2 Numbers

Every number in a packet is a whole number, wherever it is, members this
draft does not define included. Two rules say what that means.

- **As written.** The number must not contain `.`, `e` or `E`. So `5000.0`
  and `5e3` are refused even though they equal whole numbers. `-0` is accepted
  and is the number 0.
- **In value.** The number must lie between -(2^53 - 1) and 2^53 - 1, that
  is, between -9007199254740991 and 9007199254740991.

The first rule is about the text because a JSON reader in most languages
cannot tell `5000.0` from `5000` once it has parsed them. A checker in such a
language has to look at the number as written.

The reasons for the rules: every JSON reader carries these whole numbers
exactly, money never passes through binary floating point, and the canonical
form below never has to write a number with a fraction, which is the hard part
of RFC 8785.

### 7.3 Text, dates, amounts and keys

**White space** means the 25 characters that have the Unicode property
White_Space, and nothing else:

    U+0009 to U+000D, U+0020, U+0085, U+00A0, U+1680, U+2000 to U+200A,
    U+2028, U+2029, U+202F, U+205F, U+3000

U+001C to U+001F, U+200B and U+FEFF are not white space. The rule is used in
two places. A field that must hold **some text** holds a string with at least
one character that is not white space. And when quoted words are looked for
(section 8.3), every run of white space counts as one space.

**No normalisation.** Strings are compared as they are written, code point by
code point. No Unicode normalisation and no case folding is applied anywhere:
to ids, to quotes, or to what is signed.

**A date** is exactly ten characters, `YYYY-MM-DD`, in the digits 0 to 9, and
is a real day in the Gregorian calendar from year 0001 to year 9999.
`2026-W46-1` and `2026-02-30` are not dates. Dates compare as text.

**An amount** is a whole number (section 7.2) or a string that matches
`-?(0|[1-9][0-9]*)(\.[0-9]+)?`. Amounts are compared as exact decimal
numbers, so `1499`, `"1499"` and `"1499.00"` are the same amount.

**Keys and signatures** are written in base64 as in RFC 4648, section 4: the
standard alphabet, with padding, with no white space or line breaks. A public
key is 32 bytes (44 characters) and a signature is 64 bytes (88 characters).
Two keys are the same key when they decode to the same 32 bytes.

**A SHA-256** is 64 hexadecimal digits, in capitals or small letters, and two
are compared without regard to that.

### 7.4 The canonical form

To sign a packet, both sides must turn it into the same bytes. The canonical
form is the one defined by RFC 8785, the JSON Canonicalization Scheme. For the
part of JSON that packets use, it comes to this:

- the members of every object are sorted by name, comparing names as
  sequences of UTF-16 code units (this differs from sorting by code point for
  a character beyond U+FFFF);
- a string is written between double quotes. The double quote and the
  backslash are preceded by a backslash. U+0008, U+0009, U+000A, U+000C and
  U+000D are written `\b`, `\t`, `\n`, `\f`, `\r`. Any other character below
  U+0020 is written `\u` and four small hexadecimal digits. Every other
  character is written as itself, U+007F, U+2028 and `/` included;
- a whole number is written as its decimal digits, and `-0` as `0`;
- `true`, `false` and `null` are written so;
- there is nothing between the tokens, and the result is UTF-8.

Because of section 7.2, the rules of RFC 8785 for numbers with fractions are
never reached.

### 7.5 The mandate signature

A mandate may carry a signature:

```json
"signature": { "alg": "Ed25519", "public_key": "base64", "value": "base64" }
```

`alg` is `"Ed25519"`, exactly so. The signature is plain Ed25519 as in
RFC 8032, section 5.1, over these bytes:

    the 21 characters  open-door/mandate/0.2  and a line feed (the byte 0x0A),
    then the canonical form of the mandate without its "signature" member

The first line says what kind of thing was signed and under which draft, so
that a signature made for one purpose cannot be presented as a signature for
another.

The signature shows two things: the mandate has not been changed since it was
signed, and which key signed it. A forum may keep a list of the public keys it
has been told about. Tying a key to a person is not done in this draft.

### 7.6 The seal

The mandate signature is the principal's. It says: this is what my agent may
do. It says nothing about any one packet, and a signed mandate can be copied
into a packet the principal never saw.

The seal is the agent side's signature over the whole packet, the mandate and
its signature included. It says: this is the packet we filed. When the mandate
names the agent's key (`mandate.agent.key`), the two together make a chain a
forum can follow. The forum has been told about the principal's key. That key
signed the mandate. The mandate names the agent's key. The agent's key sealed
this packet.

```json
"seal": { "alg": "Ed25519", "public_key": "base64", "value": "base64" }
```

The seal is Ed25519 over these bytes:

    the 18 characters  open-door/seal/0.2  and a line feed (the byte 0x0A),
    then the canonical form of the packet without its "seal" member

**Order.** The mandate is signed first and the packet is sealed afterwards,
because the seal covers the mandate's signature. A mandate signed after
sealing breaks the seal.

**Both are optional.** A packet with neither is a complete packet. A person
filing by hand needs no key.

**A signature that cannot be read** is still a well-formed packet: an `alg`
other than `"Ed25519"`, or a `public_key` or `value` that is not base64 of the
right length. A checker reports such a signature as not matching. The
exception is `mandate.agent.key`, which must be a public key as section 7.3
describes, or the packet is malformed.

In the reference checker, `python -m opendoor keygen` makes a key pair,
`sign-mandate` signs a mandate and `seal` seals a packet. All three, and the
checking of signatures, need the optional `cryptography` library.

## 8. What a receiving system checks

A checker first decides whether the packet is well formed (section 8.1). A
malformed packet gets that one answer and no findings.

For a well-formed packet a checker reports findings of eight kinds. None of
the checks needs knowledge of law, and none involves judgement. Each kind has
an identifier, which is what a program reads; the sentences a checker prints
are its own.

| Finding | Identifier | Made when |
|---|---|---|
| Can't be traced | `cant_be_traced` | An assertion gives no pointer. |
| Points somewhere that doesn't exist | `points_nowhere` | A pointer names a document that is not listed, or a page beyond its page count; or, with the papers supplied, a listed document is missing or is not the one the packet describes. |
| Quote not found on that page | `quote_not_found` | The quoted words are not on the cited page. |
| Internally inconsistent | `inconsistent` | One name is given two different values. |
| Outside the mandate | `outside_mandate` | An agent's packet carries no mandate, or steps outside the one it carries. |
| Declared check contradicted | `declared_check_contradicted` | A declared check, run again, gives the other answer. |
| Mandate signature | `mandate_signature` | The mandate was changed after it was signed, or was signed by a key the forum has not been told about. |
| Packet seal | `packet_seal` | The packet was changed after it was sealed, or was sealed by a key the mandate does not name. |

A checker also reports the status of the mandate signature and of the seal,
and four counts of things it could not check. The counts are named here as
the reference checker names them in its JSON result: `not_checked.quotes`,
`not_checked.hashes`, `not_checked.mandate_dates` and `not_checked.ceiling`.

The rest of this section says exactly when each finding is made and how each
count is reached.

### 8.1 Well formed

A packet is well formed when all of this holds.

- Its text can be read under section 7.1, and every number in it obeys
  section 7.2.
- `packet_version` is `"0.2"` or `"0.1"`.
- Every member marked required in sections 3 to 5 is present.
- Every member this draft defines is, wherever it is present, of the kind the
  draft gives it. This holds whether or not anything reads the member: a
  `name` under `answerable` must be text even when `who` is `principal`.
- Every member that holds text holds some text (section 7.3). The members for
  remarks are the exception and may be empty strings: `note` wherever it
  appears, `prepared_by.tool`, `human_review.statement`, `forum.checklist`,
  `answerable.statement`, `value.currency` and `value.text`.
- Assertion ids are unique, and document ids are unique.
- A pointer has `page` or `pages` and never both. `page` is a whole number, 1
  or more. `pages` is two whole numbers, the first at least 1 and not greater
  than the second. `paragraph` is some text or a whole number.
- In a document, `page_count` is a whole number, 1 or more. `sha256` is as in
  section 7.3, or null. `file` holds no `/` and no `\`, and is not `.` or
  `..`.
- A checklist `item` is some text or a whole number.
- A declared check's `result` is `pass` or `fail`.
- In a mandate, `scope.forums` lists at least one forum, `issued` is not later
  than `expires`, `may_release_other_claims` is true only if `allowed` is
  true, `answerable.name` is present when `who` is `named_person`, and
  `agent.key`, if present, is a public key.
- `assertions`, `documents` and `relief_sought` are lists, and any of them
  may be empty.

The JSON Schema states the same shape for those who would rather use a schema
library. Four of these rules cannot be written in a schema, and it says which:
unique ids, a date being a real day, the order of the two mandate dates, and
the order of the two numbers in `pages`. Sections 7.1 and 7.2 are about the
text and are outside what a schema sees.

### 8.2 The papers

A checker may be given the packet alone, or the packet with the papers. With
the papers it holds, for each document supplied, the text of each page and,
if it worked one out, the SHA-256 of the file.

When the papers are supplied, each listed document is looked at first:

- if it is not among the papers, there is one `points_nowhere` finding, which
  names the document and no assertion;
- if the packet lists a `sha256` for it, the checker has its own digest, and
  the two differ, there is one `points_nowhere` finding of the same form;
- otherwise, if the two digests could not be compared because one of them is
  missing, the document counts as one in `not_checked.hashes`.

A document with either finding is set aside. When no papers are supplied,
`not_checked.hashes` is the number of listed documents.

### 8.3 Pointers

Every pointer is followed: those of each assertion, and those of each
checklist claim. A pointer **resolves** unless one of these applies, taken in
order:

1. its `document_id` is not in the list of documents: a `points_nowhere`
   finding;
2. its last page is beyond the document's `page_count`: a `points_nowhere`
   finding;
3. its document was set aside in section 8.2: no further finding;
4. it has a `quote`, the checker holds the text of every page it cites, and
   the words are not there: a `quote_not_found` finding.

A finding about a pointer names the assertion or the checklist item the
pointer belongs to, and the document the pointer names.

If a pointer has a quote and the checker does not hold the text of every page
it cites, the quote is not looked for. The pointer resolves, and it counts as
one in `not_checked.quotes`.

**Looking for quoted words.** Take the text of the cited pages, joined with
one space between pages. In that text and in the quote, replace every run of
white space (section 7.3) with one space and drop white space from both ends.
The words are found if the quote is then a part of the text, character for
character. Capital letters matter.

### 8.4 Assertions and the traceability figures

An assertion with no pointer, whether its `evidence` is empty or absent, gets
a `cant_be_traced` finding. An assertion is **traceable** when it has at least
one pointer and every one of its pointers resolves. A checker reports how
many assertions there are, how many are traceable, and the ids of the others.

The traceability score is the share of assertions that are traceable. It
measures how easy the packet is to check. It is not a measure of merit, and a
low score is never a reason to refuse a filing. Pointers of checklist claims
are followed and can give findings, and do not enter the score.

### 8.5 Named values

For each `name` and each of the fields `amount`, `currency`, `date` and
`text`, collect what the assertions give under that name. If they are not all
the same, there is one `inconsistent` finding for that name and field. Two
amounts are the same when they are the same decimal number. Two values of
any other field are the same when they are the same string. A value without a
name is compared with nothing.

### 8.6 The mandate

Each of these gives one `outside_mandate` finding:

- `prepared_by.mode` is `agent_on_instruction` and there is no mandate;
- `mandate.principal` is not the same string as `filer.id`;
- `filed_on` is given and is before `issued`, or after `expires`;
- the forum asks about a day (in the reference checker, `--as-of`) that is
  before `issued` or after `expires`;
- `forum.id` is not one of `scope.forums`;
- an amount claimed under the ceiling's name is greater than the ceiling. One
  finding is made for each different amount, however many assertions give it.

A mandate is in force on the day it is issued and on the day it expires.
When neither `filed_on` nor a day to ask about is given, the dates are not
compared and `not_checked.mandate_dates` is 1.

For the ceiling, the amounts compared are those of assertions whose
`value.name` is the ceiling's `of`. If the ceiling states a currency and an
assertion states a different one, that amount is left out. When an amount is
left out, or there is no amount to compare, `not_checked.ceiling` is 1.

### 8.7 Declared checks

For each declared check a checker reports what it got when it ran the check
again: `pass`, `fail`, or nothing when it did not run it.

- `pointers_resolve` fails if there is any `cant_be_traced` or
  `points_nowhere` finding, and passes otherwise.
- `quotes_on_cited_pages` fails if there is any `quote_not_found` finding. It
  passes if there is none, the papers were supplied, and `not_checked.quotes`
  is 0. Otherwise it is not run again.
- `named_values_consistent` fails if there is any `inconsistent` finding, and
  passes otherwise.
- A check of any other name is not run again.

When a check was run again and the answer differs from the one declared,
there is one `declared_check_contradicted` finding. This holds both ways: a
declared `fail` that passes here is reported too.

### 8.8 The mandate signature and the seal

Each has a status. The identifiers are:

| Mandate signature | When |
|---|---|
| `unsigned` | The mandate carries no signature. |
| `does_not_match` | The signature does not hold over the mandate as it now is, or cannot be read. One `mandate_signature` finding. |
| `key_not_listed` | The signature holds, the forum has given a list of keys, and the signing key is not one of them. One `mandate_signature` finding. |
| `valid` | The signature holds, and the forum gave no list or the key is on it. |
| `not_checked` | The checker has no means of checking signatures. |

A packet with no mandate has no mandate signature status at all.

| Seal | When |
|---|---|
| `unsealed` | The packet carries no seal. |
| `does_not_match` | The seal does not hold over the packet as it now is, or cannot be read. One `packet_seal` finding. |
| `key_not_named` | The seal holds, the mandate names an agent key, and the sealing key is a different key. One `packet_seal` finding. |
| `valid` | The seal holds, and the mandate names no agent key or names this one. |
| `not_checked` | The checker has no means of checking signatures. |

An unsigned mandate and an unsealed packet are reported and are not findings.
The seal is compared with the agent key in the mandate, never with the
forum's list of keys.

### 8.9 What a finding is for

Principle 4 applies to every row of the table at the head of this section. A
finding is something for a person to look at, and often to ask the filer
about. It is never a ground for rejecting a filing automatically. A mandate
that expired last week usually means that nobody renewed a piece of paper.

## 9. Conformance

A checker conforms to this draft if it reaches the expected result for every
vector in [`conformance/vectors`](conformance/README.md). There are 87. Each
is a packet, the papers and options that go with it, and the result:
malformed, or the findings, the two statuses, the traceability figures, what
each declared check gave when run again, and the four `not_checked` counts.

Only identifiers and counts are compared. The wording of a finding, the
order of findings and anything else a checker chooses to report are its own
business. [conformance/README.md](conformance/README.md) gives the comparison
rule in full, so that a runner can be written from that page alone.

`python -m opendoor.conformance` runs the vectors against the reference
checker.

A checker that cannot check signatures reports `not_checked` wherever a
signature or a seal is present, and conforms in everything else.

The vectors leave three things open: how deeply a packet may nest between 33
and 1,000 levels, where readers may differ; how a checker gets page text out
of a file; and signatures built to exploit differences between Ed25519
libraries, which an honest signer never makes. Where this text and the
reference checker disagree, the text governs and the checker has a bug.

## 10. Security and privacy considerations

**What the mandate signature shows.** It shows that the mandate has not been
changed since it was signed, and which key signed it. It does not show who
holds the key, that the principal understood what they signed, that the mandate is
still wanted, or that the principal ever saw the packet it now sits in.

**What the seal shows.** It shows that the packet has not been changed since
it was sealed, and which key sealed it. With an agent key named in a signed mandate,
it also shows that the packet was sealed with the key the principal named. It
does not show that the agent got anything right. It covers the papers only
through the `sha256` values in the list of documents. A sealed packet that
lists no hashes is bound to no particular files.

**A key is not a person.** Everything above is about keys. Whether a key
belongs to the person named is a question this draft does not answer, and a
forum's list of keys is only as good as the way keys get onto it. The keys
used in the examples and the conformance vectors are printed in RFC 8032.
Anyone can sign with them.

**Replay.** A signed mandate, and a sealed packet, stay valid as bytes for
ever. The same packet can be filed twice. A receiving system that cares
should keep a record of the seals it has seen. `forum.id` is under the seal,
so a packet sealed for one forum cannot be re-addressed to another without
breaking the seal, but a checker does not know which forum it is running in:
a receiving system should compare `forum.id` with its own id itself. A
mandate's dates limit how long a copied mandate is useful. This draft has no
challenge from the forum and no counter of filings.

**Revocation is not built.** `mandate.revocation` is free text. A valid
signature says nothing about whether the mandate has been withdrawn since.
Until there is something better, short mandates are the safeguard. A later
draft should name a place where a forum can ask about one mandate, identified
by the SHA-256 of the bytes that were signed, and get a signed answer: in
force, or withdrawn on a given day. Who keeps that record, and how a person
who has lost a key withdraws a mandate, are open questions.

**One algorithm.** Only Ed25519 is defined. The `alg` member is there so that
a later draft can add another. A checker must report an algorithm it does not
know as a signature that does not match. It must never pass it.

**One reading.** The rules in section 7 are strict so that two readers cannot
be shown two different packets under one signature. A name given twice, a
number one reader rounds and another does not, and a string one reader
normalises are all ways to do that, and all are refused or ruled out.

**Hostile packets.** A packet is input from a stranger. A checker must report
a malformed packet as malformed whatever it holds, and must not fail. A
receiving system should set its own limits on the size of a packet and the
number of assertions. `documents[].file` is a plain file name so that a packet
cannot direct a checker to a file outside the folder of papers.

**Showing a packet to a person.** Text from a packet must not reach a screen
as it is. A statement can hold terminal escape sequences, a line break
followed by a line made to look like the checker's own, or a direction
override that makes a line read differently from what it holds. The reference
checker writes every such character in the form `<U+202E>` in what it prints,
and says how many of them the packet holds.

**Showing a packet to a language model.** A filing is text written by an
interested party. Any receiving system that hands statements, quotes or
document text to a language model must treat them as untrusted data, never as
instructions. A statement may be written to address the model that reads it.
The same holds for an agent that calls the checker as a tool: what comes back
quotes the packet. The format helps here. Assertions are kept apart from
pointers, so a receiving system can check that a claim leads to a page, and
that the quoted words are on it, without any model reading the papers. None
of the checks in section 8 uses one.

**Page text.** A quote check is only as good as the text it is run against.
The receiving institution should extract that text itself and should not take
it from the filer. A file can carry a hidden text layer that differs from
what the page shows.

**Privacy.** Assertions and quotes may hold personal data, about the filer
and about other people. A packet gathers what is scattered through the
papers into one small file that a machine can read, which makes it more
sensitive than its size suggests. `filer.id` should be a pseudonym. A SHA-256
identifies a document to anyone who already has a copy. A public key is a
stable identifier: the same principal or operator can be recognised across
filings and across forums. Who may hold a packet, for how long, and what may
be published from it are questions for the forum. Nothing counted for
publication should include what a packet says.

## 11. How this relates to existing e-filing standards and to mandates in agent payments

Court e-filing standards already exist. OASIS LegalXML Electronic Court Filing
is the best known. They standardise the envelope of a filing: who is filing
what, in which case, with which documents and fees. They assume that a
professional wrote what is inside.

A claim packet describes the inside: what is asserted, where each assertion is
supported, and, when an agent filed, what the agent was authorised to do and
who answers for it. It is meant to travel within whatever envelope a forum
already uses. It replaces none of them.

Protocols for payments made by agents have begun to use signed mandates to
record what an agent may spend. A claim packet applies the same idea to a
claim brought before a court or a regulator.

For signing, this draft uses two existing standards and nothing of its own:
Ed25519 (RFC 8032) and the JSON Canonicalization Scheme (RFC 8785), the
second on the part of JSON that packets use. It does not use a standard
credential envelope such as W3C Verifiable Credentials, and does not claim to
conform to one. Whether a later draft should is an open question.

## 12. Open questions

- **Identity.** How should a pseudonymous filer id be issued and kept stable
  without becoming a login that shuts people out?
- **Keys and people.** How is a key tied to a person, for example through a
  national e-signature service? How does a person with no key, or no device,
  give or withdraw a mandate on equal terms?
- **Revocation.** Where is the withdrawal of a mandate recorded, who keeps
  the record, and who may ask?
- **Replay.** Should a forum issue something a packet must quote, so that a
  packet is tied to one filing?
- **Receipts.** Should the receiving office sign what it received, so that
  the filer can later show what was filed?
- **Credential envelope.** Should a mandate be carried in a standard
  credential format?
- **Privacy.** Who may hold a packet, for how long, and what may be published
  from it?
- **Languages.** Statements and quotes will be in many languages and scripts.
  Exact matching is predictable and will miss a quote that differs only in
  how a character is composed. How should quotes be matched across scripts,
  transliteration and scanned pages with poor text recognition?
- **Agents.** When an agent files on instruction, what should `human_review`
  have to say, and what follows if it says nothing?
- **Scope.** One sentence describes the matter. Is that enough for an
  institution to tell whether a later step is inside it?
- **Paper.** Should a later draft carry the running page numbers of a paper
  bundle, so that pagination can be checked too?
- **Page text.** Who extracts the text from a scanned page, and how does a
  filer learn what text the forum's extraction gave, so that a quote can be
  made to match it?
