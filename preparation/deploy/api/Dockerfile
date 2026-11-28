FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl file \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

WORKDIR /app
COPY elp-api/pyproject.toml elp-api/uv.lock ./
# 容器直接从 /app 导入源码，不安装项目包，避免构建时额外拉取 hatchling。
RUN uv sync --frozen --no-dev --no-install-project

COPY elp-api/ /app/
COPY preparation/deploy/common/ /app/deploy/common/
COPY preparation/deploy/api/entrypoint.sh /usr/local/bin/api-entrypoint
COPY preparation/deploy/api/migrate.sh /usr/local/bin/migrate
COPY preparation/database /app/preparation/database

ENV PATH="/app/.venv/bin:$PATH" \
    ELP_SQL_BASELINE_DIR=/app/preparation/database

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app app \
    && chmod 0755 /usr/local/bin/api-entrypoint /usr/local/bin/migrate

USER app
EXPOSE 8000
CMD ["/usr/local/bin/api-entrypoint"]
