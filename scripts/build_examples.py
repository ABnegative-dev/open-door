"""Rebuild the example packets in examples/packets, with what `validate` and `summary` print.

    python scripts/build_examples.py

Each example is built from its bundle in checkslip/sample and its hand-written
assertions.json, as `python -m opendoor make-packet` builds it. The agent-filed
examples are then signed and sealed with the RFC 8032 test keys (see
example_keys.py): the principal signs the mandate, and the agent's operator
seals the packet that contains it. Three examples are altered on purpose along
the way, to show what the checker reports. STEPS lists what is done to each
example, in order.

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


def seal(packet):
    """The agent's operator seals the packet with the key the mandate names."""
    signing.seal_packet(packet, example_keys.private("agent-operator"))


def seal_with_another_key(packet):
    """M-06: the packet is sealed with a key the mandate does not name."""
    signing.seal_packet(packet, example_keys.private("unlisted"))


def raise_ceiling(packet):
    """M-04: the ceiling is raised from Rs. 12,60,000 to Rs. 15,00,000 after the mandate was signed."""
    packet["mandate"]["scope"]["ceiling"]["amount"] = 1500000


def change_court_fee(packet):
    """M-05: the court fee in assertion a7 is changed from Rs. 300 to Rs. 3,000 after sealing."""
    fee = next(a for a in packet["assertions"] if a["id"] == "a7")
    assert fee["statement"] == "Court fee of Rs. 300 has been paid." and fee["value"]["amount"] == 300
    fee["statement"] = "Court fee of Rs. 3,000 has been paid."
    fee["value"]["amount"] = 3000


# What is done to each example after make-packet has built it. Examples not listed are left as built.
STEPS = {
    "CS-0004": [sign_mandate, seal],
    "CS-0005": [sign_mandate, seal],
    "CS-0011": [sign_mandate, seal],
    "M-01": [sign_mandate, seal],
    "M-02": [sign_mandate, seal],
    "M-03": [sign_mandate, seal],
    "M-04": [sign_mandate, raise_ceiling, seal],
    "M-05": [sign_mandate, seal, change_court_fee],
    "M-06": [sign_mandate, seal_with_another_key],
}
EXAMPLES = [f"CS-{n:04d}" for n in range(1, 13)] + [f"M-{n:02d}" for n in range(1, 7)]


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
