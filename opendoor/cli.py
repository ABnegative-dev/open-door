"""Command line for Open Door: validate, summary, make-packet, keygen, sign-mandate, seal, mcp-server."""

import argparse
import json
import sys

from . import __version__, signing
from .bundle import make_packet
from .packet import PacketError, check, is_date, load_packet
from .summary import summarise
from .text import json_safe, visible
from .validate import render, validate

MALFORMED = 2


def _day(text):
    if not is_date(text):
        raise argparse.ArgumentTypeError("write the date as YYYY-MM-DD")
    return text


def _print_json(result):
    print(json_safe(json.dumps(result, indent=2, ensure_ascii=False)))


def cmd_validate(args):
    try:
        packet = load_packet(args.packet)
    except PacketError as error:
        if not args.json:
            raise
        # With --json a malformed packet is still answered in JSON, so that a program reading
        # the output has one thing to parse. The exit status says the same.
        _print_json({"tool": "opendoor", "version": __version__,
                     "well_formed": False, "malformed": error.problems})
        return MALFORMED
    trusted = signing.read_trusted_keys(args.trusted_keys) if args.trusted_keys else None
    result = validate(packet, args.docs, args.as_of, trusted)
    if args.json:
        _print_json(result)
    else:
        print(render(packet, result), end="")
    return 0


def cmd_keygen(args):
    private, public = signing.keygen(args.out, name=args.name)
    print(f"Wrote {private} (keep it to yourself) and {public} (safe to share).")
    print("A key shows which key signed a mandate. It does not show who holds the key.")


def _write(packet, path):
    check(packet)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(packet, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def cmd_sign_mandate(args):
    agent_key = signing.read_public_key(args.agent_key) if args.agent_key else None
    packet = signing.sign_mandate(load_packet(args.packet), signing.read_key(args.key), agent_key)
    _write(packet, args.out)
    print(f"Signed the mandate with key {signing.short(packet['mandate']['signature']['public_key'])} "
          f"and wrote {args.out}.")
    if signing.agent_key(packet):
        print(f"The mandate names the agent key {signing.short(signing.agent_key(packet))}")


def cmd_seal(args):
    packet = signing.seal_packet(load_packet(args.packet), signing.read_key(args.key))
    _write(packet, args.out)
    key, named = packet["seal"]["public_key"], signing.agent_key(packet)
    print(f"Sealed the packet with key {signing.short(key)} and wrote {args.out}.")
    if named and not signing.same_key(key, named):
        print(f"Note: the mandate names a different agent key ({signing.short(named)}). "
              "`validate` will say so.")
    if "mandate" in packet and "signature" not in packet["mandate"]:
        print("Note: the mandate is not signed. A seal covers the mandate and its signature, "
              "so a mandate signed later will break this seal.")


def cmd_make_packet(args):
    key = signing.read_key(args.sign_key) if args.sign_key else None
    packet = make_packet(args.bundle, args.assertions, args.out, key)
    print(
        f"Wrote {args.out}/packet.json ({len(packet['assertions'])} assertions) and "
        f"{len(packet['documents'])} document files in {args.out}/docs."
    )


def cmd_summary(args):
    print(summarise(load_packet(args.packet)), end="")


def cmd_mcp_server(args):
    from .mcp_server import main as serve  # imported here: nothing else needs it
    return serve()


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

    sign = commands.add_parser(
        "sign-mandate", help="sign the mandate in a packet (the principal does this, before sealing)")
    sign.add_argument("packet")
    sign.add_argument("--key", required=True, help="the principal's private key file, written by keygen")
    sign.add_argument("--agent-key", metavar="PUBLIC",
                      help="public key file of the agent's operator; the mandate will name it")
    sign.add_argument("--out", required=True, help="where to write the signed packet")
    sign.set_defaults(run=cmd_sign_mandate)

    seal = commands.add_parser(
        "seal", help="seal a packet (the agent side does this, after the mandate is signed)")
    seal.add_argument("packet")
    seal.add_argument("--key", required=True, help="the sealer's private key file, written by keygen")
    seal.add_argument("--out", required=True, help="where to write the sealed packet")
    seal.set_defaults(run=cmd_seal)

    summary = commands.add_parser("summary", help="describe a packet in one paragraph")
    summary.add_argument("packet")
    summary.set_defaults(run=cmd_summary)

    server = commands.add_parser(
        "mcp-server", help="offer the checks to an agent over the Model Context Protocol (experimental)")
    server.set_defaults(run=cmd_mcp_server)
    return parser


def main(argv=None):
    """Exit status: 0 whenever the packet could be checked, whatever was found; 2 if malformed.

    Also 2 when a file cannot be read or a key cannot be used, and 1 when
    `mcp-server` is asked for and the `mcp` library is not installed.
    """
    args = build_parser().parse_args(argv)
    try:
        return args.run(args) or 0
    except PacketError as error:
        print("opendoor: this is not a well-formed packet:", file=sys.stderr)
        for problem in error.problems:
            print(f"  - {problem}", file=sys.stderr)
        return MALFORMED
    except (OSError, signing.SigningError) as error:
        print(visible(f"opendoor: {error}"), file=sys.stderr)
        return MALFORMED
