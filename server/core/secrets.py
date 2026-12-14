# server/core/secrets.py
"""
Symmetric encryption for secrets stored at rest (e.g. GitHub PATs in the
Setting table).

The key is derived from AW_SECRET so no extra key management is required, but
that means rotating AW_SECRET invalidates stored ciphertext — affected secrets
simply need to be re-entered. Values that are not recognised as ciphertext are
returned unchanged, so pre-existing plaintext rows keep working until rewritten.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from .config import AW_SECRET

_PREFIX = "enc:v1:"


def _fernet() -> Fernet:
    # Fernet requires a 32-byte urlsafe-base64 key; derive one deterministically.
    key = base64.urlsafe_b64encode(hashlib.sha256(AW_SECRET.encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a secret for storage. Returns a prefixed, self-describing token."""
    if plaintext is None:
        return plaintext
    token = _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")
    return _PREFIX + token


def decrypt_secret(stored: str | None) -> str | None:
    """
    Decrypt a stored secret. Legacy plaintext (no prefix) is returned as-is so
    the app keeps working during the transition.
    """
    if not stored or not stored.startswith(_PREFIX):
        return stored
    try:
        return _fernet().decrypt(stored[len(_PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        # Key changed or data corrupted; fall back to the raw value rather than
        # crashing. The caller will get an auth failure and can re-enter it.
        return stored
