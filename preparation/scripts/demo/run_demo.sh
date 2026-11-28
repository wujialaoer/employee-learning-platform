#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/../../.." && pwd)
DEMO_DIR="$ROOT_DIR/preparation/database/demo"

if ! command -v uv >/dev/null 2>&1; then
  echo '{"status":"ERROR","code":"UV_NOT_FOUND"}' >&2
  exit 1
fi

: "${ELP_DEMO_DB_HOST:?ELP_DEMO_DB_HOST is required}"
: "${ELP_DEMO_DB_PORT:?ELP_DEMO_DB_PORT is required}"
: "${ELP_DEMO_DB_USER:?ELP_DEMO_DB_USER is required}"
: "${ELP_DEMO_DB_NAME:?ELP_DEMO_DB_NAME is required}"
: "${ELP_DEMO_INITIAL_PASSWORD:?ELP_DEMO_INITIAL_PASSWORD is required}"
if [ "${ELP_DEMO_DB_PASSWORD+x}" != x ]; then
  echo '{"status":"ERROR","code":"MISSING_ENVIRONMENT"}' >&2
  exit 1
fi

case "$ELP_DEMO_DB_NAME" in
  elp_demo_test*|elp_test*) ;;
  *)
    echo '{"status":"ERROR","code":"UNSAFE_DATABASE_NAME"}' >&2
    exit 1
    ;;
esac

uv run --project "$ROOT_DIR/elp-api" python "$DEMO_DIR/seed_demo.py"
uv run --project "$ROOT_DIR/elp-api" python "$DEMO_DIR/verify_demo.py"
