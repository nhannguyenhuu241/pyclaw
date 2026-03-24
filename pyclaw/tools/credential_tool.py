"""Credential context tool — inject pre-configured CLI credentials into agent context.

Mirrors Go's internal/tools/credential_context.go + credential_presets.go + credentialed_exec.go.

Security:
- Credentials are decrypted from DB but never exposed in tool results
- Env vars are only injected into subprocess env, not logged
- Direct exec mode enforced: no shell operators allowed
"""
from __future__ import annotations

import asyncio
import os
import re
from typing import Any

from pyclaw.tools.registry import ToolResult

# ── Credential presets (mirrors Go's credential_presets.go) ──────────────────

CREDENTIAL_PRESETS = {
    "github": {
        "binary": "gh",
        "description": "GitHub CLI — authenticated as configured user",
        "env_vars": ["GITHUB_TOKEN", "GH_TOKEN"],
        "deny_args": ["--admin", "delete-repo", "repo delete"],
        "tips": "Use 'gh issue list --json' for structured output. Use --limit to control results.",
    },
    "npm": {
        "binary": "npm",
        "description": "npm package manager — pre-authenticated",
        "env_vars": ["NPM_TOKEN", "NODE_AUTH_TOKEN"],
        "deny_args": ["publish --access public"],
        "tips": "Use 'npm info <package> --json' for package metadata.",
    },
    "pip": {
        "binary": "pip",
        "description": "Python package manager",
        "env_vars": ["PIP_TOKEN", "TWINE_PASSWORD"],
        "deny_args": ["uninstall --yes"],
        "tips": "Use 'pip show <package>' for package info.",
    },
    "docker": {
        "binary": "docker",
        "description": "Docker CLI — pre-authenticated to registry",
        "env_vars": ["DOCKER_TOKEN", "REGISTRY_TOKEN"],
        "deny_args": ["rm -f", "rmi -f", "system prune"],
        "tips": "Use '--format json' for structured output where available.",
    },
    "aws": {
        "binary": "aws",
        "description": "AWS CLI — pre-configured with IAM credentials",
        "env_vars": ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"],
        "deny_args": ["iam create-user", "iam delete-", "ec2 terminate"],
        "tips": "Always use --output json for structured results.",
    },
    "gcloud": {
        "binary": "gcloud",
        "description": "Google Cloud CLI — authenticated",
        "env_vars": ["GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_CLOUD_PROJECT"],
        "deny_args": ["projects delete", "iam service-accounts delete"],
        "tips": "Use --format=json for machine-readable output.",
    },
}

# Shell operator patterns that must be blocked in direct exec mode
_SHELL_OPERATORS = re.compile(
    r"[;&|><!`$]|\b(sudo|su|chmod|chown|rm\s+-rf|eval|source|\.|exec)\b",
    re.IGNORECASE,
)


def _check_shell_injection(cmd: str) -> bool:
    """Return True if cmd contains shell operator patterns."""
    return bool(_SHELL_OPERATORS.search(cmd))


def generate_credential_context(presets: list[str]) -> str:
    """Build system prompt supplement listing available credentialed CLIs."""
    if not presets:
        return ""
    lines = [
        "\n\n## Credentialed CLI Tools\n",
        "The following CLI tools have pre-configured authentication.",
        "Credentials are injected automatically — do NOT attempt to provide or read credentials.\n",
        "⚠️ CRITICAL: These tools run in DIRECT EXEC MODE (no shell).",
        "- Do NOT use shell operators: ;  &&  ||  |  >  >>  <  $()  ``",
        "- Do NOT use environment variables: $VAR, ${VAR}",
        "- Each exec() call runs ONE command only",
        "- Use --json or --format=json for structured output\n",
        "### Available CLIs:\n",
    ]
    for name in presets:
        p = CREDENTIAL_PRESETS.get(name)
        if p:
            lines.append(f"**{p['binary']}** — {p['description']}")
            if p.get("deny_args"):
                lines.append(f"  Blocked: {', '.join(p['deny_args'])}")
            if p.get("tips"):
                lines.append(f"  Tip: {p['tips']}")
            lines.append("")
    lines.append("### When a command is blocked:")
    lines.append("Tell the user: \"This operation requires admin approval and cannot be performed automatically.\"")
    return "\n".join(lines)


