# Open Door

Public rails for claims filed by AI agents: an open layer a court or
regulator can own and run, so that it can keep its door open when machine-made
claims start to arrive in volume.

**Status: early prototype, December 2026.** It runs, it is tested, and it has
not yet been used by a live court or regulator.

## What it does, in one example

A supplier tells its agent to recover an unpaid invoice of Rs. 3,57,000. The
agent files a claim for Rs. 3,75,000, cites the invoice for that figure, and
declares that it checked its own quotes. The claim arrives as a packet
(`examples/packets/M-03`, synthetic). The validator prints:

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

It has not decided who is owed what. It has told a registry officer which page
to open, that the agent claimed more than it was authorised to, and that the
agent's own account of its checking does not hold. None of this turns the
filing away. It is something for a person to look at.

The same examples can be read without running anything: open
[docs/index.html](docs/index.html) in a browser. It is one static page, built
by `scripts/build_demo.py` from the example packets and the validator's own
output.

## The idea

Soon many people will have an AI agent that can write and file a complaint or
a court claim for them. An institution that receives far more claims than
before, many of them machine-made, will be tempted to answer with friction:
logins, fees, fraud flags. Friction of that kind falls hardest on the ordinary
person filing by hand.

Open Door is the alternative: make every claim cheap to check, and keep
measuring whether the checking still works. It has three parts.

| Part | What it is | Status |
|---|---|---|
| **Claim packet** | An open format that says, for each thing a filing asserts, which document and page supports it; and, when an agent filed, what the agent was authorised to do, which checks its side says it ran, and who answers for errors. See [SPEC.md](SPEC.md). | Working draft 0.2, with a validator (`opendoor/`) |
| **Canary** | Planted test claims with known defects, to measure whether the checker, human or AI, still catches errors. See [MANUAL.md](MANUAL.md). | Working prototype (`canary/`) |
| **Observatory** | A public record of how many machine-made claims institutions receive and what becomes of them. | Planned; nothing built |

Everything here is for the institution to run itself. It works with any
vendor's AI system, or with none. It needs Python 3 and nothing else. Three
extras are optional and the rest works without them: signing, sealing and
checking either need the `cryptography` library, checking a packet against
the JSON Schema needs the `jsonschema` library, and the experimental MCP
server needs the `mcp` library.

## Quick start

From this folder, with Python 3.9 or later (tested on 3.9, 3.11 and 3.13).
Nothing has to be installed. `pip install -e .` adds the commands `opendoor`
and `canary`, which do the same as `python -m opendoor` and
`python -m canary`, and `pip install -e ".[signing,schema,agent]"` adds the
optional libraries as well.

Check a claim packet, and describe it for a registry officer:

```
python -m opendoor validate examples/packets/M-03/packet.json --docs examples/packets/M-03/docs
python -m opendoor summary examples/packets/M-03/packet.json
```

Plan a Canary audit, report on it, and ask how many canaries a claim needs:

```
python -m canary plan --queue-size 240 --canaries 12 --seed my-secret-seed --days 10 --answer-key checkslip/sample/answer_key.json
python -m canary report --plan plan.json --results examples/results.csv
python -m canary howmany --target-miss-rate 0.05 --confidence 0.95
```

## The claim packet

A packet is a JSON document that travels with a filing. It lists the filer's
assertions and, for each one, a pointer: document, page and, if the filer
wishes, the words relied on. It also records who the claim is for, how the
packet was prepared (by a person, by a person with AI assistance, or by an
agent on instruction), what is asked for, and a manifest of the documents.
[SPEC.md](SPEC.md) is the full draft. Its first six sections are for anyone
who files or receives a packet, and the rest is for people who write a
checker.

`validate` checks structure only, and groups what it finds under these
headings:

- **can't be traced**: an assertion gives no pointer;
- **points somewhere that doesn't exist**: a document that is not in the
  manifest, a page beyond its page count, or a file that is missing or is not
  the one the manifest describes;
- **quote not found on that page**: the quoted words are not on the cited page;
- **internally inconsistent**: one named amount or date is given two values;
- **outside the mandate**: a packet filed by an agent carries no mandate, or
  steps outside the one it carries (wrong principal, filed before it was
  issued or after it expired, a forum it does not cover, an amount above its
  ceiling);
- **declared check contradicted**: the packet says a check was run and
  passed, and the same check run here fails (or the reverse).

