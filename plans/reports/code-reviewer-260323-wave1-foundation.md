# Code Review Summary — Wave 1 Foundation

**Date:** 2026-03-23
**Reviewer:** code-reviewer

---

## Scope

- Files reviewed: `pyclaw/crypto.py`, `pyclaw/auth.py`, `pyclaw/main.py`, `pyclaw/context.py`, `pyclaw/store/models.py`, `pyclaw/store/pg/agents.py`, `pyclaw/store/pg/api_keys.py`, `pyclaw/store/pg/sessions.py`, `pyclaw/routes/agents.py`
- Lines of code analyzed: ~550
- Review focus: Wave 1 Go→Python Strangler Fig migration — security, correctness, async patterns

---

## Overall Assessment

Code is generally well-structured and mirrors the Go implementation faithfully. No ORMs, raw parameterized SQL throughout. The three critical issues below must be fixed before production; the rest are low-risk.

---

## Critical Issues (Must Fix)

### C1 — `ContextVar` leaked across concurrent requests (`context.py` + `auth.py`)

`contextvars.ContextVar` is per-task (asyncio Task), not per-request. FastAPI reuses the same task for the handler coroutine, but **middleware/dependencies run in the same task as the handler**, so the vars propagate correctly within one request. However, `asyncio.create_task(store.update_last_used(...))` in `auth.py:96` spawns a child task that **inherits a copy** of the context at creation time — which is fine for that fire-and-forget.

The real hazard: if Uvicorn is run with `--workers > 1` (multiprocess) this is non-issue, but with a **thread pool** (sync endpoints, or `run_in_threadpool`), `ContextVar` is not propagated into threads. Currently all endpoints are `async`, so this is safe *today*, but one sync route added later will silently read stale/empty context.

**Action:** Add a module-level comment warning that all routes must stay `async` or use `contextvars.copy_context().run(...)` for threadpool calls. This is a latent footgun, not immediately broken, but warrants a guard.

**Severity:** High (latent — safe now, breaks silently later)

---

### C2 — `PGAgentStore.list()` ignores `owner_id` — returns ALL agents (`store/pg/agents.py:67-72`)

```python
async def list(self, owner_id: str) -> list[AgentData]:
    """List all agents (owner list — used by admins/owners)."""
    rows = await self._pool.fetch(
        f"SELECT {_SELECT_COLS} FROM agents WHERE deleted_at IS NULL ORDER BY created_at DESC"
    )
```

The `owner_id` parameter is accepted but **never used in the WHERE clause**. Any authenticated user can call `GET /v1/agents` and — since `list_agents()` in the route calls `list_accessible()` not `list()`, this method is currently unused in the route. But the method signature promises owner-scoped results and delivers full-table results. If a future caller uses `list()` expecting owner scoping, it will leak all tenants' agents.

**Action:** Either add `AND owner_id = $1` to the query, or rename to `list_all()` and document it as admin-only. Since the route correctly uses `list_accessible()`, the immediate risk is low, but the deceptive signature is a bug waiting to happen.

**Severity:** High (data leak if ever called directly)

---

### C3 — `crypto.py` silently returns plaintext on bad base64 / short ciphertext

```python
except Exception:
    return ciphertext  # not valid base64 → treat as plain text

if len(data) < 12:
    return ciphertext  # too short → treat as plain text
```

Silently returning corrupt/invalid ciphertext as "plaintext" means an attacker who truncates or corrupts a stored encrypted value will receive the raw (still-prefixed) ciphertext string rather than an error. The prefix `aes-gcm:` will then appear in application logic as a user-visible value.

Worse: the `decrypt` fallback on bad base64 returns the full `"aes-gcm:..."` string to callers, which may be logged or returned in API responses.

**Action:** Raise `ValueError` (same as the `aesgcm.decrypt` failure path) instead of silently returning. The "backwards compat" comment does not justify swallowing corrupt data.

**Severity:** High (silent data corruption / potential info leak)

---

## High Priority Findings

### H1 — Auth: swallowed DB exception hides misconfiguration (`auth.py:98-99`)

```python
except Exception:
    pass  # DB unavailable → fall through to 401
```

Any exception during API key lookup (connection error, query error, misconfiguration) silently falls through to 401. This is operationally dangerous: a DB outage will cause **all API-key-authenticated requests to return 401**, with no log entry. Users see auth failures; operators see nothing.

**Action:** Log the exception at `WARNING` level before the `pass`. Something like:
```python
except Exception as exc:
    logger.warning("api_key_lookup_failed", error=str(exc))
```

---

### H2 — `update` in `agents.py` builds dynamic SQL with column names from an allowlist — safe, but fragile

`set_clauses.append(f"{col} = ${idx}")` where `col = k` comes from the `allowed` set. This is safe because keys are checked against `allowed` before use, so no injection. However, the pattern is fragile: if `allowed` is ever modified to include a column name containing special characters, injection becomes possible. The approach should be documented as "column names are from a compile-time constant set — never from user input."

Not a current vulnerability, just a pattern that needs a comment warning.

---

### H3 — `GET /v1/agents/{agent_id}` access check misses shared agents (`routes/agents.py:104`)

```python
if agent.owner_id != user_id and not agent.is_default:
    raise HTTPException(status_code=403, ...)
```

`list_accessible()` correctly checks `agent_shares`, but `get_agent()` does NOT check `agent_shares`. A user who has been granted share access to an agent can see it in the list (`list_accessible`) but gets 403 on `GET /v1/agents/{id}`. This is a logic gap vs. Go's implementation (Go likely uses the same ACL check in both places).

