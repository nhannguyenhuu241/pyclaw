"""List installed Python packages for skills runtime info."""
from __future__ import annotations
import importlib.metadata


def list_installed_packages() -> list[dict]:
    """List all installed Python packages with versions."""
    packages = []
    for dist in importlib.metadata.distributions():
        packages.append({
            "name": dist.metadata["Name"],
            "version": dist.metadata["Version"],
        })
    return sorted(packages, key=lambda p: p["name"].lower())


def is_package_installed(name: str) -> bool:
    """Check if a package is installed."""
    try:
        importlib.metadata.version(name)
        return True
    except importlib.metadata.PackageNotFoundError:
        return False


def get_package_version(name: str) -> str:
    """Get installed version of a package."""
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return ""


__all__ = ["list_installed_packages", "is_package_installed", "get_package_version"]
