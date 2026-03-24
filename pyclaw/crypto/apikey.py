"""API key hashing utilities."""
import hashlib
import hmac
import secrets


def hash_api_key(key: str) -> str:
    """SHA-256 hash of an API key for storage."""
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key(prefix: str = "gck") -> tuple[str, str]:
    """Generate a new API key and its hash. Returns (raw_key, hash)."""
    raw = f"{prefix}_{secrets.token_urlsafe(32)}"
    return raw, hash_api_key(raw)


def compare_api_key(provided: str, stored_hash: str) -> bool:
    """Constant-time comparison of provided key with stored hash."""
    provided_hash = hash_api_key(provided)
    return hmac.compare_digest(provided_hash, stored_hash)