class CredentialContextTool:
    """Inject pre-configured CLI credentials and run commands with them.

    This tool allows agents to execute CLI commands with pre-configured
    credentials without ever seeing or logging the actual secret values.
    """

    def __init__(self, pool=None, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    def tool_name(self) -> str:
        return "credentialed_exec"

    def tool_description(self) -> str:
        return (
            "Execute a CLI command with pre-configured credentials injected automatically. "
            "Use for GitHub CLI (gh), npm, Docker, AWS, GCloud commands that need auth. "
            "DIRECT EXEC MODE: no shell operators, no pipes, one command per call."
        )

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["preset", "command"],
            "properties": {
                "preset": {
                    "type": "string",
                    "enum": list(CREDENTIAL_PRESETS.keys()),
                    "description": "Credential preset to use (github, npm, pip, docker, aws, gcloud)",
                },
                "command": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Command as array of strings (no shell operators). E.g. ['gh', 'issue', 'list', '--json']",
                },
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds (default: 30, max: 120)",
                },
            },
        }

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        preset_name = str(arguments.get("preset") or "")
        command = arguments.get("command") or []
        timeout = min(int(arguments.get("timeout") or 30), 120)

        if not preset_name or preset_name not in CREDENTIAL_PRESETS:
            return ToolResult.error(f"invalid preset '{preset_name}'. Valid: {', '.join(CREDENTIAL_PRESETS)}")
        if not command or not isinstance(command, list):
            return ToolResult.error("command must be a non-empty array of strings")

        # Security: check for shell injection attempts in command
        cmd_str = " ".join(str(c) for c in command)
        if _check_shell_injection(cmd_str):
            return ToolResult.error(
                "Shell operators detected. DIRECT EXEC MODE only — "
                "use command as array without ; & | > < $ operators."
            )

        preset = CREDENTIAL_PRESETS[preset_name]

        # Check deny patterns
        for deny in preset.get("deny_args", []):
            if deny.lower() in cmd_str.lower():
                return ToolResult.error(
                    f"Command blocked: '{deny}' is not permitted. "
                    "This operation requires admin approval."
                )

        # Load credentials from secure_cli store or env vars
        env = dict(os.environ)
        await self._inject_credentials(preset_name, preset, env)

        try:
            proc = await asyncio.create_subprocess_exec(
                *[str(c) for c in command],
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
            out = stdout.decode("utf-8", errors="replace").strip()
            err = stderr.decode("utf-8", errors="replace").strip()

            # Scrub credential values from output (security)
            for var in preset.get("env_vars", []):
                val = env.get(var, "")
                if val and len(val) > 4:
                    out = out.replace(val, "***")
                    err = err.replace(val, "***")

            if proc.returncode != 0:
                return ToolResult.error(f"Command failed (exit {proc.returncode}):\n{err or out}")
            return ToolResult.ok(out or "(no output)")
        except asyncio.TimeoutError:
            return ToolResult.error(f"Command timed out after {timeout}s")
        except FileNotFoundError:
            return ToolResult.error(f"Binary not found: {command[0]}")
        except Exception as exc:
            return ToolResult.error(f"Execution failed: {exc}")

    async def _inject_credentials(self, preset_name: str, preset: dict, env: dict) -> None:
        """Load encrypted credentials from store and inject into env dict."""
        if not self._pool:
            return
        try:
            from pyclaw.store.pg.secure_cli import PGSecureCLIStore
            # SecureCLI state stores credential metadata; env vars set via config
            # For now: load from config_secrets if available
            from pyclaw.store.pg.config_secrets import PGConfigSecretsStore
            secrets_store = PGConfigSecretsStore(self._pool, self._enc_key)
            for var in preset.get("env_vars", []):
                secret = await secrets_store.get(f"credential.{preset_name}.{var.lower()}")
                if secret and secret.value:
                    env[var] = secret.value
        except Exception:
            pass  # Fall through to env vars already set in process environment


class ListCredentialsTool:
    """List available pre-configured credential presets."""

    def tool_name(self) -> str:
        return "list_credentials"

    def tool_description(self) -> str:
        return "List available pre-configured CLI credential presets (GitHub, npm, Docker, etc.)."

    def tool_schema(self) -> dict[str, Any]:
        return {"type": "object", "properties": {}}

    async def execute(self, arguments: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        lines = ["Available credential presets:\n"]
        for name, p in CREDENTIAL_PRESETS.items():
            lines.append(f"- **{name}** ({p['binary']}): {p['description']}")
        return ToolResult.ok("\n".join(lines))
