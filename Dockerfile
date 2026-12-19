# syntax=docker/dockerfile:1

# --- builder: install Python dependencies into a virtualenv ---
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

# No pip/setuptools needed inside the venv: uv installs packages directly.
RUN python -m venv --without-pip /opt/venv

# Copy dependency metadata and the lockfile for reproducible, cache-friendly installs.
COPY pyproject.toml uv.lock ./

# Export locked runtime deps with uv (kept out of the runtime venv), then install
# them into /opt/venv. This avoids shipping uv and its dependencies in the final image.
RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=cache,target=/root/.cache/uv \
    pip install --disable-pip-version-check uv \
    && uv export --frozen --no-dev --no-emit-project --no-hashes -o /tmp/requirements.txt \
    && uv pip install --python /opt/venv --no-compile -r /tmp/requirements.txt

# --- runtime: minimal image with only what's needed to run ---
FROM python:3.12-slim AS runtime

ARG VERSION=dev
ARG VCS_REF=unknown
ARG BUILD_DATE=unknown

LABEL org.opencontainers.image.title="HLRA" \
      org.opencontainers.image.description="Web manager for SSH, RDP, and VNC connections" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.source="https://github.com/artyvr/hlra" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Self-contained RDP stack: FreeRDP client, virtual X server and VNC bridge.
# Browser assets are vendored in ./static, so no CDN is needed at runtime.
# Required packages for RDP sessions: freerdp3-x11 (or freerdp2-x11 fallback), xvfb, x11vnc.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        x11vnc \
        xvfb \
        xfonts-base \
    && (apt-get install -y --no-install-recommends freerdp3-x11 \
        || apt-get install -y --no-install-recommends freerdp2-x11) \
    && (command -v xfreerdp3 >/dev/null || ln -sf /usr/bin/xfreerdp /usr/local/bin/xfreerdp3) \
    && command -v xfreerdp3 >/dev/null \
    && command -v x11vnc >/dev/null \
    && command -v Xvfb >/dev/null

# Bring in Python dependencies from the builder stage.
COPY --from=builder /opt/venv /opt/venv

# Copy the application (only runtime files).
COPY app ./app
COPY templates ./templates
COPY static ./static

# Runtime config
ENV HLRA_HOST=0.0.0.0 \
    HLRA_PORT=8000 \
    HLRA_DATABASE_URL=sqlite+aiosqlite:////app/data/hlra.db

RUN mkdir -p /app/data

EXPOSE 8000

# Run as non-root
RUN useradd -m -u 1000 hlra && chown -R hlra:hlra /app
USER hlra

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
