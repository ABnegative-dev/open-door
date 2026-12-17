# Open Door claim packet, draft 0.2

*A working draft, December 2026. Expect it to change. Comments are the point.*

*New in 0.2: the mandate and its optional signature, declared checks,
`filed_on`. A 0.1 packet is still read. The shape of a packet is also given as
a JSON Schema in [`schema/claim-packet-0.2.schema.json`](schema/claim-packet-0.2.schema.json).*

## What a packet is

A claim packet is a small JSON document that travels with a filing: a
complaint to a regulator, a petition, an appeal. It lists what the filer
asserts, and for each assertion it says exactly where in the filed papers the
support is to be found: which document, which page, and if the filer wishes,
which words.

It exists so that whoever receives the filing, a clerk or a program, can go
straight to the page instead of hunting for it. It makes a claim cheap to
check. It does not check it.

When the filing is made by an AI agent for a person, the packet carries four
things in a form a machine can read:

1. **the authority the agent was given** (the `mandate`);
2. **the evidence for each assertion** (the pointers);
3. **the checks the filer's side says it ran** (`checks_declared`);
4. **who answers if the packet is wrong** (`mandate.answerable`).

A person filing for themselves needs only the second.

## Design principles

1. **Any vendor or no vendor.** The format is open and plain. Any software may
   write or read it, and nothing in it names or favours a product.
2. **A person filing by hand can produce one.** Every field can be filled in
   from the papers with a pen, a form or a text editor. Nothing requires an
   account, a subscription or an AI system.
3. **It makes claims cheap to check; it does not decide them.** A packet whose
   pointers all resolve may still be wrong, late or in the wrong place. A
   packet with broken pointers may describe a perfectly good claim.
4. **An aid, not a gate.** A receiving institution must never reject, delay or
   deprioritise a filing merely because it has no packet, or an imperfect one.
   The filing is the papers. The packet is a convenience laid on top of them.
5. **Disclosure of AI assistance is recorded, never used to penalise.** The
   packet says how it was prepared so that institutions can learn what is
   arriving at their door. It is not a ground for objection, a risk score or
   a reason to look harder at one filer than another.

## The fields

```json
{
  "packet_version": "0.2",
  "filed_on":     "2026-11-09",
  "filer":        { "id": "filer-7f3a", "jurisdiction": "Navapura" },
  "prepared_by":  { "mode": "agent_on_instruction", "tool": "optional free text" },
  "human_review": { "reviewed": true,
                    "statement": "I have read this and it is true to the best of my knowledge" },
  "mandate":      { "see": "The mandate, below" },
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
  ]
}
```

