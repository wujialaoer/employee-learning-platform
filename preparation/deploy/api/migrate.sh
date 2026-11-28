#!/bin/sh
set -eu

python /app/deploy/common/wait_for_dependencies.py --skip-minio
alembic upgrade head
