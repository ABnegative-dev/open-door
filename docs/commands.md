# Commands

Everything in this repository that is run from a command line, in one place.
The reasons for each are in [README.md](../README.md), [SPEC.md](../SPEC.md)
and [MANUAL.md](../MANUAL.md).

## Installing

Python 3.9 or later. Nothing else is required.

```
python -m pip install -e .                      # the checker and the audit, standard library only
python -m pip install -e ".[signing]"           # also sign, seal and check signatures (cryptography)
python -m pip install -e ".[signing,schema,agent]"   # everything the tests can use
```

This gives two commands, `opendoor` and `canary`. Without installing, the
same commands are `python -m opendoor` and `python -m canary`, run from the
root of the repository.

The JavaScript checker in `js/` needs Node 22 or later and has nothing to
install.

## `opendoor`: the claim packet

| Command | What it does |
|---|---|
| `validate PACKET [--docs DIR] [--as-of YYYY-MM-DD] [--trusted-keys FILE] [--json]` | Checks structure and follows every pointer. With `--docs` it also compares file hashes and looks for the quoted words on the cited pages. With `--as-of` it asks whether the mandate is in force on that day. With `--trusted-keys` it says when a mandate was signed by a key the forum has not been told about. |
| `summary PACKET` | One paragraph describing the packet for a registry officer. It repeats what the packet says and checks nothing. |
| `keygen --out DIR [--name NAME]` | Makes an Ed25519 key pair: two text files, each the raw key in base64. |
| `sign-mandate PACKET --key PRIVATE [--agent-key PUBLIC] --out FILE` | Signs the mandate in a packet. The principal does this. With `--agent-key` the mandate first names that key as the one the packet must be sealed with. |
| `seal PACKET --key PRIVATE --out FILE` | Seals a packet whose mandate is already signed. The agent's operator does this, last. |
| `make-packet --bundle B --assertions A --out DIR [--sign-key PRIVATE]` | Builds a packet for a CheckSlip sample bundle from a hand-written assertions file. |
| `mcp-server` | Offers the checks to an agent as tools. Experimental; see below. |

`keygen`, `sign-mandate` and `seal` need the `signing` extra. `validate` works
without it and reports signatures as not checked.

`validate` exits with status 2 when the file is not a well-formed packet and
0 otherwise, whatever it found. A finding is something for a person to look
at. It is never an error, because a packet is an aid and not a gate.

Signing and sealing a packet of your own, then checking it:

```
opendoor keygen --out my-keys --name principal
opendoor keygen --out my-keys --name operator
opendoor sign-mandate packet.json --key my-keys/principal.private --agent-key my-keys/operator.public --out packet.json
opendoor seal packet.json --key my-keys/operator.private --out packet.json
opendoor validate packet.json --trusted-keys my-keys/principal.public
```

### From an agent (experimental)

The same checks are offered as tools over the Model Context Protocol, so that
an agent can check its own packet before it files. This needs the `agent`
extra and Python 3.10 or later.

```json
{
  "mcpServers": {
    "opendoor": { "command": "opendoor", "args": ["mcp-server"] }
  }
}
```

| Tool | What it does |
|---|---|
| `validate_packet` | Takes a packet, and optionally a folder of documents, and returns what `validate --json` prints. |
| `summarise_packet` | Returns the one-paragraph description. |
| `packet_schema` | Returns the JSON Schema. |

The tools check structure and traceability, as the command line does. They
never say whether a claim is true.

## The JavaScript checker

```
node js/cli.mjs PACKET [--docs DIR] [--as-of YYYY-MM-DD] [--trusted-keys FILE]
```

Prints the same result as `opendoor validate --json`, with the same exit
status. [js/README.md](../js/README.md) says what is in the folder and why it
exists.

## Conformance

```
python -m opendoor.conformance [DIR] [--verbose]    # the reference checker against the vectors
node js/conformance.mjs [DIR]                       # the JavaScript checker against the same vectors
python scripts/fuzz_checkers.py [--cases 2000] [--seed 1] [--sentences] [--keep FILE]
```

