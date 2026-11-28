#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/../../.." && pwd)

if [ "$#" -ne 2 ] || [ "$1" != "--confirm" ]; then
  echo '{"status":"ERROR","code":"EXPLICIT_CONFIRMATION_REQUIRED"}' >&2
  exit 1
fi

: "${ELP_DEMO_DB_HOST:?ELP_DEMO_DB_HOST is required}"
: "${ELP_DEMO_DB_PORT:?ELP_DEMO_DB_PORT is required}"
: "${ELP_DEMO_DB_USER:?ELP_DEMO_DB_USER is required}"
: "${ELP_DEMO_DB_NAME:?ELP_DEMO_DB_NAME is required}"
if [ "${ELP_DEMO_DB_PASSWORD+x}" != x ]; then
  echo '{"status":"ERROR","code":"MISSING_ENVIRONMENT"}' >&2
  exit 1
fi
if [ "$2" != "$ELP_DEMO_DB_NAME" ]; then
  echo '{"status":"ERROR","code":"CONFIRMATION_MISMATCH"}' >&2
  exit 1
fi

case "$ELP_DEMO_DB_NAME" in
  elp_demo_test*|elp_test*) ;;
  *)
    echo '{"status":"ERROR","code":"UNSAFE_DATABASE_NAME"}' >&2
    exit 1
    ;;
esac

if ! command -v uv >/dev/null 2>&1; then
  echo '{"status":"ERROR","code":"UV_NOT_FOUND"}' >&2
  exit 1
fi

uv run --project "$ROOT_DIR/elp-api" python - "$2" <<'PY'
import json
import os
import re
import sys

import pymysql

name = sys.argv[1]
if not re.fullmatch(r"[a-z0-9_]{1,64}", name) or not name.startswith(
    ("elp_demo_test", "elp_test")
):
    print(json.dumps({"status": "ERROR", "code": "UNSAFE_DATABASE_NAME"}))
    raise SystemExit(1)

try:
    port = int(os.environ["ELP_DEMO_DB_PORT"])
    if not 1 <= port <= 65535:
        raise ValueError
    connection = pymysql.connect(
        host=os.environ["ELP_DEMO_DB_HOST"],
        port=port,
        user=os.environ["ELP_DEMO_DB_USER"],
        password=os.environ.get("ELP_DEMO_DB_PASSWORD", ""),
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=10,
        read_timeout=30,
        write_timeout=30,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci")
            cursor.execute("SET time_zone = '+00:00'")
            cursor.execute("SELECT VERSION(), @@global.time_zone")
            version, time_zone = cursor.fetchone()
            if not str(version).lower().startswith("13.0.2-mariadb") or time_zone != "+00:00":
                print(json.dumps({"status": "ERROR", "code": "UNSAFE_DATABASE_BASELINE"}))
                raise SystemExit(1)
            cursor.execute(f"DROP DATABASE IF EXISTS `{name}`")
            cursor.execute(
                f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 "
                "COLLATE utf8mb4_0900_ai_ci"
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    print(json.dumps({"status": "DATABASE_RESET_EMPTY", "database": name}))
except (KeyError, ValueError):
    print(json.dumps({"status": "ERROR", "code": "INVALID_ENVIRONMENT"}))
    raise SystemExit(1) from None
except pymysql.MySQLError:
    print(json.dumps({"status": "ERROR", "code": "DEMO_DATABASE_ERROR"}))
    raise SystemExit(1) from None
except Exception:
    print(json.dumps({"status": "ERROR", "code": "DEMO_RESET_FAILED"}))
    raise SystemExit(1) from None
PY
