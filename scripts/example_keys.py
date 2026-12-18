"""The keys the examples and the conformance vectors are signed with.

They are the Ed25519 test vectors printed in RFC 8032, section 7.1. Anyone can
read them there, so anyone can sign with them, and a signature made with one
of them shows nothing about who made it. They are used so that every example
can be rebuilt byte for byte without this repository keeping a key of its own.

Never use them for a real mandate. `python -m opendoor keygen` makes a real key.
"""

import base64

# Role in the examples: (name in the RFC, secret key, public key), in hexadecimal as the RFC prints them.
RFC8032 = {
    # The person who gives the mandate. A forum has been told about this key (trusted-keys.txt).
    "principal": (
        "TEST 1",
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
        "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
    ),
    # The operator of the agent. The example mandates name this key as the agent key.
    "agent-operator": (
        "TEST 2",
        "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
        "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
    ),
    # A key nobody has been told about: no forum lists it and no mandate names it.
    "unlisted": (
        "TEST 3",
        "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
        "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
    ),
}


def _base64(hexadecimal):
    return base64.b64encode(bytes.fromhex(hexadecimal)).decode("ascii")


def private(role):
    """The secret key for a role, in base64, as `sign-mandate --key` reads it from a file."""
    return _base64(RFC8032[role][1])


def public(role):
    """The public key for a role, in base64, as it appears in a packet."""
    return _base64(RFC8032[role][2])
