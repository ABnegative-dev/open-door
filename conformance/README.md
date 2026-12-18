# Conformance vectors

This folder holds 91 small test cases for a program that checks claim packets.
Each one is a packet, the papers and options that go with it, and the result a
conforming checker must reach. They cover the places where two careful readers
of [SPEC.md](../SPEC.md) could otherwise build checkers that disagree: what
counts as white space, how a number may be written, what a date is, how keys
are compared, what exactly is signed.

A checker written in any language conforms to draft 0.2 if it reaches the
expected result for every vector. This page says what is in a vector and
exactly what is compared, so that a runner can be written from this page alone.

Everything here is invented. The matter is always the same one: a subscriber
was charged Rs. 1,499 twice and asks for the second charge back. The signing
keys are the test keys printed in RFC 8032, section 7.1, which anyone can read
there and which protect nothing.

## Running them against the reference checker

```
python -m opendoor.conformance                 # the vectors in conformance/vectors
python -m opendoor.conformance DIR --verbose   # another folder, naming every vector
```

The exit status is 0 when no vector differs, 1 when one does, and 2 when there
is nothing to run. Sixteen vectors need an Ed25519 signature checked. Without
the optional `cryptography` library the reference checker skips those and says
so.

## What is in a vector

A vector is one JSON file, written in ASCII, so that a character such as
U+00A0 can be seen in the file as `\u00a0`. Its top-level members are:

| Member | Present | Meaning |
|---|---|---|
| `name` | always | The file name without `.json`. |
| `description` | always | What the vector shows, in a sentence or two. Never compared. |
| `packet` | one of the two | The packet, as a JSON object. |
| `packet_text` | one of the two | The packet as JSON text, in a string. See below. |
| `documents` | sometimes | The papers: an object from document id to an array of strings, one string for each page, in order. |
| `digests` | sometimes | An object from document id to the SHA-256, in hexadecimal, that the receiving system worked out for the file it holds. |
| `options` | sometimes | `as_of`, a day written YYYY-MM-DD, and `trusted_keys`, an array of public keys in base64. |
| `signed_text` | sometimes | For information. See below. |
| `expected` | always | The result. See "What is compared". |

**`packet_text`.** Some rules are about how the packet is written, and they
cannot be shown with a packet that has already been parsed. A JSON reader in
most languages cannot tell `5000.0` from `5000` afterwards, and it has already
decided what to do with a name given twice. Where the point of a vector is the
text (a number with a fraction or an exponent, a whole number beyond the
limits, half of a surrogate pair, a repeated name, a byte order mark, deep
nesting), the vector carries the packet as text in `packet_text`, and the
runner must read that text itself under the rules of SPEC.md, section 7. The
text is what a packet file would hold after it is decoded from UTF-8, so a
byte order mark appears as U+FEFF at its start. Every other vector uses
`packet`.

**`documents`.** When this member is present, the papers have been supplied,
and a document in the packet's list that is missing from it was not supplied.
When it is absent, no papers were supplied at all. A vector never needs a file
read from disk. The page text is given as it is, with no form feeds to split.

**`digests`.** The vectors carry no files, so there is nothing to hash. Where
a vector is about hashes, it gives the digest the receiving system would have
computed. A document is compared when the packet lists a `sha256` for it and
this member gives a digest for it. Hexadecimal digits compare without regard
to case.

**`options.trusted_keys`** is the forum's list of keys it accepts for signed
mandates. When the member is absent the forum has given no list, which is
different from giving an empty one.

**`signed_text`** has two members, `mandate` and `seal`. Each is the exact
text the signature was made over: the context line, a line feed, and the
canonical form (SPEC.md, section 7). The bytes signed are this text in UTF-8.
It is there so that an implementer can check a canonical form without first
getting a signature library to work. A runner may compare it with the text its
own checker would sign.

A vector gives everything its packet needs. Nothing is read from
`examples/keys` or from anywhere else.

## What is compared

Only identifiers and counts are compared. Sentences never are, so a checker is
free to word its findings in its own way and in any language.

**A malformed packet.** `expected` is `{"well_formed": false}` and nothing
else. The checker must report the packet as malformed. It must not fail, and
its reasons are not compared.

**A well-formed packet.** `expected` has these members, and a runner compares
each of them with what its checker reports:

| Member | Compared as |
|---|---|
| `well_formed` | `true`. |
| `assertions` | The number of assertions in the packet. |
| `traceable` | The number of assertions whose every pointer resolves. |
| `untraceable` | The ids of the other assertions, as a set. Sort both lists before comparing. |
| `findings` | See below. |
| `mandate_signature` | Its `status`, or `null` when the packet has no mandate. |
| `seal` | Its `status`. |
| `declared_checks` | For each declared check, in the packet's order: `check`, the name declared, and `rerun`, which is `"pass"`, `"fail"` or `null` when the check was not run again. |
| `not_checked` | Four counts: `quotes`, `hashes`, `mandate_dates`, `ceiling`. A count that a checker leaves out is 0. |

