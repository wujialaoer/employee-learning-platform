#!/bin/sh
set -eu
umask 077

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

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

read_env_value() {
    python3 - "$env_file" "$1" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
key = sys.argv[2]
value = None
for raw_line in path.read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, candidate = line.split("=", 1)
    if name.strip() != key:
        continue
    value = candidate.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    break
if value is not None:
    print(value)
PY
}

backup_dir=${BACKUP_DIR:-$(read_env_value BACKUP_DIR)}
backup_dir=${backup_dir:-./backups}
backup_retention=${BACKUP_RETENTION_DAYS:-$(read_env_value BACKUP_RETENTION_DAYS)}
backup_retention=${backup_retention:-14}
case "$backup_retention" in
    *[!0-9]*) fail "BACKUP_RETENTION_DAYS must be a non-negative integer" ;;
esac

case "$backup_dir" in
    /*) ;;
    *) backup_dir="$compose_dir/$backup_dir" ;;
esac
mkdir -p "$backup_dir"
backup_dir=$(CDPATH='' cd -- "$backup_dir" && pwd)
[ "$backup_dir" != "/" ] || fail "BACKUP_DIR must not be the filesystem root"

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

project_name=${COMPOSE_PROJECT_NAME:-$(read_env_value COMPOSE_PROJECT_NAME)}
project_name=${project_name:-$(basename "$compose_dir" | tr '[:upper:]' '[:lower:]')}
project_name=$(printf '%s' "$project_name" | tr -cd 'A-Za-z0-9_.-')
[ -n "$project_name" ] || fail "Cannot determine the Compose project name"

container_id() {
    podman ps --filter status=running \
        --filter "label=io.podman.compose.project=$project_name" \
        --filter "label=io.podman.compose.service=$1" \
        --format '{{.ID}}'
}

cd "$compose_dir"
stage_dir=
archive_tmp=
checksum_tmp=
minio_container=
minio_paused=false

cleanup() {
    status=$?
    if [ "$minio_paused" = true ] && [ -n "$minio_container" ]; then
        podman unpause "$minio_container" >/dev/null 2>&1 || true
    fi
    if [ -n "$stage_dir" ]; then
        rm -rf "$stage_dir"
    fi
    if [ -n "$archive_tmp" ]; then
        rm -f "$archive_tmp"
    fi
    if [ -n "$checksum_tmp" ]; then
        rm -f "$checksum_tmp"
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

stage_dir=$(mktemp -d "$backup_dir/.elp-backup.XXXXXX")
mkdir -p "$stage_dir/mariadb" "$stage_dir/minio"

# Freeze MinIO before taking the database snapshot. Every object referenced by
# the dump then exists in the copy, so a restore cannot end up with database rows
# pointing at missing objects. The two snapshots are still not atomic: objects
# written before the dump but no longer referenced can remain as orphans, which
# the worker UPLOADING cleanup prunes. Uploads and private reads block while
# MinIO is paused.
minio_container=$(container_id minio)
[ -n "$minio_container" ] || fail "Cannot find the running MinIO container"
podman pause "$minio_container" >/dev/null
minio_paused=true

# A single-transaction dump gives a consistent InnoDB snapshot while MariaDB runs.
# --master-data=2 records the binlog file and position as a comment so a restore
# can be reconciled with the object snapshot and later binlogs.
# Dump only the application database so restore does not roll back mysql.user
# credentials or grants that may have been rotated since this backup was taken.
# Expand credentials and database name inside the MariaDB container.
# shellcheck disable=SC2016
compose_cmd exec -T mariadb sh -c \
    'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb-dump --protocol=TCP --host=127.0.0.1 --user=root --single-transaction --master-data=2 --quick --routines --events --triggers --hex-blob --default-character-set=utf8mb4 --add-drop-database --databases "$MARIADB_DATABASE"' \
    > "$stage_dir/mariadb/database.sql"
[ -s "$stage_dir/mariadb/database.sql" ] || fail "MariaDB dump is empty"

binlog_position=$(sed -n "s/^-- CHANGE MASTER TO MASTER_LOG_FILE='\([^']*\)', MASTER_LOG_POS=\([0-9]*\);.*/\1 \2/p" \
    "$stage_dir/mariadb/database.sql" | head -n 1) || binlog_position=

podman cp "$minio_container:/data/." "$stage_dir/minio"
podman unpause "$minio_container" >/dev/null
minio_paused=false

timestamp=$(date -u +%Y%m%dT%H%M%SZ)
archive_name="elp-backup-${timestamp}-$$.tar.gz"
archive_tmp="$backup_dir/.${archive_name}.tmp"
checksum_tmp="$backup_dir/.${archive_name}.sha256.tmp"
printf 'created_utc=%s\nmariadb=database.sql\nmariadb_binlog=%s\nminio=data-directory\nconsistent=no\n' \
    "$timestamp" "${binlog_position:-unknown}" > "$stage_dir/manifest.txt"
tar -czf "$archive_tmp" -C "$stage_dir" mariadb minio manifest.txt

if command -v sha256sum >/dev/null 2>&1; then
    checksum_line=$(sha256sum "$archive_tmp")
else
    checksum_line=$(shasum -a 256 "$archive_tmp")
fi
checksum=${checksum_line%% *}
printf '%s  %s\n' "$checksum" "$archive_name" > "$checksum_tmp"
mv "$archive_tmp" "$backup_dir/$archive_name"
mv "$checksum_tmp" "$backup_dir/$archive_name.sha256"
archive_tmp=
checksum_tmp=

# Restrict retention cleanup to artifacts created by this script.
find "$backup_dir" -maxdepth 1 -type f -name 'elp-backup-*.tar.gz' -mtime "+$backup_retention" -delete
find "$backup_dir" -maxdepth 1 -type f -name 'elp-backup-*.tar.gz.sha256' -mtime "+$backup_retention" -delete

printf '%s\n' "Backup archive: $backup_dir/$archive_name"
printf '%s\n' "SHA-256 file:  $backup_dir/$archive_name.sha256"
