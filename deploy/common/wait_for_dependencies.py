import argparse
import os
import subprocess
import sys
import time
from urllib.parse import unquote, urlparse

import boto3
import pymysql
from botocore.config import Config


def log(message: str) -> None:
    print(message, flush=True)


def wait_for(label: str, operation, timeout: int) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            operation()
            log(f"{label} is ready")
            return
        except Exception as exc:
            log(f"Waiting for {label}: {type(exc).__name__}")
            time.sleep(3)
    raise SystemExit(f"Timed out waiting for {label}")


def database_connection():
    url = urlparse(os.environ["DATABASE_URL"])
    return pymysql.connect(
        host=url.hostname or "mariadb",
        port=url.port or 3306,
        user=unquote(url.username or ""),
        password=unquote(url.password or ""),
        database=url.path.lstrip("/"),
        charset="utf8mb4",
        connect_timeout=3,
        read_timeout=3,
        write_timeout=3,
    )


def check_database() -> None:
    connection = database_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    finally:
        connection.close()


def check_minio() -> None:
    client = boto3.client(
        "s3",
        endpoint_url=os.environ["MINIO_INTERNAL_ENDPOINT"],
        aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
        aws_secret_access_key=os.environ["MINIO_SECRET_KEY"],
        region_name=os.environ.get("MINIO_REGION", "us-east-1"),
        config=Config(signature_version="s3v4"),
    )
    client.head_bucket(Bucket=os.environ["MINIO_BUCKET"])


def alembic_revision(arguments: list[str]) -> str | None:
    result = subprocess.run(
        ["alembic", *arguments],
        cwd="/app",
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        print(f"alembic {' '.join(arguments)} failed", file=sys.stderr, flush=True)
        return None
    revisions = [line.strip().split()[0] for line in result.stdout.splitlines() if line.strip()]
    if len(revisions) != 1:
        print(
            f"alembic {' '.join(arguments)} returned {len(revisions)} revisions; expected exactly one",
            file=sys.stderr,
            flush=True,
        )
        return None
    return revisions[0]


def wait_for_migrations(timeout: int) -> None:
    expected = alembic_revision(["heads"])
    if not expected:
        raise SystemExit("Cannot determine the expected Alembic head revision")

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = alembic_revision(["current"])
        if not current:
            print("Cannot determine the current Alembic revision; waiting", file=sys.stderr, flush=True)
        elif current == expected:
            log("Database migrations are ready")
            return
        log("Waiting for database migrations")
        time.sleep(3)
    raise SystemExit("Timed out waiting for database migrations")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-minio", action="store_true")
    parser.add_argument("--wait-migrations", action="store_true")
    arguments = parser.parse_args()

    timeout = int(os.environ.get("DEPENDENCY_WAIT_TIMEOUT_SECONDS", "180"))
    wait_for("MariaDB", check_database, timeout)
    if not arguments.skip_minio:
        wait_for("MinIO application credentials", check_minio, timeout)
    if arguments.wait_migrations:
        wait_for_migrations(timeout)


if __name__ == "__main__":
    main()
