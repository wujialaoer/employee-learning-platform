#!/bin/sh
set -eu

python /app/deploy/common/wait_for_dependencies.py --wait-migrations

exec python -m app.worker
