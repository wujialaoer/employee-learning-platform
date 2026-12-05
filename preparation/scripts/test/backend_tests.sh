#!/usr/bin/env bash
# 后端 pytest 全量回归的统一入口（AGENTS §8）。
#
# 后端测试不连开发库，而是访问一次性隔离 MariaDB（默认 127.0.0.1:13306，root 空密码）：
#   - 主集与用户管理专项使用库 elp_w3b_test，并要求显式 DATABASE_URL；
#   - 分类专项只接受库名 elp_w3a_test，因此必须与主集分开调用；
#   - 两段都会清空各自库里的表，所以本脚本拒绝指向开发库端口 3306。
#
# 用法（仓库根目录）：
#   bash preparation/scripts/test/backend_tests.sh                  # 主集 + 用户管理 + 分类专项
#   bash preparation/scripts/test/backend_tests.sh --integration   # 追加真实服务集成测试
#   bash preparation/scripts/test/backend_tests.sh --list          # 只打印命令
#
# 依赖容器（一次性，`--rm` 启动，用完 podman stop 即删除）：
#   podman run --rm -d --name elp-test-mariadb -e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=yes \
#     -p 127.0.0.1:13306:3306 -p 127.0.0.1:13307:3306 docker.io/library/mariadb:13.0.2 \
#     --default-time-zone=+00:00 --character-set-server=utf8mb4 --collation-server=utf8mb4_0900_ai_ci
#   podman run --rm -d --name elp-test-silo -e MINIO_ROOT_USER=integration-access \
#     -e MINIO_ROOT_PASSWORD=integration-secret -p 127.0.0.1:19000:9000 \
#     docker.io/pgsty/silo:RELEASE.2026-11-12T00-00-00Z server /data
# 第二个容器只在 --integration 时需要；上面的 integration-* 凭据是 tests/integration 固定的一次性测试值。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DB_HOST="${TEST_DB_HOST:-127.0.0.1}"
DB_PORT="${TEST_DB_PORT:-13306}"
INTEGRATION_DB_PORT="${TEST_INTEGRATION_DB_PORT:-13307}"
INTEGRATION_S3_PORT="${TEST_INTEGRATION_S3_PORT:-19000}"
RUN_INTEGRATION=0
LIST_ONLY=0
# 兼容 macOS 自带 bash 3.2：set -u 下无参数时不展开 "$@"。
if [ "$#" -gt 0 ]; then
  for arg in "$@"; do
    case "$arg" in
      --integration) RUN_INTEGRATION=1 ;;
      --list) LIST_ONLY=1 ;;
      *) echo "unknown option: $arg (supported: --integration, --list)" >&2; exit 2 ;;
    esac
  done
fi

if [ "$DB_PORT" = "3306" ]; then
  echo "refusing to run: port 3306 is the development database; use the isolated test instance (default 13306)" >&2
  exit 2
fi

W3B_URL="mariadb+pymysql://root@${DB_HOST}:${DB_PORT}/elp_w3b_test?charset=utf8mb4"
W3A_URL="mariadb+pymysql://root@${DB_HOST}:${DB_PORT}/elp_w3a_test?charset=utf8mb4"
INTEGRATION_DB_URL="mariadb+pymysql://root@${DB_HOST}:${INTEGRATION_DB_PORT}/"
INTEGRATION_S3_URL="http://127.0.0.1:${INTEGRATION_S3_PORT}/"

ensure_test_databases() {
  (cd "$REPO_ROOT/elp-api" && uv run --frozen python - "$DB_HOST" "$DB_PORT" <<'PY'
import sys

import pymysql

host, port = sys.argv[1], int(sys.argv[2])
connection = pymysql.connect(host=host, port=port, user="root", password="", connect_timeout=5)
try:
    with connection.cursor() as cursor:
        cursor.execute("SELECT VERSION()")
        version = str(cursor.fetchone()[0])
        if not version.startswith("13.0.2"):
            raise SystemExit(f"expected MariaDB 13.0.2 on {host}:{port}, got {version}")
        for name in ("elp_w3a_test", "elp_w3b_test"):
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS {name}"
                " CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
    print(f"test databases ready on {host}:{port} ({version})")
finally:
    connection.close()
PY
  )
}

run() {
  echo "+ $*"
  "$@"
}

cd "$REPO_ROOT/elp-api"
export PYTHONDONTWRITEBYTECODE=1

if [ "$LIST_ONLY" = "1" ]; then
  echo "uv sync --frozen"
  echo "ensure_test_databases (${DB_HOST}:${DB_PORT})"
  echo "DATABASE_URL=${W3B_URL} uv run --frozen pytest -q --ignore=tests/test_categories_backend.py"
  echo "DATABASE_URL=${W3A_URL} uv run --frozen pytest -q tests/test_categories_backend.py"
  if [ "$RUN_INTEGRATION" = "1" ]; then
    echo "P0_INTEGRATION=1 P0_INTEGRATION_DATABASE_URL=${INTEGRATION_DB_URL} P0_INTEGRATION_MINIO_ENDPOINT=${INTEGRATION_S3_URL} uv run --frozen pytest -q tests/integration"
  fi
  exit 0
fi

run uv sync --frozen
ensure_test_databases
DATABASE_URL="$W3B_URL" run uv run --frozen pytest -q --ignore=tests/test_categories_backend.py
DATABASE_URL="$W3A_URL" run uv run --frozen pytest -q tests/test_categories_backend.py
if [ "$RUN_INTEGRATION" = "1" ]; then
  P0_INTEGRATION=1 P0_INTEGRATION_DATABASE_URL="$INTEGRATION_DB_URL" P0_INTEGRATION_MINIO_ENDPOINT="$INTEGRATION_S3_URL" \
    run uv run --frozen pytest -q tests/integration
fi
