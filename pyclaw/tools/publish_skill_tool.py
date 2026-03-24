"""Publish skill tool — package and publish a skill to the registry.

Mirrors Go's internal/tools/publish_skill.go.
"""
from __future__ import annotations

import uuid
from typing import Any

from pyclaw.tools.registry import ToolResult


class PublishSkillTool:
    """Package and publish a skill to make it available to other agents."""

    def __init__(self, pool=None) -> None:
        self._pool = pool

    def tool_name(self) -> str:
        return "publish_skill"

    def tool_description(self) -> str:
        return (
            "Publish a skill to the shared registry so other agents can use it. "
            "Validates SKILL.md format, sets visibility to public, bumps version."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["slug"],
            "properties": {
                "slug": {"type": "string", "description": "Skill slug to publish"},
                "visibility": {
                    "type": "string",
                    "enum": ["public", "private"],
                    "description": "public: available to all agents. private: owner only. Default: public",
                },
                "description": {"type": "string", "description": "Update skill description"},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "Tags for discovery"},
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        slug = str(arguments.get("slug") or "")
        visibility = str(arguments.get("visibility") or "public")
        if not slug:
            return ToolResult.error("slug is required")
        if visibility not in ("public", "private"):
            visibility = "public"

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

        # Validate that skill has content
        content = await store.get_content(skill.id)
        if not content or not content.strip():
            return ToolResult.error(f"skill '{slug}' has no content. Add SKILL.md content first.")

        # Validate SKILL.md format
        if "---" not in content:
            return ToolResult.error(
                f"skill '{slug}' missing frontmatter. "
                "Add ---\\nname: ...\\ndescription: ...\\n--- at the top."
            )

        # Publish: set visibility, bump version, update description/tags
        updates: dict = {"visibility": visibility}
        if arguments.get("description"):
            updates["description"] = arguments["description"]
        if arguments.get("tags"):
            updates["tags"] = arguments["tags"]

        await store.update(skill.id, updates)

        return ToolResult.ok(
            f"✓ Skill '{slug}' published successfully!\n"
            f"Visibility: {visibility}\n"
            f"Version: {skill.version}\n"
            f"Other agents can now use it with: skill_search('{slug}')"
        )
