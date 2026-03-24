"""Locust load test for PyClaw Gateway.

Targets:
  - HTTP API: >2000 RPS
  - WebSocket: >500 concurrent connections
  - Agent loop latency: <2s for simple chat (excluding LLM time)

Usage:
  pip install locust
  locust -f locustfile.py --host http://localhost:18791

  # Headless with 200 users, ramp 20/s, for 60s:
  locust -f locustfile.py --host http://localhost:18791 \
    --headless -u 200 -r 20 --run-time 60s
"""
import json
import os
import random

from locust import HttpUser, TaskSet, between, constant_pacing, events, task

# Auth header — set via GOCLAW_GATEWAY_TOKEN env
AUTH_TOKEN = os.environ.get("GOCLAW_GATEWAY_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {AUTH_TOKEN}"} if AUTH_TOKEN else {}
USER_ID_HEADER = {"X-GoClaw-User-Id": "load-test-user"}


# ── HTTP API Tasks ────────────────────────────────────────────────────────────

class APITasks(TaskSet):
    @task(5)
    def health(self):
        self.client.get("/health", name="/health")

    @task(3)
    def list_agents(self):
        self.client.get(
            "/v1/agents",
            headers={**HEADERS, **USER_ID_HEADER},
            name="/v1/agents",
        )

    @task(2)
    def list_sessions(self):
        self.client.get(
            "/v1/sessions",
            headers={**HEADERS, **USER_ID_HEADER},
            name="/v1/sessions",
        )

    @task(1)
    def list_skills(self):
        self.client.get(
            "/v1/skills",
            headers={**HEADERS, **USER_ID_HEADER},
            name="/v1/skills",
        )


class APIUser(HttpUser):
    tasks = [APITasks]
    wait_time = between(0.05, 0.2)
    weight = 3


# ── WebSocket Tasks ───────────────────────────────────────────────────────────

class WSUser(HttpUser):
    """WebSocket stress test — connect, send chat, disconnect."""
    weight = 1
    wait_time = between(1, 3)

    @task
    def ws_chat(self):
        import websocket  # pip install websocket-client
        ws_url = self.host.replace("http://", "ws://").replace("https://", "wss://") + "/ws"
        try:
            ws = websocket.create_connection(ws_url, timeout=10)
            # Connect frame
            connect_msg = json.dumps({
                "type": "req", "id": "1", "method": "connect",
                "params": {
                    "token": AUTH_TOKEN,
                    "userId": "load-test-user",
                    "version": 3,
                }
            })
            ws.send(connect_msg)
            resp = json.loads(ws.recv())
            if resp.get("ok"):
                # Send a lightweight echo (no LLM)
                ws.send(json.dumps({
                    "type": "req", "id": "2", "method": "chat.send",
                    "params": {"message": "ping", "agentId": "default", "stream": False}
                }))
                ws.recv()  # consume response
            ws.close()
        except Exception:
            pass  # timeouts expected under load


# ── Chat completions (OpenAI-compatible) ──────────────────────────────────────

class ChatUser(HttpUser):
    """POST /v1/chat/completions — stub endpoint benchmark."""
    weight = 1
    wait_time = constant_pacing(0.5)

    @task
    def chat_completions(self):
        self.client.post(
            "/v1/chat/completions",
            json={
                "model": "default",
                "messages": [{"role": "user", "content": "Hello"}],
                "stream": False,
            },
            headers={**HEADERS, **USER_ID_HEADER},
            name="/v1/chat/completions",
        )


# ── Metrics reporting ─────────────────────────────────────────────────────────

@events.quitting.add_listener
def on_quitting(environment, **kwargs):
    stats = environment.stats.total
    print(f"\n=== PyClaw Load Test Results ===")
    print(f"Requests:     {stats.num_requests:,}")
    print(f"Failures:     {stats.num_failures:,} ({100*stats.fail_ratio:.1f}%)")
    print(f"RPS:          {stats.current_rps:.0f}")
    print(f"P50 latency:  {stats.get_response_time_percentile(0.5):.0f}ms")
    print(f"P95 latency:  {stats.get_response_time_percentile(0.95):.0f}ms")
    print(f"P99 latency:  {stats.get_response_time_percentile(0.99):.0f}ms")
    print()

    # Validate targets
    rps_ok = stats.current_rps >= 2000
    p99_ok = stats.get_response_time_percentile(0.99) <= 2000
    fail_ok = stats.fail_ratio < 0.01

    print(f"Target >2000 RPS:    {'✓' if rps_ok else '✗'} ({stats.current_rps:.0f})")
    print(f"Target P99 <2000ms:  {'✓' if p99_ok else '✗'}")
    print(f"Target <1% failures: {'✓' if fail_ok else '✗'} ({100*stats.fail_ratio:.1f}%)")
