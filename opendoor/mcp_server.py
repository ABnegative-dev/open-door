"""Experimental: the packet checks as tools for an agent, over the Model Context Protocol.

    python -m opendoor.mcp_server        (or, once installed: opendoor mcp-server)

speaks MCP on standard input and output. It needs the optional `mcp` library
(the official Python SDK). The rest of the package does not.

The tools do what the command line does and no more: they check structure and
traceability and never say whether a claim is true.
"""

import json
import os
import sys

from .packet import PacketError, check
from .summary import summarise
from .validate import DISCLAIMER, validate

SCHEMA_NAME = "claim-packet-0.2.schema.json"
_PACKAGE = os.path.dirname(os.path.abspath(__file__))
# An installed copy carries the schema inside the package. In a checkout it is in schema/ at the top.
SCHEMA_PATHS = (
    os.path.join(_PACKAGE, "schema", SCHEMA_NAME),
    os.path.join(os.path.dirname(_PACKAGE), "schema", SCHEMA_NAME),
)
MISSING = (
    "opendoor: the MCP server needs the optional 'mcp' library (pip install mcp; it needs "
    "Python 3.10 or later). Everything else in Open Door works without it."
)


def validate_packet(packet: dict, docs_dir: str = "", as_of: str = "") -> dict:
    """Check the structure of an Open Door claim packet: can each assertion be followed to the
    page it cites, does the packet stay within its mandate, do its declared checks hold, has the
    mandate been changed since it was signed, has the packet been changed since it was sealed.
    Returns the same findings as `python -m opendoor validate --json`. `docs_dir` is a folder
    holding the documents, for hash and quote checks. Never says whether a claim is true."""
    problems_or_result = _checked(packet)
    if "malformed" in problems_or_result:
        return problems_or_result
    result = validate(packet, docs_dir or None, as_of or None)
    result["reminder"] = DISCLAIMER
    return result


def summarise_packet(packet: dict) -> str:
    """Describe a claim packet in one paragraph, as for a registry officer. Repeats what the
    packet says and checks nothing."""
    problems = _checked(packet)
    if "malformed" in problems:
        return "This is not a well-formed packet: " + "; ".join(problems["malformed"])
    return summarise(packet)


def packet_schema() -> dict:
    """Return the JSON Schema (2020-12) for an Open Door claim packet, draft 0.2."""
    path = next((path for path in SCHEMA_PATHS if os.path.isfile(path)), SCHEMA_PATHS[-1])
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _checked(packet):
    try:
        check(packet)
    except PacketError as error:
        return {"well_formed": False, "malformed": error.problems}
    return {}


def build_server():
    """Return an MCP server offering the three tools, or None if the SDK is not installed."""
    try:
        try:
            from mcp.server.mcpserver import MCPServer as Server  # SDK 2.x
        except ImportError:
            from mcp.server.fastmcp import FastMCP as Server  # SDK 1.x
    except ImportError:
        return None
    server = Server(
        "opendoor",
        instructions=(
            "Open Door claim packets (experimental). These tools check structure and "
            "traceability only. They never say whether a claim is true, and a finding is "
            "never a ground for refusing a filing automatically."
        ),
    )
    for tool in (validate_packet, summarise_packet, packet_schema):
        server.tool()(tool)
    return server


def main():
    server = build_server()
    if server is None:
        print(MISSING, file=sys.stderr)
        return 1
    server.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
