"""Command line for Open Door: validate, summary, make-packet, keygen, sign-mandate."""

import argparse
import json
import sys

from . import __version__, signing
from .bundle import make_packet
from .packet import PacketError, check, is_date, load_packet
from .summary import summarise
from .validate import render, validate

MALFORMED = 2


def _day(text):
    if not is_date(text):
        raise argparse.ArgumentTypeError("write the date as YYYY-MM-DD")
    return text


def cmd_validate(args):
    packet = load_packet(args.packet)
    trusted = signing.read_trusted_keys(args.trusted_keys) if args.trusted_keys else None
    result = validate(packet, args.docs, args.as_of, trusted)
    if args.json:
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        print(render(packet, result), end="")


def cmd_keygen(args):
    private, public = signing.keygen(args.out, name=args.name)
    print(f"Wrote {private} (keep it to yourself) and {public} (safe to share).")
    print("A key shows which key signed a mandate. It does not show who holds the key.")


def cmd_sign_mandate(args):
    packet = signing.sign_mandate(load_packet(args.packet), signing.read_key(args.key))
    check(packet)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(packet, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print(f"Signed the mandate with key {signing.short(packet['mandate']['signature']['public_key'])} "
          f"and wrote {args.out}.")


def cmd_make_packet(args):
    key = signing.read_key(args.sign_key) if args.sign_key else None
    packet = make_packet(args.bundle, args.assertions, args.out, key)
    print(
        f"Wrote {args.out}/packet.json ({len(packet['assertions'])} assertions) and "
        f"{len(packet['documents'])} document files in {args.out}/docs."
    )


def cmd_summary(args):
    print(summarise(load_packet(args.packet)), end="")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="opendoor",
        description="Check the structure of a claim packet. Never judges whether a claim is true.",
    )
    parser.add_argument("--version", action="version", version=f"opendoor {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("validate", help="check that every assertion can be traced")
    check.add_argument("packet", help="the packet (a JSON file)")
    check.add_argument("--docs", metavar="DIR",
                       help="folder holding the documents, to check hashes and quoted words")
    check.add_argument("--as-of", type=_day, metavar="YYYY-MM-DD",
                       help="also ask whether the mandate is in force on this day")
    check.add_argument("--trusted-keys", metavar="FILE",
                       help="public keys this forum accepts for signed mandates, one per line")
    check.add_argument("--json", action="store_true", help="print the result as JSON")
    check.set_defaults(run=cmd_validate)

    make = commands.add_parser("make-packet", help="build a packet from a CheckSlip sample bundle")
    make.add_argument("--bundle", required=True, help="a CheckSlip bundle, e.g. checkslip/sample/CS-0001.md")
    make.add_argument("--assertions", required=True, help="hand-written assertions file (JSON)")
    make.add_argument("--out", required=True, help="folder to write packet.json and docs/ into")
    make.add_argument("--sign-key", metavar="PRIVATE", help="sign the mandate, if it is not signed")
    make.set_defaults(run=cmd_make_packet)

    keygen = commands.add_parser("keygen", help="make an Ed25519 key pair")
    keygen.add_argument("--out", required=True, help="folder to write the two key files into")
    keygen.add_argument("--name", default="mandate-key",
                        help="what to call the two files (default: mandate-key)")
    keygen.set_defaults(run=cmd_keygen)

    sign = commands.add_parser("sign-mandate", help="sign the mandate in a packet")
    sign.add_argument("packet")
    sign.add_argument("--key", required=True, help="private key file written by keygen")
    sign.add_argument("--out", required=True, help="where to write the signed packet")
    sign.set_defaults(run=cmd_sign_mandate)

    summary = commands.add_parser("summary", help="describe a packet in one paragraph")
    summary.add_argument("packet")
    summary.set_defaults(run=cmd_summary)
    return parser


def main(argv=None):
    """Exit status: 0 whenever the packet could be checked, whatever was found; 2 if malformed."""
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except PacketError as error:
        print("opendoor: this is not a well-formed packet:", file=sys.stderr)
        for problem in error.problems:
            print(f"  - {problem}", file=sys.stderr)
        return MALFORMED
    except (OSError, signing.SigningError) as error:
        print(f"opendoor: {error}", file=sys.stderr)
        return MALFORMED
    return 0
