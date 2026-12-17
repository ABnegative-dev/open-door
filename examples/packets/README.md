# Example packets

The twelve CheckSlip sample bundles, each turned into a claim packet
([SPEC.md](../../SPEC.md)). Everything here is synthetic: the court, the
parties and every fact are invented.

Each folder holds:

| File | What it is |
|---|---|
| `assertions.json` | Hand-written. What the bundle's own papers assert, with a pointer for each assertion. |
| `packet.json` | The packet, built by `make-packet` from the bundle and the assertions file. |
| `docs/` | The bundle's sections as separate documents with pages, also written by `make-packet`. Pages end with a form feed. |
| `validate.txt`, `summary.txt` | What `validate --docs` and `summary` print. |

To rebuild and check one, from the top of the repository:

```
python -m opendoor make-packet --bundle checkslip/sample/CS-0006.md \
    --assertions examples/packets/CS-0006/assertions.json --out examples/packets/CS-0006
python -m opendoor validate examples/packets/CS-0006/packet.json --docs examples/packets/CS-0006/docs
python -m opendoor summary examples/packets/CS-0006/packet.json
```

`tests/test_opendoor.py` rebuilds all twelve and compares every file.

## How the packets were written

Each packet asserts what its bundle says, defects included. Where the pleading
relies on an annexure, the assertion points to the annexure and quotes it as
the pleading describes it. The manifest lists the papers that were actually
filed. Nothing was added to make a defect show up, and nothing was left out to
hide one.

The mode of preparation (`person`, `person_with_ai_assistance`,
`agent_on_instruction`) is invented for each example and spread so that it
tells you nothing about which bundles are defective.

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
