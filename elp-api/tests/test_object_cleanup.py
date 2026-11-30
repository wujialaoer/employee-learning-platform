"""P0-08A 超时上传、孤儿对象与心跳测试。"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from botocore.client import ClientError
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import utc_now
from app.services.media_cleanup import write_operation_log
from app.services.object_cleanup import cleanup_expired_uploads, cleanup_orphan_objects
from app.services.video_quota import used_bytes
from app.services.worker_heartbeat import clear_heartbeat, write_heartbeat
from tests.test_courses_support import (
    LECTURER_A,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    user_id_of,
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    with isolated_engine() as instance:
        yield instance


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    with isolated_database(engine) as factory:
        yield factory


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        worker_temp_dir=str(tmp_path),
        worker_uploading_retention_hours=24,
        minio_bucket="test-bucket",
    )


class FakeS3:
    def __init__(self, keys: list[str]) -> None:
        self.keys = keys
        self.deleted: list[str] = []

    def get_paginator(self, _name: str):
        return self

    def paginate(self, *, Bucket: str, Prefix: str):
        assert Bucket == "test-bucket"
        return [{"Contents": [{"Key": key} for key in self.keys if key.startswith(Prefix)]}]

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        assert Bucket == "test-bucket"
        self.deleted.append(Key)
        if Key in self.keys:
            self.keys.remove(Key)


class FakeS3WithTimestamps(FakeS3):
    """键项携带 LastModified；值为 (key, naive_utc_datetime) 元组。"""

    def __init__(self, items: list[tuple[str, datetime]]) -> None:
        super().__init__([key for key, _ in items])
        self.items = dict(items)

    def paginate(self, *, Bucket: str, Prefix: str):
        assert Bucket == "test-bucket"
        return [
            {
                "Contents": [
                    {"Key": key, "LastModified": modified.replace(tzinfo=UTC)}
                    for key, modified in self.items.items()
                    if key.startswith(Prefix)
                ]
            }
        ]

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, datetime]:
        assert Bucket == "test-bucket"
        modified = self.items[Key]
        return {"LastModified": modified.replace(tzinfo=UTC)}


def seed_editable(db: Session) -> dict[str, str]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        with_curriculum=True,
    )
    return {
        "courseId": seeded["courseId"],
        "chapterId": seeded["chapterId"],
        "videoId": seeded["videoId"],
    }


def test_expired_upload_quota_waits_for_object_cleanup_confirmation(
    db: Session, settings: Settings
) -> None:
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    video_id = str(uuid4())
    object_key = f"raw/{lecturer_id}/{video_id}/expired.mp4"
    db.execute(
        text(
            "INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes,"
            " content_type, status, enabled, sort_order, version, created_at, updated_at)"
            " VALUES (:id, :chapter_id, 'expired', :object_key, 'expired.mp4', 2048,"
            " 'video/mp4', 'UPLOADING', 1, 2, 0, :created_at, :created_at)"
        ),
        {
            "id": video_id,
            "chapter_id": seeded["chapterId"],
            "object_key": object_key,
            "created_at": utc_now() - timedelta(hours=25),
        },
    )
    db.commit()
    before = used_bytes(db, lecturer_id)

    assert cleanup_expired_uploads(db, settings) == 1
    row = db.execute(
        text("SELECT status, failure_reason FROM videos WHERE id = :video_id"),
        {"video_id": video_id},
    ).one()
    assert row[0] == "FAILED"
    assert row[1] == "UPLOAD_EXPIRED"
    assert used_bytes(db, lecturer_id) == before
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM operation_logs WHERE action = 'UPLOAD_EXPIRED_CLEANUP'")
        ).scalar_one()
        == 1
    )

    client = FakeS3([object_key])
    assert cleanup_orphan_objects(db, settings, client=client) == {
        "deleted": 1,
        "retry": 0,
        "skippedDerived": 0,
    }
    assert used_bytes(db, lecturer_id) == before - 2048
    assert cleanup_orphan_objects(db, settings, client=client)["deleted"] == 0


def test_expired_upload_cleanup_rechecks_state_after_candidate_snapshot(
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    video_id = str(uuid4())
    upload_key = f"raw/{lecturer_id}/{video_id}/upload.mp4"
    final_key = f"raw/{lecturer_id}/{video_id}/media.mp4"
    created_at = utc_now() - timedelta(hours=25)
    db.execute(
        text(
            "INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes,"
            " content_type, status, enabled, sort_order, version, created_at, updated_at)"
            " VALUES (:id, :chapter_id, 'racing', :object_key, 'upload.mp4', 2048,"
            " 'video/mp4', 'UPLOADING', 1, 2, 0, :created_at, :created_at)"
        ),
        {
            "id": video_id,
            "chapter_id": seeded["chapterId"],
            "object_key": upload_key,
            "created_at": created_at,
        },
    )
    db.commit()

    original_execute = Session.execute
    raced = False

    def execute_with_upload_complete(self, statement, *args, **kwargs):
        nonlocal raced
        result = original_execute(self, statement, *args, **kwargs)
        if self is db and not raced and "WHERE v.status = 'UPLOADING'" in str(statement):
            raced = True
            # 模拟 upload-complete 在候选快照之后、清理当前读之前提交。
            with Session(db.get_bind()) as other:
                other.execute(
                    text(
                        "UPDATE videos SET object_key = :final_key, status = 'PROCESSING',"
                        " version = version + 1 WHERE id = :video_id"
                    ),
                    {"final_key": final_key, "video_id": video_id},
                )
                other.execute(
                    text(
                        "INSERT INTO media_jobs"
                        " (id, type, course_id, video_id, resource_id, content_version, status,"
                        "  created_at, updated_at)"
                        " VALUES (:id, 'VIDEO_METADATA', NULL, :video_id, :video_id, 1,"
                        "  'PENDING', UTC_TIMESTAMP(6), UTC_TIMESTAMP(6))"
                    ),
                    {"id": str(uuid4()), "video_id": video_id},
                )
                other.commit()
        return result

    monkeypatch.setattr(Session, "execute", execute_with_upload_complete)

    assert cleanup_expired_uploads(db, settings) == 0
    assert raced is True
    assert tuple(
        db.execute(
            text("SELECT status, object_key FROM videos WHERE id = :video_id"),
            {"video_id": video_id},
        ).one()
    ) == ("PROCESSING", final_key)
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE video_id = :video_id"),
            {"video_id": video_id},
        ).scalar_one()
        == "PENDING"
    )
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM operation_logs WHERE action = 'UPLOAD_EXPIRED_CLEANUP'")
        ).scalar_one()
        == 0
    )


def test_orphan_cleanup_deletes_known_logged_and_unreferenced_objects_safely(
    db: Session, settings: Settings
) -> None:
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    known_raw = db.execute(
        text("SELECT object_key FROM videos WHERE id = :video_id"),
        {"video_id": seeded["videoId"]},
    ).scalar_one()
    derived = f"derived/{seeded['courseId']}/{seeded['videoId']}/transcript.json"
    write_operation_log(
        db,
        operator_id=lecturer_id,
        action="VIDEO_DELETE_CLEANUP",
        target_type="video",
        target_id=seeded["videoId"],
        detail={
            "rawObjectKey": f"raw/{lecturer_id}/deleted.mp4",
            "rawSizeBytes": 1024,
            "quotaOwnerId": lecturer_id,
            "derivedObjectKeys": [derived],
            "retryable": True,
        },
        request_id="test-cleanup",
    )
    db.commit()
    orphan_raw = f"raw/{lecturer_id}/orphan.mp4"
    orphan_cover = f"covers/{seeded['courseId']}/orphan.jpg"
    unknown_derived = f"derived/{seeded['courseId']}/unknown.json"
    client = FakeS3([str(known_raw), derived, orphan_raw, orphan_cover, unknown_derived])

    result = cleanup_orphan_objects(db, settings, client=client)

    assert result == {"deleted": 4, "retry": 0, "skippedDerived": 1}
    assert set(client.deleted) == {
        f"raw/{lecturer_id}/deleted.mp4",
        derived,
        orphan_raw,
        orphan_cover,
    }
    assert str(known_raw) not in client.deleted
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM operation_logs WHERE action = 'OBJECT_CLEANUP_SUCCEEDED'")
        ).scalar_one()
        == 4
    )


def test_sensitive_cleanup_registration_deletes_only_known_derived_objects(
    db: Session, settings: Settings
) -> None:
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    transcript = f"derived/{seeded['courseId']}/{seeded['videoId']}/transcript.json"
    summary = f"derived/{seeded['courseId']}/summary.json"
    unknown = f"derived/{seeded['courseId']}/unknown.json"
    write_operation_log(
        db,
        operator_id=lecturer_id,
        action="COURSE_SENSITIVE_CLEANUP",
        target_type="course",
        target_id=seeded["courseId"],
        detail={"derivedObjectKeys": [transcript, summary], "retryable": True},
        request_id="test-sensitive-cleanup",
    )
    db.commit()
    client = FakeS3([transcript, unknown])

    assert cleanup_orphan_objects(db, settings, client=client) == {
        "deleted": 2,
        "retry": 0,
        "skippedDerived": 1,
    }
    assert set(client.deleted) == {transcript, summary}
    assert cleanup_orphan_objects(db, settings, client=client)["deleted"] == 0


def test_sensitive_cleanup_success_is_scoped_to_registration_generation(
    db: Session, settings: Settings
) -> None:
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    derived = f"derived/{seeded['courseId']}/{seeded['videoId']}/transcript.json"
    first_registration = utc_now() - timedelta(hours=3)
    second_registration = utc_now() - timedelta(hours=1)

    def register(created_at: datetime) -> None:
        db.execute(
            text(
                "INSERT INTO operation_logs"
                " (id, operator_id, action, target_type, target_id, detail_json, request_id,"
                "  created_at)"
                " VALUES (:id, :operator, 'COURSE_SENSITIVE_CLEANUP', 'course', :course,"
                "         :detail, 'test-sensitive-generation', :created)"
            ),
            {
                "id": str(uuid4()),
                "operator": lecturer_id,
                "course": seeded["courseId"],
                "detail": json.dumps({"derivedObjectKeys": [derived], "retryable": True}),
                "created": created_at,
            },
        )
        db.commit()

    register(first_registration)
    first_client = FakeS3WithTimestamps([(derived, first_registration - timedelta(minutes=1))])
    assert cleanup_orphan_objects(db, settings, client=first_client)["deleted"] == 1

    # 同键对象被重新生成，并产生第二代清理登记；第一代成功记录不得抑制它。
    register(second_registration)
    second_client = FakeS3WithTimestamps([(derived, second_registration - timedelta(minutes=1))])
    assert cleanup_orphan_objects(db, settings, client=second_client)["deleted"] == 1
    assert second_client.deleted == [derived]


def test_failed_raw_quota_is_not_released_when_delete_fails(
    db: Session, settings: Settings
) -> None:
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    video_id = str(uuid4())
    object_key = f"raw/{lecturer_id}/{video_id}/failed.mp4"
    db.execute(
        text(
            "INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes,"
            " content_type, status, enabled, sort_order, version, created_at, updated_at)"
            " VALUES (:id, :chapter_id, 'failed', :object_key, 'failed.mp4', 1048576,"
            " 'video/mp4', 'UPLOADING', 1, 2, 0, UTC_TIMESTAMP(6), UTC_TIMESTAMP(6))"
        ),
        {
            "id": video_id,
            "chapter_id": seeded["chapterId"],
            "object_key": object_key,
        },
    )
    db.execute(
        text("UPDATE videos SET status = 'FAILED', failure_reason = 'TEST' WHERE id = :video_id"),
        {"video_id": video_id},
    )
    db.commit()

    class FailingS3(FakeS3):
        def delete_object(self, *, Bucket: str, Key: str) -> None:
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "denied"}}, "DeleteObject"
            )

    before = used_bytes(db, lecturer_id)
    assert before == 2 * 1_048_576
    assert cleanup_orphan_objects(db, settings, client=FailingS3([str(object_key)]))["retry"] == 1
    assert used_bytes(db, lecturer_id) == before

    client = FakeS3([str(object_key)])
    assert cleanup_orphan_objects(db, settings, client=client)["deleted"] == 1
    assert used_bytes(db, lecturer_id) == before - 1_048_576


def test_heartbeat_file_is_atomic_and_cleared(settings: Settings) -> None:
    write_heartbeat(settings, active_job_id="job-1")
    path = Path(settings.worker_temp_dir) / "heartbeat.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["status"] == "RUNNING"
    assert payload["activeJobId"] == "job-1"
    assert payload["timestamp"].endswith("Z")
    clear_heartbeat(settings)
    assert not path.exists()


def test_fresh_unregistered_raw_object_is_not_deleted(db: Session, settings: Settings) -> None:
    """D-045 M8：清理快照不得误删并发新上传；仅登记键或超过保留期的对象可删。"""
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    fresh_key = f"raw/{lecturer_id}/{uuid4()}/fresh.mp4"
    stale_key = f"raw/{lecturer_id}/{uuid4()}/stale.mp4"
    now = utc_now()
    client = FakeS3WithTimestamps(
        [
            (fresh_key, now - timedelta(minutes=5)),
            (stale_key, now - timedelta(hours=25)),
        ]
    )
    result = cleanup_orphan_objects(db, settings, client=client)
    assert result["deleted"] == 1
    assert client.deleted == [stale_key]
    assert seeded["courseId"]


def test_recreated_derived_object_is_skipped_and_registration_invalidated(
    db: Session, settings: Settings
) -> None:
    """D-045 M10：登记后被重建的同键派生对象不删除，且登记失效。"""
    seeded = seed_editable(db)
    lecturer_id = user_id_of(db, LECTURER_A)
    derived = f"derived/{seeded['courseId']}/{seeded['videoId']}/transcript.json"
    registered_at = utc_now() - timedelta(hours=2)
    # operation_logs 追加不可更新，直接按登记时间插入历史日志行。
    db.execute(
        text(
            "INSERT INTO operation_logs"
            " (id, operator_id, action, target_type, target_id, detail_json, request_id,"
            "  created_at)"
            " VALUES (:id, :operator, 'COURSE_SENSITIVE_CLEANUP', 'course', :course,"
            "         :detail, 'test-invalidated', :created)"
        ),
        {
            "id": str(uuid4()),
            "operator": lecturer_id,
            "course": seeded["courseId"],
            "detail": json.dumps({"derivedObjectKeys": [derived], "retryable": True}),
            "created": registered_at,
        },
    )
    db.commit()
    recreated_at = registered_at + timedelta(hours=1)
    client = FakeS3WithTimestamps([(derived, recreated_at)])

    first = cleanup_orphan_objects(db, settings, client=client)
    assert first["deleted"] == 0
    assert first["skippedDerived"] == 1
    assert client.deleted == []
    invalidated = db.execute(
        text(
            "SELECT COUNT(*) FROM operation_logs WHERE action = 'OBJECT_CLEANUP_KEY_INVALIDATED'"
            " AND JSON_UNQUOTE(JSON_EXTRACT(detail_json, '$.objectKey')) = :key"
        ),
        {"key": derived},
    ).scalar_one()
    assert invalidated == 1

    # 失效后的键在后续轮次也不再进入待清理集合。
    second = cleanup_orphan_objects(db, settings, client=client)
    assert second["deleted"] == 0
    assert client.deleted == []
