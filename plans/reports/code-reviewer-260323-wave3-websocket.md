# Code Review Summary — Wave 3 WebSocket Server

## Scope
- Files reviewed: `pyclaw/ws/protocol.py`, `pyclaw/ws/bus.py`, `pyclaw/ws/client.py`, `pyclaw/ws/router.py`, `pyclaw/ws/ratelimit.py`, `pyclaw/ws/methods/chat.py`, `pyclaw/ws/methods/agents.py`, `pyclaw/routes/ws.py`
- Lines of code analyzed: ~530
- Review focus: Security, correctness, performance (critical issues only)

---

## Overall Assessment

Solid structural implementation that mirrors the Go gateway correctly. The critical surface area is small — but three production-blocking issues exist: auth bypass via empty gateway token, task leak on `chat.send`, and a wrong handler wired to `chat.history`.

---

## Critical Issues

### 1. Auth Bypass When `gateway_token` Is Empty (`router.py:81`)

```python
if gateway_token:
    if not token or not hmac.compare_digest(token.encode(), gateway_token.encode()):
        ...
        return

client.authenticated = True
```

If `cfg.gateway.token` is empty string or `None`, **the entire token check is skipped** and every client is authenticated immediately. An empty config = open gateway.

**Fix:** Require a non-empty token at startup; fail hard if `gateway_token` is not configured:

```python
# in make_connect_handler — reject at build time, not runtime
if not gateway_token:
    raise ValueError("gateway_token must be set; refusing to start with open auth")
```

Or at minimum, if `gateway_token` is empty, reject all connections:

```python
if not gateway_token or not token or not hmac.compare_digest(token.encode(), gateway_token.encode()):
    ...
    return
```

---

### 2. Task Leak — `chat.send` Task Not Awaited / Not Cancel-Safe (`routes/ws.py:148`, `methods/chat.py:154`)

```python
# routes/ws.py
asyncio.create_task(method_router.dispatch(client, frame))  # fire-and-forget
```

`dispatch` itself creates another task inside `handle_chat_send`:

```python
task = asyncio.create_task(_run())
client.track_run(sess_key, task)
```

**Problem:** If the WS disconnects between the outer `dispatch` task starting and `client.track_run(sess_key, task)` being called, the inner `_run()` task is never registered and therefore never cancelled in the finally block of `websocket_endpoint`. The agent loop runs indefinitely against a dead connection.

**Fix:** The outer dispatch task must be tracked too (or dispatch must be `await`ed for the ACK portion). The simplest fix is to track the `_run` task *before* the ACK, not after:

```python
task = asyncio.create_task(_run())
client.track_run(sess_key, task)               # register FIRST
await client.send_response(ok_response(...))   # ACK second
```

(Currently ACK is sent at line 129, task created at line 154 — the window is small but real under load.)

---

### 3. `chat.history` Wired to `chat_abort` Handler (`routes/ws.py:53`)

```python
method_router.register("chat.history", chat_abort)  # stub: abort reuses same pattern
```

This means calling `chat.history` over WS actually runs the abort logic. Any client calling `chat.history` will silently cancel a running session. This is a correctness bug, not a stub — it actively destroys state.

**Fix:** Register a proper stub that returns `not_implemented` or remove the registration entirely until `chat.history` is implemented:

```python
async def _history_stub(client: WSClient, frame: RequestFrame) -> None:
    await client.send_response(
        error_response(frame.id, "not_implemented", "chat.history not yet available")
    )
method_router.register("chat.history", _history_stub)
```

---

## High Priority Findings

### 4. `TokenBucket.allow()` Not Thread/Coroutine-Safe (`ratelimit.py:23-31`)

`allow()` is a synchronous method with a read-modify-write on `_tokens` and `_last`. In asyncio this is safe *only* because the event loop is single-threaded, but if the app ever uses `run_in_executor` or `anyio` worker threads, two concurrent calls produce a race. More practically, `time.monotonic()` is called twice without a lock, so `_last` may lag. This is low-risk now but worth noting.

### 5. `bus.publish()` Iterates `_subscribers` Without Lock (`bus.py:48`)

```python
def publish(self, event: Event) -> None:
    for sub_id, q in list(self._subscribers.items()):
```

`list()` snapshots the dict keys at one moment, which prevents `RuntimeError` from size changes, but `subscribe`/`unsubscribe` use `async with self._lock`. Since `publish` is sync and runs on the event loop thread between awaits, this is safe in practice — but the asymmetry (async lock on write, no lock on read) is fragile. If `publish` is ever called from a thread, it will race.

