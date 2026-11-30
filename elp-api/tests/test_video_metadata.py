"""P0-08B 真实 ffprobe 元数据、READY 冻结与失败清理测试。"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.media_job import MediaJob
from app.services.media import metadata as metadata_service
from app.services.media.metadata import process_metadata_job
from app.services.media_cleanup import schedule_refresh_jobs
from app.services.media_queue import claim_job
from tests.test_courses_support import (
    LECTURER_A,
    isolated_database,
    isolated_engine,
    seed_category,
    seed_course,
    seed_media_job,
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
    return Settings(app_env="test", worker_temp_dir=str(tmp_path / "worker"))


@pytest.fixture(scope="session")
def sample_mp4(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg/ffprobe not installed")
    path = tmp_path_factory.mktemp("media") / "sample.mp4"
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


def seed_processing_video(db: Session) -> dict[str, str]:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        with_curriculum=True,
    )
    video_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes,"
            " content_type, status, enabled, sort_order, version, created_at, updated_at)"
            " VALUES (:video_id, :chapter_id, 'processing', :object_key, 'processing.mp4',"
            " 1024, 'video/mp4', 'PROCESSING', 1, 2, 0, UTC_TIMESTAMP(6), UTC_TIMESTAMP(6))"
        ),
        {
            "video_id": video_id,
            "chapter_id": seeded["chapterId"],
            "object_key": f"raw/test/{video_id}/processing.mp4",
        },
    )
    db.commit()
    return {
        "courseId": seeded["courseId"],
        "chapterId": seeded["chapterId"],
        "videoId": video_id,
    }


def test_real_ffprobe_writes_ready_and_triggers_downstream_jobs(
    db: Session,
    settings: Settings,
    sample_mp4: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_processing_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    monkeypatch.setattr(
        metadata_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_mp4, destination),
    )
    job = claim_job(db, settings)
    assert job is not None and job.id == job_id

    process_metadata_job(db, settings, job)

    row = db.execute(
        text(
            "SELECT status, duration_sec, width, height, failure_reason FROM videos"
            " WHERE id = :video_id"
        ),
        {"video_id": seeded["videoId"]},
    ).one()
    assert row[0] == "READY"
    assert row[1] == 1
    assert row[2] == 320
    assert row[3] == 240
    assert row[4] is None
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "SUCCEEDED"
    )
    downstream = db.execute(
        text(
            "SELECT type, status FROM media_jobs WHERE course_id = :course_id"
            " AND type IN ('COVER_EXTRACT', 'LEARNING_ASSIST') ORDER BY type"
        ),
        {"course_id": seeded["courseId"]},
    ).all()
    assert downstream == [("COVER_EXTRACT", "PENDING"), ("LEARNING_ASSIST", "PENDING")]
    asr_rows = db.execute(
        text(
            "SELECT j.video_id, j.content_version, j.status FROM media_jobs j"
            " WHERE j.type = 'ASR' AND j.video_id IN ("
            "   SELECT v.id FROM videos v JOIN course_chapters ch ON ch.id = v.chapter_id"
            "   WHERE ch.course_id = :course_id)"
        ),
        {"course_id": seeded["courseId"]},
    ).all()
    assert len(asr_rows) == 2
    assert {row[0] for row in asr_rows} == {
        db.execute(
            text("SELECT id FROM videos WHERE chapter_id = :chapter_id AND sort_order = 1"),
            {"chapter_id": seeded["chapterId"]},
        ).scalar_one(),
        seeded["videoId"],
    }
    assert all(row[2] == "PENDING" for row in asr_rows)
    assert list(Path(settings.worker_temp_dir).iterdir()) == []

    process_metadata_job(db, settings, job)
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM media_jobs WHERE type = 'COVER_EXTRACT'")
        ).scalar_one()
        == 1
    )


def test_sensitive_course_never_enqueues_asr_or_assist(db: Session) -> None:
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        sensitivity="SENSITIVE",
        with_curriculum=True,
    )
    schedule_refresh_jobs(db, seeded["courseId"])
    db.commit()
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM media_jobs WHERE type IN ('ASR', 'LEARNING_ASSIST')"),
        ).scalar_one()
        == 0
    )
    assert (
        db.execute(
            text("SELECT COUNT(*) FROM media_jobs WHERE type = 'COVER_EXTRACT'")
        ).scalar_one()
        == 1
    )


def test_ready_metadata_is_frozen_by_database(db: Session) -> None:
    seeded = seed_processing_video(db)
    db.execute(
        text(
            "UPDATE videos SET status = 'READY', duration_sec = 10, width = 640,"
            " height = 480 WHERE id = :video_id"
        ),
        {"video_id": seeded["videoId"]},
    )
    db.commit()
    with pytest.raises(DBAPIError):
        db.execute(
            text("UPDATE videos SET duration_sec = 20 WHERE id = :video_id"),
            {"video_id": seeded["videoId"]},
        )
        db.commit()


def test_corrupt_file_marks_video_and_job_failed_and_cleans_temp_files(
    db: Session,
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seeded = seed_processing_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-video")
    monkeypatch.setattr(
        metadata_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(corrupt, destination),
    )
    job = claim_job(db, settings)
    assert job is not None

    original_commit = Session.commit
    commits = 0

    def counted_commit(self: Session) -> None:
        nonlocal commits
        if self is db:
            commits += 1
        original_commit(self)

    monkeypatch.setattr(Session, "commit", counted_commit)
    process_metadata_job(db, settings, job)

    assert commits == 1
    row = db.execute(
        text("SELECT status, failure_reason FROM videos WHERE id = :video_id"),
        {"video_id": seeded["videoId"]},
    ).one()
    assert row[0] == "FAILED"
    assert row[1] == "VIDEO_METADATA_INVALID"
    assert (
        db.execute(
            text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
        ).scalar_one()
        == "FAILED"
    )
    assert (
        db.execute(
            text(
                "SELECT COUNT(*) FROM operation_logs"
                " WHERE action = 'VIDEO_FAILED_CLEANUP' AND target_id = :video_id"
            ),
            {"video_id": seeded["videoId"]},
        ).scalar_one()
        == 1
    )
    assert list(Path(settings.worker_temp_dir).iterdir()) == []


def test_processing_job_row_deleted_mid_flight_exits_without_crash(
    db: Session, settings: Settings, sample_mp4: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-045 M9：领取后任务行被并发删除时幂等退出，不得抛 ObjectDeletedError。"""
    from sqlalchemy.exc import InvalidRequestError

    seeded = seed_processing_video(db)
    job_id = seed_media_job(
        db,
        course_id=seeded["courseId"],
        job_type="VIDEO_METADATA",
        video_id=seeded["videoId"],
    )
    job = db.get(MediaJob, job_id)
    assert job is not None
    db.execute(text("UPDATE media_jobs SET status = 'RUNNING' WHERE id = :id"), {"id": job_id})
    db.commit()

    monkeypatch.setattr(
        metadata_service,
        "download_object",
        lambda *_args, destination, **_kwargs: shutil.copyfile(sample_mp4, destination),
    )
    monkeypatch.setattr(metadata_service, "probe_video", lambda *_args: None)
    db.execute(text("DELETE FROM media_jobs WHERE id = :id"), {"id": job_id})
    db.commit()

    # 行已删除：refresh 必须抛 InvalidRequestError 并被处理器吞掉。
    try:
        db.refresh(job)
        raised = False
    except InvalidRequestError:
        raised = True
    assert raised is True
    db.rollback()
    # 处理器本身不得抛出异常。
    process_metadata_job(db, settings, job)
