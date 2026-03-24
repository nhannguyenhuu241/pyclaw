"""OpenAPI spec + Swagger UI endpoints.

Mirrors Go internal/http/openapi.go.
Serves /v1/openapi.json and /docs UI.
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse

router = APIRouter(tags=["docs"])

_SWAGGER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>PyClaw API Documentation</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5.18.2/swagger-ui.css">
  <style>
    html { box-sizing: border-box; overflow-y: scroll; }
    body { margin: 0; background: #fafafa; }
    .topbar { display: none; }
  </style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5.18.2/swagger-ui-bundle.js"></script>
  <script>
    SwaggerUIBundle({
      url: "/v1/openapi.json",
      dom_id: "#swagger-ui",
      deepLinking: true,
      presets: [SwaggerUIBundle.presets.apis, SwaggerUIBundle.SwaggerUIStandalonePreset],
      layout: "BaseLayout",
      defaultModelsExpandDepth: 2,
      tryItOutEnabled: true,
    });
  </script>
</body>
</html>"""


@router.get("/v1/openapi.json", include_in_schema=False)
async def openapi_spec() -> JSONResponse:
    """Serve the OpenAPI JSON spec."""
    from pyclaw.main import app
    return JSONResponse(
        content=app.openapi(),
        headers={"Access-Control-Allow-Origin": "*"},
    )


@router.get("/docs", include_in_schema=False)
@router.get("/docs/", include_in_schema=False)
async def swagger_ui() -> HTMLResponse:
    """Serve the Swagger UI."""
    return HTMLResponse(content=_SWAGGER_HTML)
