#!/bin/sh
# D-045 M19：生产 TLS 配置占位符守卫。
# nginx 镜像按 /docker-entrypoint.d/*.sh 顺序执行本脚本；检测到未替换的
# wildcard Host 模板（server_name _ / 308 https://$host）时拒绝启动，
# 避免伪 Host 头开放重定向。与 API 侧 TRUSTED_HOSTS refuse-to-start 对齐。
set -eu

CONF="${NGINX_CONF_PATH:-/etc/nginx/nginx.conf}"

if [ ! -f "$CONF" ]; then
  echo "[tls-guard] nginx config not found at $CONF" >&2
  exit 1
fi

# 该脚本已随镜像内置，开发/演示用纯 HTTP 配置也会执行它。只有真正监听 443 的
# TLS 配置才需要占位符守卫，否则 nginx.conf 里合法的 server_name _ 会被误判。
if ! grep -Eq 'listen[[:space:]]+443' "$CONF"; then
  echo "[tls-guard] HTTP-only nginx config; TLS placeholder check skipped."
  exit 0
fi

if grep -Eq 'server_name[[:space:]]*_;' "$CONF"; then
  echo "[tls-guard] refusing to start: placeholder 'server_name _;' found in $CONF" >&2
  echo "[tls-guard] replace it with the explicit production hostnames before enabling TLS." >&2
  exit 1
fi

if grep -Eq 'return[[:space:]]+308[[:space:]]+https://\$host' "$CONF"; then
  echo "[tls-guard] refusing to start: wildcard Host redirect 'https://\\$host' found in $CONF" >&2
  echo "[tls-guard] replace it with the explicit production server names." >&2
  exit 1
fi

echo "[tls-guard] nginx TLS config placeholders verified."