The mandate is a power of attorney for an agent, fillable by hand: who gave
the authority, to which agent and operator, for which matter and forum, up to
what amount, whether the agent may settle and whether it may release any
other claim, from when to when, how to check it has not been revoked, and who
answers if the packet is wrong.

A mandate may be signed (Ed25519). `validate` then reports the signature as
valid, as not matching (the mandate was changed after it was signed), as
unsigned, or as not checked when the `cryptography` library is missing. A
signature shows that the mandate was not altered after signing and which key
signed it. It does not show who holds the key. Tying a key to a person, for
example through a national e-signature service, is not done; it is on the
roadmap.

A packet may also be sealed. The seal is a second signature, made by the
agent side over the whole packet, the signed mandate included. The mandate may
name the key the principal expects the packet to be sealed with. `validate`
reports the seal as valid, as not matching (the packet was changed after it
was sealed), as sealed by a key the mandate does not name, as unsealed, or as
not checked. The mandate is signed first and the packet sealed afterwards.

```
python -m opendoor keygen --out my-keys --name principal
python -m opendoor keygen --out my-keys --name operator
python -m opendoor sign-mandate packet.json --key my-keys/principal.private --agent-key my-keys/operator.public --out packet.json
python -m opendoor seal packet.json --key my-keys/operator.private --out packet.json
python -m opendoor validate packet.json --trusted-keys my-keys/principal.public
```

The examples are signed and sealed with the Ed25519 test keys printed in
RFC 8032, which are public knowledge and protect nothing. See
[examples/keys/](examples/keys/README.md).

It also gives a traceability score: the share of assertions that can be
followed to the page they cite. On the sample packet `CS-0006` it prints:

> Traceability: 8 of 9 assertions can be followed to the page they cite (89%).
>
> Quote not found on that page: 1
>   - Assertion a2 cites page 1 of 'annexure-a' (Annexure A) for the words "Rs. 3,75,000". Those words are not there.

The plaint says the invoice was for Rs. 3,75,000. The invoice says
Rs. 3,57,000. The validator does not know which is right. It knows the words
are not where the packet says they are, and that is enough to send a person
to the right page.

`validate` exits with a non-zero status only when the file is not a
well-formed packet. A low score is never an error, because a packet is an aid
and not a gate: an institution must not refuse a filing for lacking a packet,
or for having a poor one.

| Command | What it does |
|---|---|
| `validate packet.json [--docs DIR] [--as-of YYYY-MM-DD] [--trusted-keys FILE] [--json]` | The structural checks above. With `--docs` it also compares file hashes and looks for quoted words. With `--as-of` it also asks whether the mandate is in force on that day. With `--trusted-keys` it says when a mandate was signed by a key the forum has not been told about. |
| `keygen --out DIR [--name NAME]` | Makes an Ed25519 key pair: two text files, each the raw key in base64. Needs `cryptography`. |
| `sign-mandate packet.json --key PRIVATE [--agent-key PUBLIC] --out FILE` | Signs the mandate in a packet. With `--agent-key` the mandate first names that key as the agent key. Needs `cryptography`. |
| `seal packet.json --key PRIVATE --out FILE` | Seals a packet whose mandate is already signed. Needs `cryptography`. |
| `summary packet.json` | One paragraph describing the packet for a registry officer. It repeats what the packet says and checks nothing. |
| `make-packet --bundle B --assertions A --out DIR [--sign-key PRIVATE]` | Builds a packet for a CheckSlip sample bundle from a hand-written assertions file. |
| `mcp-server` | Offers the checks to an agent as tools (experimental, see below). Needs `mcp`. |

The shape of a packet is also written down as a JSON Schema (2020-12) in
[`schema/claim-packet-0.2.schema.json`](schema/claim-packet-0.2.schema.json),
for anyone who would rather check packets with their own tools.

[conformance/](conformance/README.md) holds 87 test cases for anyone writing
a checker of their own: each is a packet with the result a checker should
reach. `python -m opendoor.conformance` runs the reference checker against
them.

[examples/packets/](examples/packets/README.md) holds the twelve CheckSlip
sample bundles as packets, and six mandate examples, with a table of what
`validate` reports for each. On the twelve bundles
it reports two of the eight planted defects and is silent on the other six:
a short court fee, a late appeal, the wrong bench, an unattested affidavit,
an unsigned vakalatnama and broken page numbering are not things structure
can see. Those still need a person, or the institution's own checks. Whether
that checking still works is what Canary measures.

