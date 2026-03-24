"""AES-256-GCM encryption re-export."""
from pyclaw.crypto.core import encrypt, decrypt, derive_key, is_encrypted

__all__ = ["encrypt", "decrypt", "derive_key", "is_encrypted"]
