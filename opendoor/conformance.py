"""Run the conformance vectors against this checker.

    python -m opendoor.conformance [DIR]

A vector is one JSON file: a packet, the papers and options that go with it,
and the result a conforming checker must reach. conformance/README.md says
what is in a vector and exactly what is compared. The rule is short: the
identifiers in the result are compared and the sentences never are, so a
second checker is free to word its findings as it likes.

Exit status: 0 when no vector differs, 1 when one does, 2 when there is
nothing to run.
"""

import argparse
import json
import os
import sys

from . import signing
from .packet import PacketError, problems_in, read_json
from .text import visible
from .validate import validate

DEFAULT_DIR = os.path.join("conformance", "vectors")
NOT_CHECKED = ("quotes", "hashes", "mandate_dates", "ceiling")
# Statuses that can only be reached by checking an Ed25519 signature.
NEEDS_LIBRARY = (signing.VALID, signing.NO_MATCH, signing.UNLISTED, signing.NOT_NAMED)


def _status(entry):
    return None if entry is None else entry["status"]


def comparable(result):
    """Reduce a result, expected or actual, to the part that is compared.

    Findings become [kind, assertion, checklist_item, document_id] and are
    sorted, so their order does not matter. A count that is left out of
    `not_checked` is 0. Sentences, scores and everything else are dropped.
    """
    if not result.get("well_formed", True):
        return {"well_formed": False}
    findings = [[f["kind"], f.get("assertion"), f.get("checklist_item"), f.get("document_id")]
                for f in result["findings"]]
    return {
        "well_formed": True,
        "assertions": result["assertions"],
        "traceable": result["traceable"],
        "untraceable": sorted(result["untraceable"]),
        "findings": sorted(findings, key=json.dumps),
        "mandate_signature": _status(result["mandate_signature"]),
        "seal": _status(result["seal"]),
        "declared_checks": [[c["check"], c["rerun"]] for c in result["declared_checks"]],
        "not_checked": {name: result["not_checked"].get(name, 0) for name in NOT_CHECKED},
    }


def packet_of(vector):
    """The packet a vector carries, or None if its text cannot be read as a packet."""
    if "packet_text" not in vector:
        return vector["packet"]
    try:
        return read_json(vector["packet_text"])
    except PacketError:
        return None


def run(vector):
    """What this checker makes of a vector's packet, in the form comparable() gives."""
    packet = packet_of(vector)
    if packet is None or problems_in(packet):
        return {"well_formed": False}
    options = vector.get("options", {})
    return comparable(validate(
        packet,
        as_of=options.get("as_of"),
        trusted_keys=options.get("trusted_keys"),
        pages=vector.get("documents"),
        digests=vector.get("digests"),
    ))


def needs_library(vector):
    """True if the expected result can only be reached by checking a signature."""
    expected = vector["expected"]
    return bool(expected.get("well_formed")) and any(
        _status(expected.get(part)) in NEEDS_LIBRARY for part in ("mandate_signature", "seal"))


def signed_text_differences(vector):
    """Compare a vector's `signed_text`, where it gives one, with the bytes this checker signs."""
    stated = vector.get("signed_text")
    packet = packet_of(vector)
    if not stated or packet is None:
        return []
    ours = {}
    try:
        if "mandate" in stated:
            ours["mandate"] = signing.mandate_bytes(packet["mandate"]).decode("utf-8")
        if "seal" in stated:
            ours["seal"] = signing.seal_bytes(packet).decode("utf-8")
    except (KeyError, TypeError, ValueError):
        return ["signed_text: this checker cannot write the canonical form of this packet"]
    return [f"signed_text.{part}: the vector gives {stated[part]!r}, this checker signs {text!r}"
            for part, text in ours.items() if text != stated[part]]


def differences(vector):
    """Plain lines saying where this checker's result differs from the vector's; empty if nowhere."""
    expected, actual = comparable(vector["expected"]), run(vector)
    lines = [f"{part}: the vector expects {json.dumps(expected.get(part))}, "
             f"this checker gives {json.dumps(actual.get(part))}"
             for part in sorted(set(expected) | set(actual)) if expected.get(part) != actual.get(part)]
    return lines + signed_text_differences(vector)


def load(folder):
    """Every vector in a folder, by file name. A vector's `name` must be its file name."""
    vectors = []
    for file_name in sorted(os.listdir(folder)):
        if file_name.endswith(".json"):
            with open(os.path.join(folder, file_name), encoding="utf-8") as handle:
                vector = json.load(handle)
            if vector.get("name") != file_name[:-len(".json")]:
                raise ValueError(f"{file_name}: 'name' is {vector.get('name')!r}; it must be the "
                                 "file name without .json")
            vectors.append(vector)
    return vectors


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m opendoor.conformance",
        description="Run the Open Door conformance vectors against this checker.",
    )
    parser.add_argument("folder", nargs="?", default=DEFAULT_DIR, metavar="DIR",
                        help=f"folder of vectors (default: {DEFAULT_DIR})")
    parser.add_argument("-v", "--verbose", action="store_true", help="name every vector as it runs")
    args = parser.parse_args(argv)
    try:
        vectors = load(args.folder)
    except (OSError, ValueError) as error:
        print(visible(f"conformance: cannot read the vectors in {args.folder} ({error})"),
              file=sys.stderr)
        return 2
    if not vectors:
        print(f"conformance: there are no vectors in {args.folder}", file=sys.stderr)
        return 2
    agree = differ = skipped = 0
    for vector in vectors:
        if needs_library(vector) and not signing.available():
            skipped += 1
            if args.verbose:
                print(visible(f"skipped  {vector['name']}"))
            continue
        found = differences(vector)
        if found:
            differ += 1
            print(visible(f"DIFFERS  {vector['name']}: {vector['description']}"))
            for line in found:
                print(visible(f"           {line}"))
        else:
            agree += 1
            if args.verbose:
                print(visible(f"agrees   {vector['name']}"))
    print(f"{len(vectors)} vectors: {agree} agree, {differ} differ, {skipped} skipped.")
    if skipped:
        print(f"Skipped vectors need a signature checked, and {signing.MISSING}.")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
