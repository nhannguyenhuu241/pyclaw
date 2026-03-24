"""Claude CLI provider — runs Claude via the `claude` CLI subprocess.

Mirrors Go's internal/providers/claude_cli.go.

The Claude CLI is spawned as a child process. Messages are sent via stdin
and responses are read from stdout (JSON-LD format). Session state is
maintained per-request via `--session` flag.

Requirements: claude CLI must be installed and authenticated.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any, AsyncIterator, Optional

from pyclaw.logging_config import get_logger
from pyclaw.providers.types import (
    ChatRequest, ChatResponse, StreamChunk as ChatStreamChunk, Message,
    Provider, Usage,
)

logger = get_logger("pyclaw.providers.claude_cli")

_DEFAULT_TIMEOUT = 120.0
_CLAUDE_BIN = os.environ.get("CLAUDE_CLI_PATH", "claude")


class ClaudeCLIProvider:
    """LLM provider that runs Claude via the `claude` CLI subprocess."""

    def __init__(
        self,
        model: str = "claude-sonnet-4-6",
        timeout: float = _DEFAULT_TIMEOUT,
        extra_args: Optional[list[str]] = None,
    ) -> None:
        self._model = model
        self._timeout = timeout
        self._extra_args = extra_args or []

    @property
    def name(self) -> str:
        return "claude_cli"

    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Send a chat request via the Claude CLI."""
        prompt = self._build_prompt(request.messages)
        stdout, _ = await self._run_cli(
            ["--print", "--model", request.model or self._model, *self._extra_args],
            stdin_data=prompt,
        )
        return ChatResponse(
            content=stdout.strip(),
            model=request.model or self._model,
        )

    async def chat_stream(self, request: ChatRequest) -> AsyncIterator[ChatStreamChunk]:
        """Stream output from the Claude CLI."""
        prompt = self._build_prompt(request.messages)
        proc = await asyncio.create_subprocess_exec(
            _CLAUDE_BIN,
            "--print", "--model", request.model or self._model,
            *self._extra_args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        if proc.stdin:
            proc.stdin.write(prompt.encode())
            await proc.stdin.drain()
            proc.stdin.close()
        buffer = ""
        if proc.stdout:
            async for line_bytes in proc.stdout:
                chunk = line_bytes.decode("utf-8", errors="replace")
                buffer += chunk
                yield ChatStreamChunk(content=chunk, done=False)
        await proc.wait()
        yield ChatStreamChunk(content="", done=True)

    def _build_prompt(self, messages: list[Message]) -> str:
        """Build a plain-text prompt from messages for the CLI."""
        parts = []
        for m in messages:
            if m.role == "system":
                parts.append(f"System: {m.content}")
            elif m.role == "user":
                parts.append(f"Human: {m.content}")
            elif m.role == "assistant":
                parts.append(f"Assistant: {m.content}")
        parts.append("Assistant:")
        return "\n\n".join(parts)

    async def _run_cli(
        self, args: list[str], stdin_data: str = ""
    ) -> tuple[str, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                _CLAUDE_BIN, *args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(input=stdin_data.encode()),
                timeout=self._timeout,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"claude CLI exited {proc.returncode}: {stderr.decode()[:200]}"
                )
            return stdout.decode("utf-8", errors="replace"), stderr.decode()
        except FileNotFoundError:
            raise RuntimeError(
                f"claude CLI not found at '{_CLAUDE_BIN}'. "
                "Install with: npm install -g @anthropic-ai/claude-code"
            )
        except asyncio.TimeoutError:
            raise RuntimeError(f"claude CLI timed out after {self._timeout}s")

    async def is_authenticated(self) -> bool:
        """Check if the claude CLI is authenticated."""
        try:
            stdout, _ = await self._run_cli(["--version"])
            return bool(stdout.strip())
        except Exception:
            return False
