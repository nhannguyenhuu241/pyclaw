"""Image generation tool — standalone thin wrapper.

Mirrors Go internal/tools/create_image.go.
Supports: DashScope (Qwen-VL), OpenAI DALL-E.
Provider resolution order: dashscope → openai → error.
"""
from __future__ import annotations

from typing import Any

import httpx

from pyclaw.logging_config import get_logger

logger = get_logger("pyclaw.tools.create_image_tool")

_DASHSCOPE_IMAGE_URL = (
    "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis"
)
_OPENAI_DEFAULT_BASE = "https://api.openai.com/v1"


class CreateImageTool:
    """Generate an image from a text description.

    Supports: DashScope (Qwen-VL), OpenAI DALL-E.
    Provider resolution order: dashscope → openai → error.
    """

    def __init__(self, pool=None, encryption_key: str = "") -> None:
        self._pool = pool
        self._enc_key = encryption_key

    @property
    def name(self) -> str:
        return "create_image"

    @property
    def description(self) -> str:
        return (
            "Generate an image from a text description. "
            "Returns the image URL or a base64 data URI."
        )

    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "Text description of the image to generate",
                },
                "size": {
                    "type": "string",
                    "description": "Image size (e.g. '1024x1024')",
                    "default": "1024x1024",
                },
                "quality": {
                    "type": "string",
                    "enum": ["standard", "hd"],
                    "description": "Generation quality",
                    "default": "standard",
                },
                "n": {
                    "type": "integer",
                    "description": "Number of images to generate (default: 1)",
                    "default": 1,
                },
                "provider": {
                    "type": "string",
                    "description": "Force a specific provider ('dashscope', 'openai'). Empty = auto.",
                    "default": "",
                },
            },
        }

    async def execute(self, args: dict[str, Any]) -> str:
        """Generate an image. Returns image URL, base64 data URI, or error message."""
        prompt = str(args.get("prompt") or "").strip()
        if not prompt:
            return "error: prompt is required"

        size = str(args.get("size") or "1024x1024")
        quality = str(args.get("quality") or "standard")
        n = max(1, min(4, int(args.get("n") or 1)))
        forced_provider = str(args.get("provider") or "").lower()

        pool = self._pool
        if pool is None:
            try:
                from pyclaw import db as db_module
                pool = db_module.get()
            except Exception:
                pass

        # Resolve providers
        providers = await self._resolve_providers(pool, forced_provider)
        if not providers:
            return "error: no image generation provider configured"

        for provider_name, api_key, base_url in providers:
            try:
                result = await self._call_provider(
                    provider_name, api_key, base_url, prompt, size, quality, n
                )
                if result:
                    return result
            except Exception as exc:
                logger.warning(
                    "create_image.provider_error",
                    provider=provider_name,
                    error=str(exc),
                )
                continue

        return "error: all image generation providers failed"

    async def _resolve_providers(
        self,
        pool,
        forced: str,
    ) -> list[tuple[str, str, str]]:
        """Return list of (provider_name, api_key, base_url) to try in order."""
        if pool is None:
            return []

        try:
            from pyclaw.providers.factory import ProviderFactory
            from pyclaw.crypto import decrypt_api_key

            factory = ProviderFactory(pool, self._enc_key)

            order = [forced] if forced else ["dashscope", "openai"]
            results: list[tuple[str, str, str]] = []

            for name in order:
                try:
                    p = await factory.get(name)
                    if p is None:
                        continue
                    api_key = getattr(p, "_api_key", "")
                    base_url = getattr(p, "_base_url", "") or _OPENAI_DEFAULT_BASE
                    results.append((name, api_key, base_url))
                except Exception:
                    pass
            return results
        except Exception as exc:
            logger.warning("create_image.resolve_error", error=str(exc))
            return []

    async def _call_provider(
        self,
        provider_name: str,
        api_key: str,
        base_url: str,
        prompt: str,
        size: str,
        quality: str,
        n: int,
    ) -> str:
        """Call the appropriate provider API. Returns URL or empty string on failure."""
        if provider_name == "dashscope":
            return await self._call_dashscope(api_key, prompt, size, n)
        # Default: OpenAI-compatible
        return await self._call_openai(api_key, base_url, prompt, size, quality, n)

    async def _call_openai(
        self,
        api_key: str,
        base_url: str,
        prompt: str,
        size: str,
        quality: str,
        n: int,
    ) -> str:
        base_url = base_url.rstrip("/")
        body: dict[str, Any] = {
            "prompt": prompt,
            "size": size,
            "n": n,
            "quality": quality,
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{base_url}/images/generations",
                headers={"Authorization": f"Bearer {api_key}"},
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        items = data.get("data", [])
        if not items:
            return ""
        item = items[0]
        if item.get("url"):
            return str(item["url"])
        if item.get("b64_json"):
            return f"data:image/png;base64,{item['b64_json']}"
        return ""

    async def _call_dashscope(
        self,
        api_key: str,
        prompt: str,
        size: str,
        n: int,
    ) -> str:
        # Parse size into width/height
        width, height = 1024, 1024
        if "x" in size:
            parts = size.split("x", 1)
            try:
                width, height = int(parts[0]), int(parts[1])
            except ValueError:
                pass

        body = {
            "model": "wanx2.1-t2i-turbo",
            "input": {"prompt": prompt},
            "parameters": {
                "size": f"{width}*{height}",
                "n": n,
            },
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                _DASHSCOPE_IMAGE_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "X-DashScope-Async": "enable",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            resp.raise_for_status()
            data = resp.json()

        # DashScope may return async task or direct results
        output = data.get("output", {})
        task_status = output.get("task_status", "")

        if task_status in ("", "SUCCEEDED"):
            results = output.get("results", [])
            if results:
                url = results[0].get("url", "")
                return url

        # Async task — poll
        task_id = output.get("task_id", "")
        if not task_id:
            return ""

        import asyncio
        poll_url = f"https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}"
        for _ in range(30):
            await asyncio.sleep(2)
            async with httpx.AsyncClient(timeout=30.0) as client:
                r = await client.get(
                    poll_url,
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                r.raise_for_status()
                poll_data = r.json()
            status = poll_data.get("output", {}).get("task_status", "")
            if status == "SUCCEEDED":
                results = poll_data.get("output", {}).get("results", [])
                if results:
                    return str(results[0].get("url", ""))
                return ""
            if status in ("FAILED", "CANCELED"):
                return ""

        return ""