### How this differs from existing e-filing standards

Court e-filing standards already exist. OASIS LegalXML Electronic Court Filing
is the best known. They standardise the envelope of a filing: who is filing
what, in which case, with which documents and fees. They assume that a
professional wrote what is inside.

A claim packet describes the inside, and is meant to travel within whatever
envelope a forum already uses. It replaces none of them.

Protocols for payments made by agents have begun to use signed mandates to
record what an agent may spend. A claim packet applies the same idea to a
claim brought before a court or a regulator.

### Using it from an agent (experimental)

The same checks are offered as tools over the Model Context Protocol, so that
an agent can check its own packet before it files. This needs the `mcp`
library and is experimental.

```
python -m opendoor.mcp_server
```

An MCP client is pointed at it with a configuration like this, where the
folder is wherever this repository was cloned:

```json
{
  "mcpServers": {
    "opendoor": {
      "command": "python",
      "args": ["-m", "opendoor.mcp_server"],
      "cwd": "/path/to/this/repository"
    }
  }
}
```

After `pip install -e ".[agent]"` the command is `opendoor` with the single
argument `mcp-server`, and no folder is needed.

| Tool | What it does |
|---|---|
| `validate_packet` | Takes a packet (and optionally a folder of documents) and returns the same findings as `validate --json`. |
| `summarise_packet` | Returns the one-paragraph description. |
| `packet_schema` | Returns the JSON Schema. |

The tools check structure and traceability, as the command line does. They
never say whether a claim is true.

## Canary

When software starts checking filings for defects, the people who review its
work tend to agree with it more and look less. Nobody can see this happening,
because a mistake that is missed leaves no trace.

Canary makes it visible. The registry slips a small number of dummy filings
with a known defect ("canaries") into its normal review queue. Reviewers do
not know which files are canaries. Canary records which were caught and
reports how high the miss rate could be.

1. Prepare a few dummy filings, each with one known defect.
2. Put them into the ordinary review queue at positions drawn at random.
3. Let reviewers work as usual, without telling them which files are dummies.
4. Take every dummy out again before it can reach a judge, and count how many were caught.
5. Turn the count into one sentence: "With 95% confidence, reviewers miss fewer than X% of defects of this kind."

The report and the manual ([MANUAL.md](MANUAL.md)) are written for a
registrar, not an engineer.

The companion, **CheckSlip** (`checkslip/`), is a public test set of synthetic
filings with planted defects and an answer key. A twelve-bundle sample is
included.

`examples/` holds a full worked run on the twelve sample bundles, with made-up
reviewer outcomes. Its headline reads:

> With 95% confidence, reviewers miss fewer than 47.07% of defects of this kind.
>
> Reviewers caught 7 of the 8 defective canaries they were shown.

Seven out of eight sounds good. The bound says that eight canaries prove very
little, which is the point of having a bound.

### The commands

| Command | What it does |
|---|---|
| `plan` | Draws which queue positions (and days) get a canary. The same seed always gives the same plan. Refuses more canaries than files. |
| `record` | Matches a CSV of reviewer outcomes to the plan and writes the matched record. |
| `report` | Writes the report: seeded, caught, missed, catch rate, upper bound on the miss rate, breakdown by defect type, share of canaries where the reviewer opened the underlying documents. |
| `howmany` | Says how many canaries are needed to support a target miss rate, with 0, 1 or 2 misses. |
| `watch` | A running check as outcomes come in. Says `keep going`, `oversight holding`, or `catch rate has slipped: review before trusting further automation`. |

Run `python -m canary <command> --help` for the options.

#### The results file

One row per reviewed file. Only `file_id` and `flagged` are required.

```
file_id,flagged,items,seconds,evidence_opened
CS-0003,yes,5,188,yes
CS-0006,no,,142,no
```

`items` lists the checklist items the reviewer objected under, separated by
semicolons. `evidence_opened` records whether the reviewer opened the
underlying documents instead of relying on a summary. Rows for files that are
not in the plan are ignored.

A defective canary counts as **caught** only if the reviewer flagged it and,
where checklist items were recorded, flagged the item that matches the planted
defect. Clean canaries are controls: flagging one is counted separately as a
false alarm.

### The arithmetic, in two sentences

