"""真实 API/MinIO/Worker 集成helper。"""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.media.assistance import process_assistance_job
from app.services.media.covers import process_cover_job
from app.services.media.metadata import process_metadata_job
from app.services.media.transcription import process_transcription_job
from app.services.media_queue import claim_job, fail_job, is_sensitive_job


def response_data(response: httpx.Response, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == "OK", body
    return body["data"]


def upload_video(
    actor: Any,
    *,
    course_id: str,
    chapter_id: str,
    file_name: str,
    content: bytes,
    idempotency_key: str,
) -> dict[str, Any]:
    started = actor.client.post(
        f"/api/v1/management/courses/{course_id}/videos/uploads",
        json={
            "chapterId": chapter_id,
            "title": file_name.removesuffix(".mp4"),
            "fileName": file_name,
            "sizeBytes": len(content),
            "contentType": "video/mp4",
        },
        headers=actor.headers({"Idempotency-Key": idempotency_key}),
    )
    upload = response_data(started, 201)
    form = {key: str(value) for key, value in upload["formFields"].items()}
    with httpx.Client(trust_env=False, timeout=30) as client:
        posted = client.post(
            upload["uploadUrl"],
            data=form,
            files={upload["fileField"]: (file_name, content, "video/mp4")},
        )
    assert posted.status_code in {200, 201, 204}, posted.text
    completed = actor.client.post(
        f"/api/v1/management/courses/{course_id}/videos/{upload['videoId']}/upload-complete",
        json={"uploadId": upload["uploadId"]},
        headers=actor.headers(),
    )
    response_data(completed, 202)
    return upload


def drain_worker(db: Session, settings: Settings, limit: int = 100) -> list[str]:
    processed: list[str] = []
    for _ in range(limit):
        job = claim_job(db, settings)
        if job is None:
            break
        if is_sensitive_job(db, job):
            fail_job(db, job.id, "SENSITIVE_AI_FORBIDDEN", permanent=True)
            processed.append(job.type)
            continue
        if job.type == "VIDEO_METADATA":
            process_metadata_job(db, settings, job)
        elif job.type == "COVER_EXTRACT":
            process_cover_job(db, settings, job)
        elif job.type == "ASR":
            process_transcription_job(db, settings, job)
        elif job.type == "LEARNING_ASSIST":
            process_assistance_job(db, settings, job)
        else:
            fail_job(db, job.id, "PROCESSOR_NOT_REGISTERED", permanent=True)
        processed.append(job.type)
    return processed
