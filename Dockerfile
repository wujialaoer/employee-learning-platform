# 企业员工学习平台 —— 统一构建文件
#
# 单一 Dockerfile 多 target，替代原 preparation/deploy/{web,api,worker}/Dockerfile：
#   web           Nginx 静态托管 + 反向代理（构建阶段用 Node.js）
#   api           FastAPI 服务与 alembic 迁移入口
#   worker        异步媒体 Worker（含 FFmpeg）
#   database      MariaDB 官方镜像 + 仓库内 my.cnf（避免运行时 bind mount 配置文件）
#   storage-init  Silo/mc 对象存储初始化脚本
#
# 用法：podman-compose up -d --build（compose 已按服务声明 target）。
# 基础镜像全部走 Docker Hub：本机 Podman Machine 无法访问 ghcr.io，且 MinIO 官方镜像已停更。
# 所有配置与脚本在构建期 COPY 进镜像，因此容器运行时不再挂载仓库内文件——
# macOS 的 libkrun Machine 只共享显式声明的宿主目录，bind 仓库路径会直接报 statfs 失败。

ARG PYTHON_IMAGE=docker.io/library/python:3.14-slim-bookworm
ARG NODE_IMAGE=docker.io/library/node:26-alpine
ARG NGINX_IMAGE=docker.io/library/nginx:stable-alpine-slim
ARG UV_IMAGE=docker.io/astral/uv:0.13.10
ARG MARIADB_IMAGE=docker.io/library/mariadb:13.0.2
# 与 podman-compose.yml 的 SILO_IMAGE / SILO_MC_IMAGE 同步固定；升级对象存储时一起改。
ARG MC_IMAGE=docker.io/pgsty/mc:RELEASE.2026-11-12T00-00-00Z

## ---------- 前端构建：类型检查 + Vite 产物 ----------
FROM ${NODE_IMAGE} AS web-build

WORKDIR /app
COPY elp-web/package.json elp-web/package-lock.json elp-web/.npmrc ./
RUN npm ci
COPY elp-web/ ./
RUN npm run type-check
RUN npm run build

## ---------- uv 二进制来源（仅用于 COPY --from）----------
FROM ${UV_IMAGE} AS uv-bin

## ---------- Python 运行时基线：api 与 worker 共享同一依赖层 ----------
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
# 容器直接从 /app 导入源码，不安装项目包，避免构建时额外拉取 hatchling。
RUN uv sync --frozen --no-dev --no-install-project

COPY elp-api/ /app/
COPY preparation/deploy/common/ /app/deploy/common/

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app app

## ---------- API ----------
FROM py-base AS api

COPY preparation/deploy/api/entrypoint.sh /usr/local/bin/api-entrypoint
COPY preparation/deploy/api/migrate.sh /usr/local/bin/migrate
COPY preparation/database /app/preparation/database

ENV PATH="/app/.venv/bin:$PATH" \
    ELP_SQL_BASELINE_DIR=/app/preparation/database

RUN chmod 0755 /usr/local/bin/api-entrypoint /usr/local/bin/migrate

USER app
EXPOSE 8000
CMD ["/usr/local/bin/api-entrypoint"]

## ---------- Worker：在 api 基线上加 FFmpeg ----------
FROM py-base AS worker

# MLX/ModelScope 属于宿主原生可选路径，镜像默认不装，避免拖入 PyTorch/CUDA。
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY preparation/deploy/worker/entrypoint.sh /usr/local/bin/worker-entrypoint

ENV PATH="/app/.venv/bin:$PATH"

RUN chmod 0755 /usr/local/bin/worker-entrypoint \
    && install -d -o app -g app /tmp/elp-worker

USER app
CMD ["/usr/local/bin/worker-entrypoint"]

## ---------- Web：静态产物 + Nginx 配置内置 ----------
FROM ${NGINX_IMAGE} AS web

# 演示环境用 nginx.conf；生产把 NGINX_CONF 设为 nginx-tls.conf 并同时提供证书目录。
ARG NGINX_CONF=nginx.conf

COPY --from=web-build /app/dist /usr/share/nginx/html
COPY preparation/deploy/nginx/${NGINX_CONF} /etc/nginx/nginx.conf
COPY preparation/deploy/web/tls-guard.sh /docker-entrypoint.d/00-tls-guard.sh

# busybox wget 用于 compose 健康探针；配置占位符守卫只在 TLS 配置上生效。
RUN chmod 0755 /docker-entrypoint.d/00-tls-guard.sh

## ---------- 数据库：官方镜像 + 仓库内参数文件 ----------
FROM ${MARIADB_IMAGE} AS database

COPY preparation/deploy/mariadb/my.cnf /etc/mysql/mariadb.conf.d/elp.cnf

## ---------- 对象存储初始化：Silo 客户端 + 幂等脚本 ----------
FROM ${MC_IMAGE} AS storage-init

COPY preparation/deploy/minio/init.sh /init/minio-init.sh

ENTRYPOINT ["/bin/sh", "/init/minio-init.sh"]
