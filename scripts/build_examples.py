"""Rebuild the example packets in examples/packets, with what `validate` and `summary` print.

    python scripts/build_examples.py

Each example is built from its bundle in checkslip/sample and its hand-written
assertions.json, as `python -m opendoor make-packet` builds it. The mandates
of the agent-filed examples are then signed with the RFC 8032 test keys (see
example_keys.py). One example is altered afterwards on purpose, to show what
the checker reports. STEPS lists what is done to each example, in order.

Signing needs the optional `cryptography` library.
"""

import contextlib
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from opendoor import signing  # noqa: E402
from opendoor.bundle import make_packet  # noqa: E402
from opendoor.cli import main as opendoor  # noqa: E402
from opendoor.packet import check  # noqa: E402
from scripts import example_keys  # noqa: E402

SAMPLE = os.path.join(ROOT, "checkslip", "sample")
PACKETS = os.path.join(ROOT, "examples", "packets")


def sign_mandate(packet):
    """The principal signs the mandate."""
    signing.sign_mandate(packet, example_keys.private("principal"))


def raise_ceiling(packet):
    """M-04: the ceiling is raised from Rs. 12,60,000 to Rs. 15,00,000 after the mandate was signed."""
    packet["mandate"]["scope"]["ceiling"]["amount"] = 1500000


# What is done to each example after make-packet has built it. Examples not listed are left as built.
STEPS = {
    "CS-0004": [sign_mandate],
    "CS-0005": [sign_mandate],
    "CS-0011": [sign_mandate],
    "M-01": [sign_mandate],
    "M-02": [sign_mandate],
    "M-03": [sign_mandate],
    "M-04": [sign_mandate, raise_ceiling],
}
EXAMPLES = [f"CS-{n:04d}" for n in range(1, 13)] + ["M-01", "M-02", "M-03", "M-04"]


def _printed(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        opendoor(list(argv))
    return out.getvalue()


def build(name, out_dir):
    """Write packet.json, docs/, validate.txt and summary.txt for one example into out_dir."""
    assertions = os.path.join(PACKETS, name, "assertions.json")
    with open(assertions, encoding="utf-8") as handle:
        bundle = json.load(handle)["bundle"]
    packet = make_packet(os.path.join(SAMPLE, bundle + ".md"), assertions, out_dir)
    for step in STEPS.get(name, []):
        step(packet)
    check(packet)
    path = os.path.join(out_dir, "packet.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(packet, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    for file_name, text in (
        ("validate.txt", _printed("validate", path, "--docs", os.path.join(out_dir, "docs"))),
        ("summary.txt", _printed("summary", path)),
    ):
        with open(os.path.join(out_dir, file_name), "w", encoding="utf-8") as handle:
            handle.write(text)
    return packet


if __name__ == "__main__":
    if not signing.available():
        sys.exit("build_examples: " + signing.MISSING)
    for example in EXAMPLES:
        build(example, os.path.join(PACKETS, example))
    print(f"Rebuilt {len(EXAMPLES)} examples in {PACKETS}")
