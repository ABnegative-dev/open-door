"""Optional: sign a mandate with Ed25519, and check the signature.

This needs the `cryptography` library. Without it, everything else in the
package still works and a signature is reported as "not checked".

What a signature shows: the mandate has not been changed since it was signed,
and which key signed it. What it does not show: who holds that key. Tying a
key to a person is not done here.

Keys are kept as plain text files: the 32 raw bytes of the key in base64, on
one line. Lines beginning with # are comments.

The bytes that are signed are the mandate without its `signature`, written as
UTF-8 JSON with sorted keys and no spaces between tokens.
"""

import base64
import binascii
import json
import os

ALG = "Ed25519"
SIGNED = "mandate-without-signature, canonical JSON"
VALID, NO_MATCH, UNSIGNED, NOT_CHECKED, UNLISTED = (
    "valid", "does not match", "unsigned", "not checked", "valid, key not listed",
)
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


def canonical(mandate):
    """The bytes that are signed."""
    unsigned = {key: value for key, value in mandate.items() if key != "signature"}
    return json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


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
    except (binascii.Error, ValueError):
        raise SigningError(f"the {what} is not base64") from None
    if len(raw) != (64 if what == "signature" else 32):
        raise SigningError(f"the {what} has the wrong length")
    return raw


def keygen(out_dir, comment="Open Door mandate key."):
    """Write mandate-key.private and mandate-key.public into out_dir."""
    ed25519 = _ed25519()
    if ed25519 is None:
        raise SigningError(MISSING)
    from cryptography.hazmat.primitives import serialization
    private = ed25519.Ed25519PrivateKey.generate()
    secret = private.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for name, raw, note in (
        ("mandate-key.private", secret, "PRIVATE half. Keep it to yourself."),
        ("mandate-key.public", public, "Public half. Safe to share."),
    ):
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(f"# {comment} Ed25519, raw key in base64. {note}\n")
            handle.write(base64.b64encode(raw).decode("ascii") + "\n")
        paths.append(path)
    return paths


def sign_mandate(packet, private_key):
    """Add `mandate.signature` to the packet, signing with the base64 private key."""
    ed25519 = _ed25519()
    if ed25519 is None:
        raise SigningError(MISSING)
    if not isinstance(packet.get("mandate"), dict):
        raise SigningError("the packet has no mandate to sign")
    from cryptography.hazmat.primitives import serialization
    key = ed25519.Ed25519PrivateKey.from_private_bytes(_raw(private_key, "private key"))
    mandate = packet["mandate"]
    mandate.pop("signature", None)
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    mandate["signature"] = {
        "alg": ALG,
        "public_key": base64.b64encode(public).decode("ascii"),
        "value": base64.b64encode(key.sign(canonical(mandate))).decode("ascii"),
        "signed": SIGNED,
    }
    return packet


def check_signature(mandate, trusted_keys=None):
    """Return (status, sentence) for a mandate's signature."""
    signature = mandate.get("signature")
    if signature is None:
        return UNSIGNED, "The mandate carries no signature."
    ed25519 = _ed25519()
    if ed25519 is None:
        return NOT_CHECKED, f"The mandate is signed, but {MISSING}."
    short = str(signature.get("public_key", ""))[:12]
    try:
        if signature.get("alg") != ALG:
            raise SigningError("unknown algorithm")
        key = ed25519.Ed25519PublicKey.from_public_bytes(_raw(signature["public_key"], "public key"))
        key.verify(_raw(signature["value"], "signature"), canonical(mandate))
    except Exception:  # an unreadable signature and a wrong one come to the same thing
        return NO_MATCH, (
            "The mandate in this packet is not the mandate that was signed. It was changed "
            "after it was signed, or the signature belongs to something else."
        )
    if trusted_keys is not None and signature["public_key"] not in trusted_keys:
        return UNLISTED, (
            f"The mandate has not been changed since it was signed, but it was signed by a key "
            f"this forum has not been told about ({short}...)."
        )
    return VALID, (
        f"The mandate has not been changed since it was signed with the key {short}... "
        "This does not show who holds that key."
    )
