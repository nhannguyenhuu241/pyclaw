"""Team task embedding — vector search for tasks."""
from __future__ import annotations

from uuid import UUID


class TeamsTasksEmbeddingMixin:
    async def update_task_embedding(
        self, task_id: UUID, embedding: list[float], tenant_id: UUID
    ) -> None:
        """UPDATE team_tasks SET embedding=$1::vector WHERE id=$2"""
        try:
            vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
            await self._pool.execute(
                "UPDATE team_tasks SET embedding = $1::vector WHERE id = $2",
                vec_str,
                task_id,
            )
        except Exception:
            pass  # pgvector may not be installed

    async def search_similar_tasks(
        self,
        embedding: list[float],
        team_id: UUID,
        tenant_id: UUID,
        limit: int = 10,
    ) -> list[dict]:
        """Vector similarity search on team_tasks."""
        try:
            vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
            rows = await self._pool.fetch(
                """SELECT id, title, status, assignee_id,
                          embedding <=> $1::vector AS distance
                   FROM team_tasks
                   WHERE team_id = $2 AND tenant_id = $3 AND embedding IS NOT NULL
                   ORDER BY distance ASC LIMIT $4""",
                vec_str,
                team_id,
                tenant_id,
                limit,
            )
            return [dict(r) for r in rows]
        except Exception:
            return []
