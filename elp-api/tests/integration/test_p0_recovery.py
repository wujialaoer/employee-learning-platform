"""P0-20A 上传、Worker、进度与会话异常恢复。"""

from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from botocore.exceptions import ClientError
from sqlalchemy import text

from app.services.object_cleanup import cleanup_orphan_objects
from tests.integration.helpers import drain_worker, response_data, upload_video

COURSE_PUBLISHED = "30000000-0000-4000-8000-000000000001"
VIDEO_PUBLISHED = "50000000-0000-4000-8000-000000000001"
COURSE_DRAFT = "30000000-0000-4000-8000-000000000003"
CHAPTER_DRAFT = "40000000-0000-4000-8000-000000000004"
VIDEO_DRAFT_PROCESSING = "50000000-0000-4000-8000-000000000004"


def sample_mp4(tmp_path: Path) -> Path:
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is required for the real media recovery flow")
    path = tmp_path / "recovery.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=320x240:d=1",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    return path


def start_upload(actor, content_size: int, key: str) -> dict:
    response = actor.client.post(
        f"/api/v1/management/courses/{COURSE_DRAFT}/videos/uploads",
        json={
            "chapterId": CHAPTER_DRAFT,
            "title": "恢复测试视频",
            "fileName": "recovery.mp4",
            "sizeBytes": content_size,
            "contentType": "video/mp4",
        },
        headers=actor.headers({"Idempotency-Key": key}),
    )
    return response_data(response, 201)


