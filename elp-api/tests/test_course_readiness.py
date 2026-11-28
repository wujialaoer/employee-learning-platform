"""P0-09A 课程就绪校验器表驱动测试。"""

from __future__ import annotations

import pytest

from app.schemas.course_readiness import (
    CourseReadinessSnapshot,
    ReadinessChapter,
    ReadinessVideo,
)
from app.services.course_readiness import validate_course_readiness


def video(**overrides: object) -> ReadinessVideo:
    data = {
        "id": "video-1",
        "chapterId": "chapter-1",
        "title": "视频",
        "enabled": True,
        "status": "READY",
        "durationSec": 60,
        "width": 1280,
        "height": 720,
    }
    data.update(overrides)
    return ReadinessVideo.model_validate(data)


def chapter(videos: tuple[ReadinessVideo, ...], **overrides: object) -> ReadinessChapter:
    data = {"id": "chapter-1", "title": "第一章", "enabled": True, "videos": videos}
    data.update(overrides)
    return ReadinessChapter.model_validate(data)


def snapshot(
    chapters: tuple[ReadinessChapter, ...], **overrides: object
) -> CourseReadinessSnapshot:
    data = {
        "id": "course-1",
        "title": "课程",
        "categoryId": "category-1",
        "summary": "简介",
        "sensitivity": "NORMAL",
        "coverStatus": "PLACEHOLDER",
        "chapters": chapters,
    }
    data.update(overrides)
    return CourseReadinessSnapshot.model_validate(data)


def test_valid_course_is_ready_and_snapshot_is_unchanged() -> None:
    data = snapshot((chapter((video(),)),))
    before = data.model_dump()
    result = validate_course_readiness(data)
    assert result.ready is True
    assert result.issues == []
    assert data.model_dump() == before


@pytest.mark.parametrize(
    ("data", "codes"),
    [
        (snapshot(()), {"NO_ENABLED_CHAPTERS"}),
        (snapshot((chapter((), enabled=False),)), {"NO_ENABLED_CHAPTERS"}),
        (snapshot((chapter(()),)), {"CHAPTER_HAS_NO_READY_VIDEO"}),
        (
            snapshot((chapter((video(status="PROCESSING"),)),)),
            {"VIDEO_PROCESSING", "CHAPTER_HAS_NO_READY_VIDEO"},
        ),
        (
            snapshot((chapter((video(status="UPLOADING"),)),)),
            {"VIDEO_PROCESSING", "CHAPTER_HAS_NO_READY_VIDEO"},
        ),
        (
            snapshot((chapter((video(status="FAILED"),)),)),
            {"VIDEO_FAILED", "CHAPTER_HAS_NO_READY_VIDEO"},
        ),
        (snapshot((chapter((video(durationSec=None),)),)), {"VIDEO_METADATA_INCOMPLETE"}),
        (snapshot((chapter((video(width=0),)),)), {"VIDEO_METADATA_INCOMPLETE"}),
        (snapshot((chapter((video(height=-1),)),)), {"VIDEO_METADATA_INCOMPLETE"}),
        (snapshot((chapter((video(),)),), coverStatus="PENDING"), {"COURSE_COVER_PENDING"}),
        (
            snapshot((chapter((video(chapterId="other"),)),)),
            {"VIDEO_CHAPTER_MISMATCH", "CHAPTER_HAS_NO_READY_VIDEO"},
        ),
        (snapshot((chapter((video(),)),), title=""), {"COURSE_TITLE_REQUIRED"}),
        (snapshot((chapter((video(),)),), categoryId=""), {"COURSE_CATEGORY_REQUIRED"}),
        (snapshot((chapter((video(),)),), summary=""), {"COURSE_SUMMARY_REQUIRED"}),
    ],
)
def test_not_ready_conditions_return_structured_codes(
    data: CourseReadinessSnapshot, codes: set[str]
) -> None:
    result = validate_course_readiness(data)
    assert result.ready is False
    assert codes <= {issue.code for issue in result.issues}


def test_disabled_processing_video_does_not_block_ready_video() -> None:
    data = snapshot((chapter((video(), video(id="video-2", status="PROCESSING", enabled=False))),))
    assert validate_course_readiness(data).ready is True


def test_every_enabled_chapter_requires_a_ready_video() -> None:
    data = snapshot(
        (
            chapter((video(),)),
            chapter((), id="chapter-2", title="第二章"),
        )
    )
    result = validate_course_readiness(data)
    assert result.ready is False
    assert any(
        issue.code == "CHAPTER_HAS_NO_READY_VIDEO" and issue.chapterId == "chapter-2"
        for issue in result.issues
    )
