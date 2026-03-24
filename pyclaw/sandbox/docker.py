"""Docker sandbox — run untrusted code in isolated containers.

Mirrors Go's internal/sandbox/docker.go.

Requires Docker daemon running and the `docker` SDK:
    pip install docker
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.sandbox")

# Execution limits
DEFAULT_TIMEOUT = 30       # seconds
DEFAULT_MEM_LIMIT = "256m"
DEFAULT_CPU_QUOTA = 50000  # 50% of one CPU (Docker --cpu-quota)

# Safe image defaults per language
_LANG_IMAGES = {
    "python": "python:3.12-slim",
    "javascript": "node:20-slim",
    "js": "node:20-slim",
    "node": "node:20-slim",
    "bash": "bash:5",
    "sh": "bash:5",
    "ruby": "ruby:3-slim",
    "go": "golang:1.22-alpine",
}

_LANG_CMD = {
    "python": ["python3", "-c"],
    "javascript": ["node", "-e"],
    "js": ["node", "-e"],
    "node": ["node", "-e"],
    "bash": ["bash", "-c"],
    "sh": ["sh", "-c"],
    "ruby": ["ruby", "-e"],
}


@dataclass
class SandboxResult:
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


class DockerSandbox:
    """Execute code in an isolated Docker container."""

    def __init__(
        self,
        timeout: int = DEFAULT_TIMEOUT,
        mem_limit: str = DEFAULT_MEM_LIMIT,
        network_mode: str = "none",
    ) -> None:
        self._timeout = timeout
        self._mem_limit = mem_limit
        self._network_mode = network_mode

    async def run(
        self,
        code: str,
        language: str = "python",
        image: Optional[str] = None,
    ) -> SandboxResult:
        """Run code in a Docker container. Requires Docker SDK."""
        try:
            import docker  # type: ignore
        except ImportError:
            return SandboxResult(
                stdout="",
                stderr="docker SDK not installed — pip install docker",
                exit_code=1,
            )

        lang = language.lower()
        img = image or _LANG_IMAGES.get(lang, "python:3.12-slim")
        cmd_prefix = _LANG_CMD.get(lang)
        if cmd_prefix is None:
            return SandboxResult(
                stdout="",
                stderr=f"unsupported language '{language}'",
                exit_code=1,
            )
        cmd = cmd_prefix + [code]

        loop = asyncio.get_running_loop()
        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(None, self._run_sync, docker, img, cmd),
                timeout=self._timeout + 5,
            )
            return result
        except asyncio.TimeoutError:
            return SandboxResult(stdout="", stderr="execution timeout", exit_code=1, timed_out=True)
        except Exception as exc:
            logger.error("sandbox.run_failed", language=language, error=str(exc))
            return SandboxResult(stdout="", stderr=str(exc), exit_code=1)

    def _run_sync(self, docker_module, image: str, cmd: list[str]) -> SandboxResult:
        client = docker_module.from_env()
        try:
            container = client.containers.run(
                image,
                cmd,
                mem_limit=self._mem_limit,
                network_mode=self._network_mode,
                detach=False,
                stdout=True,
                stderr=True,
                remove=True,
                timeout=self._timeout,
                security_opt=["no-new-privileges"],
                read_only=True,
                tmpfs={"/tmp": "size=64m"},
            )
            stdout = container.decode("utf-8", errors="replace") if isinstance(container, bytes) else str(container)
            return SandboxResult(stdout=stdout, stderr="", exit_code=0)
        except Exception as exc:
            return SandboxResult(stdout="", stderr=str(exc), exit_code=1)
        finally:
            try:
                client.close()
            except Exception:
                pass
