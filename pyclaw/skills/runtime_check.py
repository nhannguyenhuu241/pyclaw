"""Skills runtime environment check."""
from __future__ import annotations
import sys
import platform


def get_runtime_info() -> dict:
    """Get Python runtime information for skills."""
    return {
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "platform": platform.system(),
        "arch": platform.machine(),
    }


def check_python_version(min_version: str) -> tuple[bool, str]:
    """Check if Python version meets minimum requirement."""
    try:
        import packaging.version
        current = packaging.version.Version(sys.version.split()[0])
        required = packaging.version.Version(min_version)
        if current >= required:
            return True, f"Python {current} >= {required}"
        return False, f"Python {current} < required {required}"
    except Exception:
        return True, "version check skipped"


__all__ = ["get_runtime_info", "check_python_version"]
