# Code Review Summary — Wave 4 (Phase 13–15) Security Audit

**Date:** 2026-03-24
**Scope:** Phase 13–15 implementation (tools + routes layers)
**Files reviewed:** 20 files (~1 100 LOC)
**Focus:** SSRF, path traversal, SQL injection, HMAC safety, OWASP

---

## Overall Assessment

Implementation is structurally sound and avoids string-interpolated SQL. However there are **4 critical / high-severity security bugs** that must be fixed before production use.

---

## Critical Issues

### C1 — SSRF: Incomplete blocklist misses cloud metadata endpoints
**File:** `tools/media_read.py:20`

```python
_SSRF_BLOCKED = ("localhost", "127.", "10.", "192.168.", "172.16.", "::1")
```

**Missing entries (all exploitable on cloud infra):**
- `169.254.169.254` — AWS/Azure/GCP/DigitalOcean instance metadata
- `metadata.google.internal` — GCP metadata FQDN
- `100.100.100.200` — Alibaba Cloud ECS metadata
- `0.0.0.0` — maps to loopback on most OS
- `172.17.` through `172.31.` — full RFC 1918 /12 range (only `172.16.` is blocked, leaving `172.17–31.*` open — covers default Docker bridge `172.17.0.0/16` and many AWS VPC subnets)
- `[::ffff:127.0.0.1]` / `::ffff:` prefix — IPv4-mapped IPv6 loopback bypasses all prefix checks

**Impact:** Any authenticated user with `read_image`, `read_audio`, `read_video`, or `read_document` tool access can exfiltrate AWS IMDSv1 credentials, GCP service account tokens, etc. by supplying a URL like `http://169.254.169.254/latest/meta-data/iam/security-credentials/`.

**Same blocklist is copy-pasted in `tools/media_gen.py`** (no separate check) — all three fetch paths are affected.

---

### C2 — HMAC token parse breaks on paths containing colons
**File:** `routes/file_token.py:31–34`

```python
parts = token.split(":")
if len(parts) != 3:
    return False
tok_path, tok_expiry, tok_sig = parts
```

The token format is `{path}:{expiry}:{sig}`. Any path containing `:` (e.g. `wake:agent-id:abc123` — generated verbatim in `routes/wake.py:37`) produces a token with 5 colon-separated segments. `verify_file_token` returns `False` unconditionally for any such token, making file tokens **non-functional** for wake-session paths. Not exploitable for forgery but breaks the feature entirely for a documented use-case, and the constant-time comparison is bypassed (returns early) meaning timing oracle on expiry check is still present.

**Fix:** use `rsplit(":", 2)` (split at most 2 times from the right) so the path segment absorbs all colons.

---

### C3 — IDOR: Summoner job status leaks across agent/user boundaries
**File:** `routes/summoner.py:87–93`

```python
@router.get("/status", dependencies=[Depends(authenticate)])
async def summoner_status(agent_id: UUID, request: Request) -> dict[str, Any]:
    job_id = str(request.query_params.get("job_id") or "")
    if not job_id or job_id not in _jobs:
        raise HTTPException(status_code=404, ...)
    return _jobs[job_id]  # No check that job belongs to agent_id or requesting user
```

`_jobs` is a process-global dict keyed by UUID. Any authenticated user who guesses or obtains a `job_id` from a different agent/user can read that job's generated identity content (`new_identity` up to 200 chars) and status. The `agent_id` route param is validated for existence at POST time but is **not checked** at GET time.

---

### C4 — Unrestricted file extension upload — polyglot / MIME confusion
**File:** `routes/media.py:41–42`

```python
suffix = Path(orig_name).suffix.lower() or ".bin"
filename = f"goclaw_media_{uuid.uuid4().hex[:12]}{suffix}"
```

No allowlist on `suffix`. Attacker can upload `.php`, `.cgi`, `.py`, `.sh`, `.html`, `.svg` (XSS vector), `.zip` (zip bomb), `.exe`, etc. The stored filename carries the attacker-controlled extension. Even though pyclaw itself is a Python server (not Apache/nginx with PHP-FPM), serving an `.svg` or `.html` with content `text/html` MIME triggers stored XSS if the frontend renders the `/v1/media/{filename}` URL in an `<img>` or `<object>` tag with a permissive CSP.

