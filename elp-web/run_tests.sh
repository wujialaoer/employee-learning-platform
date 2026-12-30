#!/usr/bin/env bash
# ==============================================================================
# 前端统一测试执行入口（Node.js 26 + Vue 3 + vue-tsc + Vitest + Vite）
#
# 功能：
#   1. 一键全量回归（默认）：TypeScript 类型检查 + 全量 24 文件 Vitest 单测 + Vite 生产构建；
#   2. 查看全部前端测试文件与单例名称（--list / --list-cases）；
#   3. 一键执行任务书 1222 七项核心验收专项（--core）；
#   4. 单独执行任意测试文件或指定测试用例（支持 -t 关键词匹配）。
#
# 常用示例（在仓库根目录或 elp-web/ 目录均可执行）：
#   ./elp-web/run_tests.sh                                                  # 一键全量回归
#   ./elp-web/run_tests.sh --core                                           # 任务书 1222 七项核心专项（14 项）
#   ./elp-web/run_tests.sh --list                                           # 列出全部前端测试文件
#   ./elp-web/run_tests.sh --list-cases tests/unit/core-acceptance-1222.spec.ts
#   ./elp-web/run_tests.sh tests/unit/router.spec.ts                        # 单独执行某个测试文件
#   ./elp-web/run_tests.sh tests/unit/core-acceptance-1222.spec.ts -t "FE-01" # 单独执行某条用例
#   ./elp-web/run_tests.sh --no-build                                       # 跳过构建，仅跑类型检查与单测
# ==============================================================================
set -euo pipefail

WEB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RUN_TYPECHECK=1
RUN_BUILD=1
RUN_CORE=0
LIST_FILES=0
LIST_CASES=0
VITEST_ARGS=()

usage() {
  cat <<'EOF'
用法：./elp-web/run_tests.sh [选项] [测试文件路径 / vitest 参数...]

模式选项：
  (无参数)             一键全量回归：vue-tsc 类型检查 + 全量 Vitest + Vite 生产构建
  --core               仅运行任务书 1222 七项核心验收专项（tests/unit/core-acceptance-1222.spec.ts）
  --list               列出全部前端测试文件清单
  --list-cases [文件]  列出指定测试文件（或全部）内的 describe / it 用例名称
  --no-typecheck       跳过 vue-tsc 类型检查
  --no-build           跳过 Vite 生产构建
  -h, --help           显示本帮助信息

单独执行示例：
  ./elp-web/run_tests.sh tests/unit/router.spec.ts
  ./elp-web/run_tests.sh tests/unit/core-acceptance-1222.spec.ts -t "FE-01"
  ./elp-web/run_tests.sh -t "课程中心"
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
      shift
      ;;
    --no-typecheck)
      RUN_TYPECHECK=0
      shift
      ;;
    --no-build)
      RUN_BUILD=0
      shift
      ;;
    *)
      VITEST_ARGS+=("$1")
      shift
      ;;
  esac
done

cd "$WEB_DIR"

# 1. 列出全部测试文件
if [ "$LIST_FILES" = "1" ]; then
  echo "=== 前端测试文件清单（目录：elp-web/tests/unit/） ==="
  find tests/unit -maxdepth 1 -type f -name '*.spec.ts' | sort | while read -r file; do
    count=$(grep -Ec "^[[:space:]]*(it|test)\(" "$file" || true)
    if [ "$file" = "tests/unit/core-acceptance-1222.spec.ts" ]; then
      echo "  $file  (${count} 项)  [★ 任务书 1222 七项核心验收专项]"
    else
      echo "  $file  (${count} 项)"
    fi
  done
  echo ""
  echo "提示：执行 ./elp-web/run_tests.sh --list-cases <文件> 可查看具体用例名；用 -t \"关键词\" 可只跑单条用例。"
  exit 0
fi

# 2. 列出指定文件或全部文件的 describe / it 用例名称
if [ "$LIST_CASES" = "1" ]; then
  TARGETS=(${VITEST_ARGS[@]+"${VITEST_ARGS[@]}"})
  if [ "${#TARGETS[@]}" -eq 0 ]; then
    while IFS= read -r f; do
      TARGETS+=("$f")
    done < <(find tests/unit -maxdepth 1 -type f -name '*.spec.ts' | sort)
  fi
  for file in "${TARGETS[@]}"; do
    echo "=== $file ==="
    grep -En "^[[:space:]]*(describe|it|test)\(" "$file" | sed 's/^/  /' || true
  done
  exit 0
fi

run_cmd() {
  echo "+ $*"
  "$@"
}

# 模式 A：任务书 1222 七项核心验收专项或指定单个测试文件/单例
if [ "$RUN_CORE" = "1" ]; then
  VITEST_ARGS=("tests/unit/core-acceptance-1222.spec.ts" ${VITEST_ARGS[@]+"${VITEST_ARGS[@]}"})
fi

if [ "${#VITEST_ARGS[@]}" -gt 0 ]; then
  run_cmd npx vitest run "${VITEST_ARGS[@]}"
  exit 0
fi

# 模式 B：一键全量回归
if [ "$RUN_TYPECHECK" = "1" ]; then
  echo ">>> [1/3] 前端 TypeScript 类型检查（vue-tsc）"
  run_cmd npm run type-check
fi

echo ">>> [2/3] 前端全量 Vitest 单元测试"
run_cmd npm test

if [ "$RUN_BUILD" = "1" ]; then
  echo ">>> [3/3] 前端 Vite 生产分包构建"
  run_cmd npm run build
fi

echo ">>> 前端全量回归全部通过。"
