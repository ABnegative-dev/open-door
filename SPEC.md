# Open Door claim packet, draft 0.1

*A working draft, December 2026. Expect it to change. Comments are the point.*

## What a packet is

A claim packet is a small JSON document that travels with a filing: a
complaint to a regulator, a petition, an appeal. It lists what the filer
asserts, and for each assertion it says exactly where in the filed papers the
support is to be found: which document, which page, and if the filer wishes,
which words.

It exists so that whoever receives the filing, a clerk or a program, can go
straight to the page instead of hunting for it. It makes a claim cheap to
check. It does not check it.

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
  "packet_version": "0.1",
  "filer":        { "id": "filer-7f3a", "jurisdiction": "Navapura" },
  "prepared_by":  { "mode": "person_with_ai_assistance", "tool": "optional free text" },
  "human_review": { "reviewed": true,
                    "statement": "I have read this and it is true to the best of my knowledge" },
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
  ]
}
```

| Field | Required | Meaning |
|---|---|---|
| `packet_version` | yes | `"0.1"` for this draft. |
| `filer` | yes | Who the claim is for. `id` is a pseudonym chosen by the filer or given by the forum; `jurisdiction` is where the filer is. No name, address or other personal data is required by this draft. |
| `prepared_by` | yes | `mode` is one of `person`, `person_with_ai_assistance`, `agent_on_instruction`. `tool` is optional free text. |
| `human_review` | yes | `reviewed` is true or false: has the person the claim is for read the packet? `statement` is optional, in their own words or the forum's. |
| `forum` | yes | `id` of the court, tribunal or regulator, and `case_type`. Both are the forum's own labels. An optional `checklist` names the scrutiny checklist the claims below answer. |
| `relief_sought` | yes | A list of plain sentences, one for each thing asked for. |
| `assertions` | yes | See below. |
| `documents` | yes | The manifest: every document filed. `id`, `title` and `page_count` are required. `sha256` is the SHA-256 of the file; a person filing on paper leaves it out and the receiving office may add it when it scans the papers. `file` is the file's name, if it is not the same as the `id`. |
| `checklist_claims` | no | The filer's own answers to the forum's scrutiny checklist: `item`, `answer` (the forum's words, such as `in_order` or `not_applicable`), an optional `note`, and optional `evidence` pointers. They are claims by the filer, not findings. |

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

## What a reader can check without understanding the claim

These are the checks `python -m opendoor validate` makes. They need no
knowledge of law and no judgement.

| Finding | Meaning |
|---|---|
| Can't be traced | An assertion gives no pointer. |
| Points somewhere that doesn't exist | A pointer names a document that is not in the manifest or a page beyond its page count; or, with the papers to hand, a listed file is missing or its hash differs. |
| Quote not found on that page | The quoted words are not on the cited page. The match is exact apart from spacing and line breaks. Page text is read from a `.txt` file with pages separated by form feeds, which is what `pdftotext` writes. |
| Internally inconsistent | One named amount or date is given two different values. |

The **traceability score** is the share of assertions whose every pointer
resolves. It measures how easy the packet is to check. It is not a measure of
merit, and a low score is never a reason to refuse a filing.

## What this draft does not do

- It does not say whether any assertion is true, or whether the cited page
  really supports it. A quote can be found on the page and still prove nothing.
- It does not apply any forum's rules: time limits, fees, jurisdiction, form.
- It does not see what is not written down: a missing signature, an unattested
  affidavit, a page that is blank.
- It does not identify the filer, authenticate anyone or prevent a false
  packet being filed.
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
- **Paper.** Should a later draft carry the running page numbers of a paper
  bundle, so that pagination can be checked too?
- **Who extracts the text?** A quote check is only as good as the page text.
  The receiving institution should produce that text itself and not take it
  from the filer.