`Content-Disposition: inline; filename={abs_path.name}` at line 75 uses the stored UUID-name — safe from header injection — but the underlying file content is unvalidated.

---

## High Priority Findings

### H1 — agents_sharing: permission stored without allowlist
**File:** `routes/agents_sharing.py:37`

```python
permission = str(body.get("permission") or "read")
```

No validation against `{"read", "write", "admin"}`. Arbitrary string (e.g. `"superadmin"`, `"*"`) is persisted to `agent_shares.permission`. If downstream Go code ever `switch`es on this column, unexpected values cause logic errors or elevation.

### H2 — tools/invoke endpoint executes arbitrary registered tool with caller-controlled arguments
**File:** `routes/tools.py:49–72`

`POST /v1/tools/{tool_name}/invoke` is authenticated but does not constrain which tools are invokable. The `build_default_registry` includes filesystem tools (`edit_file`, etc.) and exec tools. The `workspace` in `tool_context` defaults to `~/.goclaw/workspace` but an authenticated user can supply `{"context": {"workspace": "/"}}` — this value is passed through to tools that use `context.get("workspace")` without further validation. Combined with `edit_file`, this could enable writes outside the intended workspace depending on tool implementation.

### H3 — SSRF via redirect chain (httpx default `follow_redirects=False` — partially mitigated)
**Files:** `tools/media_read.py`, `tools/media_gen.py`

httpx `>=0.20` defaults `follow_redirects=False` so open-redirect attacks do not chain. **However**, `media_gen.py:112–115` fetches image URLs returned by the provider API without any SSRF check:

```python
elif item.get("url"):
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.get(item["url"])  # no _is_blocked_url check
```

If a compromised or malicious provider returns an internal URL as the image URL, the server fetches it. Same pattern in `media_gen.py:298` (video download URL from MiniMax). Low-probability but should be defended.

---

## Positive Observations

- All SQL queries use parameterized `$1/$2` placeholders — no SQL injection.
- `_resolve_safe()` uses `.resolve()` + prefix check — correct path traversal guard (survives symlinks on resolved paths).
- `hmac.compare_digest` used for constant-time comparison in `file_token.py` — correct intent even if the split bug precedes it.
- File size limits enforced on upload (`_MAX_UPLOAD = 50MB`) and read tool (`_MAX_FILE_SIZE = 20MB`).
- `agents_sharing` uses typed UUID params preventing UUID-as-SQLi.
- `media.py` generates UUID-based stored filenames, preventing directory traversal via filename.

---

## Recommended Actions

| # | Severity | Action |
|---|----------|--------|
| 1 | Critical | Add `169.254.`, `metadata.google`, `0.0.0.0`, `100.100.`, `172.17.`–`172.31.`, `::ffff:` to `_SSRF_BLOCKED`. Prefer IP resolution + CIDR check over prefix strings. |
| 2 | Critical | Change `token.split(":")` to `token.rsplit(":", 2)` in `verify_file_token`. |
| 3 | Critical | Add `agent_id` ownership check in `summoner_status`: verify `_jobs[job_id]["agent_id"] == str(agent_id)`. |
| 4 | Critical | Add extension allowlist in `media.py` upload: `ALLOWED_EXT = {".jpg",".jpeg",".png",".gif",".webp",".mp3",".mp4",".ogg",".wav",".pdf",".txt",".csv"}` |
| 5 | High | Add `permission` allowlist in `agents_sharing.py`: reject values outside `{"read","write","admin"}`. |
| 6 | High | Apply `_is_blocked_url` check on provider-returned image/video download URLs in `media_gen.py`. |
| 7 | High | Restrict `/v1/tools/{name}/invoke` to a safe subset of tools, or validate `workspace` in `tool_context` against an agent-scoped boundary. |

---

## Metrics

- SQL injection: 0 issues (all parameterized)
- Path traversal: 1 partial risk (`workspace="."` fallback resolved correctly by `_resolve_safe`)
- SSRF holes: 6+ unblocked address ranges/hosts
- HMAC correctness: 1 parse bug (functional breakage + timing bypass)
- IDOR: 1 (summoner status)
- Auth bypass: 0
- Linting issues: not run (Python 3.14 environment not available in working dir)
