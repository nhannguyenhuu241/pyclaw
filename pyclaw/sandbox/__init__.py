"""Sandbox — Docker-based code execution.

Mirrors Go's internal/sandbox/docker.go.
"""
from pyclaw.sandbox.docker import DockerSandbox, SandboxResult

__all__ = ["DockerSandbox", "SandboxResult"]
