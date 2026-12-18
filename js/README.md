# The checker, a second time

This folder holds a second implementation of the packet checker, in
JavaScript. It applies the same rules as the Python reference in `opendoor/`
and shares no code with it. It runs in a browser or in Node 22, and has no
dependencies.

It is here for two reasons.

**A format with one implementation is described by that implementation's
accidents.** Writing the checker again in a language with other ideas about
numbers, strings, white space and objects is the cheapest way to find them.
Doing so found these, and each is now a rule in [SPEC.md](../SPEC.md) with a
conformance vector:

- a date check that let an ISO week date through (`2026-W01-1`);
- "white space" that meant whatever the language at hand calls white space;
- named values compared by the way one language prints them;
- base64 that one library read strictly and another leniently;
- patterns that accepted a line feed at the end of a hash or an amount;
- a malformed mandate that crashed the reference instead of being reported.

**The page at <https://abnegative-dev.github.io/open-door/> needs a checker
that runs where the reader is.** It files a small claim in front of you, lets
you interfere with it, and runs this code on the result.

## What is here

| File | What it does |
|---|---|
| `read.mjs` | Reads the JSON text of a packet strictly: no member name twice, no byte order mark, and numbers with a fraction kept as written so that they can be refused. `JSON.parse` does none of this. |
| `canonical.mjs` | The canonical form that is signed: RFC 8785, for the part of JSON a packet may use. |
| `text.mjs` | What counts as white space, and what is safe to show: a control character or a direction override from a packet is written out as `<U+202E>`, never printed. |
| `packet.mjs` | Whether a packet is well formed, and the rules for dates and amounts. |
| `sign.mjs` | Signs a mandate, seals a packet and checks both, with Ed25519 through WebCrypto. |
| `check.mjs` | The eight kinds of finding and the traceability score. |
| `conformance.mjs` | Runs the vectors in `../conformance/vectors`. |
| `cli.mjs` | Checks one packet from the command line and prints the result as JSON. |

It does not write the one-paragraph summary, build packets from bundles or
offer the MCP tools. Those are in the Python.

## Running it

From the root of the repository:

```
node js/cli.mjs examples/packets/M-05/packet.json --docs examples/packets/M-05/docs
node js/conformance.mjs
```

`cli.mjs` exits with status 2 when the packet is malformed and 0 otherwise,
whatever it found. Findings are for a person to read and are never an error.

The tests, from this folder:

```
node --test
```

## How the two are kept together

1. **The conformance vectors.** Both checkers must reach the expected result
   on every vector. Only identifiers are compared, never sentences, so a
   checker may word its findings as it likes. The vectors have already earned
   their keep once: when the reference began to check `answerable.name`
   wherever it appears, this checker failed the new vector until it followed.
2. **The example packets.** `tests/test_second_implementation.py` runs both
   over the eighteen examples in eight settings each and compares everything
   they report, sentences included.
3. **Fuzzing.** `scripts/fuzz_checkers.py` damages the example packets at
   random, signs and seals some of them again, and asks both checkers. They
   must agree on every case and neither may crash. With `--sentences` they
   must also say the same thing about every well-formed packet, word for
   word. A disagreement becomes a rule in the specification and then a vector.

Signature checks use the platform's Ed25519. Implementations of Ed25519 agree
on signatures made honestly and can differ on contrived ones (a public key of
small order, a value not written in its canonical form). A forum that depends on
the answer should use one library and say which.
