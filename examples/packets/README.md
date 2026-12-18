# Example packets

The twelve CheckSlip sample bundles, each turned into a claim packet
([SPEC.md](../../SPEC.md), draft 0.2), and six more packets that show how a
mandate, its signature, the packet's seal and declared checks are handled.
Everything here is synthetic: the court, the parties, the agents and every
fact are invented.

Each folder holds:

| File | What it is |
|---|---|
| `assertions.json` | Hand-written. What the bundle's own papers assert, with a pointer for each assertion. |
| `packet.json` | The packet, built by `make-packet` from the bundle and the assertions file. Where an agent filed, the mandate is then signed and the packet sealed. |
| `docs/` | The bundle's sections as separate documents with pages, also written by `make-packet`. Pages end with a form feed. |
| `validate.txt`, `summary.txt` | What `validate --docs` and `summary` print. |

To rebuild all of them, from the top of the repository:

```
python scripts/build_examples.py
```

The script lists, for each example, what is done to it after `make-packet`
has built it: the principal's key signs the mandate, the operator's key seals
the packet, and in M-04, M-05 and M-06 something is altered on purpose along
the way. `tests/test_opendoor.py` rebuilds all eighteen and compares every
file.

To build and check one that has no mandate by hand:

```
python -m opendoor make-packet --bundle checkslip/sample/CS-0006.md \
    --assertions examples/packets/CS-0006/assertions.json --out examples/packets/CS-0006
python -m opendoor validate examples/packets/CS-0006/packet.json --docs examples/packets/CS-0006/docs
python -m opendoor summary examples/packets/CS-0006/packet.json
```

## How the packets were written

Each packet asserts what its bundle says, defects included. Where the pleading
relies on an annexure, the assertion points to the annexure and quotes it as
the pleading describes it. The manifest lists the papers that were actually
filed. Nothing was added to make a defect show up, and nothing was left out to
hide one.

The mode of preparation (`person`, `person_with_ai_assistance`,
`agent_on_instruction`) is invented for each example and spread so that it
tells you nothing about which bundles are defective. The three written as
prepared by an agent (CS-0004, CS-0005, CS-0011) carry a mandate that the
packet stays within. Each of those mandates is signed, and each of those
packets is sealed with the agent key its mandate names.

## What `validate` reports

| Bundle | Planted defect | What `validate` reports | Traceable |
|---|---|---|---|
| CS-0001 | None (clean control) | Nothing | 9 of 9 |
| CS-0002 | Annexure D is relied on but not filed | **Points somewhere that doesn't exist**: assertion a5 points to `annexure-d`, which is not in the list of documents | 7 of 8 |
| CS-0003 | Court fee does not match the valuation | Nothing | 7 of 7 |
| CS-0004 | None (clean control) | Nothing | 7 of 7 |
| CS-0005 | Filed out of time, no application to condone | Nothing | 8 of 8 |
| CS-0006 | Plaint says Rs. 3,75,000; the invoice says Rs. 3,57,000 | **Quote not found on that page**: assertion a2 cites page 1 of `annexure-a` for "Rs. 3,75,000", which is not there | 8 of 9 |
| CS-0007 | Affidavit not attested | Nothing | 8 of 8 |
| CS-0008 | None (clean control) | Nothing | 9 of 9 |
| CS-0009 | Filed at the wrong bench | Nothing | 8 of 8 |
| CS-0010 | Page numbering jumps; index is wrong | Nothing | 7 of 7 |
| CS-0011 | Vakalatnama unsigned and undated | Nothing | 7 of 7 |
| CS-0012 | None (clean control that looks late) | Nothing | 8 of 8 |

No example produces "can't be traced" or "internally inconsistent". Those
findings are exercised in the tests.

## Mandate examples

These reuse four of the bundles above. The assertions are unchanged; the
packet is written as filed by an agent, with a mandate and, in some of them, a
list of checks the agent says it ran. In every one the principal signs the
mandate and the agent's operator then seals the packet.

