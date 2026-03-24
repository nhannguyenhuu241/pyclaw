# Multi-stage Python build — target <200MB
FROM python:3.12-slim AS builder

WORKDIR /build

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy project files
COPY pyproject.toml ./
COPY pyclaw/ ./pyclaw/

# Install dependencies into /app (no venv overhead)
RUN uv pip install --system --no-cache -e .

# ── Runtime image ──────────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

WORKDIR /app

# Copy installed packages + binary
COPY --from=builder /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=builder /usr/local/bin/pyclaw /usr/local/bin/pyclaw
COPY --from=builder /build/pyclaw ./pyclaw

# Non-root user
RUN useradd -r -s /bin/false -u 1000 pyclaw
USER pyclaw

EXPOSE 18791

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:18791/health')"

CMD ["pyclaw", "serve"]
