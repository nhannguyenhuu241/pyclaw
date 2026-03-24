"""Skills grants + agent skills + skill dependency endpoints.

Mirrors Go's internal/http/skills_grants.go + skills.go (agent skills).
"""
from __future__ import annotations
from typing import Any
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request
from pyclaw import context as ctx_module, db as db_module
from pyclaw.auth import authenticate

router = APIRouter(prefix="/v1/skills", tags=["skills-grants"])


# ── Skill grants ──────────────────────────────────────────────────────────────

@router.get("/{skill_id}/grants", dependencies=[Depends(authenticate)])
async def list_skill_grants(skill_id: UUID) -> dict[str, Any]:
    from pyclaw.store.pg.skills import PGSkillStore
    grants = await PGSkillStore(db_module.get()).list_grants(skill_id)
    return {"skill_id": str(skill_id), "grants": grants}


@router.post("/{skill_id}/grants/agent", status_code=201, dependencies=[Depends(authenticate)])
async def grant_agent_skill(skill_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    agent_id_str = str(body.get("agent_id") or body.get("agentId") or "")
    if not agent_id_str:
        raise HTTPException(status_code=400, detail={"error": "agent_id required"})
    from pyclaw.store.pg.skills import PGSkillStore
    user_id = ctx_module.get_user_id() or ""
    await PGSkillStore(db_module.get()).grant(skill_id, agent_id_str, granted_by=user_id)
    return {"skill_id": str(skill_id), "agent_id": agent_id_str, "granted": True}


@router.delete("/{skill_id}/grants/agent/{agent_id}", status_code=204, dependencies=[Depends(authenticate)])
async def revoke_agent_skill(skill_id: UUID, agent_id: str) -> None:
    from pyclaw.store.pg.skills import PGSkillStore
    await PGSkillStore(db_module.get()).revoke(skill_id, agent_id)


@router.post("/{skill_id}/grants/user", status_code=201, dependencies=[Depends(authenticate)])
async def grant_user_skill(skill_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    user_id = str(body.get("user_id") or body.get("userId") or "")
    if not user_id:
        raise HTTPException(status_code=400, detail={"error": "user_id required"})
    from pyclaw.store.pg.skills import PGSkillStore
    granted_by = ctx_module.get_user_id() or ""
    await PGSkillStore(db_module.get()).grant(skill_id, user_id, granted_by=granted_by)
    return {"skill_id": str(skill_id), "user_id": user_id, "granted": True}


@router.delete("/{skill_id}/grants/user/{user_id}", status_code=204, dependencies=[Depends(authenticate)])
async def revoke_user_skill(skill_id: UUID, user_id: str) -> None:
    from pyclaw.store.pg.skills import PGSkillStore
    await PGSkillStore(db_module.get()).revoke(skill_id, user_id)


@router.post("/{skill_id}/toggle", dependencies=[Depends(authenticate)])
async def toggle_skill(skill_id: UUID, request: Request) -> dict[str, Any]:
    body = await request.json()
    enabled = bool(body.get("enabled", True))
    from pyclaw.store.pg.skills import PGSkillStore
    status = "active" if enabled else "disabled"
    await PGSkillStore(db_module.get()).update(skill_id, {"status": status})
    return {"skill_id": str(skill_id), "enabled": enabled}


# ── Agent skills ──────────────────────────────────────────────────────────────

@router.get("/runtimes", dependencies=[Depends(authenticate)])
async def list_runtimes() -> dict[str, Any]:
    """List available runtime environments for skills."""
    import sys
    return {"runtimes": [{"name": "python", "version": sys.version.split()[0], "available": True}]}


# ── Skill dependency management ───────────────────────────────────────────────

@router.post("/install-deps", dependencies=[Depends(authenticate)])
async def install_skill_deps(request: Request) -> dict[str, Any]:
    """Install dependencies for one or more skills."""
    body = await request.json()
    packages = body.get("packages") or []
    if not packages:
        raise HTTPException(status_code=400, detail={"error": "packages required"})
    from pyclaw.skills.deps import install_packages
    installed, failed = await install_packages(packages)
    return {"installed": installed, "failed": failed}


@router.post("/rescan-deps", dependencies=[Depends(authenticate)])
async def rescan_skill_deps() -> dict[str, Any]:
    """Rescan all skills for missing dependencies."""
    from pyclaw.skills.deps import check_installed, scan_imports
    user_id = ctx_module.get_user_id() or ""
    from pyclaw.store.pg.skills import PGSkillStore
    skills = await PGSkillStore(db_module.get()).list(owner_id=user_id, limit=100)
    missing_all = []
    for skill in skills:
        content = await PGSkillStore(db_module.get()).get_content(skill.id)
        if content:
            imports = scan_imports(content)
            _, missing = check_installed(imports)
            missing_all.extend(missing)
    return {"missing_packages": list(set(missing_all)), "scanned_skills": len(skills)}