### 6. `agents.update` Passes Unsanitized `params` Keys to Store (`agents.py:98-100`)

```python
updates = {k: v for k, v in params.items()
           if k not in ("agentId", "agentKey", "id", "owner_id", "created_at")}
updated = await store.update(agent.id, updates)
```

This passes arbitrary client-supplied keys (e.g. `updated_at`, `agent_type`, `provider`, `model`) directly to `store.update()`. Whether this is safe depends entirely on the store implementation. If `PGAgentStore.update()` uses those keys to build a SQL `SET` clause, a client can overwrite any column including `agent_type`, potentially escalating from `open` to `predefined`. Needs an explicit allowlist.

---

## Medium Priority

### 7. `_write_pump` Swallows All Exceptions (`routes/ws.py:92`)

```python
except Exception:
    pass
```

Silent failure means the write pump exits and no events reach the client, but the read loop continues processing and queueing events into a drained-but-unclosed queue forever. The pump exit should trigger a disconnect.

### 8. `_bus_forwarder` Is Never Awaited After Cancellation (`routes/ws.py:157`)

```python
write_task.cancel()
bus_task.cancel()
await bus.unsubscribe(client.id)
```

Tasks are cancelled but not `await`ed. Cancellation is cooperative — the coroutines may still be running when `unsubscribe` is called. Should be:

```python
write_task.cancel()
bus_task.cancel()
await asyncio.gather(write_task, bus_task, return_exceptions=True)
await bus.unsubscribe(client.id)
```

### 9. Protocol Version Check Bypassed When Client Sends `version: 0` (`router.py:71`)

```python
if client_version and client_version != PROTOCOL_VERSION:
```

`version: 0` (or omitting `version`) skips the check entirely. A client that sends no version field is accepted on any future protocol version. Should be:

```python
if client_version != 0 and client_version != PROTOCOL_VERSION:
```

Or require version explicitly.

### 10. `get_bus()` / `get_manager()` — Lazy Singletons Created Without Lock

Both `bus.py:73` and `client.py:116` use the same pattern:

```python
if _bus is None:
    _bus = EventBus()
```

In asyncio this is fine (single thread), but `init_bus()` / `init_manager()` exist for setup and the lazy fallback creates a second instance if `init_*` was not called before the first request. The two instances are silent: no error, different state. Enforce call order or remove the lazy creation.

---

## Low Priority

- `parse_frame` (`protocol.py:117`) silently swallows all exceptions including `MemoryError`. Limit message size before parsing to prevent DoS via giant JSON.
- `_active_runs` cleanup on task exception path relies on the `finally:` in `_run()` (`chat.py:152`). This is correct but the pattern should be documented since it's the only cleanup path.
- `int(params.get("version", 0))` (`router.py:63`) throws `ValueError` if client sends `"version": "bad"`. Should wrap in try/except.

---

## Positive Observations

- `hmac.compare_digest` used correctly for constant-time token comparison — good.
- Per-client event queue with bounded size + drop-on-full is the right pattern; no backpressure deadlock possible.
- `is_session_busy` guard prevents duplicate concurrent runs on the same session.
- Rate limiter wired at the read pump level (before dispatch) so it cannot be bypassed by method routing.
- Graceful disconnect cancels active runs in the `finally` block.

---

## Recommended Actions (Prioritized)

1. **[Critical]** Fix auth bypass: reject all connections when `gateway_token` is empty — either fail at startup or unconditionally reject.
2. **[Critical]** Fix `chat.history` → `chat_abort` mis-wiring in `routes/ws.py:53`.
3. **[Critical]** Fix task registration race: call `client.track_run()` before sending ACK response in `chat.py`.
4. **[High]** Add allowlist to `agents.update` params filtering to block unintended column overwrites.
5. **[Medium]** `await asyncio.gather(write_task, bus_task, return_exceptions=True)` before bus unsubscribe.
6. **[Medium]** Replace `except Exception: pass` in `_write_pump` with a logged break-and-disconnect.
7. **[Low]** Add max message size guard before `json.loads` in `parse_frame`.
8. **[Low]** Wrap `int(params.get("version", 0))` in try/except in `handle_connect`.

---

## Metrics

- Type Coverage: Adequate — dataclasses + type hints throughout
- Test Coverage: Not assessed (test files not in scope)
- Critical Issues: 3
- High Issues: 1
- Medium Issues: 4
- Low Issues: 3
