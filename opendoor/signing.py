"""Optional: sign a mandate and seal a packet with Ed25519, and check both.

This needs the `cryptography` library. Without it, everything else in the
package still works and a signature or a seal is reported as "not checked".

There are two signatures, made by two parties.

The mandate signature is the principal's: it covers what the agent may do. It
shows that the mandate has not been changed since it was signed, and which key
signed it.

The seal is the agent side's: it covers the whole packet, the mandate and its
signature included. It shows that the packet has not been changed since it was
sealed, and which key sealed it. A mandate may name the key its principal
expects to seal with (`mandate.agent.key`), and the seal is compared with it.

Neither shows who holds a key. Tying a key to a person is not done here.

What is signed. In both cases the bytes signed are a context line followed by
a canonical form (RFC 8785, see canonical.py):

    b"open-door/mandate/0.2\\n" + canonical(mandate without "signature")
    b"open-door/seal/0.2\\n"    + canonical(packet without "seal")

The context line says what kind of thing was signed and under which rule, so
that a signature made for one purpose cannot be presented as a signature for
another. The signatures are plain Ed25519 as in RFC 8032, section 5.1.

Order matters. The mandate is signed first and the packet is sealed
afterwards, because the seal covers the mandate's signature.

Keys and signatures are written in base64 as in RFC 4648, section 4: the
standard alphabet, with padding, and no white space. A key is 32 bytes (44
characters) and a signature 64 bytes (88 characters). Two keys are the same
key when they decode to the same 32 bytes. Key files are plain text: the key
on one line, and lines beginning with # are comments.
"""

import base64
import os
import re

from .canonical import canonical
from .text import visible

ALG = "Ed25519"
MANDATE_CONTEXT = b"open-door/mandate/0.2\n"
SEAL_CONTEXT = b"open-door/seal/0.2\n"

# Status identifiers. They are part of the JSON result and of the conformance vectors; the
# words a reader sees are in STATUS_WORDS.
VALID, NO_MATCH, NOT_CHECKED = "valid", "does_not_match", "not_checked"
UNSIGNED, UNLISTED = "unsigned", "key_not_listed"
UNSEALED, NOT_NAMED = "unsealed", "key_not_named"
STATUS_WORDS = {
    VALID: "valid",
    NO_MATCH: "does not match",
    NOT_CHECKED: "not checked",
    UNSIGNED: "unsigned",
    UNLISTED: "signed by a key this forum has not been told about",
    UNSEALED: "unsealed",
    NOT_NAMED: "sealed by a key the mandate does not name",
}
MISSING = "the 'cryptography' library is not installed (pip install cryptography)"
# Base64 as in RFC 4648, section 4: the standard alphabet, with padding, and nothing else. No
# white space, no line breaks, no URL-safe alphabet.
_BASE64 = re.compile(r"(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?")


class SigningError(ValueError):
    """Raised when a key cannot be read or the library is missing."""


def _ed25519():
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError:
        return None
    return ed25519


def available():
    return _ed25519() is not None


def mandate_bytes(mandate):
    """The bytes that are signed: the context line, then the mandate without its signature."""
    unsigned = {key: value for key, value in mandate.items() if key != "signature"}
    return MANDATE_CONTEXT + canonical(unsigned)


def seal_bytes(packet):
    """The bytes that are sealed: the context line, then the packet without its seal."""
    unsealed = {key: value for key, value in packet.items() if key != "seal"}
    return SEAL_CONTEXT + canonical(unsealed)


def read_key(path):
    """Return the base64 text of a key file, without comments."""
    with open(path, encoding="utf-8") as handle:
        lines = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
    if len(lines) != 1:
        raise SigningError(f"{path}: expected one line of base64")
    return lines[0]


def read_public_key(path):
    """Like read_key, but refuses a file that says it holds a private key.

    A private key and a public key look the same: 32 bytes. This keeps someone
    from writing their private key into a packet by picking the wrong file.
    """
    with open(path, encoding="utf-8") as handle:
        marked = any(line.startswith("#") and "PRIVATE" in line for line in handle)
    if marked or path.endswith(".private"):
        raise SigningError(f"{path} looks like a private key. Give the public half")
    return read_key(path)


def read_trusted_keys(path):
    """Public keys a forum accepts: one base64 key per line, optionally followed by a label."""
    with open(path, encoding="utf-8") as handle:
        return {line.split()[0] for line in handle if line.strip() and not line.startswith("#")}


def _raw(text, what):
    if not isinstance(text, str) or not _BASE64.fullmatch(text):
        raise SigningError(f"the {what} is not base64")
    raw = base64.b64decode(text)
    if len(raw) != (64 if what == "signature" else 32):
        raise SigningError(f"the {what} has the wrong length")
    return raw


def is_public_key(text):
    """True for 32 bytes written in base64. This is a check of shape only."""
    try:
        return isinstance(text, str) and bool(_raw(text, "public key"))
    except SigningError:
        return False


def same_key(one, other):
    """Keys are compared as bytes, so two ways of writing one key in base64 are one key."""
    try:
        return _raw(one, "public key") == _raw(other, "public key")
    except SigningError:
        return False


def short(key):
    """Enough of a key to recognise it by.

    A key in a packet may be any text, so what is shown of it is made safe to print.
    """
    return visible(str(key)[:12]) + "..."


