#!/bin/sh
set -eu
umask 077

usage() {
    printf '%s\n' "Usage: $0 --password-stdin < new-password-file" >&2
    printf '%s\n' "The password must be one URL-safe line; it is never printed." >&2
}

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

if [ "$#" -eq 1 ] && [ "$1" = "--help" ]; then
    usage
    exit 0
fi
if [ "$#" -ne 1 ] || [ "$1" != "--password-stdin" ]; then
    usage
    exit 2
fi

new_password=
if ! IFS= read -r new_password; then
    [ -n "$new_password" ] || fail "A new password is required on stdin"
fi
if IFS= read -r extra_line; then
    : "$extra_line"
    fail "Provide exactly one password line on stdin"
fi
case "$new_password" in
    ""|*[!A-Za-z0-9._~-]*)
        fail "Password must contain only URL-unreserved characters: A-Z a-z 0-9 . _ ~ -"
        ;;
esac

script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
compose_dir=$(CDPATH='' cd -- "$script_dir/../../.." && pwd)
compose_file=${COMPOSE_FILE:-"$compose_dir/podman-compose.yml"}
env_file=${ENV_FILE:-"$compose_dir/.env"}
case "$env_file" in
    /*) ;;
    *) env_file="$compose_dir/$env_file" ;;
esac
[ -r "$env_file" ] || fail "Cannot read environment file: $env_file"
[ -r "$compose_file" ] || fail "Cannot read compose file: $compose_file"

if podman compose version >/dev/null 2>&1; then
    compose_backend=plugin
elif command -v podman-compose >/dev/null 2>&1; then
    compose_backend=standalone
else
    fail "Neither podman compose nor podman-compose is available"
fi

compose_cmd() {
    if [ "$compose_backend" = plugin ]; then
        podman compose -f "$compose_file" --env-file "$env_file" "$@"
    else
        podman-compose -f "$compose_file" --env-file "$env_file" "$@"
    fi
}

mariadb_root() {
    # Expand credentials inside the MariaDB container, not on the host.
    # shellcheck disable=SC2016
    compose_cmd exec -T mariadb sh -c \
        'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb --protocol=TCP --host=127.0.0.1 --user=root --batch --skip-column-names'
}

cd "$compose_dir"
# Read the configured user inside the container.
# shellcheck disable=SC2016
mariadb_user=$(compose_cmd exec -T mariadb sh -c 'printf "%s\n" "$MARIADB_USER"')
case "$mariadb_user" in
    ""|*[!A-Za-z0-9_]*|[rR][oO][oO][tT])
        fail "MARIADB_USER must be a non-root SQL identifier containing only letters, digits, and underscores"
        ;;
esac

sql_escape() {
    printf '%s' "$1" | sed "s/'/''/g"
}

sql_user=$(sql_escape "$mariadb_user")
sql_password=$(sql_escape "$new_password")
existing=$(printf "SELECT COUNT(*) FROM mysql.user WHERE User='%s' AND Host='%%';\n" "$sql_user" | mariadb_root)
[ "$existing" = "1" ] || fail "Existing MariaDB application user '${mariadb_user}'@'%' was not found"

printf "ALTER USER '%s'@'%%' IDENTIFIED BY '%s';\n" "$sql_user" "$sql_password" | mariadb_root >/dev/null
unset new_password sql_password 2>/dev/null || true

printf '%s\n' "MariaDB application password rotated for '${mariadb_user}'@'%'."
printf '%s\n' "Set MARIADB_PASSWORD in $env_file to the same new value, then recreate api, worker, and migrate."
