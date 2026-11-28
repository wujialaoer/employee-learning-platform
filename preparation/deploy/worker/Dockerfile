FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ffmpeg file \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

WORKDIR /app
COPY elp-api/pyproject.toml elp-api/uv.lock ./
# 容器直接从 /app 导入源码，不安装项目包，避免构建时额外拉取 hatchling。
RUN uv sync --frozen --no-dev --no-install-project

COPY elp-api/ /app/
COPY preparation/deploy/common/ /app/deploy/common/
COPY preparation/deploy/worker/entrypoint.sh /usr/local/bin/worker-entrypoint

ENV PATH="/app/.venv/bin:$PATH"

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app app \
    && install -d -o app -g app /tmp/elp-worker \
    && chmod 0755 /usr/local/bin/worker-entrypoint

USER app
CMD ["/usr/local/bin/worker-entrypoint"]