def test_progress_upload_and_worker_recovery(
    application, actor_factory, db, settings, s3, tmp_path
) -> None:
    with actor_factory() as create_actor:
        lecturer = create_actor("multi_role")
        employee = create_actor("employee")
        admin = create_actor("admin")
        media = sample_mp4(tmp_path)
        content = media.read_bytes()
        response_data(lecturer.client.delete(
            f"/api/v1/management/courses/{COURSE_DRAFT}/videos/{VIDEO_DRAFT_PROCESSING}",
            headers=lecturer.headers(),
        ))

        first_key = str(uuid4())
        first = start_upload(lecturer, len(content), first_key)
        replay = start_upload(lecturer, len(content), first_key)
        assert replay["videoId"] == first["videoId"]
        form = {key: str(value) for key, value in first["formFields"].items()}
        with httpx.Client(trust_env=False, timeout=30) as client:
            failed = client.post(first["uploadUrl"], data=form)
        assert failed.status_code >= 400
        second = upload_video(
            lecturer,
            course_id=COURSE_DRAFT,
            chapter_id=CHAPTER_DRAFT,
            file_name=media.name,
            content=content,
            idempotency_key=str(uuid4()),
        )
        assert second["videoId"] != first["videoId"]
        deleted = lecturer.client.delete(
            f"/api/v1/management/courses/{COURSE_DRAFT}/videos/{first['videoId']}",
            headers=lecturer.headers(),
        )
        response_data(deleted)
        print("recovery: failed upload used a new idempotency key and released its reservation")

        processed = drain_worker(db, settings)
        assert "VIDEO_METADATA" in processed
        db.rollback()
        cover_status = db.execute(
            text("SELECT cover_status FROM courses WHERE id=:id"), {"id": COURSE_DRAFT}
        ).scalar_one()
        assert cover_status in {"READY", "PLACEHOLDER"}
        job = (
            db.execute(
                text(
                    "SELECT id,status FROM media_jobs WHERE course_id=:course_id"
                    " AND type='COVER_EXTRACT' ORDER BY created_at DESC LIMIT 1"
                ),
                {"course_id": COURSE_DRAFT},
            )
            .mappings()
            .one()
        )
        if cover_status == "PLACEHOLDER":
            for _ in range(settings.worker_max_retries + 1):
                db.execute(
                    text("UPDATE media_jobs SET available_at=UTC_TIMESTAMP(6) WHERE id=:id"),
                    {"id": job["id"]},
                )
                db.commit()
                drain_worker(db, settings, limit=10)
                db.rollback()
                current = db.execute(
                    text("SELECT status FROM media_jobs WHERE id=:id"), {"id": job["id"]}
                ).scalar_one()
                if current == "FAILED":
                    break
            assert current == "FAILED"
        detail = response_data(
            lecturer.client.get(
                f"/api/v1/management/courses/{COURSE_DRAFT}", headers=lecturer.headers()
            )
        )
        submitted = response_data(
            lecturer.client.post(
                f"/api/v1/management/courses/{COURSE_DRAFT}/submit",
                json={"version": detail["version"]},
                headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
            )
        )
        assert submitted["status"] == "PENDING_REVIEW"
        approved = response_data(
            admin.client.post(
                f"/api/v1/admin/courses/{COURSE_DRAFT}/audit/decision",
                json={"action": "APPROVE", "version": detail["version"]},
                headers=admin.headers({"Idempotency-Key": str(uuid4())}),
            )
        )
        assert approved["status"] == "PUBLISHED"
        print("recovery: cover retry/placeholder did not block course review")

        # 未登记对象在保留期内不回收，避免清理快照与并发新上传竞态误删（单元用例见
        # test_object_cleanup.py）；这里对真实对象存储验证保留与超期回收两侧。
        orphan_key = f"raw/orphan-{uuid4()}.mp4"
        s3.put_object(Bucket=settings.minio_bucket, Key=orphan_key, Body=b"orphan")
        cleanup_orphan_objects(db, settings)
        s3.head_object(Bucket=settings.minio_bucket, Key=orphan_key)
        print("recovery: orphan cleanup keeps an unreferenced object inside the retention window")
        past_retention = settings.model_copy(update={"worker_uploading_retention_hours": -1})
        cleanup_orphan_objects(db, past_retention)
        with pytest.raises(ClientError):
            s3.head_object(Bucket=settings.minio_bucket, Key=orphan_key)
        print("recovery: orphan object cleanup removed the unreferenced object past retention")

        progress_url = f"/api/v1/courses/{COURSE_PUBLISHED}/videos/{VIDEO_PUBLISHED}/progress"
        before = response_data(employee.client.get(progress_url, headers=employee.headers()))
        first_session = response_data(
            employee.client.post(
                f"/api/v1/courses/{COURSE_PUBLISHED}/learning-sessions",
                json={"sessionKey": str(uuid4()), "videoId": VIDEO_PUBLISHED},
                headers=employee.headers(),
            )
        )
        base = {
            "sessionId": first_session["sessionId"],
            "eventId": str(uuid4()),
            "sequence": before["nextSequence"] + 1,
            "positionSec": before["positionSec"],
            "watchedDeltaSec": 0,
            "clientOccurredAt": datetime.now(UTC).isoformat(),
        }
        db.rollback()
        count_before = db.execute(text("SELECT COUNT(*) FROM progress_events")).scalar_one()
        conflict = employee.client.put(progress_url, json=base, headers=employee.headers())
        assert conflict.status_code == 409 and conflict.json()["code"] == "SEQUENCE_CONFLICT"
        db.rollback()
        assert db.execute(text("SELECT COUNT(*) FROM progress_events")).scalar_one() == count_before
        payload = {**base, "sequence": before["nextSequence"]}
        applied = response_data(
            employee.client.put(progress_url, json=payload, headers=employee.headers())
        )
        assert applied["processingResult"] == "APPLIED"
        duplicate = response_data(
            employee.client.put(progress_url, json=payload, headers=employee.headers())
        )
        assert duplicate == applied
        stale = response_data(
            employee.client.put(
                progress_url,
                json={
                    **base,
                    "eventId": str(uuid4()),
                    "sequence": max(1, before["nextSequence"] - 1),
                },
                headers=employee.headers(),
            )
        )
        assert stale["processingResult"] == "STALE"
        second_session = response_data(
            employee.client.post(
                f"/api/v1/courses/{COURSE_PUBLISHED}/learning-sessions",
                json={"sessionKey": str(uuid4()), "videoId": VIDEO_PUBLISHED},
                headers=employee.headers(),
            )
        )
        superseded = employee.client.put(
            progress_url,
            json={**payload, "eventId": str(uuid4()), "sequence": applied["nextSequence"]},
            headers=employee.headers(),
        )
        assert superseded.status_code == 409 and superseded.json()["code"] == "SESSION_SUPERSEDED"
        after = response_data(employee.client.get(progress_url, headers=employee.headers()))
        assert after["lastSequence"] == applied["lastSequence"]
        assert second_session["nextSequence"] == applied["nextSequence"]
        if before["completed"]:
            assert after["completed"] is True
        print(
            "recovery: sequence conflict, duplicate, stale and superseded session"
            " preserved long-term progress"
        )
