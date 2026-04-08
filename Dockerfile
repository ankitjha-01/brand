# STAGE 1: THE BUILDER (Heavy OS + Tools)
FROM ghcr.io/astral-sh/uv:python3.12-bookworm AS base
WORKDIR /app

# Copy dependencies first so Docker can reuse cached installs if they don't change
COPY pyproject.toml uv.lock ./

# Compile to bytecode (faster boot) & copy real files (no shortcuts/symlinks)
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy

# Install deps using cache (speed) and bind mounts (no extra layers/files)
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=/app/uv.lock \
    --mount=type=bind,source=pyproject.toml,target=/app/pyproject.toml \
    uv sync --frozen --no-dev

# Code changes only bust the cache from this line down
COPY src /app/src


# STAGE 2: PRODUCTION (Slim OS + Code Only)
FROM python:3.12-slim AS final

EXPOSE 8000
ENV PYTHONUNBUFFERED=1

ARG VERSION=0.1.0
ENV APP_VERSION=$VERSION

WORKDIR /app

# Pull ONLY the clean /app folder from Stage 1. Leave heavy tools behind.
COPY --from=base /app /app

# Tell the OS to use the Python environment we just copied over
ENV PATH="/app/.venv/bin:$PATH"

# Bind to 0.0.0.0 so outside traffic can enter the container
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]