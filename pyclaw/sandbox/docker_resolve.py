"""Docker image resolver for sandbox containers."""
from __future__ import annotations

DEFAULT_SANDBOX_IMAGE = "goclaw-sandbox:bookworm-slim"

def resolve_image(configured_image: str = "") -> str:
    """Resolve sandbox Docker image name with fallback to default."""
    return configured_image or DEFAULT_SANDBOX_IMAGE

def is_docker_available() -> bool:
    """Check if Docker daemon is reachable."""
    import subprocess
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True, timeout=5,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False

__all__ = ["resolve_image", "is_docker_available", "DEFAULT_SANDBOX_IMAGE"]
