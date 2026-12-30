#!/bin/sh
# ==============================================================================
# 后端容器统一启动入口（整合原 api / worker / migrate 三个分散脚本）
#
# 用法：
#   elp-entrypoint api       等待依赖与迁移完成，启动 FastAPI (Uvicorn)
#   elp-entrypoint worker    等待依赖与迁移完成，启动异步媒体 Worker
#   elp-entrypoint migrate   等待 MariaDB 就绪，执行 alembic upgrade head
# ==============================================================================
set -eu

mode="${1:-api}"

case "$mode" in
    api)
        python /app/deploy/common/wait_for_dependencies.py --wait-migrations
        set -- \
            uvicorn app.main:app \
            --host 0.0.0.0 \
            --port 8000 \
            --workers "${API_WORKERS:-1}" \
            --log-level "${UVICORN_LOG_LEVEL:-info}"
        if [ "${TRUST_PROXY_HEADERS:-false}" = "true" ]; then
            : "${FORWARDED_ALLOW_IPS:?FORWARDED_ALLOW_IPS must be explicit when TRUST_PROXY_HEADERS=true}"
            set -- "$@" --proxy-headers --forwarded-allow-ips "$FORWARDED_ALLOW_IPS"
        fi
        exec "$@"
        ;;
    worker)
        python /app/deploy/common/wait_for_dependencies.py --wait-migrations
        exec python -m app.worker
        ;;
    migrate)
        python /app/deploy/common/wait_for_dependencies.py --skip-minio
        exec alembic upgrade head
        ;;
    *)
        echo "unsupported entrypoint mode: $mode (expected: api | worker | migrate)" >&2
        exit 2
        ;;
esac