| Field | Required | Meaning |
|---|---|---|
| `packet_version` | yes | `"0.2"` for this draft. |
| `filed_on` | no | The day the packet was filed, written YYYY-MM-DD. |
| `filer` | yes | Who the claim is for. `id` is a pseudonym chosen by the filer or given by the forum; `jurisdiction` is where the filer is. No name, address or other personal data is required by this draft. |
| `prepared_by` | yes | `mode` is one of `person`, `person_with_ai_assistance`, `agent_on_instruction`. `tool` is optional free text. |
| `human_review` | yes | `reviewed` is true or false: has the person the claim is for read the packet? `statement` is optional, in their own words or the forum's. |
| `mandate` | when an agent filed | Required when `prepared_by.mode` is `agent_on_instruction`; optional otherwise. See below. |
| `forum` | yes | `id` of the court, tribunal or regulator, and `case_type`. Both are the forum's own labels. An optional `checklist` names the scrutiny checklist the claims below answer. |
| `relief_sought` | yes | A list of plain sentences, one for each thing asked for. |
| `assertions` | yes | See below. |
| `documents` | yes | The manifest: every document filed. `id`, `title` and `page_count` are required. `sha256` is the SHA-256 of the file; a person filing on paper leaves it out and the receiving office may add it when it scans the papers. `file` is the file's name, if it is not the same as the `id`. |
| `checklist_claims` | no | The filer's own answers to the forum's scrutiny checklist: `item`, `answer` (the forum's words, such as `in_order` or `not_applicable`), an optional `note`, and optional `evidence` pointers. They are claims by the filer, not findings. |
| `checks_declared` | no | Checks the preparer says it ran before filing. See below. |

A free-text `note` may be added at the top level. Readers ignore fields they
do not know.

### Assertions

Each assertion has:

- `id`, unique within the packet;
- `statement`, in plain language: one thing that could be right or wrong;
- `type`: `fact`, `date`, `amount`, `legal_ground` or `procedural`;
- `value`, optional: `{ "name", "amount", "currency" }` for an amount,
  `{ "name", "date" }` (written YYYY-MM-DD) for a date. The `name` is a short
  label chosen by the filer. Wherever the same name appears it must carry the
  same value;
- `evidence`: one or more pointers.

A pointer is `{ "document_id", "page" }` or `{ "document_id", "pages": [first, last] }`,
with an optional `paragraph` and an optional `quote`. Pages are counted from 1
within the document. A `quote` is a short excerpt copied from the cited page.

## The mandate

A mandate is a power of attorney for an agent. It says what the agent may do
for the person, and it can be filled in by hand.

```json
"mandate": {
  "principal": "filer-7f3a",
  "agent":     { "name": "free text", "operator": "who runs the agent" },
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
| `agent` | `name` of the agent, in free text, and its `operator`: the person or body that runs it. |
| `scope` | What the agent may claim: the `forums` (one or more forum ids), the `respondent`, and the `matter` in one plain sentence. `ceiling` is optional (see below). |
| `may_settle` | `allowed` is true or false. When true, an optional `floor` is the least the agent may accept, and `may_release_other_claims` says whether the agent may release or close any claim other than this one. It is false unless stated. |
| `issued`, `expires` | The days the mandate starts and ends, written YYYY-MM-DD. |
| `revocation` | How the institution can find out whether the mandate has been withdrawn. |
| `answerable` | Who answers if the packet is wrong: `who` is `principal`, `operator` or `named_person` (then with a `name`). An optional `statement` in their words. |

**The ceiling.** A ceiling limits one named amount. `of` is the `value.name`
of the assertion that states the amount claimed. The validator compares every
assertion carrying that name with the ceiling. It does not add amounts up,
convert currencies or work out interest. If no assertion carries the name, the
ceiling is reported as not compared.

**An example.** A subscriber is charged Rs. 1,499 twice. She tells her agent
to recover the second charge and to concede nothing else. The mandate above
says so: one respondent, one matter, a ceiling of Rs. 1,499, settlement
allowed at the full amount, and no authority to release any other claim. The
merchant replies with an offer: the refund, if she closes every other
complaint she has open. That offer asks the agent to release other claims.
It is outside the mandate, so the agent cannot accept it. It goes back to her.
The institution, the merchant and the agent can all read the same line and
reach the same answer.

### Signing a mandate (optional)

A mandate may carry a signature:

```json
"signature": { "alg": "Ed25519", "public_key": "base64", "value": "base64",
               "signed": "mandate-without-signature, canonical JSON" }
```

The bytes signed are the mandate without its `signature`, written as UTF-8
JSON with keys sorted and no spaces between tokens. `python -m opendoor keygen`
makes a key pair and `sign-mandate` applies it. Keys are text files holding
the raw key in base64. Signing and checking need the `cryptography` library;
nothing else in the package does.

`validate` reports one of: **valid**; **does not match** (the mandate was
changed after it was signed); **unsigned**; **not checked** (the library is
missing). A forum may give `validate` a list of the public keys it accepts
(`--trusted-keys`); a good signature by any other key is reported as "signed
by a key this forum has not been told about".

A signature shows two things: the mandate has not been altered since it was
signed, and which key signed it. It does not show who holds the key. Binding
a key to a person, for example through a national e-signature service, is
not done. It is work for the coming year.

The canonical form above is a stopgap. A later draft should adopt the JSON
Canonicalization Scheme (RFC 8785) and a standard credential envelope such as
W3C Verifiable Credentials. This draft does not claim to conform to either.

## Declared checks

`checks_declared` lists checks the preparer says it ran before filing:
`{ "check": name, "result": "pass" or "fail", "by": who ran it }`.

They are declarations, not findings. Three of them the validator can run
again itself: `pointers_resolve`, `quotes_on_cited_pages` and
`named_values_consistent`. If it gets a different answer, it says so. Any
other name is listed as "declared, not re-run".

## What a reader can check without understanding the claim

These are the checks `python -m opendoor validate` makes. They need no
knowledge of law and no judgement.

| Finding | Meaning |
|---|---|
| Can't be traced | An assertion gives no pointer. |
| Points somewhere that doesn't exist | A pointer names a document that is not in the manifest or a page beyond its page count; or, with the papers to hand, a listed file is missing or its hash differs. |
| Quote not found on that page | The quoted words are not on the cited page. The match is exact apart from spacing and line breaks. Page text is read from a `.txt` file with pages separated by form feeds, which is what `pdftotext` writes. |
| Internally inconsistent | One named amount or date is given two different values. |
| Outside the mandate | An agent-filed packet carries no mandate; or the principal is not the filer; or the packet was filed before `issued` or after `expires` (also tested for any day given with `--as-of`); or the forum is not in `scope.forums`; or a named amount is above the ceiling. |
| Declared check contradicted | The packet declares a check passed (or failed), and the same check run here gives the other answer. |
| Mandate signature | The mandate was changed after it was signed, or was signed by a key the forum has not been told about. An unsigned mandate is reported as unsigned and is not a finding. |

The **traceability score** is the share of assertions whose every pointer
resolves. It measures how easy the packet is to check. It is not a measure of
merit, and a low score is never a reason to refuse a filing.

Principle 4 applies to every row of the table. A finding is something for a
person to look at, and often to ask the filer about. It is never a ground for
rejecting a filing automatically. A mandate that expired last week usually
means that nobody renewed a piece of paper.

## How this differs from existing e-filing standards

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

## What this draft does not do

- It does not say whether any assertion is true, or whether the cited page
  really supports it. A quote can be found on the page and still prove nothing.
- It does not apply any forum's rules: time limits, fees, jurisdiction, form.
- It does not see what is not written down: a missing signature, an unattested
  affidavit, a page that is blank.
- It does not identify the filer, authenticate anyone or prevent a false
  packet being filed.
- It does not establish that a mandate is genuine, that the principal
  understood it, or that it has not been revoked. It compares the packet with
  the mandate the packet carries. A valid signature shows which key signed,
  not whose key it is.
- It does not make anyone liable. `answerable` records who says they answer
  for errors. What follows from that is for the law of the place.
- It does not detect whether AI was used. It records what the filer says.
- It does not replace the papers. Where the packet and the papers differ, the
  papers govern.

## Open questions

- **Identity.** How should a pseudonymous filer id be issued and kept stable
  without becoming a login that shuts people out?
- **Signatures.** Should the packet be signed, by whom, and how does a person
  with no digital signature take part on equal terms?
- **Privacy.** Assertions and quotes may contain personal data. Who may hold a
  packet, for how long, and what may be published from it?
- **Languages.** Statements and quotes will be in many languages and scripts.
  How are quotes matched across scripts, transliteration and scanned pages
  with poor text recognition?
- **Agents.** When an agent files on instruction, what should `human_review`
  have to say, and what follows if it says nothing?
- **Mandates.** How is a key tied to a person, where is revocation recorded,
  and how does a person without a device give or withdraw a mandate?
- **Scope.** One sentence describes the matter. Is that enough for an
  institution to tell whether a later step is inside it?
- **Paper.** Should a later draft carry the running page numbers of a paper
  bundle, so that pagination can be checked too?
- **Who extracts the text?** A quote check is only as good as the page text.
  The receiving institution should produce that text itself and not take it
  from the filer.