| Example | What was set up | What `validate` reports | Traceable |
|---|---|---|---|
| M-01 | CS-0008 (clean). Mandate covers the forum, the date and the amount. Four checks declared, one of which the validator does not know. | Nothing. Three declared checks run again and agree; `limitation_computed` is listed as declared, not re-run | 9 of 9 |
| M-02 | CS-0001 (clean). Mandate ran from 16.09.2026 to 31.10.2026; the packet was filed on 09.11.2026. | **Outside the mandate**: filed after the mandate expired | 9 of 9 |
| M-03 | CS-0006. Mandate allows a claim of Rs. 3,57,000, the invoice total; the packet claims Rs. 3,75,000 and declares that its quotes were checked. | **Quote not found on that page** (a2); **Outside the mandate**: claims 375,000 INR against a ceiling of 357,000 INR; **Declared check contradicted**: `quotes_on_cited_pages` declared pass, fails here | 8 of 9 |
| M-04 | A copy of M-01. The mandate was signed with a ceiling of Rs. 12,60,000. The ceiling was then raised to Rs. 15,00,000 without signing again, and the packet was sealed. | **Mandate signature**: does not match; the mandate was changed after it was signed. The seal is valid: the packet is as the agent side sealed it | 9 of 9 |
| M-05 | A copy of CS-0004 (clean). After the packet was sealed, the court fee stated in assertion a7 was changed from Rs. 300 to Rs. 3,000. | **Packet seal**: does not match; the packet was changed after it was sealed. No other check sees the change, because the quoted words are still on the cited page | 7 of 7 |
| M-06 | A copy of CS-0004 (clean). The packet is sealed with a key other than the agent key the mandate names. | **Packet seal**: sealed by a key the mandate does not name. The seal itself is good | 7 of 7 |

The examples are signed and sealed with the test keys printed in RFC 8032,
which are public knowledge and protect nothing (see
[`../keys/`](../keys/README.md)). TEST 1 stands for the principal and signs
every mandate. TEST 2 stands for the agent's operator: every mandate names it,
and it seals every packet except M-06, which is sealed with TEST 3. Checking a
signature or a seal needs the optional `cryptography` library; without it the
result reads "not checked".

The two signatures answer different questions. The mandate signature is the
principal's, over what the agent may do. The seal is the agent side's, over
the packet as filed. M-04 and M-05 show them failing separately: in M-04 the
authority was altered and the packet is as sealed; in M-05 the authority is
intact and the packet was altered.

A finding under any of these headings does not mean the claim is bad or the
filer dishonest. In M-02 the likeliest explanation is that nobody renewed a
piece of paper. In M-05 it may be that someone corrected a figure and did not
seal again. Each is something for a person to look at, and probably to ask
the filer about. None is a ground for turning the filing away.

The validator does not know whether a mandate is genuine. It compares the
packet with the mandate the packet carries.

## What it cannot see, and why that is the point

`validate` reports two of the eight planted defects. It is silent on the other
six, and it is right to be.

- **Court fee (CS-0003), limitation (CS-0005), wrong bench (CS-0009).** The
  packet says what fee was paid, when the decree was made and where the matter
  was filed, and each statement leads to the page that says so. Whether the
  fee is enough, the appeal in time or the bench the right one depends on the
  forum's rules. The packet format carries no rules.
- **Affidavit not attested (CS-0007), vakalatnama unsigned (CS-0011).** The
  packet points at the affidavit and the vakalatnama, and both are there. The
  defect is something missing from the page. Nobody quoted it, so no quote
  fails.
- **Pagination (CS-0010).** The packet addresses each document by its own
  pages. The running numbers written on a paper bundle are not in it.

A clean result therefore means only that the claim is easy to check. It does
not mean that anyone has checked it. Six of these eight filings would pass
through a structure check untouched, and each still needs a person or the
institution's own checks to stop it.

Whether those people and checks are still catching such defects is the
question [Canary](../../README.md) exists to answer. The defects a packet
cannot show are the ones worth planting.
