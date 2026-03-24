"""Skill dependency management — scan, check, install Python dependencies.

Mirrors Go's internal/skills/dep_scanner.go + dep_checker.go + dep_installer.go.

Security: only installs packages from tenant allowlist; runs with timeout.
"""
from __future__ import annotations

import asyncio
import ast
import importlib.util
import sys
from pathlib import Path
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.skills.deps")

_INSTALL_TIMEOUT = 60  # seconds
_STDLIB_MODULES: frozenset[str] = frozenset(sys.stdlib_module_names)  # type: ignore[attr-defined]

# Default allowlist of safe installable packages
_DEFAULT_ALLOWLIST: frozenset[str] = frozenset({
    "httpx", "requests", "aiohttp", "pydantic", "orjson", "rich",
    "pandas", "numpy", "pillow", "beautifulsoup4", "lxml", "markdown",
    "jinja2", "pyyaml", "toml", "python-dotenv", "tqdm", "click",
    "cryptography", "boto3", "google-cloud-storage", "openai", "anthropic",
})


def scan_imports(content: str) -> list[str]:
    """Parse Python source and extract third-party import names."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module.split(".")[0])
    # Filter: only third-party (not stdlib, not relative)
    third_party = [
        m for m in imports
        if m and m not in _STDLIB_MODULES and not m.startswith("_")
    ]
    return sorted(set(third_party))


def check_installed(packages: list[str]) -> tuple[list[str], list[str]]:
    """Check which packages are installed. Returns (installed, missing)."""
    installed, missing = [], []
    for pkg in packages:
        if importlib.util.find_spec(pkg) is not None:
            installed.append(pkg)
        else:
            missing.append(pkg)
    return installed, missing


async def install_packages(
    packages: list[str],
    allowlist: Optional[frozenset[str]] = None,
) -> tuple[list[str], list[str]]:
    """Install missing packages via pip. Returns (installed, failed).

    Only installs packages on the allowlist for security.
    """
    if not packages:
        return [], []

    allowed = allowlist if allowlist is not None else _DEFAULT_ALLOWLIST
    to_install = [p for p in packages if p.lower() in allowed]
    blocked = [p for p in packages if p.lower() not in allowed]

    if blocked:
        logger.warning("skills.deps_blocked", packages=blocked)

    if not to_install:
        return [], packages

    cmd = [sys.executable, "-m", "pip", "install", "--quiet", *to_install]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=_INSTALL_TIMEOUT)
        if proc.returncode == 0:
            logger.info("skills.deps_installed", packages=to_install)
            return to_install, blocked
        else:
            err = stderr.decode()[:200] if stderr else ""
            logger.error("skills.deps_install_failed", packages=to_install, error=err)
            return [], packages
    except asyncio.TimeoutError:
        logger.error("skills.deps_install_timeout", packages=to_install)
        return [], packages
    except Exception as exc:
        logger.error("skills.deps_install_error", error=str(exc))
        return [], packages


def check_python_version(min_version: str) -> bool:
    """Check if current Python meets minimum version requirement."""
    if not min_version:
        return True
    try:
        parts = [int(x) for x in min_version.strip().split(".")]
        current = sys.version_info[:len(parts)]
        return tuple(current) >= tuple(parts)
    except Exception:
        return True
