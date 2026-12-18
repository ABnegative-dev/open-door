# Open Door

An open protocol for claims filed by AI agents. It sets out what an agent
hands over with a claim, so that the court or regulator receiving it can check
the filing cheaply, and can keep its door open when machine-made claims start
to arrive in volume.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/packet-flow-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/figures/packet-flow-light.svg">
  <img src="docs/figures/packet-flow-light.svg" width="880" alt="A person signs a mandate. Their agent puts it in a claim packet, points every assertion at a page, and seals the packet. The receiving counter checks the signature, the seal, each pointer and the limits of the mandate, and lists what it finds for an officer.">
</picture>

**[File a claim in your browser.](https://abnegative-dev.github.io/open-door/)**
The page files a small claim in front of you and lets you interfere with it:
raise the amount past what the person authorised, quote words that are not in
the bank statement, change the packet after it was sealed. The checker runs in
the page and shows what a registry officer would be told.

**Status:** working draft 0.2, December 2026. Two implementations that share
no code agree on 91 conformance vectors. No court or regulator has used it
yet.

## The problem

Soon many people will have an AI agent that can write and file a complaint or
a court claim for them. An institution that receives far more claims than
before, many of them machine-made, will be tempted to answer with friction:
logins, fees, fraud flags. Friction of that kind falls hardest on the ordinary
person filing by hand.

Open Door takes the other course. Every claim arrives with what is needed to
check it cheaply, and the institution keeps measuring whether its checking
still works. There are three parts.

| Part | What it is | Where it stands |
|---|---|---|
| **Claim packet** | An open format that travels with a filing and says what it asserts, where each assertion is supported, and what the agent was authorised to do. [SPEC.md](SPEC.md) | Draft 0.2, two checkers, 91 vectors |
| **Canary** | Planted test filings with known defects, to measure whether review, by people or by software, still catches errors. [MANUAL.md](MANUAL.md) | Working prototype |
| **Observatory** | A public record of how many machine-made claims institutions receive and what becomes of them. | Planned; nothing built |

All of it is for the institution to run itself, with any vendor's AI system or
with none.

## What travels with a filing

A claim packet is a JSON document that goes with the filing. It holds four
things.

- **Assertions.** Each thing the claim says, one at a time, with a pointer to
  the document and page that supports it and, if the filer wishes, the words
  relied on.
- **A mandate**, when an agent files. It is a power of attorney for an agent,
  and it can be filled in by hand: who gave the authority, to which agent, for
  which matter and forum, up to what amount, from when to when, whether the
  agent may settle, and who answers if the packet is wrong. The person may
  sign it.
- **Declared checks.** What the filer's side says it checked before filing,
  and with what result.
- **A seal.** The signature of the agent's operator over the whole packet, the
  signed mandate included. Any later change breaks it.

Signatures are Ed25519 over the RFC 8785 canonical form of what is signed,
with a line of context in front, so that a signed mandate can never be passed
off as a seal. [SPEC.md](SPEC.md) is the full draft. Its first six sections
are for anyone who files or receives a packet, and the rest are for people who
write a checker.

## What the receiving side learns

A supplier tells its agent to recover an unpaid invoice of Rs. 3,57,000. The
agent files a claim for Rs. 3,75,000, cites the invoice for that figure, and
declares that it checked its own quotes. This is `examples/packets/M-03`. Like
every example here, it is invented.

```
$ opendoor validate examples/packets/M-03/packet.json --docs examples/packets/M-03/docs

Traceability: 8 of 9 assertions can be followed to the page they cite (89%).

Quote not found on that page: 1
  - Assertion a2 cites page 1 of 'annexure-a' (Annexure A) for the words "Rs. 3,75,000". Those words are not there.

Outside the mandate: 1
  - The packet claims 375,000 INR as 'invoice_amount' (in a2, a6). The mandate allows no more than 357,000 INR.

Declared check contradicted: 1
  - The packet declares that the check 'quotes_on_cited_pages' was run by agent with the result 'pass'. Run again here, the result is 'fail' (1 finding above).

Mandate signature: valid
  - The mandate has not been changed since it was signed with the key 11qYAYKxCrfV... This does not show who holds that key.

Packet seal: valid
  - The packet has not been changed since it was sealed with the key PUAXw+hDiVqS..., the agent key the mandate names. This does not show who holds that key.
```

The checker has not decided who is owed what. It has told a registry officer
which page to open, that the agent claimed more than it was authorised to, and
that the agent's account of its own checking does not hold. None of this turns
the filing away. A finding is something for a person to look at.

There are eight kinds of finding: an assertion with no pointer; a pointer to a
document or page that does not exist; quoted words that are not on the cited
page; one named amount or date given two values; a step outside the mandate; a
declared check that fails when it is run again; a mandate changed after it was
signed; and a packet changed after it was sealed, or sealed with a key the
mandate does not name.

What structure cannot see matters as much. On the twelve CheckSlip sample
bundles the checker reports two of the eight planted defects. A short court
fee, a late appeal, the wrong bench, an unattested affidavit, an unsigned
vakalatnama and broken page numbering still need a person, or the
institution's own rules. Whether that review still works is the question
Canary answers.

## Two checkers, one set of vectors

A format with one implementation is described by that implementation's
accidents. So there are two.

- [`opendoor/`](opendoor) is the reference checker, in Python, on the standard
  library alone.
- [`js/`](js/README.md) is a second checker, in JavaScript, which shares no
  code with the first. It runs in a browser, and it is what the page above
  runs.
- [`conformance/`](conformance/README.md) holds 91 vectors. Each is a packet,
  the papers that go with it, and the result a conforming checker must reach.
  The page beside them says exactly what is compared, in enough detail to
  write a runner for a third checker from that page alone.
- `scripts/fuzz_checkers.py` damages the example packets at random, signs and
  seals some of them again, and puts every case to both checkers. They must
  give the same answer to every case, say the same thing about every
  well-formed packet word for word, and never crash.

Writing the second checker found six places where the draft had left a
decision to the programming language, among them what counts as white space,
what counts as a date and how forgiving base64 may be. It also found a
malformed mandate that crashed the reference. Each is now a rule in the
specification, with a vector. [js/README.md](js/README.md) has the list.

A packet is written by one side of a dispute and read on someone else's
screen, so neither checker prints anything from a packet that a terminal would
act on. Control characters and direction overrides are written out, in the
form `<U+202E>`.

## Canary: does review still catch anything?

When software starts checking filings, the people who review its work tend to
agree with it more and look less. Nobody sees this happen, because a mistake
that is missed leaves no trace.

Canary makes it visible. The registry slips a small number of dummy filings,
each with a known defect, into its ordinary review queue at positions drawn at
random. Reviewers do not know which files they are. Every dummy is taken out
again before it can reach a judge, and the count of those caught becomes one
sentence:

> With 95% confidence, reviewers miss fewer than 47.07% of defects of this kind.

That is the headline of the worked example in [`examples/`](examples), where
reviewers caught seven of eight. Seven of eight sounds good. The bound says
that eight canaries prove very little, which is the reason for having a bound.
It takes 59 canaries, all of them caught, to support "fewer than 5%".

The reviewer under audit can be a person, an AI system, or a person working
behind one. [MANUAL.md](MANUAL.md) is written for a registrar.
[docs/statistics.md](docs/statistics.md) gives the arithmetic: the exact
binomial bound, why the plan has to be fixed before the audit starts, and the
sequential test behind `canary watch`, with the error rates it really has.

CheckSlip ([`checkslip/`](checkslip)) is the companion test set: synthetic
filings with planted defects and an answer key. A sample of twelve is
included.

## Try it

```
python -m pip install -e ".[signing]"
opendoor validate examples/packets/M-03/packet.json --docs examples/packets/M-03/docs
opendoor summary examples/packets/M-03/packet.json
canary howmany --target-miss-rate 0.05 --confidence 0.95

node js/cli.mjs examples/packets/M-05/packet.json --docs examples/packets/M-05/docs
```

The Python needs version 3.9 or later and nothing else. The `signing` extra
adds the `cryptography` library, which is needed only to sign, seal and check
signatures. The JavaScript needs Node 22 and has nothing to install.
[docs/commands.md](docs/commands.md) lists every command, including the
experimental tools that let an agent check its own packet before it files. To
read the examples without running anything, open
[docs/index.html](docs/index.html).

The tests:

```
python -m unittest
python -m opendoor.conformance
node js/conformance.mjs
python scripts/fuzz_checkers.py --sentences
```

## In this repository

| Where | What |
|---|---|
| [SPEC.md](SPEC.md) | The claim packet, draft 0.2. |
| [`schema/`](schema) | The shape of a packet as a JSON Schema, for anyone who would rather check packets with their own tools. |
| [`opendoor/`](opendoor) | The reference checker and its command line. |
| [`js/`](js/README.md) | The second checker. |
| [`conformance/`](conformance/README.md) | The vectors both must agree on. |
| [`site/`](site) | The page that files a claim in the reader's browser. |
| [`canary/`](canary), [MANUAL.md](MANUAL.md), [docs/statistics.md](docs/statistics.md) | The audit, its manual, and the statistics behind it. |
| [`checkslip/`](checkslip) | The test set of synthetic filings with planted defects. |
| [`examples/`](examples/packets/README.md) | Eighteen packets with what the checker says about each, and one audit worked from plan to report. |
| [CHANGELOG.md](CHANGELOG.md) | What has changed, and what each change breaks. |

## What it does not do

- **It does not judge claims.** The checker looks at structure and
  traceability. It never says whether an assertion is true or whether a claim
  should succeed. Canary never judges what an AI system produced. It measures
  the review around it.
- **It does not prove authority.** The checker compares a packet with the
  mandate it carries. A valid signature shows which key signed, and nothing
  about who holds that key.
- **It is not a gate.** Nothing here is meant to give an institution a new
  reason to turn a filing away, and a filing with no packet at all must still
  be accepted.
- **It does not detect AI.** A packet records what the filer says about how it
  was prepared. That record is for understanding what is arriving, never for
  penalising it.
- **It does not score staff.** Canary reports on a process.
- **It belongs to no vendor.** It neither knows nor cares which system the
  institution or the filer uses.

## Limits

- The format is a first draft, written without a court, a regulator or a
  litigant in the room. [SPEC.md](SPEC.md) lists the open questions on
  identity, privacy, languages and revocation.
- Nothing ties a signing key to a person yet. Doing that, for example through
  a national e-signature service, is on the roadmap.
- A quote check is only as good as the page text. The sample documents are
  short typed descriptions and not scanned paper.
- The Canary bound holds only if reviewers cannot tell canaries from real
  filings, and only for defects like the ones planted. The sample bundles are
  plain text and would not pass for real paper.
- Nothing has been tested in a live court. The examples use invented filings
  and invented reviewer outcomes.

## Beside existing standards

Court e-filing standards already exist, and OASIS LegalXML Electronic Court
Filing is the best known. They standardise the envelope of a filing: who is
filing what, in which case, with which documents and fees. They assume that a
professional wrote what is inside. A claim packet describes the inside, and is
meant to travel within whatever envelope a forum already uses.

Protocols for payments made by agents have begun to use signed mandates to
record what an agent may spend. A claim packet applies the same idea to a
claim brought before a court or a regulator.

## Roadmap

1. **Draft 0.3.** Take the draft to registry staff, legal aid lawyers and
   people who have filed for themselves, and change it.
2. **Reviewer study.** Find out, with real reviewers and CheckSlip bundles,
   whether canaries can be made indistinguishable, and what catch rates look
   like with and without AI assistance.
3. **The manual in the registry's working language.** Finish
   [MANUAL.md](MANUAL.md) with registry staff and translate it.
4. **A first registry trial.** One registry, one audit, with the method and
   the results published.
5. **Keys tied to people.** Work out, with one forum, how a signing key is
   bound to the person who gave the mandate, and how a mandate is revoked.
6. **Observatory.** Agree with one institution what it is willing to count and
   publish about machine-made claims.

## Licence

Code: [Apache License 2.0](LICENSE). The CheckSlip sample data in `checkslip/`
and the example packets built from it in `examples/packets/` are released
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