**Findings** are compared without regard to order. Turn each finding into the
list `[kind, assertion, checklist_item, document_id]`, using `null` where a
finding does not name an assertion, a checklist item or a document. Sort the
expected lists and the reported lists in the same way, for example by their
JSON text, and compare. Two findings that give the same list are two findings:
the comparison is of how many there are of each, and a vector may expect the
same list twice.

Nothing else is compared. A checker may report more than this (the reference
checker also reports a traceability figure, a sentence for every finding, and
who declared each check), and a runner ignores it.

## The identifiers

**Kinds of finding.** The columns say what each finding names.

| `kind` | `assertion` | `checklist_item` | `document_id` |
|---|---|---|---|
| `cant_be_traced` | the assertion that gives no pointer | `null` | `null` |
| `points_nowhere`, about a pointer | the assertion the pointer belongs to, or `null` | the checklist item it belongs to, or `null` | the document the pointer names |
| `points_nowhere`, about a document that was not supplied or is not the one listed | `null` | `null` | the document |
| `quote_not_found` | as for a pointer | as for a pointer | the document the pointer names |
| `inconsistent` | `null` | `null` | `null` |
| `outside_mandate` | `null` | `null` | `null` |
| `declared_check_contradicted` | `null` | `null` | `null` |
| `mandate_signature` | `null` | `null` | `null` |
| `packet_seal` | `null` | `null` | `null` |

A checklist item is written in a finding as the packet wrote it, a number or
text.

**Status of the mandate signature:** `unsigned`, `valid`, `does_not_match`,
`key_not_listed`, `not_checked`. The statuses `does_not_match` and
`key_not_listed` each come with one finding of kind `mandate_signature`.

**Status of the seal:** `unsealed`, `valid`, `does_not_match`,
`key_not_named`, `not_checked`. The statuses `does_not_match` and
`key_not_named` each come with one finding of kind `packet_seal`.

`not_checked` is what a checker reports when it has no means of checking
signatures. No vector expects it. A runner for such a checker skips the
vectors that expect `valid`, `does_not_match`, `key_not_listed` or
`key_not_named`.

**Declared checks that can be run again:** `pointers_resolve`,
`quotes_on_cited_pages`, `named_values_consistent`. Any other name has a
`rerun` of `null`.

SPEC.md, section 8, says when each finding is made and how each count is
reached.

## The vectors

| Files | How many | What they pin down |
|---|---|---|
| `trace-*` | 11 | Following pointers: no pointer, a document that is not listed, a page beyond the count, checklist pointers, papers that are missing or are not the ones listed. |
| `quote-*` | 9 | Looking for quoted words: line breaks, which characters are white space, exact matching, quotes across pages. |
| `value-*` | 4 | When two values under one name are the same. |
| `mandate-*` | 13 | The mandate: principal, forum, the first and last day, the ceiling. |
| `declared-*` | 6 | Declared checks run again, and checks this draft does not define, whatever they are called. |
| `signed-*` | 13 | The mandate signature and the seal: every status, keys compared as bytes, members a reader does not know, members whose names a programming language treats specially. |
| `canonical-*` | 3 | The canonical form: order of members, how strings are written, whole numbers at the limits. Each has `signed_text`. |
| `date-*` | 4 | What a date is. |
| `number-*` | 6 | Numbers refused because of how they are written. All use `packet_text`. |
| `json-*` | 10 | Reading the JSON text: repeated names, a byte order mark, nesting. All use `packet_text`. |
| `shape-*` | 12 | The shape of a packet: required members, what counts as some text, members a reader does not know, a value of the wrong kind where a word belongs. |

## What the vectors do not cover

- Files. Reading a PDF, extracting its text, and splitting a text file into
  pages at form feeds are things the reference checker's command line does.
  They are not part of the format.
- Bytes that are not UTF-8. A vector holds its packet as a JSON value or as a
  string, so a file in another encoding cannot be shown.
- Nesting between 33 and 1,000 levels, where the draft lets readers differ.
- Signatures made to exploit differences between Ed25519 libraries, such as a
  signature whose second half is not reduced. An honest signer never makes
  one.
- The sentences a checker prints.

## Rebuilding them

```
python scripts/build_conformance.py
```

writes every file in `vectors/` again. The expected results are written by
hand in that script, from SPEC.md. They are not copied from the reference
checker's output. The tests then require two things: that the files in this
folder are what the script writes, and that the reference checker agrees with
every one of them.
