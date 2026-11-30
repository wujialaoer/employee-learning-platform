"""P0-20A 五账号真实 API/MariaDB/MinIO/Worker 核心闭环。"""

from __future__ import annotations

import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text

from tests.integration.helpers import drain_worker, response_data, upload_video

COURSE_PUBLISHED = "30000000-0000-4000-8000-000000000001"
COURSE_SENSITIVE = "30000000-0000-4000-8000-000000000002"


def sample_mp4(tmp_path: Path) -> Path:
    if not shutil.which("ffmpeg"):
        import pytest

        pytest.skip("ffmpeg is required for the real media integration flow")
    path = tmp_path / "integration.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x240:d=1",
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


def test_five_account_core_flow_with_real_media(
    application, actor_factory, db, settings, s3, tmp_path
) -> None:
    with actor_factory() as create_actor:
        admin = create_actor("admin")
        lecturer = create_actor("lecturer")
        lecturer2 = create_actor("lecturer2")
        employee = create_actor("employee")
        multi_role = create_actor("multi_role")
        assert (
            "course:learn"
            in multi_role.client.get("/api/v1/users/me").json()["data"]["permissions"]
        )
        assert (
            "course:manage:own"
            in multi_role.client.get("/api/v1/users/me").json()["data"]["permissions"]
        )
        print("flow: five accounts authenticated and forced password rotation completed")

        categories = response_data(employee.client.get("/api/v1/categories"))
        category_id = categories[0]["id"]
        created = response_data(
            lecturer.client.post(
                "/api/v1/management/courses",
                json={
                    "title": "真实媒体闭环课程",
                    "summary": "独立 MinIO 与 Worker 集成测试",
                    "categoryId": category_id,
                    "sensitivity": "NORMAL",
                },
                headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
            ),
            201,
        )
        course_id = created["id"]
        chapter = response_data(
            lecturer.client.post(
                f"/api/v1/management/courses/{course_id}/chapters",
                json={"title": "第一章", "sortOrder": 1, "enabled": True},
                headers=lecturer.headers(),
            ),
            201,
        )
        media = sample_mp4(tmp_path)
        upload = upload_video(
            lecturer,
            course_id=course_id,
            chapter_id=chapter["chapter"]["id"],
            file_name=media.name,
            content=media.read_bytes(),
            idempotency_key=str(uuid4()),
        )
        video_id = upload["videoId"]
        processed = drain_worker(db, settings)
        assert "VIDEO_METADATA" in processed and "COVER_EXTRACT" in processed
        video = response_data(
            lecturer.client.get(
                f"/api/v1/management/courses/{course_id}/videos/{video_id}",
                headers=lecturer.headers(),
            )
        )
        assert video["status"] == "READY" and video["durationSec"] >= 1
        object_key = db.execute(
            text("SELECT object_key FROM videos WHERE id=:id"), {"id": video_id}
        ).scalar_one()
        assert s3.head_object(Bucket=settings.minio_bucket, Key=object_key)["ContentLength"] > 0
        print(f"flow: upload, metadata and cover processed through real MinIO/Worker ({processed})")

        detail = response_data(
            lecturer.client.get(
                f"/api/v1/management/courses/{course_id}", headers=lecturer.headers()
            )
        )
        submitted = response_data(
            lecturer.client.post(
                f"/api/v1/management/courses/{course_id}/submit",
                json={"version": detail["version"]},
                headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
            )
        )
        assert submitted["status"] == "PENDING_REVIEW"
        approved = response_data(
            admin.client.post(
                f"/api/v1/admin/courses/{course_id}/audit/decision",
                json={"action": "APPROVE", "version": detail["version"]},
                headers=admin.headers({"Idempotency-Key": str(uuid4())}),
            )
        )
        assert approved["status"] == "PUBLISHED"
        assert employee.client.get(f"/api/v1/courses/{course_id}").status_code == 200
        print("flow: submit and approve published the course for the learner")

        stream = employee.client.get(
            f"/api/v1/courses/{course_id}/videos/{video_id}/stream",
            headers={"Range": "bytes=0-9"},
        )
        assert stream.status_code == 206
        assert len(stream.content) == 10
        assert stream.headers["content-range"].startswith("bytes 0-9/")
        session = response_data(
            employee.client.post(
                f"/api/v1/courses/{course_id}/learning-sessions",
                json={"sessionKey": str(uuid4()), "videoId": video_id},
                headers=employee.headers(),
            )
        )
        progress_url = f"/api/v1/courses/{course_id}/videos/{video_id}/progress"
        initial = response_data(employee.client.get(progress_url, headers=employee.headers()))
        assert initial["status"] == "NOT_STARTED" and initial["nextSequence"] == 1
        payload = {
            "sessionId": session["sessionId"],
            "eventId": str(uuid4()),
            "sequence": 1,
            "positionSec": 1,
            "watchedDeltaSec": 1,
            "clientOccurredAt": datetime.now(UTC).isoformat(),
        }
        saved = response_data(
            employee.client.put(progress_url, json=payload, headers=employee.headers())
        )
        assert saved["processingResult"] == "APPLIED" and saved["nextSequence"] == 2
        duplicate = response_data(
            employee.client.put(progress_url, json=payload, headers=employee.headers())
        )
        assert duplicate == saved
        print("flow: private Range stream, learning session and idempotent progress passed")

        rating = response_data(
            employee.client.put(
                f"/api/v1/courses/{course_id}/rating",
                json={"rating": 10},
                headers=employee.headers(),
            )
        )
        assert rating["myRating"] == 10
        comment = response_data(
            employee.client.post(
                f"/api/v1/courses/{course_id}/comments",
                json={"content": "真实闭环评论"},
                headers=employee.headers(),
            ),
            201,
        )
        reply = response_data(
            lecturer.client.post(
                f"/api/v1/management/comments/{comment['id']}/replies",
                json={"content": "感谢反馈"},
                headers=lecturer.headers(),
            ),
            201,
        )
        assert reply["content"] == "感谢反馈"
        hidden = response_data(
            admin.client.post(
                f"/api/v1/admin/comments/{comment['id']}/moderation",
                json={"action": "HIDE", "reason": "审核演示", "version": 0},
                headers=admin.headers({"Idempotency-Key": str(uuid4())}),
            )
        )
        assert hidden["moderationStatus"] == "HIDDEN"
        restored = response_data(
            admin.client.post(
                f"/api/v1/admin/comments/{comment['id']}/moderation",
                json={"action": "RESTORE", "reason": "恢复演示", "version": 1},
                headers=admin.headers({"Idempotency-Key": str(uuid4())}),
            )
        )
        assert restored["moderationStatus"] == "VISIBLE"
        overview = response_data(
            admin.client.get("/api/v1/management/statistics/overview", headers=admin.headers())
        )
        assert overview["metrics"]["learnerCount"] >= 1
        assert overview["metrics"]["completedVideoCount"] >= 0
        assert overview["metrics"]["ratingCount"] >= 1
        print(
            "flow: rating, comment, lecturer reply, moderation and statistics reconciliation passed"
        )

        seeded_assist = employee.client.get(
            f"/api/v1/courses/{COURSE_PUBLISHED}/learning-assist", headers=employee.headers()
        )
        assert seeded_assist.status_code == 200, seeded_assist.text
        seeded_question = seeded_assist.json()["data"]["questions"][0]
        assert seeded_question["id"]
        assert seeded_question["source"]["chapterId"] == "40000000-0000-4000-8000-000000000002"
        assert seeded_question["source"]["videoId"] == "50000000-0000-4000-8000-000000000002"

        sensitive = employee.client.get(
            f"/api/v1/courses/{COURSE_SENSITIVE}/learning-assist", headers=employee.headers()
        )
        assert sensitive.status_code == 200
        assert sensitive.json()["data"]["status"] == "DISABLED"
        assert sensitive.json()["data"]["summary"] is None
        assert (
            db.execute(
                text("SELECT COUNT(*) FROM learning_assist_contents WHERE course_id=:id"),
                {"id": COURSE_SENSITIVE},
            ).scalar_one()
            == 0
        )
        assert (
            db.execute(
                text("SELECT COUNT(*) FROM ai_question_logs WHERE course_id=:id"),
                {"id": COURSE_SENSITIVE},
            ).scalar_one()
            == 0
        )
        forbidden_preview = lecturer2.client.get(
            f"/api/v1/management/courses/{course_id}/preview", headers=lecturer2.headers()
        )
        assert forbidden_preview.status_code == 403
        print("flow: sensitive-course AI blocking and lecturer ownership passed")
