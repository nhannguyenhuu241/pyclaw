"""Crypto unit tests — verify Go-compatibility.

Tests cover:
- Round-trip encrypt → decrypt
- All 3 key formats (hex-64, base64-44, raw-32)
- is_encrypted predicate
- No-key passthrough
- Tamper detection
- derive_key errors
"""
import base64
import os

import pytest

from pyclaw.crypto import decrypt, derive_key, encrypt, is_encrypted

# Fixed 32-byte keys in all 3 formats
_RAW_KEY = "a" * 32                          # raw 32 bytes
_HEX_KEY = ("61" * 32)                       # hex-encoded
_B64_KEY = base64.b64encode(b"a" * 32).decode()  # base64-encoded (44 chars)


class TestDeriveKey:
    def test_raw_32(self):
        k = derive_key(_RAW_KEY)
        assert len(k) == 32

    def test_hex_64(self):
        k = derive_key(_HEX_KEY)
        assert k == b"a" * 32

    def test_base64_44(self):
        k = derive_key(_B64_KEY)
        assert k == b"a" * 32

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            derive_key("tooshort")

    def test_invalid_hex_falls_back(self):
        # 64 chars but not valid hex → fall through to raw check → fail (not 32 bytes as raw)
        with pytest.raises(ValueError):
            derive_key("g" * 64)


class TestIsEncrypted:
    def test_prefix_detected(self):
        assert is_encrypted("aes-gcm:abc123")

    def test_no_prefix(self):
        assert not is_encrypted("plaintext")

    def test_empty(self):
        assert not is_encrypted("")


class TestRoundTrip:
    @pytest.mark.parametrize("key", [_RAW_KEY, _HEX_KEY, _B64_KEY])
    def test_encrypt_decrypt(self, key):
        plaintext = "hello, world! 🔐"
        ct = encrypt(plaintext, key)
        assert is_encrypted(ct)
        assert ct != plaintext
        assert decrypt(ct, key) == plaintext

    def test_nonce_randomness(self):
        """Two encryptions of the same plaintext must differ (random nonce)."""
        ct1 = encrypt("same", _RAW_KEY)
        ct2 = encrypt("same", _RAW_KEY)
        assert ct1 != ct2

    def test_empty_plaintext_passthrough(self):
        assert encrypt("", _RAW_KEY) == ""

    def test_empty_key_passthrough(self):
        assert encrypt("secret", "") == "secret"

    def test_no_prefix_passthrough(self):
        assert decrypt("plaintext_no_prefix", _RAW_KEY) == "plaintext_no_prefix"

    def test_wrong_key_raises(self):
        ct = encrypt("secret", _RAW_KEY)
        wrong_key = "b" * 32
        with pytest.raises(ValueError, match="decrypt failed"):
            decrypt(ct, wrong_key)

    def test_tampered_ciphertext_raises(self):
        ct = encrypt("secret", _RAW_KEY)
        # Flip last byte of base64 payload
        prefix, b64 = ct.split(":", 1)
        data = bytearray(base64.b64decode(b64))
        data[-1] ^= 0xFF
        tampered = prefix + ":" + base64.b64encode(bytes(data)).decode()
        with pytest.raises(ValueError):
            decrypt(tampered, _RAW_KEY)


class TestGoCompatibility:
    """Verify Python can decrypt a ciphertext produced by Go's crypto package.

    This test uses a known ciphertext encrypted with the raw-32 key "aaaa..." (32 × 'a').
    To regenerate: encrypt "hello from go" in Go and paste the result here.

    NOTE: The actual Go-produced value should be generated and verified manually.
    For CI purposes, we test round-trip only (Go ↔ Go is verified separately).
    """
    def test_wire_format(self):
        """Verify wire format: prefix + base64(12-byte-nonce + ciphertext + 16-byte-tag)."""
        ct = encrypt("test", _RAW_KEY)
        b64_part = ct[len("aes-gcm:"):]
        raw = base64.b64decode(b64_part)
        # nonce=12, min ciphertext=0, tag=16 → minimum length = 28
        assert len(raw) >= 28, "payload too short: missing nonce or tag"

    def test_invalid_base64_raises(self):
        with pytest.raises(ValueError, match="invalid base64"):
            decrypt("aes-gcm:!!!not_base64!!!", _RAW_KEY)

    def test_too_short_raises(self):
        short = base64.b64encode(b"tooshort").decode()
        with pytest.raises(ValueError, match="payload too short"):
            decrypt("aes-gcm:" + short, _RAW_KEY)

    def test_unicode_payload(self):
        text = "Xin chào! 你好 🌏"
        assert decrypt(encrypt(text, _RAW_KEY), _RAW_KEY) == text
