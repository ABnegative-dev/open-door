# Changelog

What changed in this repository, newest first. Each entry is dated by the day
the work was committed. The packet format carries its own version in
`packet_version`. The Python package has been at version 0.2.0 since draft 0.2
and has not been released anywhere.

## 2026-12-18: draft 0.2, revised

The packet is still marked `"0.2"`. This revision adds two optional members
and makes the rules exact enough for a second checker to be written from
SPEC.md and the conformance vectors alone.

### Two changes that break something

- **A number with a fraction is refused.** A number in a packet is a whole
  number between -(2^53 - 1) and 2^53 - 1. The rule is about the text: a
  number written with `.`, `e` or `E` is refused, so `5000.0` and `5e3` are
  refused too. An amount with a fraction is written as text, `"1499.50"`. A
  packet that was well formed on 17 December and carries `1499.5` is now
  malformed.
- **A mandate signed under the first text of 0.2 must be signed again.** What
  is signed has changed: it is now the line `open-door/mandate/0.2`, a line
  feed, and the mandate in the RFC 8785 form. An older signature is reported
  as `does_not_match`.

### Added

- The canonical form of RFC 8785 (JSON Canonicalization Scheme), in
  `opendoor/canonical.py`, in place of the stopgap form the first text used.
- The seal: an optional signature by the agent side over the whole packet,
  the signed mandate included. `mandate.agent.key` is an optional member that
  names the key the principal expects the packet to be sealed with. New
  command `seal`. New finding kind `packet_seal`, and a seal status in every
  result: `unsealed`, `valid`, `does_not_match`, `key_not_named` or
  `not_checked`.
- An amount may be written as decimal text. `1499`, `"1499"` and `"1499.00"`
  are the same amount.
- Conformance vectors in `conformance/vectors/`, 91 of them, each a packet
  with the result a checker should reach, and a runner:
  `python -m opendoor.conformance`. `conformance/README.md` says how a result
  is compared, so that a runner can be written in another language.
- A second checker, in JavaScript, in `js/`. It shares no code with the
  reference, has no dependencies, and runs in a browser or in Node 22.
  `node js/conformance.mjs` runs it against the same vectors, and
  `node js/cli.mjs` prints what `validate --json` prints.
- `scripts/fuzz_checkers.py`, which damages the example packets at random,
  signs and seals some of them again, and puts every case to both checkers.
  They must give the same answer and, with `--sentences`, word it the same
  way. This is how the `TypeError` under "Fixed" was found.
- A page that files a small claim in the reader's browser and lets the reader
  interfere with it, in `site/`. It runs the JavaScript checker and is served
  at abnegative-dev.github.io/open-door. `scripts/build_site.py` puts the
  pages together.
- `docs/statistics.md`, a note on the statistics behind a Canary audit: the
  exact bound, the sequential test behind `watch` and the error rates it
  really has, with two figures drawn by `scripts/make_figures.py`.
- `docs/commands.md`, every command in one place, and a diagram of what
  travels with a filing at the top of the README.
- Two examples, M-05 (a packet changed after it was sealed) and M-06 (a packet
  sealed with a key the mandate does not name).
- `pyproject.toml`, so that `pip install -e .` gives the commands `opendoor`
  and `canary`. The extras are `signing`, `schema` and `agent`. The core still
  needs nothing outside the standard library.
- `opendoor mcp-server`, the same server as `python -m opendoor.mcp_server`.
- A test workflow for Python 3.9, 3.11, 3.13 and 3.15, with and without the
  extras, and a second job that runs the JavaScript checker and sets the two
  checkers against each other.
- SPEC.md section 10, security and privacy considerations, and section 9,
  conformance.

### Made exact

- **Reading the JSON text.** UTF-8 without a byte order mark; no member name
  twice in one object; no `NaN` or `Infinity`; no half of a surrogate pair;
  nothing after the object but white space. A reader accepts at least 32
  levels of nesting and refuses more than 1,000. The reference checker
  refuses more than 64.
- **Dates.** Exactly `YYYY-MM-DD` in ASCII digits and a real day, year 0001 to
  9999. `2026-W01-1` was accepted on Python 3.11 and later, and is now
  malformed.
- **White space.** The 25 characters with the Unicode White_Space property,
  defined once in `opendoor/text.py` and used both for matching a quote and
  for deciding whether a member holds some text. No Unicode normalisation and
  no case folding.
- **Named values.** Two amounts are the same when they are the same decimal
  number. Any other named value is the same when its canonical form is the
  same. The comparison used to depend on how Python prints a value.
- **Keys and signatures.** Base64 with the standard alphabet and padding
  (RFC 4648 section 4). Two keys are the same when they decode to the same
  32 bytes. A signature value that is not base64 gives `does_not_match`. It
  does not make the packet malformed.
