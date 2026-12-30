#!/usr/bin/env bash
# ==============================================================================
# 后端统一测试执行入口（Python 3.14 + uv + pytest + ruff + mypy）
#
# 功能：
#   1. 一键全量回归（默认）：静态检查（ruff / mypy / ORM-SQL 一致性）+ 全部 pytest
#      （自动隔离访问 127.0.0.1:13306 测试库；若本机未启动测试库且安装了 Podman，
#       会自动拉起一次性 MariaDB 13.0.2 容器并在测试结束后自动销毁，不触碰 3306 开发库）；
#   2. 查看全部测试文件与单例名称（--list / --list-cases）；
#   3. 一键执行任务书 1222 七项核心验收专项（--core）；
#   4. 单独执行任意测试文件、单个用例节点或 -k 关键词过滤。
#
# 常用示例（在仓库根目录或 elp-api/ 目录均可执行）：
#   ./elp-api/run_tests.sh                                             # 一键全量回归
#   ./elp-api/run_tests.sh --core                                      # 任务书 1222 七项核心专项（14 项）
#   ./elp-api/run_tests.sh --list                                      # 列出全部后端测试文件
#   ./elp-api/run_tests.sh --list-cases tests/test_config.py           # 列出指定文件内的测试单例
#   ./elp-api/run_tests.sh tests/test_config.py                        # 单独执行某个测试文件
#   ./elp-api/run_tests.sh tests/test_1222_core_acceptance.py::test_be01_login_and_forced_password_change
#   ./elp-api/run_tests.sh -k "forced_password"                        # 按关键词筛选执行单例
#   ./elp-api/run_tests.sh --no-lint                                   # 跳过静态检查，仅跑全量 pytest
#   ./elp-api/run_tests.sh --integration                               # 追加真实 MariaDB+Silo+FFmpeg 集成测试
# ==============================================================================
set -euo pipefail

API_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$API_DIR/.." && pwd)"

DB_HOST="${TEST_DB_HOST:-127.0.0.1}"
DB_PORT="${TEST_DB_PORT:-13306}"
INTEGRATION_DB_PORT="${TEST_INTEGRATION_DB_PORT:-13307}"
INTEGRATION_S3_PORT="${TEST_INTEGRATION_S3_PORT:-19000}"

RUN_LINT=1
RUN_CORE=0
RUN_INTEGRATION=0
AUTO_DB=1
SKIP_DB=0
LIST_FILES=0
LIST_CASES=0
PYTEST_ARGS=()
STARTED_CONTAINER=""

usage() {
  cat <<'EOF'
用法：./elp-api/run_tests.sh [选项] [pytest 测试文件 / 用例节点 / pytest 参数...]

模式选项：
  (无参数)             一键全量回归：ruff + mypy + models_vs_sql + 全量 pytest（主集 + 分类专项）
  --core               仅运行任务书 1222 七项核心验收专项（tests/test_1222_core_acceptance.py）
  --list               列出全部后端测试文件清单
  --list-cases [文件]  列出指定文件（或全部）可单独执行的 pytest 单例节点
  --integration        全量回归后追加执行真实服务集成测试（需 13307 MariaDB 与 19000 Silo）
  --no-lint            跳过 ruff、mypy 与 ORM-SQL 一致性检查
  --no-auto-db         测试库未就绪时不自动用 Podman 拉起一次性 MariaDB 容器
  --no-db              跳过测试库准备（适用于 test_config.py 等纯内存单元测试）
  -h, --help           显示本帮助信息

单独执行示例：
  ./elp-api/run_tests.sh tests/test_config.py
  ./elp-api/run_tests.sh tests/test_categories_backend.py
  ./elp-api/run_tests.sh tests/test_1222_core_acceptance.py::test_be01_login_and_forced_password_change
  ./elp-api/run_tests.sh -k "rating"
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --list)
      LIST_FILES=1
      shift
      ;;
    --list-cases)
      LIST_CASES=1
      shift
      ;;
    --core)
      RUN_CORE=1
      RUN_LINT=0
      shift
      ;;
    --integration)
      RUN_INTEGRATION=1
      shift
      ;;
    --no-lint)
      RUN_LINT=0
      shift
      ;;
    --no-auto-db)
      AUTO_DB=0
      shift
      ;;
    --no-db)
      SKIP_DB=1
      shift
      ;;
    *)
      PYTEST_ARGS+=("$1")
      shift
      ;;
  esac
