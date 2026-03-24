"""AES-256-GCM encryption — Go-compatible.

Wire format: "aes-gcm:" + base64(nonce[12] + ciphertext + tag[16])
Key formats: hex-64 chars (32 bytes), base64-44 chars (32 bytes), raw-32 bytes.
"""
import base64
import binascii
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_PREFIX = "aes-gcm:"


def derive_key(key: str) -> bytes:
    """Convert key string to 32-byte AES key. Raises ValueError on bad input."""
    # Hex-encoded: 64 hex chars = 32 bytes
    if len(key) == 64:
        try:
            b = binascii.unhexlify(key)
            if len(b) == 32:
                return b
        except binascii.Error:
            pass

    # Base64-encoded: 44 chars = 32 bytes
    if len(key) == 44 and key.endswith("="):
        try:
            b = base64.b64decode(key)
            if len(b) == 32:
                return b
        except Exception:
            pass

    # Raw 32 bytes
    if len(key) == 32:
        return key.encode() if isinstance(key, str) else key

    raise ValueError(
        "encryption key must be 32 bytes "
        "(hex-encoded 64 chars, base64 44 chars, or raw 32 bytes)"
    )


def is_encrypted(value: str) -> bool:
    return value.startswith(_PREFIX)


def encrypt(plaintext: str, key: str) -> str:
    """Encrypt using AES-256-GCM. Returns 'aes-gcm:' + base64(nonce+ciphertext+tag)."""
    if not key or not plaintext:
        return plaintext

    key_bytes = derive_key(key)
    nonce = os.urandom(12)
    aesgcm = AESGCM(key_bytes)
    # AESGCM.encrypt returns ciphertext+tag (tag appended)
    ct_and_tag = aesgcm.encrypt(nonce, plaintext.encode(), None)
    payload = nonce + ct_and_tag
    return _PREFIX + base64.b64encode(payload).decode()


def decrypt(ciphertext: str, key: str) -> str:
    """Decrypt AES-256-GCM ciphertext produced by Encrypt (Go or Python).
    If value lacks the prefix, returns as-is (backwards compat).
    """
    if not key or not ciphertext:
        return ciphertext

    if not is_encrypted(ciphertext):
        return ciphertext

    try:
        data = base64.b64decode(ciphertext[len(_PREFIX):])
    except Exception:
        raise ValueError("decrypt failed: invalid base64 encoding")

    if len(data) < 28:  # nonce(12) + tag(16) minimum
        raise ValueError("decrypt failed: payload too short")

    key_bytes = derive_key(key)
    nonce = data[:12]
    ct_and_tag = data[12:]

    aesgcm = AESGCM(key_bytes)
    try:
        plaintext = aesgcm.decrypt(nonce, ct_and_tag, None)
        return plaintext.decode()
    except Exception:
        raise ValueError("decrypt failed: invalid key or corrupted data")