The first two exit with status 0 when no vector differs.
[conformance/README.md](../conformance/README.md) describes a vector and
exactly what is compared, in enough detail to write a third runner from that
page alone.

`fuzz_checkers.py` damages the example packets at random and puts each case to
both checkers. It exits with status 0 when they agree on every case and
neither has crashed. With `--sentences` they must also word every finding the
same way. The same seed gives the same cases, and `--keep` writes any
disagreement out in the form of a vector.

## `canary`: the audit

| Command | What it does |
|---|---|
| `plan` | Draws which queue positions, and which days, get a canary. The same seed always gives the same plan. Refuses more canaries than files. |
| `record` | Matches a CSV of reviewer outcomes to the plan and writes the matched record. |
| `report` | Writes the report: seeded, caught, missed, catch rate, upper bound on the miss rate, a breakdown by kind of defect, and the share of canaries where the reviewer opened the underlying documents. |
| `howmany` | Says how many canaries are needed to support a target miss rate, with none, one or two missed. |
| `watch` | A running check as outcomes come in. Says `keep going`, `oversight holding`, or `catch rate has slipped: review before trusting further automation`. |

`canary <command> --help` lists the options. A whole audit on the twelve
sample bundles:

```
canary plan --queue-size 240 --canaries 12 --seed my-secret-seed --days 10 --answer-key checkslip/sample/answer_key.json
canary report --plan plan.json --results examples/results.csv
canary howmany --target-miss-rate 0.05 --confidence 0.95
```

### The results file

One row for each file reviewed. Only `file_id` and `flagged` are required.

```
file_id,flagged,items,seconds,evidence_opened
CS-0003,yes,5,188,yes
CS-0006,no,,142,no
```

`items` lists the checklist items the reviewer objected under, separated by
semicolons. `evidence_opened` records whether the reviewer opened the
underlying documents instead of relying on a summary. Rows for files that are
not in the plan are ignored.

A defective canary counts as caught only if the reviewer flagged it and, where
checklist items were recorded, flagged the item that matches the planted
defect. Clean canaries are controls: flagging one is counted separately, as a
false alarm.

### Canaries that are packets

Where filings arrive as packets, a canary is a packet with a known defect, and
the reviewer under audit can be a person, an AI system, or a person working
behind one.

```
canary plan --queue-size 240 --canaries 12 --seed my-secret-seed --days 10 \
    --answer-key checkslip/sample/answer_key.json --packets examples/packets
```

`--packets DIR` records, for each canary in the plan, the packet at
`DIR/<canary id>/packet.json`, and refuses to draw the plan if any canary has
none. The rest of the audit is unchanged, and `--label` on `report` says which
reviewer was audited.

Three cautions:

- Plant the defects that structure cannot see. A canary packet whose only
  fault is a broken pointer tests the checker, not the reviewer.
- An AI reviewer may give the same answer to the same packet every time. Use
  many different canaries, not one canary many times, or the count means
  nothing.
- The sample packets are marked SYNTHETIC in every file, so any reviewer can
  tell them apart. They show the mechanics. They are not usable canaries.

## Rebuilding what is generated

Everything generated in this repository is committed, and a test fails if the
committed copy is not what its script writes.

| Script | Writes |
|---|---|
| `scripts/build_examples.py` | The example packets in `examples/packets`, signed and sealed with the RFC 8032 test keys. |
| `scripts/build_conformance.py` | The vectors in `conformance/vectors`. |
| `scripts/build_demo.py` | `docs/index.html`, the plain page of examples. |
| `scripts/make_figures.py` | The two figures in the note on the statistics. |
| `scripts/make_diagram.py` | The diagram at the top of the README. |
| `scripts/build_site.py OUT` | The pages served at abnegative-dev.github.io/open-door: the page that files a claim, the JavaScript it runs, and the examples. |

## Tests

```
python -m unittest          # from the root
node --test                 # from js/
```

Tests that need an optional library, or Node, are skipped when it is not
installed, and say so.