- **The schema and the checker agree** on every case tried, apart from four
  rules a JSON Schema cannot state, which the schema's description lists.

### Changed

- The examples are signed and sealed with the Ed25519 test keys printed in
  RFC 8032 section 7.1. The example key pair committed on 17 December is
  removed from the tree. It protected nothing, and it remains in the history.
- The result of `validate --json` has a member `well_formed`, a member `seal`,
  and always all four counts under `not_checked`: `quotes`, `hashes`,
  `mandate_dates` and `ceiling`. Before, the last two were present only when
  they were not zero.
- `validate --json` on a malformed packet prints a JSON object with
  `"well_formed": false` and the list of faults, and exits with status 2 as
  before. It used to print plain text.
- `validate()` in Python accepts page text and SHA-256 digests directly
  (`pages=`, `digests=`), so a caller need not have the papers on disk.
- `sign-mandate` takes `--agent-key`, and refuses a private key given there.
  `keygen` takes `--name`.
- A control character, a character that overrides the direction of text, or a
  character that cannot be seen is never printed from a packet. The text
  output writes it as `<U+202E>` and counts how many the packet holds. The
  JSON output writes it as an escape.
- SPEC.md is arranged in twelve sections. It describes `value.text`, which the
  checker already read and the draft did not mention. It calls a mandate
  "expected" for a packet filed by an agent, because a missing mandate is a
  finding and the packet is still well formed.
- README.md is rewritten and much shorter. The tables of commands, the
  results file and the notes on canaries that are packets have moved to
  `docs/commands.md`. It says Python 3.9 or later, the oldest version the
  tests are run on. It said 3.8.
- MANUAL.md says to choose the number of canaries, and how many may be
  missed, before the audit starts. An audit that is extended after a miss
  reports "fewer than 5%" nearly twice as often as it should. It also says
  that `oversight holding` is a smaller claim than the bound.
- `docs/index.html`, the plain page of examples, is set in the same type and
  colours as the page that files a claim. It still loads nothing.

### Fixed

- A list or an object where a word was expected (for example in
  `mandate.answerable.who`) stopped the checker with a `TypeError`. It is now
  reported as a malformed packet. `tests/test_never_crashes.py` puts values of
  the wrong kind at every place in the example packets and checks that the
  checker always answers.
- An optional free-text member that holds something other than text is now
  malformed. So is an `answerable.name` that is empty or is not text where
  `who` is `principal` or `operator`. Both were passed over.
- A `sha256` followed by a line feed was accepted, because the pattern was
  matched with `$`. Patterns are now matched whole.
- A fault message that quoted half of a surrogate pair stopped
  `validate --json` with a `UnicodeEncodeError`.
- The schema allowed an empty `paragraph` or checklist `item`, a `file` named
  `..` or made of white space, and `may_release_other_claims: true` where
  settling is not allowed. The checker refused all of these already, and the
  schema now refuses them too.

## 2026-12-17: draft 0.2

- The mandate: what the agent was authorised to do, by whom, for which forum
  and matter, up to what amount, between which days, and who answers for
  errors. New finding kind `outside_mandate`.
- Declared checks: the checks the preparer says it ran. The checker runs three
  of them again and reports a different answer under
  `declared_check_contradicted`.
- Optional Ed25519 signatures on mandates, with the commands `keygen` and
  `sign-mandate`, and `--trusted-keys` on `validate`.
- A JSON Schema for the packet, `schema/claim-packet-0.2.schema.json`.
- An experimental server that offers the checks to an agent over the Model
  Context Protocol.
- Mandate examples M-01 to M-04, and the twelve sample packets rebuilt at 0.2.
- A static page, `docs/index.html`, built by `scripts/build_demo.py` from the
  example packets and the checker's own output.

## 2026-12-17: draft 0.1

- SPEC.md, the first draft of the claim packet: assertions, pointers to a
  document and a page, and the list of documents.
- The `opendoor` package, with the commands `validate`, `summary` and
  `make-packet`, and four kinds of finding: `cant_be_traced`,
  `points_nowhere`, `quote_not_found` and `inconsistent`.
- The twelve CheckSlip sample bundles as packets, with what `validate` reports
  for each.
- The project is retitled Open Door. `canary plan --packets` lets a Canary
  plan refer to packets.

## 2026-12-17: Canary and CheckSlip

- The `canary` package: `plan`, `record`, `report`, `howmany` and `watch`.
  Plans are drawn from a seed, the bound on the miss rate is the exact
  Clopper-Pearson bound, and `watch` uses a sequential test.
- The CheckSlip sample: twelve synthetic filings for a fictional court, eight
  with one planted defect each, a checklist and an answer key.
- A worked example in `examples/`, MANUAL.md in draft, and the README.
