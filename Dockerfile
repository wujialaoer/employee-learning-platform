# ==============================================================================
# 企业员工学习平台 —— 统一多阶段构建文件（任务书 1222 核心闭环）
#
# 包含 5 个构建目标（与根目录 podman-compose.yml 一一对应）：
#   web           Vue 3 构建产物 + Nginx 静态托管与 API 反向代理
#   api           FastAPI 核心服务与 Alembic 数据库迁移入口
#   worker        异步媒体 Worker（FFmpeg 提取视频元数据与首帧封面）
#   database      MariaDB 13.0.2 + 仓库内 UTC/utf8mb4 参数配置
#   storage-init  Silo/mc 对象存储私有 Bucket 与最小权限策略初始化
#
# 说明：所有运行配置文件均在构建期 COPY 进镜像，容器运行时不挂载仓库源码路径，
# 确保在 macOS / Linux / Windows 任意新设备上均可直接 `podman-compose up -d --build`。
# ==============================================================================

ARG PYTHON_IMAGE=docker.io/library/python:3.14-slim-bookworm
ARG NODE_IMAGE=docker.io/library/node:26-alpine
ARG NGINX_IMAGE=docker.io/library/nginx:stable-alpine-slim
ARG UV_IMAGE=docker.io/astral/uv:0.14.0
ARG MARIADB_IMAGE=docker.io/library/mariadb:13.0.2
ARG MC_IMAGE=docker.io/pgsty/mc:RELEASE.2026-12-16T00-00-00Z

## ---------- 1. 前端构建阶段：TypeScript 类型检查 + Vite 生产分包构建 ----------
FROM ${NODE_IMAGE} AS web-build

WORKDIR /app
COPY elp-web/package.json elp-web/package-lock.json elp-web/.npmrc ./
RUN npm ci
COPY elp-web/ ./
RUN npm run type-check
RUN npm run build

## ---------- 2. uv 二进制来源（供 Python 阶段 COPY --from） ----------
FROM ${UV_IMAGE} AS uv-bin

## ---------- 3. Python 公共运行时基线（api 与 worker 共享依赖层） ----------
FROM ${PYTHON_IMAGE} AS py-base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl file \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv-bin /uv /uvx /bin/

WORKDIR /app
COPY elp-api/pyproject.toml elp-api/uv.lock ./
# 锁文件精确安装生产依赖，不安装项目包自身，避免构建期额外拉取构建后端。
RUN uv sync --frozen --no-dev --no-install-project

COPY elp-api/ /app/
COPY deploy/common/wait_for_dependencies.py /app/deploy/common/wait_for_dependencies.py
COPY deploy/common/entrypoint.sh /usr/local/bin/elp-entrypoint
RUN chmod 0755 /usr/local/bin/elp-entrypoint \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app app

ENV PATH="/app/.venv/bin:$PATH"

## ---------- 4. API 与 Alembic 迁移镜像 ----------
FROM py-base AS api

COPY database /app/database
ENV ELP_SQL_BASELINE_DIR=/app/database

USER app
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/elp-entrypoint"]
CMD ["api"]

## ---------- 5. 异步媒体 Worker 镜像（仅执行 VIDEO_METADATA 与 COVER_EXTRACT） ----------
FROM py-base AS worker

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o app -g app /tmp/elp-worker

USER app
ENTRYPOINT ["/usr/local/bin/elp-entrypoint"]
CMD ["worker"]

## ---------- 6. Web 前端镜像（Nginx 静态托管 + API 反向代理） ----------
FROM ${NGINX_IMAGE} AS web

COPY --from=web-build /app/dist /usr/share/nginx/html
COPY deploy/nginx/nginx.conf /etc/nginx/nginx.conf

## ---------- 7. MariaDB 数据库镜像（内置 my.cnf） ----------
FROM ${MARIADB_IMAGE} AS database

COPY deploy/mariadb/my.cnf /etc/mysql/mariadb.conf.d/elp.cnf

## ---------- 8. 对象存储初始化镜像（Silo mc + 幂等初始化脚本） ----------
FROM ${MC_IMAGE} AS storage-init

COPY deploy/minio/init.sh /init/minio-init.sh
ENTRYPOINT ["/bin/sh", "/init/minio-init.sh"]