done

# 保护开发库：严禁指向默认 3306 端口（测试会清空目标测试库中的表）
if [ "$DB_PORT" = "3306" ]; then
  echo "[ERROR] 拒绝执行：端口 3306 为开发库，后端测试必须使用独立隔离库（默认 13306）。" >&2
  exit 2
fi

cd "$API_DIR"
export PYTHONDONTWRITEBYTECODE=1

# 1. 列出全部测试文件
if [ "$LIST_FILES" = "1" ]; then
  echo "=== 后端测试文件清单（目录：elp-api/tests/） ==="
  find tests -maxdepth 2 -type f -name 'test_*.py' | sort | while read -r file; do
    if [ "$file" = "tests/test_1222_core_acceptance.py" ]; then
      echo "  $file  [★ 任务书 1222 七项核心验收专项]"
    elif [ "$file" = "tests/test_categories_backend.py" ]; then
      echo "  $file  [分类专项，自动路由至 elp_w3a_test]"
    else
      echo "  $file"
    fi
  done
  echo ""
  echo "提示：执行 ./elp-api/run_tests.sh --list-cases <文件> 可查看具体单例节点；直接传入文件路径或节点即可单独执行。"
  exit 0
fi

# 2. 列出具体测试单例节点
if [ "$LIST_CASES" = "1" ]; then
  uv sync --frozen >/dev/null
  if [ "${#PYTEST_ARGS[@]}" -gt 0 ]; then
    uv run --frozen pytest --collect-only -q "${PYTEST_ARGS[@]}"
  else
    uv run --frozen pytest --collect-only -q
  fi
  exit 0
fi

cleanup() {
  if [ -n "$STARTED_CONTAINER" ]; then
    echo ">>> 清理一次性测试数据库容器：$STARTED_CONTAINER"
    podman stop "$STARTED_CONTAINER" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

# 检测隔离测试数据库是否可达
db_is_ready() {
  uv run --frozen python - "$DB_HOST" "$DB_PORT" <<'PY' >/dev/null 2>&1
import sys
import pymysql

conn = pymysql.connect(host=sys.argv[1], port=int(sys.argv[2]), user="root", password="", connect_timeout=2)
conn.close()
PY
}

# 准备隔离 MariaDB 13.0.2 测试库（elp_w3a_test / elp_w3b_test）
ensure_test_databases() {
  if ! db_is_ready; then
    if [ "$AUTO_DB" = "1" ] && command -v podman >/dev/null 2>&1; then
      STARTED_CONTAINER="elp-test-mariadb-$$"
      echo ">>> 未检测到 ${DB_HOST}:${DB_PORT}，自动启动一次性隔离 MariaDB 13.0.2 容器（${STARTED_CONTAINER}）……"
      podman run --rm -d --name "$STARTED_CONTAINER" \
        -e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=yes \
        -p "${DB_HOST}:${DB_PORT}:3306" \
        docker.io/library/mariadb:13.0.2 \
        --default-time-zone=+00:00 \
        --character-set-server=utf8mb4 \
        --collation-server=utf8mb4_0900_ai_ci >/dev/null
      for _ in $(seq 1 60); do
        if db_is_ready; then
          break
        fi
        sleep 1
      done
    else
      echo "[ERROR] 无法连接隔离测试库 ${DB_HOST}:${DB_PORT}。请先启动一次性 MariaDB 13.0.2，或安装 Podman 后移除 --no-auto-db。" >&2
      exit 1
    fi
  fi

  uv run --frozen python - "$DB_HOST" "$DB_PORT" <<'PY'
import sys
import pymysql

host, port = sys.argv[1], int(sys.argv[2])
conn = pymysql.connect(host=host, port=port, user="root", password="", connect_timeout=5)
try:
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION()")
        version = str(cur.fetchone()[0])
        if not version.startswith("13.0.2"):
            raise SystemExit(f"expected MariaDB 13.0.2 on {host}:{port}, got {version}")
        for name in ("elp_w3a_test", "elp_w3b_test"):
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS {name}"
                " CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
    print(f">>> 隔离测试数据库已就绪：{host}:{port} ({version})")
finally:
    conn.close()
PY
}

# 判断单测目标是否完全不需要数据库（秒级本地执行）
is_pure_unit_target() {
  if [ "${#PYTEST_ARGS[@]}" -eq 0 ]; then
    return 1
  fi
  for arg in "${PYTEST_ARGS[@]}"; do
    case "$arg" in
      -*|tests/test_config.py*|tests/test_envelope.py*|tests/test_health.py*|tests/test_http_middleware.py*|tests/test_logging.py*|tests/test_range_parser.py*|tests/test_course_readiness.py*|tests/test_progress_policy.py*|tests/test_baseline_sql.py*|tests/test_db_signal_mapping.py*)
        ;;
      *)
        return 1
        ;;
    esac
  done
  return 0
}

