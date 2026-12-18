"""Optional: sign a mandate with Ed25519, and check the signature.

This needs the `cryptography` library. Without it, everything else in the
package still works and a signature is reported as "not checked".

What a signature shows: the mandate has not been changed since it was signed,
and which key signed it. What it does not show: who holds that key. Tying a
key to a person is not done here.

What is signed. The bytes signed are a context line followed by the canonical
form (RFC 8785, see canonical.py) of the mandate without its `signature`:

    b"open-door/mandate/0.2\\n" + canonical(mandate without "signature")

The context line says what kind of thing was signed and under which rule, so
that a signature made for one purpose cannot be presented as a signature for
another. The signature is plain Ed25519 as in RFC 8032, section 5.1.

Keys are kept as plain text files: the 32 raw bytes of the key in base64, on
one line. Lines beginning with # are comments. Two keys are the same key when
their bytes are the same, however the base64 was written.
"""

import base64
import binascii
import os

from .canonical import canonical

ALG = "Ed25519"
MANDATE_CONTEXT = b"open-door/mandate/0.2\n"

# Status identifiers. They are part of the JSON result and of the conformance vectors; the
# words a reader sees are in STATUS_WORDS.
VALID, NO_MATCH, NOT_CHECKED = "valid", "does_not_match", "not_checked"
UNSIGNED, UNLISTED = "unsigned", "key_not_listed"
STATUS_WORDS = {
    VALID: "valid",
    NO_MATCH: "does not match",
    NOT_CHECKED: "not checked",
    UNSIGNED: "unsigned",
    UNLISTED: "signed by a key this forum has not been told about",
}
MISSING = "the 'cryptography' library is not installed (pip install cryptography)"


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


def read_key(path):
    """Return the base64 text of a key file, without comments."""
    with open(path, encoding="utf-8") as handle:
        lines = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
    if len(lines) != 1:
        raise SigningError(f"{path}: expected one line of base64")
    return lines[0]


def read_trusted_keys(path):
    """Public keys a forum accepts: one base64 key per line, optionally followed by a label."""
    with open(path, encoding="utf-8") as handle:
        return {line.split()[0] for line in handle if line.strip() and not line.startswith("#")}


def _raw(text, what):
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise SigningError(f"the {what} is not base64") from None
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
    """Enough of a key to recognise it by."""
    return str(key)[:12] + "..."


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


def sign_mandate(packet, private_key):
    """Add `mandate.signature` to the packet, signing with the base64 private key."""
    key = _private(private_key)
    if not isinstance(packet.get("mandate"), dict):
        raise SigningError("the packet has no mandate to sign")
    mandate = packet["mandate"]
    mandate.pop("signature", None)
    mandate["signature"] = _signature(key, mandate_bytes(mandate))
    return packet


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
