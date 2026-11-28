"""纯函数课程就绪校验器，不访问数据库或外部媒体服务。"""

from __future__ import annotations

from app.schemas.course_readiness import (
    CourseReadinessResult,
    CourseReadinessSnapshot,
    ReadinessIssue,
)


def validate_course_readiness(snapshot: CourseReadinessSnapshot) -> CourseReadinessResult:
    issues: list[ReadinessIssue] = []
    if not snapshot.title.strip():
        issues.append(
            ReadinessIssue(
                code="COURSE_TITLE_REQUIRED", message="Course title is required", field="title"
            )
        )
    elif len(snapshot.title.strip()) > 100:
        issues.append(
            ReadinessIssue(
                code="COURSE_TITLE_TOO_LONG", message="Course title is too long", field="title"
            )
        )
    if not snapshot.categoryId.strip():
        issues.append(
            ReadinessIssue(
                code="COURSE_CATEGORY_REQUIRED",
                message="Course category is required",
                field="categoryId",
            )
        )
    if not snapshot.summary.strip():
        issues.append(
            ReadinessIssue(
                code="COURSE_SUMMARY_REQUIRED",
                message="Course summary is required",
                field="summary",
            )
        )
    elif len(snapshot.summary.strip()) > 5000:
        issues.append(
            ReadinessIssue(
                code="COURSE_SUMMARY_TOO_LONG",
                message="Course summary is too long",
                field="summary",
            )
        )
    if snapshot.sensitivity not in {"NORMAL", "SENSITIVE"}:
        issues.append(
            ReadinessIssue(
                code="COURSE_SENSITIVITY_INVALID",
                message="Course sensitivity is invalid",
                field="sensitivity",
            )
        )
    if snapshot.coverStatus == "PENDING":
        issues.append(
            ReadinessIssue(
                code="COURSE_COVER_PENDING",
                message="Course cover is not ready",
                field="coverStatus",
            )
        )

    enabled_chapters = [chapter for chapter in snapshot.chapters if chapter.enabled]
    if not enabled_chapters:
        issues.append(
            ReadinessIssue(code="NO_ENABLED_CHAPTERS", message="Course has no enabled chapter")
        )

    for chapter in enabled_chapters:
        matching = [video for video in chapter.videos if video.chapterId == chapter.id]
        for video in chapter.videos:
            if video.chapterId != chapter.id:
                issues.append(
                    ReadinessIssue(
                        code="VIDEO_CHAPTER_MISMATCH",
                        message="Video does not belong to the chapter",
                        chapterId=chapter.id,
                        videoId=video.id,
                    )
                )
        enabled_videos = [video for video in matching if video.enabled]
        ready_videos = [video for video in enabled_videos if video.status == "READY"]
        if not ready_videos:
            issues.append(
                ReadinessIssue(
                    code="CHAPTER_HAS_NO_READY_VIDEO",
                    message="Enabled chapter has no enabled ready video",
                    chapterId=chapter.id,
                )
            )
        for video in enabled_videos:
            if video.status in {"UPLOADING", "PROCESSING"}:
                issues.append(
                    ReadinessIssue(
                        code="VIDEO_PROCESSING",
                        message="Enabled video is still processing",
                        chapterId=chapter.id,
                        videoId=video.id,
                    )
                )
            elif video.status == "FAILED":
                issues.append(
                    ReadinessIssue(
                        code="VIDEO_FAILED",
                        message="Enabled video processing failed",
                        chapterId=chapter.id,
                        videoId=video.id,
                    )
                )
            elif video.status == "READY" and (
                video.durationSec is None
                or video.durationSec <= 0
                or video.width is None
                or video.width <= 0
                or video.height is None
                or video.height <= 0
            ):
                issues.append(
                    ReadinessIssue(
                        code="VIDEO_METADATA_INCOMPLETE",
                        message="Ready video metadata is incomplete",
                        chapterId=chapter.id,
                        videoId=video.id,
                    )
                )

    return CourseReadinessResult(ready=not issues, issues=issues)