def _encode(raw):
    return base64.b64encode(raw).decode("ascii")


def _private(private_key):
    ed25519 = _ed25519()
    if ed25519 is None:
        raise SigningError(MISSING)
    return ed25519.Ed25519PrivateKey.from_private_bytes(_raw(private_key, "private key"))


def _public_text(key):
    from cryptography.hazmat.primitives import serialization
    return _encode(key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def public_key_of(private_key):
    """The base64 public half of a base64 private key."""
    return _public_text(_private(private_key))


def keygen(out_dir, comment="Open Door key.", name="mandate-key"):
    """Write NAME.private and NAME.public into out_dir."""
    ed25519 = _ed25519()
    if ed25519 is None:
        raise SigningError(MISSING)
    from cryptography.hazmat.primitives import serialization
    private = ed25519.Ed25519PrivateKey.generate()
    secret = _encode(private.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    ))
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for suffix, text, note in (
        ("private", secret, "PRIVATE half. Keep it to yourself."),
        ("public", _public_text(private), "Public half. Safe to share."),
    ):
        path = os.path.join(out_dir, f"{name}.{suffix}")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"# {comment} Ed25519, raw key in base64. {note}\n{text}\n")
        paths.append(path)
    return paths


def _signature(key, message):
    return {"alg": ALG, "public_key": _public_text(key), "value": _encode(key.sign(message))}


def _holds(signature, message):
    """True if `signature` is a good Ed25519 signature of `message`. Needs the library."""
    try:
        if signature.get("alg") != ALG:
            return False
        key = _ed25519().Ed25519PublicKey.from_public_bytes(_raw(signature["public_key"], "public key"))
        key.verify(_raw(signature["value"], "signature"), message)
    except Exception:  # an unreadable signature and a wrong one come to the same thing
        return False
    return True


def sign_mandate(packet, private_key, agent_key=None):
    """Add `mandate.signature` to the packet, signing with the base64 private key.

    With `agent_key` (a base64 public key) the mandate first names that key as
    the agent key the principal authorises.
    """
    key = _private(private_key)
    if not isinstance(packet.get("mandate"), dict):
        raise SigningError("the packet has no mandate to sign")
    if "seal" in packet:
        raise SigningError(
            "the packet is already sealed, and a seal covers the mandate and its signature. "
            "Sign the mandate first, then seal the packet"
        )
    mandate = packet["mandate"]
    if agent_key is not None:
        if not is_public_key(agent_key):
            raise SigningError("the agent key is not an Ed25519 public key (32 bytes in base64)")
        mandate["agent"]["key"] = agent_key
    mandate.pop("signature", None)
    mandate["signature"] = _signature(key, mandate_bytes(mandate))
    return packet


def seal_packet(packet, private_key):
    """Add `seal` to the packet, signing everything else in it with the base64 private key."""
    key = _private(private_key)
    packet.pop("seal", None)
    packet["seal"] = _signature(key, seal_bytes(packet))
    return packet


def agent_key(packet):
    """The agent key the packet's mandate names, or None."""
    mandate = packet.get("mandate")
    agent = mandate.get("agent") if isinstance(mandate, dict) else None
    return agent.get("key") if isinstance(agent, dict) else None


def check_signature(mandate, trusted_keys=None):
    """Return (status, sentence) for a mandate's signature."""
    signature = mandate.get("signature")
    if signature is None:
        return UNSIGNED, "The mandate carries no signature."
    if _ed25519() is None:
        return NOT_CHECKED, f"The mandate is signed, but {MISSING}."
    if not _holds(signature, mandate_bytes(mandate)):
        return NO_MATCH, (
            "The mandate in this packet is not the mandate that was signed. It was changed "
            "after it was signed, or the signature belongs to something else."
        )
    key = signature["public_key"]
    if trusted_keys is not None and not any(same_key(key, listed) for listed in trusted_keys):
        return UNLISTED, (
            f"The mandate has not been changed since it was signed, but it was signed by a key "
            f"this forum has not been told about ({short(key)})."
        )
    return VALID, (
        f"The mandate has not been changed since it was signed with the key {short(key)} "
        "This does not show who holds that key."
    )


def check_seal(packet):
    """Return (status, sentence) for a packet's seal."""
    seal, named = packet.get("seal"), agent_key(packet)
    if seal is None:
        sentence = "The packet carries no seal."
        if named:
            sentence += (" The mandate names an agent key, and nothing here shows that the "
                         "packet came from the holder of that key.")
        return UNSEALED, sentence
    if _ed25519() is None:
        return NOT_CHECKED, f"The packet is sealed, but {MISSING}."
    if not _holds(seal, seal_bytes(packet)):
        return NO_MATCH, (
            "The packet is not the packet that was sealed. It was changed after it was "
            "sealed, or the seal belongs to something else."
        )
    key = seal["public_key"]
    if named and not same_key(key, named):
        return NOT_NAMED, (
            f"The packet has not been changed since it was sealed, but it was sealed with the "
            f"key {short(key)} The mandate names a different agent key ({short(named)})."
        )
    unchanged = f"The packet has not been changed since it was sealed with the key {short(key)}"
    if named:
        unchanged += ", the agent key the mandate names."
    elif "mandate" in packet:
        unchanged += " The mandate names no agent key to compare it with."
    return VALID, unchanged + " This does not show who holds that key."