run_cmd() {
  echo "+ $*"
  "$@"
}

W3B_URL="mariadb+pymysql://root@${DB_HOST}:${DB_PORT}/elp_w3b_test?charset=utf8mb4"
W3A_URL="mariadb+pymysql://root@${DB_HOST}:${DB_PORT}/elp_w3a_test?charset=utf8mb4"
INTEGRATION_DB_URL="mariadb+pymysql://root@${DB_HOST}:${INTEGRATION_DB_PORT}/"
INTEGRATION_S3_URL="http://127.0.0.1:${INTEGRATION_S3_PORT}/"

run_cmd uv sync --frozen

# 模式 A：指定单个测试文件/单例或 --core
if [ "$RUN_CORE" = "1" ]; then
  PYTEST_ARGS=("tests/test_1222_core_acceptance.py" "-v" ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"})
fi

if [ "${#PYTEST_ARGS[@]}" -gt 0 ]; then
  if [ "$SKIP_DB" = "0" ] && ! is_pure_unit_target; then
    ensure_test_databases
  fi
  # 自动识别分类专项，路由到其专属测试库 elp_w3a_test
  TARGET_DB_URL="$W3B_URL"
  for arg in "${PYTEST_ARGS[@]}"; do
    case "$arg" in
      *test_categories_backend.py*)
        TARGET_DB_URL="$W3A_URL"
        ;;
    esac
  done
  DATABASE_URL="$TARGET_DB_URL" run_cmd uv run --frozen pytest "${PYTEST_ARGS[@]}"
  exit 0
fi

# 模式 B：一键全量回归
if [ "$RUN_LINT" = "1" ]; then
  echo ">>> [1/4] 后端静态检查（ruff / mypy / ORM-SQL 一致性）"
  run_cmd uv run --frozen ruff check .
  run_cmd uv run --frozen mypy app
  run_cmd uv run --frozen python "$REPO_ROOT/scripts/test/models_vs_sql.py"
fi

echo ">>> [2/4] 准备隔离测试数据库"
if [ "$SKIP_DB" = "0" ]; then
  ensure_test_databases
fi

echo ">>> [3/4] 执行后端主测试集（elp_w3b_test）"
DATABASE_URL="$W3B_URL" run_cmd uv run --frozen pytest -q --ignore=tests/test_categories_backend.py

echo ">>> [4/4] 执行分类专项测试集（elp_w3a_test）"
DATABASE_URL="$W3A_URL" run_cmd uv run --frozen pytest -q tests/test_categories_backend.py

if [ "$RUN_INTEGRATION" = "1" ]; then
  echo ">>> [附加] 执行真实服务集成测试（MariaDB + Silo + FFmpeg）"
  P0_INTEGRATION=1 \
  P0_INTEGRATION_DATABASE_URL="$INTEGRATION_DB_URL" \
  P0_INTEGRATION_MINIO_ENDPOINT="$INTEGRATION_S3_URL" \
    run_cmd uv run --frozen pytest -q tests/integration
fi

echo ">>> 后端全量回归全部通过。"
