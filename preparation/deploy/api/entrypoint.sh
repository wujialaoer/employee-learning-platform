#!/bin/sh
set -eu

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
