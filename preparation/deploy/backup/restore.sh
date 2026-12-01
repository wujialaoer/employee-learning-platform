#!/bin/sh
set -eu
umask 077

usage() {
    printf '%s\n' "Usage: $0 --confirm-restore /path/to/elp-backup-YYYYMMDDTHHMMSSZ.tar.gz" >&2
    printf '%s\n' "A matching .sha256 file is required. No action is taken without --confirm-restore." >&2
}

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

if [ "$#" -eq 1 ] && [ "$1" = "--help" ]; then
    usage
    exit 0
fi
if [ "$#" -ne 2 ] || [ "$1" != "--confirm-restore" ]; then
    usage
    exit 2
fi

backup_file=$2
case "$backup_file" in
    /*) ;;
    *) backup_file="$PWD/$backup_file" ;;
esac
[ -f "$backup_file" ] || fail "Backup file does not exist: $backup_file"
checksum_file="$backup_file.sha256"
[ -f "$checksum_file" ] || fail "Checksum file does not exist: $checksum_file"

# Verify both the digest and that the sidecar names this exact archive.
python3 - "$backup_file" "$checksum_file" <<'PY'
import hashlib
import pathlib
import sys

backup = pathlib.Path(sys.argv[1])
sidecar = pathlib.Path(sys.argv[2])
records = sidecar.read_text(encoding="ascii").strip().splitlines()
if len(records) != 1:
    raise SystemExit("Checksum file must contain exactly one record")
fields = records[0].split()
if len(fields) != 2 or fields[1].lstrip("*") != backup.name:
    raise SystemExit("Checksum file does not name the selected backup archive")
expected = fields[0].lower()
if len(expected) != 64 or any(character not in "0123456789abcdef" for character in expected):
    raise SystemExit("Invalid SHA-256 digest in checksum file")
digest = hashlib.sha256()
with backup.open("rb") as stream:
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
if digest.hexdigest() != expected:
    raise SystemExit("Backup checksum verification failed")
PY

# Reject traversal, links, devices, and unexpected archive members before extraction.
python3 - "$backup_file" <<'PY'
import pathlib
import sys
import tarfile
from pathlib import PurePosixPath

archive_path = pathlib.Path(sys.argv[1])
required = set()
seen = set()
with tarfile.open(archive_path, "r:gz") as archive:
    for member in archive:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise SystemExit(f"Unsafe archive path: {member.name}")
        if member.issym() or member.islnk() or member.isdev() or member.isfifo():
            raise SystemExit(f"Unsupported archive member type: {member.name}")
        normalized = member.name.rstrip("/")
        if normalized in seen:
            raise SystemExit(f"Duplicate archive member: {member.name}")
        seen.add(normalized)
        if member.name == "manifest.txt" or (path.parts and path.parts[0] in {"mariadb", "minio"}):
            required.add(normalized)
        else:
            raise SystemExit(f"Unexpected archive member: {member.name}")
if "manifest.txt" not in required or "mariadb/database.sql" not in required or "minio" not in required:
    raise SystemExit("Backup archive is missing MariaDB, MinIO, or manifest content")
PY
printf '%s\n' "Backup checksum and archive layout verified."

# Surface the snapshot coordinates. Database and object storage are captured
# separately, so a restore can leave orphan objects for the worker cleanup to
# prune; it must never leave database rows pointing at missing objects.
python3 - "$backup_file" <<'PY'
import sys
import tarfile

with tarfile.open(sys.argv[1], "r:gz") as archive:
    manifest = archive.extractfile("manifest.txt").read().decode("utf-8")
for line in manifest.splitlines():
    if line.startswith(("created_utc=", "mariadb_binlog=", "consistent=")):
        print(f"manifest: {line}")
PY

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

project_name=${COMPOSE_PROJECT_NAME:-$(python3 - "$env_file" <<'PY'
import pathlib
import sys

for raw_line in pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, value = line.split("=", 1)
    if name.strip() == "COMPOSE_PROJECT_NAME":
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        print(value)
        break
PY
)}
project_name=${project_name:-$(basename "$compose_dir" | tr '[:upper:]' '[:lower:]')}
project_name=$(printf '%s' "$project_name" | tr -cd 'A-Za-z0-9_.-')
[ -n "$project_name" ] || fail "Cannot determine the Compose project name"

container_id() {
    service=$1
    state=${2:-running}
    if [ "$state" = all ]; then
        podman ps -a \
            --filter "label=io.podman.compose.project=$project_name" \
            --filter "label=io.podman.compose.service=$service" \
            --format '{{.ID}}'
    else
        podman ps --filter status=running \
            --filter "label=io.podman.compose.project=$project_name" \
            --filter "label=io.podman.compose.service=$service" \
            --format '{{.ID}}'
    fi
}

restore_dir=
restore_started=false
cleanup() {
    status=$?
    if [ -n "$restore_dir" ]; then
        rm -rf "$restore_dir"
    fi
    if [ "$status" -ne 0 ] && [ "$restore_started" = true ]; then
        printf '%s\n' "Restore failed after services were stopped. Inspect the data before restarting services." >&2
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

cd "$compose_dir"
api_container=$(container_id api all)
worker_container=$(container_id worker all)
web_container=$(container_id web all)
migrate_container=$(container_id migrate all)
mariadb_container=$(container_id mariadb all)
minio_container=$(container_id minio all)
[ -n "$api_container" ] && [ -n "$worker_container" ] && [ -n "$web_container" ] \
    && [ -n "$migrate_container" ] && [ -n "$mariadb_container" ] && [ -n "$minio_container" ] \
    || fail "api, worker, web, migrate, mariadb, and minio containers must exist before restore"
minio_init_container=$(container_id minio-init all)

minio_mount_type=$(podman inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Type}}{{end}}{{end}}' "$minio_container")
minio_mount_name=$(podman inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' "$minio_container")
minio_mount_source=$(podman inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' "$minio_container")
minio_image=$(podman inspect --format '{{.Image}}' "$minio_container")
case "$minio_mount_type" in
    bind)
        [ -n "$minio_mount_source" ] || fail "Cannot determine the MinIO host data directory"
        minio_data_mount="type=bind,source=$minio_mount_source,target=/data"
        ;;
    volume)
        [ -n "$minio_mount_name" ] || fail "Cannot determine the MinIO data volume"
        minio_data_mount="type=volume,source=$minio_mount_name,target=/data"
        ;;
    *)
        fail "Unsupported MinIO /data mount type: ${minio_mount_type:-unknown}"
        ;;
esac
[ -n "$minio_image" ] || fail "Cannot determine the MinIO image"

restore_dir=$(mktemp -d "${TMPDIR:-/tmp}/elp-restore.XXXXXX")
tar -xzf "$backup_file" -C "$restore_dir"
[ -s "$restore_dir/mariadb/database.sql" ] || fail "Restored MariaDB dump is empty"
[ -d "$restore_dir/minio" ] || fail "Restored MinIO directory is missing"

printf '%s\n' "WARNING: restoring this archive overwrites the application MariaDB database and the complete MinIO host data directory or volume." >&2
restore_started=true
compose_cmd stop api worker migrate web minio-init >/dev/null

if [ -z "$(container_id mariadb)" ]; then
    podman start "$mariadb_container" >/dev/null
fi
attempt=0
until compose_cmd exec -T mariadb sh -c \
    'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb-admin --protocol=TCP --host=127.0.0.1 --user=root ping --silent' \
    >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 60 ] || fail "MariaDB did not become ready for restore"
    sleep 2
done

# Restore MariaDB first while its server remains available.
# Expand credentials inside the MariaDB container, not on the host.
# shellcheck disable=SC2016
compose_cmd exec -T mariadb sh -c \
    'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb --protocol=TCP --host=127.0.0.1 --user=root' \
    < "$restore_dir/mariadb/database.sql"

# Validate the restored database before replacing object storage or starting
# application services. This check is read-only and safe for real restored data;
# unlike the fresh-install smoke test it does not assert seed category values.
restore_check_file="$compose_dir/preparation/database/tests/03_restore_integrity.sql"
[ -r "$restore_check_file" ] || fail "Restore integrity script is missing: $restore_check_file"
podman cp "$restore_check_file" "$mariadb_container:/tmp/elp_restore_integrity.sql"
# shellcheck disable=SC2016
compose_cmd exec -T mariadb sh -c \
    'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb --protocol=TCP --host=127.0.0.1 --user=root --default-character-set=utf8mb4 "$MARIADB_DATABASE" < /tmp/elp_restore_integrity.sql'
podman exec "$mariadb_container" rm -f /tmp/elp_restore_integrity.sql >/dev/null 2>&1 || true

# Replace MinIO data through a helper container; never overlay stale objects.
compose_cmd stop minio >/dev/null
podman run --rm --user 0 \
    --mount "$minio_data_mount" \
    --mount "type=bind,source=$restore_dir/minio,target=/restore,readonly=true" \
    --entrypoint /bin/sh "$minio_image" -c \
    'set -eu; find /data -mindepth 1 -maxdepth 1 -exec rm -rf {} +; cp -a /restore/. /data/'

# Start the existing containers so a base-only compose invocation cannot alter
# the active production/TLS configuration during recovery.
podman start "$minio_container" >/dev/null
if [ -n "$minio_init_container" ]; then
    podman start "$minio_init_container" >/dev/null
fi

# Bring the restored schema to the current Alembic head before any application
# process starts. The migrate service is one-shot, so wait for its exit code.
podman start "$migrate_container" >/dev/null
attempt=0
while [ "$(podman inspect --format '{{.State.Status}}' "$migrate_container")" = "running" ]; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 300 ] || fail "Alembic migration did not finish after restore"
    sleep 2
done
migrate_exit=$(podman inspect --format '{{.State.ExitCode}}' "$migrate_container")
[ "$migrate_exit" -eq 0 ] || fail "Alembic migration failed after restore (exit $migrate_exit)"

podman start "$api_container" "$worker_container" "$web_container" >/dev/null
restore_started=false

printf '%s\n' "Restore completed. Check service health and application logs before allowing traffic."
