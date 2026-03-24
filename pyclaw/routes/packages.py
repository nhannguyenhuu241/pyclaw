"""Packages endpoint — /v1/packages

Mirrors Go's internal/http/packages.go.
Runtime package list and install via pip.
Security: only packages matching allowlist can be installed.
"""
from __future__ import annotations

import re
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/packages", tags=["packages"])

# Package name validation (mirrors Go's validPkgName regex)
_VALID_PKG = re.compile(r'^[a-zA-Z0-9@][a-zA-Z0-9._+\-/@]*$')


@router.get("", dependencies=[Depends(authenticate)])
async def list_packages() -> dict[str, Any]:
    """List installed Python packages."""
    try:
        import importlib.metadata as meta
        packages = []
        for dist in sorted(meta.distributions(), key=lambda d: d.metadata.get("Name", "")):
            name = dist.metadata.get("Name", "")
            version = dist.metadata.get("Version", "")
            if name:
                packages.append({"name": name, "version": version})
        return {"packages": packages, "count": len(packages)}
    except Exception as exc:
        return {"packages": [], "error": str(exc)}


@router.post("/install", dependencies=[Depends(authenticate)])
async def install_package(request: Request) -> dict[str, Any]:
    """Install a Python package via pip (admin only, allowlist enforced)."""
    body = await request.json()
    package = str(body.get("package") or "")
    if not package:
        raise HTTPException(status_code=400, detail={"error": "package name required"})
    if not _VALID_PKG.match(package):
        raise HTTPException(status_code=400, detail={"error": f"invalid package name: {package}"})

    # Security: check against allowlist
    from pyclaw.skills.deps import _DEFAULT_ALLOWLIST
    pkg_base = package.split("[")[0].lower()  # handle extras like "package[extra]"
    if pkg_base not in _DEFAULT_ALLOWLIST:
        raise HTTPException(status_code=403, detail={"error": f"package '{pkg_base}' not in install allowlist"})

    from pyclaw.skills.deps import install_packages
    installed, failed = await install_packages([pkg_base])
    if failed:
        raise HTTPException(status_code=500, detail={"error": f"failed to install {package}"})
    return {"installed": installed, "package": package}


@router.get("/check/{package_name}", dependencies=[Depends(authenticate)])
async def check_package(package_name: str) -> dict[str, Any]:
    """Check if a package is installed."""
    import importlib.util
    installed = importlib.util.find_spec(package_name) is not None
    version = ""
    if installed:
        try:
            import importlib.metadata as meta
            version = meta.version(package_name)
        except Exception:
            pass
    return {"package": package_name, "installed": installed, "version": version}