**Action:** The check should be:
```python
# agent is accessible if: owner OR is_default OR has share record
```
Either call `list_accessible` and filter, or add a `has_access(agent_id, user_id)` query.

---

## Medium Priority Improvements

### M1 — `_validate_user_id` silently truncates oversized IDs instead of rejecting

```python
if len(uid) > MAX_USER_ID_LENGTH:
    return None  # silently reject oversized IDs
```

The comment says "Go logs a warning but accepts ''". Accepting an empty user_id when an oversized one is provided means an attacker can send a 256-char user ID and execute the request as the "anonymous" user (empty string). That may or may not be desired. At minimum, log this event.

---

### M2 — `create_agent` accepts arbitrary JSON body keys via `AgentData(**{k: v for k, v in body.items() if k in AgentData.model_fields})`

This is correct for field filtering, but `AgentData` has `model_config = ConfigDict(populate_by_name=True)` without `extra="forbid"`. Unknown fields are silently dropped. That is fine, but consider adding `extra="ignore"` explicitly to make the intent clear (Pydantic v2 default is already `ignore`, so this is documentation only).

---

### M3 — `derive_key`: raw 32-byte string path is dangerous

```python
if len(key) == 32:
    return key.encode() if isinstance(key, str) else key
```

A 32-character ASCII string (e.g., a UUID without hyphens) will be accepted as a raw key. This is almost certainly not what a human operator intends. The key entropy would be limited to printable ASCII (~95 chars / 6.6 bits per byte = effectively 211-bit key instead of 256-bit). This code is correct per spec but the spec should require hex or base64 keys in production configs.

---

### M4 — `asyncio.create_task` in `auth.py` is fire-and-forget with no error handling

```python
asyncio.create_task(store.update_last_used(api_key.id))
```

If the task raises (e.g., DB connection lost), asyncio will log "Task exception was never retrieved" to stderr. Not critical, but noisy in production logs. Wrap in a small `_safe_update_last_used` coroutine that catches and logs exceptions.

---

### M5 — `main.py` health endpoint hardcodes version string

```python
return {"status": "ok", "service": "pyclaw", "version": "0.1.0"}
```

Version is also hardcoded in `FastAPI(version="0.1.0")`. Single source of truth should be `pyproject.toml`. Use `importlib.metadata.version("pyclaw")` instead.

---

## Low Priority Suggestions

### L1 — `_MASTER_TENANT` in `agents.py` is defined but never used

```python
_MASTER_TENANT = UUID("00000000-0000-0000-0000-000000000001")
```

YAGNI. Remove until needed.

---

### L2 — `import json` inside `_row_to_api_key` function body

`api_keys.py:15` imports `json` conditionally inside the function. Move to module-level import.

---

### L3 — `import asyncio` inside `auth.py` authenticate function

`auth.py:95` does `import asyncio` inside the hot path. Move to top of file.

---

### L4 — `budget_monthly_cents` and `tenant_id` in `AgentData` model are never written/read by the store

`store/models.py:39-40` has `budget_monthly_cents` and `tenant_id` fields that are not in `_SELECT_COLS` in `agents.py`. They will always be their default values after DB round-trips. Either add them to the SELECT or remove from the model.

---

## Positive Observations

- All SQL uses `$1, $2` positional params throughout — no string interpolation with user input. No SQL injection.
- `hmac.compare_digest` for token comparison is correct and prevents timing attacks.
- `asyncpg` used directly (no SQLAlchemy ORM) — matches Go's "raw SQL, no ORM" philosophy.
- `_allowed` set in `update()` properly whitelists column names — dynamic SQL is safe.
- `AESGCM` from `cryptography.hazmat` is the correct primitive; nonce is `os.urandom(12)` (correct GCM nonce size).
- Wire format `aes-gcm: + base64(nonce[12] + ct + tag[16])` matches Go's `internal/crypto` layout.
- `is_encrypted()` prefix check before decrypt avoids processing unencrypted legacy values.
- `PGAPIKeyStore.get_by_hash` correctly checks `NOT revoked AND (expires_at IS NULL OR expires_at > now())`.

---

## Recommended Actions (Prioritized)

1. **[C2] Fix `PGAgentStore.list()`** — add `AND owner_id = $1` or rename + document as admin-only.
2. **[H3] Fix `get_agent()` access check** — include `agent_shares` check (consistent with `list_accessible`).
3. **[C3] Fix `decrypt()` silent fallback** — raise `ValueError` on bad base64 and short ciphertext.
4. **[H1] Log swallowed DB exception in `auth.py`** — add `logger.warning(...)` before `pass`.
5. **[C1] Document ContextVar + async-only constraint** — add comment/assertion guard.
6. **[L1] Remove `_MASTER_TENANT`** — dead code.
7. **[L2/L3] Move inline imports to module level** — `json` in `api_keys.py`, `asyncio` in `auth.py`.
8. **[M4] Wrap fire-and-forget task** — catch and log exceptions in `update_last_used`.

---

## Metrics

- SQL injection risk: None detected (all parameterized)
- Timing attack risk: None (hmac.compare_digest used)
- Linting issues: 2 inline imports (L2, L3), 1 dead variable (L1)
- Logic gaps: 2 (C2 unused param, H3 access check)
- Crypto issues: 1 silent-fallback (C3)
