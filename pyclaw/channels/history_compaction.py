"""LLM-based compaction of pending message history.

Mirrors Go internal/channels/history_compaction.go.
When message count exceeds threshold, summarize old messages and replace
them with a single summary record, keeping only the most recent messages intact.
"""
from __future__ import annotations

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.channels.history_compaction")

_SUMMARY_SYSTEM = (
    "You are a concise summarizer. Summarize the following chat messages "
    "into a brief paragraph (3-5 sentences). Preserve key facts, decisions, "
    "and context relevant to an ongoing conversation."
)


async def compact_pending_history(
    pool,
    provider,
    model: str,
    channel_name: str,
    history_key: str,
    keep_recent: int = 15,
    max_tokens: int = 4096,
) -> tuple[int, str]:
    """Summarize and compact pending messages.

    Fetches all rows, summarizes the older ones via LLM, deletes all old rows,
    inserts summary as a single record, then re-inserts the kept recent rows.

    Returns (remaining_count, summary_text).
    """
    if pool is None or provider is None:
        return 0, ""

    # Fetch all messages ordered by time
    fetch_sql = """
        SELECT id, sender, sender_id, body, message_id, created_at
        FROM channel_pending_history
        WHERE channel_name = $1 AND history_key = $2
        ORDER BY created_at ASC
    """
    try:
        rows = await pool.fetch(fetch_sql, channel_name, history_key)
    except Exception as exc:
        logger.warning("history_compaction.fetch_error", key=history_key, error=str(exc))
        return 0, ""

    if not rows:
        return 0, ""

    total = len(rows)
    if total <= keep_recent:
        return total, ""

    # Split: rows to summarize vs rows to keep
    to_summarize = rows[: total - keep_recent]
    to_keep = rows[total - keep_recent :]

    # Build text for summarization
    lines = []
    for row in to_summarize:
        lines.append(f"{row['sender']}: {row['body']}")
    conversation_text = "\n".join(lines)

    # Call LLM for summary
    summary = ""
    try:
        from pyclaw.providers.types import ChatRequest, Message

        request = ChatRequest(
            model=model,
            messages=[
                Message(role="system", content=_SUMMARY_SYSTEM),
                Message(role="user", content=conversation_text),
            ],
            max_tokens=max_tokens,
        )
        response = await provider.chat(request)
        summary = (response.content or "").strip()
    except Exception as exc:
        logger.warning("history_compaction.llm_error", key=history_key, error=str(exc))
        # Fallback: simple truncated text
        summary = f"[Summary of {len(to_summarize)} messages]\n" + conversation_text[:500]

    # Delete all old records and re-insert summary + kept rows
    delete_sql = """
        DELETE FROM channel_pending_history
        WHERE channel_name = $1 AND history_key = $2
    """
    insert_summary_sql = """
        INSERT INTO channel_pending_history (channel_name, history_key, sender, sender_id, body, message_id)
        VALUES ($1, $2, '[summary]', '', $3, '')
    """
    insert_row_sql = """
        INSERT INTO channel_pending_history (channel_name, history_key, sender, sender_id, body, message_id, created_at)
        VALUES ($1, $2, $3, $4, $5, $6, $7)
    """
    try:
        async with pool.transaction():
            await pool.execute(delete_sql, channel_name, history_key)
            await pool.execute(insert_summary_sql, channel_name, history_key, summary)
            for row in to_keep:
                await pool.execute(
                    insert_row_sql,
                    channel_name,
                    history_key,
                    row["sender"],
                    row["sender_id"],
                    row["body"],
                    row["message_id"] or "",
                    row["created_at"],
                )
    except Exception as exc:
        logger.warning("history_compaction.write_error", key=history_key, error=str(exc))
        return total, summary

    remaining = 1 + len(to_keep)  # summary record + kept rows
    logger.info(
        "history_compaction.done",
        key=history_key,
        summarized=len(to_summarize),
        remaining=remaining,
    )
    return remaining, summary


async def maybe_compact(
    pool,
    provider,
    model: str,
    channel_name: str,
    history_key: str,
    current_count: int,
    threshold: int = 50,
    keep_recent: int = 15,
    max_tokens: int = 4096,
) -> bool:
    """Check if compaction is needed and run it. Returns True if compaction ran."""
    if current_count < threshold:
        return False

    logger.info(
        "history_compaction.triggered",
        key=history_key,
        count=current_count,
        threshold=threshold,
    )
    await compact_pending_history(
        pool=pool,
        provider=provider,
        model=model,
        channel_name=channel_name,
        history_key=history_key,
        keep_recent=keep_recent,
        max_tokens=max_tokens,
    )
    return True