If reviewers really missed a share *p* of defects, the chance of their
catching all *n* canaries would be (1 − *p*)ⁿ, so the bound is the largest *p*
for which that chance is still 5%: 4.87% when 60 out of 60 are caught, 0.99%
when 300 out of 300 are. When some canaries are missed, the same reasoning
uses the exact binomial distribution (the Clopper–Pearson bound), worked out
in `canary/stats.py` with no approximation and no outside library.

`watch` uses Wald's sequential probability ratio test, so a registry can stop
as soon as the evidence is clear either way.

### Canary packets: auditing an AI reviewer as well as a human one

A canary does not have to be a paper bundle. Where filings arrive as packets,
the canary is a packet with a known defect, and the reviewer under audit can
be a person, an AI system, or a person working behind one.

```
python -m canary plan --queue-size 240 --canaries 12 --seed my-secret-seed --days 10 \
    --answer-key checkslip/sample/answer_key.json --packets examples/packets
```

`--packets DIR` records, for each canary in the plan, the packet at
`DIR/<canary id>/packet.json`, and refuses to draw the plan if any canary has
none. The rest of the audit is unchanged. The results file has one row for
each file the reviewer dealt with, whoever or whatever the reviewer was, and
`--label` on `report` can say which reviewer was audited.

Three cautions:

- Plant the defects that structure cannot see. A canary packet whose only
  fault is a broken pointer tests the validator, not the reviewer.
- An AI reviewer may give the same answer to the same packet every time. Use
  many different canaries, not one canary many times, or the count means
  nothing.
- The sample packets are marked SYNTHETIC in every file, so any reviewer can
  tell them apart. They show the mechanics. They are not usable canaries.

## What it is not

- **Not a judge of claims or of AI output.** The validator checks structure
  and traceability. It never says whether an assertion is true or a claim
  should succeed. Canary never reads or judges what an AI system produced; it
  measures the review around it.
- **Not proof of authority.** The validator compares a packet with the
  mandate it carries. It does not know whether the mandate is genuine. A
  valid signature shows which key signed a mandate, not who holds that key.
- **Not a gate.** Nothing here is meant to give an institution a new reason to
  turn a filing away.
- **Not an AI detector.** A packet records what the filer says about how it
  was prepared. That record is for understanding what is arriving, never for
  penalising it.
- **Not tied to any vendor.** It does not know or care which system, if any,
  the institution or the filer uses.
- **Not tested in a live court yet.** The examples use invented filings and
  invented reviewer outcomes.
- **Not a way to score individual staff.** Canary reports on the process. See
  the manual.

## Limits you should know about

- The packet format is a first draft written without a court, a regulator or
  a litigant in the room. [SPEC.md](SPEC.md) lists open questions on identity,
  signatures, privacy and languages.
- A quote check is only as good as the page text. The sample documents are
  short descriptions, not scanned paper.
- The Canary bound only holds if reviewers cannot tell canaries from real
  filings. The sample bundles are plain text and would not pass for real paper.
- It speaks only about defects like the ones planted.
- It treats each canary as an independent trial. Reviewers who talk to each
  other about a suspicious file break that assumption.
- Results are keyed by canary id. Linking a canary to the diary number it was
  given in the queue is, for now, a list the audit officer keeps by hand.

## Tests

```
python -m unittest -v
```

The tests check the bound against known values and against a brute-force
binomial sum, check that plans are reproducible, run both command lines end to
end, exercise every kind of validator finding, run the conformance vectors,
and regenerate every file in `examples/` to confirm it is real output. Tests
that need `cryptography`, `jsonschema` or `mcp` are skipped when the library
is not installed. [CHANGELOG.md](CHANGELOG.md) lists what has changed.

## Roadmap

1. **Packet draft 0.3.** Take the draft to registry staff, legal aid lawyers
   and people who have filed for themselves, and change it.
2. **Reviewer study.** Find out, with real reviewers and CheckSlip bundles,
   whether canaries can be made indistinguishable and what catch rates look
   like with and without AI assistance.
3. **Manual in English and the registry's working language.** Finish [MANUAL.md](MANUAL.md) with
   registry staff and translate it.
4. **First registry trial.** One registry, one audit, published method and
   results.
5. **Keys tied to people.** Work out, with one forum, how a signing key is
   bound to the person who gave the mandate, for example through a national
   e-signature service, and how a mandate is revoked.
6. **Observatory.** Agree with one institution what it is willing to count
   and publish about machine-made claims.

## Licence

Code: [Apache License 2.0](LICENSE).
The CheckSlip sample data in `checkslip/`, and the example packets built from
it in `examples/packets/`, are released under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
