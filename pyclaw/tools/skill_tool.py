"""Skill search, use, manage, and publish tools.

Mirrors Go's internal/tools/skill_search.go + use_skill.go + skill_manage.go + publish_skill.go.
"""
from __future__ import annotations

import uuid
from typing import Any

from pyclaw.tools.registry import ToolResult


class SkillSearchTool:
    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "skill_search"

    def tool_description(self) -> str:
        return "Search available skills by keyword. Returns relevant skills with descriptions."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "limit": {"type": "integer", "description": "Max results (default: 5)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        query = str(arguments.get("query") or "")
        limit = int(arguments.get("limit") or 5)
        if not query:
            return ToolResult.error("query is required")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.skills import PGSkillStore
        from pyclaw.skills.search import bm25_search
        from pyclaw.skills.loader import SkillMeta

        user_id = str(context.get("user_id") or "")
        store = PGSkillStore(self._pool)
        all_skills = await store.list(owner_id=user_id, limit=200)

        # Convert to SkillMeta for BM25
        metas = []
        for s in all_skills:
            m = SkillMeta()
            m.name = s.name
            m.slug = s.slug
            m.description = s.description or ""
            m.tags = s.tags or []
            metas.append(m)

        results = bm25_search(query, metas, limit=limit)
        if not results:
            return ToolResult.ok(f"No skills found matching '{query}'.")

        lines = [f"Skills matching '{query}':"]
        for skill, score in results:
            lines.append(f"- {skill.name} (slug: {skill.slug}): {skill.description or 'No description'}")
        return ToolResult.ok("\n".join(lines))


class UseSkillTool:
    """Load and execute a skill — injects skill content into agent context."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "use_skill"

    def tool_description(self) -> str:
        return "Load a skill's content and instructions, then follow them to complete the task."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["slug"],
            "properties": {
                "slug": {"type": "string", "description": "Skill slug identifier"},
                "input": {"type": "string", "description": "Input to pass to the skill"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        slug = str(arguments.get("slug") or "")
        user_input = str(arguments.get("input") or "")
        if not slug:
            return ToolResult.error("slug is required")

        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.skills import PGSkillStore
        user_id = str(context.get("user_id") or "")
        store = PGSkillStore(self._pool)
        skill = await store.get_by_slug(slug, user_id)
        if not skill:
            return ToolResult.error(f"skill '{slug}' not found")

        content = await store.get_content(skill.id) or ""
        if not content:
            return ToolResult.error(f"skill '{slug}' has no content")

        result = f"## Skill: {skill.name}\n\n{content}"
        if user_input:
            result += f"\n\n## Your Input\n{user_input}"
        return ToolResult.ok(result)


class ManageSkillTool:
    """Create, update, delete, and list skills via tool interface."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "manage_skill"

    def tool_description(self) -> str:
        return "Create, update, or delete skills. Actions: create, update, delete, list."

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {"type": "string", "enum": ["create", "update", "delete", "list"]},
                "name": {"type": "string", "description": "Skill name (for create)"},
                "slug": {"type": "string", "description": "Skill slug (URL-safe)"},
                "description": {"type": "string"},
                "content": {"type": "string", "description": "SKILL.md content"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "visibility": {"type": "string", "enum": ["private", "public"]},
                "skill_id": {"type": "string", "description": "Skill ID (for update/delete)"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        action = str(arguments.get("action") or "")
        if not self._pool:
            try:
                from pyclaw import db as db_module
                self._pool = db_module.get()
            except Exception:
                return ToolResult.error("database not available")

        from pyclaw.store.pg.skills import PGSkillStore
        from pyclaw.store.models import SkillData
        user_id = str(context.get("user_id") or "")
        store = PGSkillStore(self._pool)

        if action == "list":
            skills = await store.list(owner_id=user_id, limit=50)
            if not skills:
                return ToolResult.ok("No skills found.")
            lines = [f"Your skills ({len(skills)}):"]
            for s in skills:
                lines.append(f"- {s.name} (slug: {s.slug}, v{s.version})")
            return ToolResult.ok("\n".join(lines))

        elif action == "create":
            name = str(arguments.get("name") or "")
            slug = str(arguments.get("slug") or "")
            if not name or not slug:
                return ToolResult.error("name and slug required for create")
            skill = SkillData(
                name=name, slug=slug,
                description=str(arguments.get("description") or ""),
                owner_id=user_id,
                visibility=str(arguments.get("visibility") or "private"),
                tags=arguments.get("tags") or [],
            )
            created = await store.create(skill)
            content = str(arguments.get("content") or "")
            if content:
                await store.set_content(created.id, content)
            return ToolResult.ok(f"Skill created: {created.slug} (id: {created.id})")

        elif action == "update":
            skill_id_str = str(arguments.get("skill_id") or "")
            if not skill_id_str:
                return ToolResult.error("skill_id required for update")
            try:
                skill_id = uuid.UUID(skill_id_str)
            except ValueError:
                return ToolResult.error("invalid skill_id")
            updates = {k: v for k, v in arguments.items() if k in ("name", "description", "tags", "visibility")}
            if updates:
                await store.update(skill_id, updates)
            content = str(arguments.get("content") or "")
            if content:
                await store.set_content(skill_id, content)
            return ToolResult.ok(f"Skill {skill_id_str} updated.")

        elif action == "delete":
            skill_id_str = str(arguments.get("skill_id") or arguments.get("slug") or "")
            if not skill_id_str:
                return ToolResult.error("skill_id or slug required for delete")
            try:
                skill_id = uuid.UUID(skill_id_str)
                await store.delete(skill_id)
            except ValueError:
                skill = await store.get_by_slug(skill_id_str, user_id)
                if not skill:
                    return ToolResult.error(f"skill not found: {skill_id_str}")
                await store.delete(skill.id)
            return ToolResult.ok(f"Skill deleted: {skill_id_str}")

        return ToolResult.error(f"invalid action: {action}")
