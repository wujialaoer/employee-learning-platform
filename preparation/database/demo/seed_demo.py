#!/usr/bin/env python3
"""P0-20C 虚构演示种子；只通过环境变量读取连接信息和初始口令。"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pymysql
from argon2 import PasswordHasher
from argon2.low_level import Type

ALLOWED_DATABASE_PREFIXES = ("elp_demo_test", "elp_test")


class DemoError(Exception):
    """只携带可安全输出的错误代码。"""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    database: str


@dataclass(frozen=True)
class UserSpec:
    id: str
    username: str
    display_name: str
    role_ids: tuple[str, ...]


@dataclass(frozen=True)
class CategorySpec:
    id: str
    name: str
    sort_order: int
    enabled: bool


@dataclass(frozen=True)
class VideoSpec:
    id: str
    title: str
    object_key: str
    file_name: str
    size_bytes: int
    duration_sec: int | None
    width: int | None
    height: int | None
    status: str


@dataclass(frozen=True)
class ChapterSpec:
    id: str
    title: str
    videos: tuple[VideoSpec, ...]


@dataclass(frozen=True)
class CourseSpec:
    id: str
    lecturer_id: str
    category_id: str
    title: str
    summary: str
    sensitivity: str
    final_status: str
    cover_status: str
    cover_object_key: str | None
    source_video_id: str | None
    rejection_reason: str | None
    chapters: tuple[ChapterSpec, ...]


@dataclass(frozen=True)
class SeedTimes:
    course_created: datetime
    submitted: datetime
    reviewed: datetime
    published: datetime
    offline: datetime
    job_created: datetime
    review_created: datetime
    now: datetime


class Summary:
    def __init__(self) -> None:
        self.counts: dict[str, Counter[str]] = defaultdict(Counter)

    def add(self, entity: str, result: str) -> None:
        self.counts[entity][result] += 1

    def as_dict(self) -> dict[str, dict[str, int]]:
        return {
            entity: dict(sorted(results.items()))
            for entity, results in sorted(self.counts.items())
        }

    @property
    def created_count(self) -> int:
        return sum(results["CREATED"] for results in self.counts.values())


def fixed_uuid(group: int, index: int) -> str:
    return f"{group:08x}-0000-4000-8000-{index:012x}"


ROLE_ADMIN = "00000000-0000-4000-8000-000000000001"
ROLE_LECTURER = "00000000-0000-4000-8000-000000000002"
ROLE_EMPLOYEE = "00000000-0000-4000-8000-000000000003"

USER_ADMIN = fixed_uuid(0x20000000, 1)
USER_LECTURER = fixed_uuid(0x20000000, 2)
USER_EMPLOYEE = fixed_uuid(0x20000000, 3)
USER_LECTURER2 = fixed_uuid(0x20000000, 4)
USER_MULTI_ROLE = fixed_uuid(0x20000000, 5)

CATEGORY_GENERAL = "10000000-0000-4000-8000-000000000001"
CATEGORY_PROFESSIONAL = "10000000-0000-4000-8000-000000000002"
CATEGORY_SECURITY = "10000000-0000-4000-8000-000000000003"
CATEGORY_MANAGEMENT = "10000000-0000-4000-8000-000000000004"
CATEGORY_DISABLED = fixed_uuid(0x10000000, 5)

COURSE_PUBLISHED = fixed_uuid(0x30000000, 1)
COURSE_SENSITIVE = fixed_uuid(0x30000000, 2)
COURSE_DRAFT = fixed_uuid(0x30000000, 3)
COURSE_PENDING = fixed_uuid(0x30000000, 4)
COURSE_REJECTED = fixed_uuid(0x30000000, 5)
COURSE_OFFLINE = fixed_uuid(0x30000000, 6)

CHAPTER_PUBLISHED_1 = fixed_uuid(0x40000000, 1)
CHAPTER_PUBLISHED_2 = fixed_uuid(0x40000000, 2)
CHAPTER_SENSITIVE = fixed_uuid(0x40000000, 3)
CHAPTER_DRAFT = fixed_uuid(0x40000000, 4)
CHAPTER_PENDING = fixed_uuid(0x40000000, 5)
CHAPTER_REJECTED = fixed_uuid(0x40000000, 6)
CHAPTER_OFFLINE = fixed_uuid(0x40000000, 7)

VIDEO_PUBLISHED_1 = fixed_uuid(0x50000000, 1)
VIDEO_PUBLISHED_2 = fixed_uuid(0x50000000, 2)
VIDEO_SENSITIVE = fixed_uuid(0x50000000, 3)
VIDEO_DRAFT = fixed_uuid(0x50000000, 4)
VIDEO_PENDING = fixed_uuid(0x50000000, 5)
VIDEO_REJECTED = fixed_uuid(0x50000000, 6)
VIDEO_OFFLINE = fixed_uuid(0x50000000, 7)

REVIEW_EMPLOYEE_PUBLISHED = fixed_uuid(0x60000000, 1)
REVIEW_LECTURER2_PUBLISHED = fixed_uuid(0x60000000, 2)
REVIEW_MULTI_HIDDEN = fixed_uuid(0x60000000, 3)
REVIEW_EMPLOYEE_SENSITIVE = fixed_uuid(0x60000000, 4)
REPLY_PUBLISHED = fixed_uuid(0x60000000, 5)
REPLY_SENSITIVE = fixed_uuid(0x60000000, 6)

SESSION_EMPLOYEE_OLD = fixed_uuid(0x70000000, 1)
SESSION_EMPLOYEE_ACTIVE = fixed_uuid(0x70000000, 2)
SESSION_LECTURER2_PUBLISHED = fixed_uuid(0x70000000, 3)
SESSION_MULTI_PUBLISHED = fixed_uuid(0x70000000, 4)
SESSION_MULTI_SENSITIVE = fixed_uuid(0x70000000, 5)

LEARNING_EMPLOYEE_PUBLISHED = fixed_uuid(0x72000000, 1)
LEARNING_LECTURER2_PUBLISHED = fixed_uuid(0x72000000, 2)
LEARNING_MULTI_PUBLISHED = fixed_uuid(0x72000000, 3)
LEARNING_MULTI_SENSITIVE = fixed_uuid(0x72000000, 4)

PROGRESS_EMPLOYEE_VIDEO_1 = fixed_uuid(0x73000000, 1)
PROGRESS_EMPLOYEE_VIDEO_2 = fixed_uuid(0x73000000, 2)
PROGRESS_LECTURER2_VIDEO_1 = fixed_uuid(0x73000000, 3)
PROGRESS_MULTI_PUBLISHED = fixed_uuid(0x73000000, 4)
PROGRESS_MULTI_SENSITIVE = fixed_uuid(0x73000000, 5)

EVENT_PREFIX = 0x74000000
EVENT_ID_PREFIX = 0x75000000
AUDIT_PREFIX = 0x80000000
MODERATION_PREFIX = 0x81000000
OPERATION_LOG_PREFIX = 0x82000000
MEDIA_JOB_PREFIX = 0x90000000

USERS = (
    UserSpec(USER_ADMIN, "admin", "虚构系统管理员", (ROLE_ADMIN,)),
    UserSpec(USER_LECTURER, "lecturer", "虚构讲师", (ROLE_LECTURER,)),
    UserSpec(USER_EMPLOYEE, "employee", "虚构员工", (ROLE_EMPLOYEE,)),
    UserSpec(USER_LECTURER2, "lecturer2", "虚构讲师二", (ROLE_LECTURER,)),
    UserSpec(
        USER_MULTI_ROLE,
        "multi_role",
        "虚构多角色账号",
        (ROLE_LECTURER, ROLE_EMPLOYEE),
    ),
)

ROLES = (
    (ROLE_ADMIN, "admin", "管理员"),
    (ROLE_LECTURER, "lecturer", "讲师"),
    (ROLE_EMPLOYEE, "employee", "员工"),
)

CATEGORIES = (
    CategorySpec(CATEGORY_GENERAL, "通用素养", 10, True),
    CategorySpec(CATEGORY_PROFESSIONAL, "专业技能", 20, True),
    CategorySpec(CATEGORY_SECURITY, "安全合规", 30, True),
    CategorySpec(CATEGORY_MANAGEMENT, "管理能力", 40, True),
    CategorySpec(CATEGORY_DISABLED, "虚构归档分类", 50, False),
)


def ready_video(
    index: int,
    course_id: str,
    title: str,
    duration_sec: int,
    *,
    status: str = "READY",
) -> VideoSpec:
    video_id = fixed_uuid(0x50000000, index)
    return VideoSpec(
        id=video_id,
        title=title,
        object_key=f"raw/demo/{course_id}/{video_id}.mp4",
        file_name=f"demo-{video_id}.mp4",
        size_bytes=2 * 1024 * 1024,
        duration_sec=duration_sec if status == "READY" else None,
        width=1280 if status == "READY" else None,
        height=720 if status == "READY" else None,
        status=status,
    )


COURSES = (
    CourseSpec(
        id=COURSE_PUBLISHED,
        lecturer_id=USER_LECTURER,
        category_id=CATEGORY_GENERAL,
        title="新员工协作入门（虚构）",
        summary="用于五账号联调的虚构普通课程，包含两个启用章节。",
        sensitivity="NORMAL",
        final_status="PUBLISHED",
        cover_status="READY",
        cover_object_key=f"covers/demo/{COURSE_PUBLISHED}/{VIDEO_PUBLISHED_1}.jpg",
        source_video_id=VIDEO_PUBLISHED_1,
        rejection_reason=None,
        chapters=(
            ChapterSpec(
                CHAPTER_PUBLISHED_1,
                "第一章：账号与协作",
                (ready_video(1, COURSE_PUBLISHED, "登录与个人资料", 600),),
            ),
            ChapterSpec(
                CHAPTER_PUBLISHED_2,
                "第二章：课程学习",
                (ready_video(2, COURSE_PUBLISHED, "学习进度与评论", 480),),
            ),
        ),
    ),
    CourseSpec(
        id=COURSE_SENSITIVE,
        lecturer_id=USER_LECTURER2,
        category_id=CATEGORY_SECURITY,
        title="敏感信息处理规范（虚构）",
        summary="用于演示敏感课程三层阻断的虚构课程，不生成学习辅助内容。",
        sensitivity="SENSITIVE",
        final_status="PUBLISHED",
        cover_status="READY",
        cover_object_key=f"covers/demo/{COURSE_SENSITIVE}/{VIDEO_SENSITIVE}.jpg",
        source_video_id=VIDEO_SENSITIVE,
        rejection_reason=None,
        chapters=(
            ChapterSpec(
                CHAPTER_SENSITIVE,
                "第一章：敏感信息识别",
                (ready_video(3, COURSE_SENSITIVE, "敏感信息处理示例", 420),),
            ),
        ),
    ),
    CourseSpec(
        id=COURSE_DRAFT,
        lecturer_id=USER_MULTI_ROLE,
        category_id=CATEGORY_PROFESSIONAL,
        title="多角色建课草稿（虚构）",
        summary="用于建课、上传和处理中状态演示的虚构草稿。",
        sensitivity="NORMAL",
        final_status="DRAFT",
        cover_status="PLACEHOLDER",
        cover_object_key=None,
        source_video_id=None,
        rejection_reason=None,
        chapters=(
            ChapterSpec(
                CHAPTER_DRAFT,
                "第一章：草稿内容",
                (
                    ready_video(
                        4,
                        COURSE_DRAFT,
                        "处理中的草稿视频",
                        0,
                        status="PROCESSING",
                    ),
                ),
            ),
        ),
    ),
    CourseSpec(
        id=COURSE_PENDING,
        lecturer_id=USER_LECTURER,
        category_id=CATEGORY_PROFESSIONAL,
        title="异步学习辅助待审核（虚构）",
        summary="用于管理员审核和学习辅助处理中状态的虚构课程。",
        sensitivity="NORMAL",
        final_status="PENDING_REVIEW",
        cover_status="PLACEHOLDER",
        cover_object_key=None,
        source_video_id=None,
        rejection_reason=None,
        chapters=(
            ChapterSpec(
                CHAPTER_PENDING,
                "第一章：异步处理",
                (ready_video(5, COURSE_PENDING, "学习辅助处理示例", 540),),
            ),
        ),
    ),
    CourseSpec(
        id=COURSE_REJECTED,
        lecturer_id=USER_LECTURER,
        category_id=CATEGORY_GENERAL,
        title="待补充说明的课程（虚构）",
        summary="用于演示驳回原因和重新编辑的虚构课程。",
        sensitivity="NORMAL",
        final_status="REJECTED",
        cover_status="READY",
        cover_object_key=f"covers/demo/{COURSE_REJECTED}/{VIDEO_REJECTED}.jpg",
        source_video_id=VIDEO_REJECTED,
        rejection_reason="虚构驳回原因：请补充章节说明后重新提交。",
        chapters=(
            ChapterSpec(
                CHAPTER_REJECTED,
                "第一章：待完善内容",
                (ready_video(6, COURSE_REJECTED, "待完善视频", 360),),
            ),
        ),
    ),
    CourseSpec(
        id=COURSE_OFFLINE,
        lecturer_id=USER_LECTURER2,
        category_id=CATEGORY_DISABLED,
        title="历史归档课程（虚构）",
        summary="用于演示下架、重新上架和学习辅助失败的虚构课程。",
        sensitivity="NORMAL",
        final_status="OFFLINE",
        cover_status="READY",
        cover_object_key=f"covers/demo/{COURSE_OFFLINE}/{VIDEO_OFFLINE}.jpg",
        source_video_id=VIDEO_OFFLINE,
        rejection_reason=None,
        chapters=(
            ChapterSpec(
                CHAPTER_OFFLINE,
                "第一章：归档内容",
                (ready_video(7, COURSE_OFFLINE, "归档视频", 300),),
            ),
        ),
    ),
)


def validate_database_name(name: str) -> None:
    if not re.fullmatch(r"[a-z0-9_]{1,64}", name) or not name.startswith(
        ALLOWED_DATABASE_PREFIXES
    ):
        raise DemoError("UNSAFE_DATABASE_NAME")


def required_env(name: str, *, allow_empty: bool = False) -> str:
    if name not in os.environ:
        raise DemoError("MISSING_ENVIRONMENT")
    value = os.environ[name]
    if not allow_empty and not value:
        raise DemoError("MISSING_ENVIRONMENT")
    return value


def load_database_config() -> DatabaseConfig:
    database = required_env("ELP_DEMO_DB_NAME")
    validate_database_name(database)
    port_text = required_env("ELP_DEMO_DB_PORT")
    try:
        port = int(port_text)
    except ValueError as exc:
        raise DemoError("INVALID_DATABASE_PORT") from exc
    if not 1 <= port <= 65535:
        raise DemoError("INVALID_DATABASE_PORT")
    return DatabaseConfig(
        host=required_env("ELP_DEMO_DB_HOST"),
        port=port,
        user=required_env("ELP_DEMO_DB_USER"),
        password=required_env("ELP_DEMO_DB_PASSWORD", allow_empty=True),
        database=database,
    )


def connect(config: DatabaseConfig) -> pymysql.Connection:
    return pymysql.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        database=config.database,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=10,
        read_timeout=30,
        write_timeout=30,
    )


def scalar(cursor: Any, sql: str, params: tuple[Any, ...] = ()) -> Any:
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return None if row is None else row[0]


def assert_server_baseline(cursor: Any, config: DatabaseConfig) -> None:
    cursor.execute("SELECT VERSION(), @@global.time_zone, DATABASE()")
    version, server_time_zone, current_database = cursor.fetchone()
    if not str(version).lower().startswith("13.0.2-mariadb"):
        raise DemoError("UNSUPPORTED_DATABASE_VERSION")
    if server_time_zone != "+00:00" or current_database != config.database:
        raise DemoError("UNSAFE_DATABASE_BASELINE")

    cursor.execute(
        """
        SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME
        FROM information_schema.SCHEMATA
        WHERE SCHEMA_NAME = DATABASE()
        """
    )
    charset, collation = cursor.fetchone()
    if charset != "utf8mb4" or collation != "utf8mb4_0900_ai_ci":
        raise DemoError("UNSAFE_DATABASE_BASELINE")

    cursor.execute(
        """
        SELECT COUNT(*) FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
          AND TABLE_NAME <> 'alembic_version'
        """
    )
    table_count = int(cursor.fetchone()[0])
    cursor.execute(
        """
        SELECT COUNT(*) FROM information_schema.COLUMNS c
        JOIN information_schema.TABLES t
          ON t.TABLE_SCHEMA = c.TABLE_SCHEMA AND t.TABLE_NAME = c.TABLE_NAME
        WHERE c.TABLE_SCHEMA = DATABASE() AND t.TABLE_TYPE = 'BASE TABLE'
          AND c.TABLE_NAME <> 'alembic_version'
        """
    )
    column_count = int(cursor.fetchone()[0])
    trigger_count = int(
        scalar(
            cursor,
            "SELECT COUNT(*) FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE()",
        )
    )
    view_count = int(
        scalar(
            cursor,
            "SELECT COUNT(*) FROM information_schema.VIEWS "
            "WHERE TABLE_SCHEMA = DATABASE()",
        )
    )
    if (table_count, column_count, trigger_count, view_count) != (26, 248, 52, 6):
        raise DemoError("SCHEMA_BASELINE_MISMATCH")


def require_absent(cursor: Any, sql: str, params: tuple[Any, ...]) -> None:
    if scalar(cursor, sql, params) is not None:
        raise DemoError("FIXED_ID_CONFLICT")


def seed_roles(cursor: Any, summary: Summary) -> None:
    for role_id, code, name in ROLES:
        cursor.execute(
            "SELECT id, code FROM roles WHERE id = %s OR code = %s", (role_id, code)
        )
        rows = cursor.fetchall()
        if rows:
            if len(rows) != 1 or rows[0][0] != role_id or rows[0][1] != code:
                raise DemoError("FIXED_ID_CONFLICT")
            summary.add("roles", "ALREADY_PRESENT")
            continue
        cursor.execute(
            "INSERT INTO roles (id, code, name) VALUES (%s, %s, %s)",
            (role_id, code, name),
        )
        summary.add("roles", "CREATED")


def seed_categories(cursor: Any, summary: Summary) -> None:
    for category in CATEGORIES:
        cursor.execute(
            "SELECT id FROM course_categories WHERE id = %s OR name = %s",
            (category.id, category.name),
        )
        rows = cursor.fetchall()
        if rows:
            if len(rows) != 1 or rows[0][0] != category.id:
                raise DemoError("FIXED_ID_CONFLICT")
            summary.add("course_categories", "ALREADY_PRESENT")
            continue
        cursor.execute(
            """
            INSERT INTO course_categories (id, name, sort_order, enabled)
            VALUES (%s, %s, %s, %s)
            """,
            (category.id, category.name, category.sort_order, int(category.enabled)),
        )
        summary.add("course_categories", "CREATED")


def seed_users(
    cursor: Any,
    summary: Summary,
    initial_password: str,
) -> None:
    hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, type=Type.ID)
    password_hash: str | None = None
    for user in USERS:
        cursor.execute(
            "SELECT id, username FROM users WHERE id = %s OR username = %s",
            (user.id, user.username),
        )
        rows = cursor.fetchall()
        if rows:
            if len(rows) != 1 or rows[0][0] != user.id or rows[0][1] != user.username:
                raise DemoError("FIXED_ID_CONFLICT")
            summary.add("users", "ALREADY_PRESENT")
        else:
            if password_hash is None:
                password_hash = hasher.hash(initial_password)
            cursor.execute(
                """
                INSERT INTO users (
                  id, username, password_hash, display_name, status,
                  must_change_password, version
                ) VALUES (%s, %s, %s, %s, 'ENABLED', 1, 0)
                """,
                (user.id, user.username, password_hash, user.display_name),
            )
            summary.add("users", "CREATED")

        for role_id in user.role_ids:
            cursor.execute(
                "SELECT 1 FROM user_roles WHERE user_id = %s AND role_id = %s",
                (user.id, role_id),
            )
            if cursor.fetchone() is not None:
                summary.add("user_roles", "ALREADY_PRESENT")
                continue
            cursor.execute(
                "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
                (user.id, role_id),
            )
            summary.add("user_roles", "CREATED")


def course_version(cursor: Any, course_id: str) -> int:
    return int(
        scalar(cursor, "SELECT version FROM courses WHERE id = %s", (course_id,))
    )


def insert_audit(
    cursor: Any,
    summary: Summary,
    audit_id: str,
    course_id: str,
    operator_id: str,
    action: str,
    from_status: str | None,
    to_status: str,
    reason: str | None,
    version: int,
    created_at: datetime,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM course_audit_records WHERE id = %s",
        (audit_id,),
    )
    cursor.execute(
        """
        INSERT INTO course_audit_records (
          id, course_id, operator_id, action, from_status, to_status,
          reason, course_version, created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            audit_id,
            course_id,
            operator_id,
            action,
            from_status,
            to_status,
            reason,
            version,
            created_at,
        ),
    )
    summary.add("course_audit_records", "CREATED")


def create_course(
    cursor: Any,
    spec: CourseSpec,
    times: SeedTimes,
    summary: Summary,
) -> bool:
    if scalar(cursor, "SELECT 1 FROM courses WHERE id = %s", (spec.id,)) is not None:
        summary.add("courses", "ALREADY_PRESENT")
        return False

    cursor.execute(
        """
        INSERT INTO courses (
          id, lecturer_id, category_id, title, summary, status, sensitivity,
          approved_version, version, cover_status, cover_object_key,
          submitted_at, reviewed_at, rejection_reason, published_at,
          created_at, updated_at
        ) VALUES (
          %s, %s, %s, %s, %s, 'DRAFT', %s, NULL, 0, 'PLACEHOLDER', NULL,
          NULL, NULL, NULL, NULL, %s, %s
        )
        """,
        (
            spec.id,
            spec.lecturer_id,
            spec.category_id,
            spec.title,
            spec.summary,
            spec.sensitivity,
            times.course_created,
            times.course_created,
        ),
    )
    summary.add("courses", "CREATED")

    for chapter_order, chapter in enumerate(spec.chapters, start=1):
        require_absent(
            cursor,
            "SELECT 1 FROM course_chapters WHERE id = %s",
            (chapter.id,),
        )
        cursor.execute(
            """
            INSERT INTO course_chapters (
              id, course_id, title, sort_order, enabled, version
            ) VALUES (%s, %s, %s, %s, 1, 0)
            """,
            (chapter.id, spec.id, chapter.title, chapter_order),
        )
        summary.add("course_chapters", "CREATED")

        for video_order, video in enumerate(chapter.videos, start=1):
            require_absent(cursor, "SELECT 1 FROM videos WHERE id = %s", (video.id,))
            require_absent(
                cursor,
                "SELECT 1 FROM videos WHERE object_key = %s",
                (video.object_key,),
            )
            cursor.execute(
                """
                INSERT INTO videos (
                  id, chapter_id, title, object_key, file_name, size_bytes,
                  content_type, duration_sec, width, height, status,
                  is_required, enabled, sort_order, version
                ) VALUES (
                  %s, %s, %s, %s, %s, %s, 'video/mp4', %s, %s, %s, %s,
                  0, 1, %s, 0
                )
                """,
                (
                    video.id,
                    chapter.id,
                    video.title,
                    video.object_key,
                    video.file_name,
                    video.size_bytes,
                    video.duration_sec,
                    video.width,
                    video.height,
                    video.status,
                    video_order,
                ),
            )
            summary.add("videos", "CREATED")

    if spec.cover_status == "READY":
        cursor.execute(
            """
            UPDATE courses
            SET cover_status = 'READY', cover_object_key = %s, source_video_id = %s
            WHERE id = %s AND status = 'DRAFT'
            """,
            (spec.cover_object_key, spec.source_video_id, spec.id),
        )

    if spec.final_status == "DRAFT":
        return True

    version = course_version(cursor, spec.id)
    cursor.execute(
        """
        UPDATE courses
        SET status = 'PENDING_REVIEW', submitted_at = %s
        WHERE id = %s AND status = 'DRAFT'
        """,
        (times.submitted, spec.id),
    )
    insert_audit(
        cursor,
        summary,
        fixed_uuid(AUDIT_PREFIX, 1 + COURSES.index(spec) * 3),
        spec.id,
        spec.lecturer_id,
        "SUBMIT",
        "DRAFT",
        "PENDING_REVIEW",
        None,
        version,
        times.submitted,
    )
    if spec.final_status == "PENDING_REVIEW":
        return True

    if spec.final_status in ("PUBLISHED", "OFFLINE"):
        cursor.execute(
            """
            UPDATE courses
            SET status = 'PUBLISHED', reviewed_at = %s, published_at = %s,
                approved_version = %s, rejection_reason = NULL
            WHERE id = %s AND status = 'PENDING_REVIEW'
            """,
            (times.reviewed, times.published, version, spec.id),
        )
        insert_audit(
            cursor,
            summary,
            fixed_uuid(AUDIT_PREFIX, 2 + COURSES.index(spec) * 3),
            spec.id,
            USER_ADMIN,
            "APPROVE",
            "PENDING_REVIEW",
            "PUBLISHED",
            None,
            version,
            times.reviewed,
        )
        if spec.final_status == "OFFLINE":
            cursor.execute(
                "UPDATE courses SET status = 'OFFLINE' WHERE id = %s AND status = 'PUBLISHED'",
                (spec.id,),
            )
            insert_audit(
                cursor,
                summary,
                fixed_uuid(AUDIT_PREFIX, 3 + COURSES.index(spec) * 3),
                spec.id,
                USER_ADMIN,
                "OFFLINE",
                "PUBLISHED",
                "OFFLINE",
                "虚构演示下架原因。",
                version,
                times.offline,
            )
        return True

    if spec.final_status == "REJECTED":
        cursor.execute(
            """
            UPDATE courses
            SET status = 'REJECTED', reviewed_at = %s,
                rejection_reason = %s, published_at = NULL
            WHERE id = %s AND status = 'PENDING_REVIEW'
            """,
            (times.reviewed, spec.rejection_reason, spec.id),
        )
        insert_audit(
            cursor,
            summary,
            fixed_uuid(AUDIT_PREFIX, 2 + COURSES.index(spec) * 3),
            spec.id,
            USER_ADMIN,
            "REJECT",
            "PENDING_REVIEW",
            "REJECTED",
            spec.rejection_reason,
            version,
            times.reviewed,
        )
        return True

    raise DemoError("INVALID_FIXTURE")


def insert_media_job(
    cursor: Any,
    summary: Summary,
    job_index: int,
    job_type: str,
    course_id: str | None,
    video_id: str | None,
    resource_id: str,
    status: str,
    stage: str,
    created_at: datetime,
    *,
    last_error: str | None = None,
) -> None:
    job_id = fixed_uuid(MEDIA_JOB_PREFIX, job_index)
    require_absent(cursor, "SELECT 1 FROM media_jobs WHERE id = %s", (job_id,))
    started_at = None
    finished_at = None
    attempt_count = 0
    if status in ("RUNNING", "SUCCEEDED", "FAILED"):
        started_at = created_at + timedelta(minutes=1)
        attempt_count = 1
    if status in ("SUCCEEDED", "FAILED"):
        finished_at = started_at + timedelta(minutes=2)
    version = course_version(cursor, course_id) if course_id is not None else 0
    cursor.execute(
        """
        INSERT INTO media_jobs (
          id, type, course_id, video_id, resource_id, content_version,
          stage, status, attempt_count, max_attempts, available_at,
          last_error, started_at, finished_at, created_at, updated_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 3, %s, %s, %s, %s, %s, %s)
        """,
        (
            job_id,
            job_type,
            course_id,
            video_id,
            resource_id,
            version,
            stage,
            status,
            attempt_count,
            created_at,
            last_error,
            started_at,
            finished_at,
            created_at,
            finished_at or started_at or created_at,
        ),
    )
    summary.add("media_jobs", "CREATED")


def insert_assist_content(
    cursor: Any,
    summary: Summary,
    course_id: str,
    status: str,
    generated_at: datetime | None,
    *,
    summary_text: str | None = None,
    qa: list[dict[str, Any]] | None = None,
    failure_reason: str | None = None,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM learning_assist_contents WHERE course_id = %s",
        (course_id,),
    )
    cursor.execute(
        """
        INSERT INTO learning_assist_contents (
          course_id, status, summary, predefined_qa_json, source_version,
          generated_at, failure_reason, version
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, 0)
        """,
        (
            course_id,
            status,
            summary_text,
            json.dumps(qa, ensure_ascii=False) if qa is not None else None,
            course_version(cursor, course_id),
            generated_at,
            failure_reason,
        ),
    )
    summary.add("learning_assist_contents", "CREATED")


def seed_media(
    cursor: Any,
    created_courses: set[str],
    times: SeedTimes,
    summary: Summary,
) -> None:
    job_index = 0

    def add(
        job_type: str,
        course_id: str | None,
        video_id: str | None,
        resource_id: str,
        status: str,
        stage: str,
        *,
        last_error: str | None = None,
    ) -> None:
        nonlocal job_index
        job_index += 1
        insert_media_job(
            cursor,
            summary,
            job_index,
            job_type,
            course_id,
            video_id,
            resource_id,
            status,
            stage,
            times.job_created,
            last_error=last_error,
        )

    if COURSE_PUBLISHED in created_courses:
        for video_id in (VIDEO_PUBLISHED_1, VIDEO_PUBLISHED_2):
            add("VIDEO_METADATA", None, video_id, video_id, "SUCCEEDED", "metadata")
            add("ASR", None, video_id, video_id, "SUCCEEDED", "transcript")
        add(
            "COVER_EXTRACT",
            COURSE_PUBLISHED,
            VIDEO_PUBLISHED_1,
            COURSE_PUBLISHED,
            "SUCCEEDED",
            "cover",
        )
        for job_type in ("SUMMARY", "PREDEFINED_QA", "LEARNING_ASSIST"):
            add(
                job_type,
                COURSE_PUBLISHED,
                None,
                COURSE_PUBLISHED,
                "SUCCEEDED",
                job_type.lower(),
            )
        insert_assist_content(
            cursor,
            summary,
            COURSE_PUBLISHED,
            "READY",
            times.job_created + timedelta(hours=1),
            summary_text=(
                "虚构摘要：先完成个人资料，再按章节顺序学习并保存进度。"
                "AI 生成内容仅供参考"
            ),
            qa=[
                {
                    "id": fixed_uuid(0x61000000, 1),
                    "question": "学习进度由谁计算？",
                    "answer": "由服务端根据有效观看事件计算。AI 生成内容仅供参考",
                    "source": {
                        "chapterId": CHAPTER_PUBLISHED_2,
                        "videoId": VIDEO_PUBLISHED_2,
                        "title": "第二章：课程学习",
                    },
                }
            ],
        )

    if COURSE_SENSITIVE in created_courses:
        add(
            "VIDEO_METADATA",
            None,
            VIDEO_SENSITIVE,
            VIDEO_SENSITIVE,
            "SUCCEEDED",
            "metadata",
        )
        add(
            "COVER_EXTRACT",
            COURSE_SENSITIVE,
            VIDEO_SENSITIVE,
            COURSE_SENSITIVE,
            "SUCCEEDED",
            "cover",
        )

    if COURSE_DRAFT in created_courses:
        add(
            "VIDEO_METADATA",
            None,
            VIDEO_DRAFT,
            VIDEO_DRAFT,
            "RUNNING",
            "metadata",
        )

    if COURSE_PENDING in created_courses:
        add(
            "VIDEO_METADATA",
            None,
            VIDEO_PENDING,
            VIDEO_PENDING,
            "SUCCEEDED",
            "metadata",
        )
        add(
            "SUMMARY",
            COURSE_PENDING,
            None,
            COURSE_PENDING,
            "RUNNING",
            "summary",
        )
        add(
            "LEARNING_ASSIST",
            COURSE_PENDING,
            None,
            COURSE_PENDING,
            "PENDING",
            "aggregate",
        )
        insert_assist_content(
            cursor,
            summary,
            COURSE_PENDING,
            "PROCESSING",
            None,
        )

    if COURSE_REJECTED in created_courses:
        add(
            "VIDEO_METADATA",
            None,
            VIDEO_REJECTED,
            VIDEO_REJECTED,
            "SUCCEEDED",
            "metadata",
        )
        add(
            "COVER_EXTRACT",
            COURSE_REJECTED,
            VIDEO_REJECTED,
            COURSE_REJECTED,
            "SUCCEEDED",
            "cover",
        )
        insert_assist_content(
            cursor,
            summary,
            COURSE_REJECTED,
            "EMPTY",
            times.job_created + timedelta(hours=1),
        )

    if COURSE_OFFLINE in created_courses:
        add(
            "VIDEO_METADATA",
            None,
            VIDEO_OFFLINE,
            VIDEO_OFFLINE,
            "SUCCEEDED",
            "metadata",
        )
        add(
            "COVER_EXTRACT",
            COURSE_OFFLINE,
            VIDEO_OFFLINE,
            COURSE_OFFLINE,
            "SUCCEEDED",
            "cover",
        )
        add(
            "SUMMARY",
            COURSE_OFFLINE,
            None,
            COURSE_OFFLINE,
            "FAILED",
            "summary",
            last_error="虚构演示：摘要服务不可用。",
        )
        add(
            "LEARNING_ASSIST",
            COURSE_OFFLINE,
            None,
            COURSE_OFFLINE,
            "FAILED",
            "aggregate",
            last_error="虚构演示：学习辅助生成失败。",
        )
        insert_assist_content(
            cursor,
            summary,
            COURSE_OFFLINE,
            "FAILED",
            None,
            failure_reason="虚构演示：学习辅助不可用，不影响课程历史记录。",
        )


def insert_session(
    cursor: Any,
    summary: Summary,
    session_id: str,
    session_key: str,
    user_id: str,
    course_id: str,
    video_id: str,
    status: str,
    started_at: datetime,
    last_activity_at: datetime,
    expires_at: datetime,
    superseded_by: str | None = None,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM learning_sessions WHERE id = %s",
        (session_id,),
    )
    cursor.execute(
        """
        INSERT INTO learning_sessions (
          id, user_id, course_id, session_key, current_video_id, status,
          superseded_by, started_at, last_activity_at, expires_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            session_id,
            user_id,
            course_id,
            session_key,
            video_id,
            status,
            superseded_by,
            started_at,
            last_activity_at,
            expires_at,
        ),
    )
    summary.add("learning_sessions", "CREATED")


def insert_event(
    cursor: Any,
    summary: Summary,
    event_index: int,
    session_id: str,
    user_id: str,
    course_id: str,
    video_id: str,
    sequence: int,
    position_sec: int,
    watched_delta_sec: int,
    processing_result: str,
    occurred_at: datetime,
) -> None:
    event_id = fixed_uuid(EVENT_ID_PREFIX, event_index)
    require_absent(
        cursor,
        "SELECT 1 FROM progress_events WHERE id = %s OR event_id = %s",
        (fixed_uuid(EVENT_PREFIX, event_index), event_id),
    )
    cursor.execute(
        """
        INSERT INTO progress_events (
          id, event_id, session_id, user_id, course_id, video_id,
          sequence, position_sec, watched_delta_sec, client_occurred_at,
          received_at, processing_result
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            fixed_uuid(EVENT_PREFIX, event_index),
            event_id,
            session_id,
            user_id,
            course_id,
            video_id,
            sequence,
            position_sec,
            watched_delta_sec,
            occurred_at,
            occurred_at,
            processing_result,
        ),
    )
    summary.add("progress_events", "CREATED")


def insert_progress(
    cursor: Any,
    summary: Summary,
    progress_id: str,
    user_id: str,
    course_id: str,
    video_id: str,
    duration_sec: int,
    position_sec: int,
    valid_watched_sec: int,
    status: str,
    completed_at: datetime | None,
    last_sequence: int,
    last_watched_at: datetime,
    version: int,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM video_progress WHERE id = %s "
        "OR (user_id = %s AND course_id = %s AND video_id = %s)",
        (progress_id, user_id, course_id, video_id),
    )
    cursor.execute(
        """
        INSERT INTO video_progress (
          id, user_id, course_id, video_id, position_sec, duration_sec,
          valid_watched_sec, status, completed_at, last_sequence,
          last_watched_at, version
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            progress_id,
            user_id,
            course_id,
            video_id,
            position_sec,
            duration_sec,
            valid_watched_sec,
            status,
            completed_at,
            last_sequence,
            last_watched_at,
            version,
        ),
    )
    summary.add("video_progress", "CREATED")


def insert_learning_record(
    cursor: Any,
    summary: Summary,
    record_id: str,
    user_id: str,
    course_id: str,
    status: str,
    started_at: datetime,
    last_learned_at: datetime,
    completed_at: datetime | None,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM course_learning_records WHERE id = %s "
        "OR (user_id = %s AND course_id = %s)",
        (record_id, user_id, course_id),
    )
    cursor.execute(
        """
        INSERT INTO course_learning_records (id, user_id, course_id, status)
        VALUES (%s, %s, %s, 'NOT_STARTED')
        """,
        (record_id, user_id, course_id),
    )
    summary.add("course_learning_records", "CREATED")
    cursor.execute(
        """
        UPDATE course_learning_records
        SET status = %s, started_at = %s, last_learned_at = %s,
            completed_at = %s, version = 1
        WHERE id = %s
        """,
        (status, started_at, last_learned_at, completed_at, record_id),
    )


def seed_learning(
    cursor: Any,
    created_courses: set[str],
    times: SeedTimes,
    summary: Summary,
) -> None:
    if COURSE_PUBLISHED not in created_courses:
        return

    old_started = times.now - timedelta(hours=3)
    old_event_1 = times.now - timedelta(minutes=150)
    old_event_2 = times.now - timedelta(minutes=145)
    old_event_3 = times.now - timedelta(minutes=140)
    stale_event = times.now - timedelta(minutes=139)
    video_2_event_1 = times.now - timedelta(minutes=135)
    video_2_event_2 = times.now - timedelta(minutes=130)
    replay_event = times.now - timedelta(minutes=5)

    insert_session(
        cursor,
        summary,
        SESSION_EMPLOYEE_OLD,
        fixed_uuid(0x71000000, 1),
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        "ACTIVE",
        old_started,
        old_event_1,
        times.now + timedelta(hours=1),
    )
    insert_event(
        cursor,
        summary,
        1,
        SESSION_EMPLOYEE_OLD,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        1,
        120,
        120,
        "APPLIED",
        old_event_1,
    )
    insert_event(
        cursor,
        summary,
        2,
        SESSION_EMPLOYEE_OLD,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        2,
        300,
        180,
        "APPLIED",
        old_event_2,
    )
    insert_event(
        cursor,
        summary,
        3,
        SESSION_EMPLOYEE_OLD,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        3,
        600,
        300,
        "APPLIED",
        old_event_3,
    )
    insert_event(
        cursor,
        summary,
        4,
        SESSION_EMPLOYEE_OLD,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        2,
        60,
        0,
        "STALE",
        stale_event,
    )
    insert_event(
        cursor,
        summary,
        5,
        SESSION_EMPLOYEE_OLD,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_2,
        1,
        120,
        120,
        "APPLIED",
        video_2_event_1,
    )
    insert_event(
        cursor,
        summary,
        6,
        SESSION_EMPLOYEE_OLD,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_2,
        2,
        480,
        360,
        "APPLIED",
        video_2_event_2,
    )
    cursor.execute(
        "UPDATE learning_sessions SET status = 'EXPIRED' WHERE id = %s",
        (SESSION_EMPLOYEE_OLD,),
    )
    insert_session(
        cursor,
        summary,
        SESSION_EMPLOYEE_ACTIVE,
        fixed_uuid(0x71000000, 2),
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        "ACTIVE",
        times.now - timedelta(hours=2),
        replay_event,
        times.now + timedelta(minutes=30),
    )
    cursor.execute(
        "UPDATE learning_sessions SET status = 'SUPERSEDED', superseded_by = %s "
        "WHERE id = %s",
        (SESSION_EMPLOYEE_ACTIVE, SESSION_EMPLOYEE_OLD),
    )
    insert_event(
        cursor,
        summary,
        7,
        SESSION_EMPLOYEE_ACTIVE,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        4,
        120,
        120,
        "APPLIED",
        replay_event,
    )

    lecturer2_event = times.now - timedelta(minutes=20)
    insert_session(
        cursor,
        summary,
        SESSION_LECTURER2_PUBLISHED,
        fixed_uuid(0x71000000, 3),
        USER_LECTURER2,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        "ACTIVE",
        times.now - timedelta(minutes=45),
        lecturer2_event,
        times.now + timedelta(minutes=45),
    )
    insert_event(
        cursor,
        summary,
        8,
        SESSION_LECTURER2_PUBLISHED,
        USER_LECTURER2,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        1,
        180,
        180,
        "APPLIED",
        lecturer2_event,
    )

    multi_published_event = times.now - timedelta(minutes=18)
    insert_session(
        cursor,
        summary,
        SESSION_MULTI_PUBLISHED,
        fixed_uuid(0x71000000, 4),
        USER_MULTI_ROLE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        "ACTIVE",
        times.now - timedelta(minutes=40),
        multi_published_event,
        times.now + timedelta(minutes=50),
    )
    insert_event(
        cursor,
        summary,
        9,
        SESSION_MULTI_PUBLISHED,
        USER_MULTI_ROLE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        1,
        90,
        90,
        "APPLIED",
        multi_published_event,
    )

    insert_progress(
        cursor,
        summary,
        PROGRESS_EMPLOYEE_VIDEO_1,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        600,
        120,
        720,
        "COMPLETED",
        old_event_3,
        4,
        replay_event,
        4,
    )
    insert_progress(
        cursor,
        summary,
        PROGRESS_EMPLOYEE_VIDEO_2,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_2,
        480,
        480,
        480,
        "COMPLETED",
        video_2_event_2,
        2,
        video_2_event_2,
        2,
    )
    insert_progress(
        cursor,
        summary,
        PROGRESS_LECTURER2_VIDEO_1,
        USER_LECTURER2,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        600,
        180,
        180,
        "IN_PROGRESS",
        None,
        1,
        lecturer2_event,
        1,
    )
    insert_progress(
        cursor,
        summary,
        PROGRESS_MULTI_PUBLISHED,
        USER_MULTI_ROLE,
        COURSE_PUBLISHED,
        VIDEO_PUBLISHED_1,
        600,
        90,
        90,
        "IN_PROGRESS",
        None,
        1,
        multi_published_event,
        1,
    )
    insert_learning_record(
        cursor,
        summary,
        LEARNING_EMPLOYEE_PUBLISHED,
        USER_EMPLOYEE,
        COURSE_PUBLISHED,
        "COMPLETED",
        old_started,
        replay_event,
        video_2_event_2,
    )
    insert_learning_record(
        cursor,
        summary,
        LEARNING_LECTURER2_PUBLISHED,
        USER_LECTURER2,
        COURSE_PUBLISHED,
        "IN_PROGRESS",
        times.now - timedelta(minutes=45),
        lecturer2_event,
        None,
    )
    insert_learning_record(
        cursor,
        summary,
        LEARNING_MULTI_PUBLISHED,
        USER_MULTI_ROLE,
        COURSE_PUBLISHED,
        "IN_PROGRESS",
        times.now - timedelta(minutes=40),
        multi_published_event,
        None,
    )

    if COURSE_SENSITIVE not in created_courses:
        return

    sensitive_event = times.now - timedelta(minutes=15)
    insert_session(
        cursor,
        summary,
        SESSION_MULTI_SENSITIVE,
        fixed_uuid(0x71000000, 5),
        USER_MULTI_ROLE,
        COURSE_SENSITIVE,
        VIDEO_SENSITIVE,
        "ACTIVE",
        times.now - timedelta(minutes=35),
        sensitive_event,
        times.now + timedelta(minutes=55),
    )
    insert_event(
        cursor,
        summary,
        10,
        SESSION_MULTI_SENSITIVE,
        USER_MULTI_ROLE,
        COURSE_SENSITIVE,
        VIDEO_SENSITIVE,
        1,
        150,
        150,
        "APPLIED",
        sensitive_event,
    )
    insert_progress(
        cursor,
        summary,
        PROGRESS_MULTI_SENSITIVE,
        USER_MULTI_ROLE,
        COURSE_SENSITIVE,
        VIDEO_SENSITIVE,
        420,
        150,
        150,
        "IN_PROGRESS",
        None,
        1,
        sensitive_event,
        1,
    )
    insert_learning_record(
        cursor,
        summary,
        LEARNING_MULTI_SENSITIVE,
        USER_MULTI_ROLE,
        COURSE_SENSITIVE,
        "IN_PROGRESS",
        times.now - timedelta(minutes=35),
        sensitive_event,
        None,
    )


def insert_rating(
    cursor: Any,
    summary: Summary,
    rating_id: str,
    course_id: str,
    user_id: str,
    rating: int,
    created_at: datetime,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM course_ratings WHERE id = %s "
        "OR (user_id = %s AND course_id = %s)",
        (rating_id, user_id, course_id),
    )
    cursor.execute(
        """
        INSERT INTO course_ratings (
          id, course_id, user_id, rating, created_at
        ) VALUES (%s, %s, %s, %s, %s)
        """,
        (rating_id, course_id, user_id, rating, created_at),
    )
    summary.add("course_ratings", "CREATED")


def insert_comment(
    cursor: Any,
    summary: Summary,
    comment_id: str,
    course_id: str,
    user_id: str,
    content: str,
    moderation_status: str,
    created_at: datetime,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM course_comments WHERE id = %s",
        (comment_id,),
    )
    cursor.execute(
        """
        INSERT INTO course_comments (
          id, course_id, user_id, parent_id, content, moderation_status,
          moderation_version, version, created_at, updated_at
        ) VALUES (%s, %s, %s, NULL, %s, %s, 0, 0, %s, %s)
        """,
        (comment_id, course_id, user_id, content, moderation_status, created_at, created_at),
    )
    summary.add("course_comments", "CREATED")


def insert_comment_reply(
    cursor: Any,
    summary: Summary,
    reply_id: str,
    comment_id: str,
    lecturer_id: str,
    content: str,
    created_at: datetime,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM course_comments WHERE id = %s",
        (reply_id,),
    )
    cursor.execute(
        """
        INSERT INTO course_comments (
          id, course_id, user_id, parent_id, content, moderation_status,
          moderation_version, version, created_at, updated_at
        )
        SELECT %s, course_id, %s, id, %s, 'VISIBLE', 0, 0, %s, %s
        FROM course_comments WHERE id = %s
        """,
        (reply_id, lecturer_id, content, created_at, created_at, comment_id),
    )
    summary.add("course_comments", "CREATED")


def insert_moderation(
    cursor: Any,
    summary: Summary,
    moderation_id: str,
    comment_id: str,
    action: str,
    reason: str,
    created_at: datetime,
) -> None:
    require_absent(
        cursor,
        "SELECT 1 FROM course_comment_moderation_records WHERE id = %s",
        (moderation_id,),
    )
    cursor.execute(
        """
        INSERT INTO course_comment_moderation_records (
          id, comment_id, operator_id, action, reason, created_at
        ) VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (moderation_id, comment_id, USER_ADMIN, action, reason, created_at),
    )
    summary.add("course_comment_moderation_records", "CREATED")


def seed_ratings_and_comments(
    cursor: Any,
    created_courses: set[str],
    times: SeedTimes,
    summary: Summary,
) -> None:
    review_time = times.review_created
    if COURSE_PUBLISHED in created_courses:
        insert_rating(
            cursor,
            summary,
            REVIEW_EMPLOYEE_PUBLISHED,
            COURSE_PUBLISHED,
            USER_EMPLOYEE,
            10,
            review_time,
        )
        insert_comment(
            cursor,
            summary,
            REVIEW_EMPLOYEE_PUBLISHED,
            COURSE_PUBLISHED,
            USER_EMPLOYEE,
            "虚构评论：章节顺序清晰，进度保存明确。",
            "VISIBLE",
            review_time,
        )
        insert_comment_reply(
            cursor,
            summary,
            REPLY_PUBLISHED,
            REVIEW_EMPLOYEE_PUBLISHED,
            USER_LECTURER,
            "虚构回复：感谢反馈，请继续学习第二章。",
            review_time + timedelta(hours=1),
        )
        insert_rating(
            cursor,
            summary,
            REVIEW_LECTURER2_PUBLISHED,
            COURSE_PUBLISHED,
            USER_LECTURER2,
            8,
            review_time + timedelta(minutes=10),
        )
        insert_comment(
            cursor,
            summary,
            REVIEW_LECTURER2_PUBLISHED,
            COURSE_PUBLISHED,
            USER_LECTURER2,
            "虚构评论：讲师访客也可以按学员方式学习。",
            "VISIBLE",
            review_time + timedelta(minutes=10),
        )
        cursor.execute(
            "UPDATE course_comments SET moderation_status = 'HIDDEN', "
            "moderation_version = 1 WHERE id = %s",
            (REVIEW_LECTURER2_PUBLISHED,),
        )
        insert_moderation(
            cursor,
            summary,
            fixed_uuid(MODERATION_PREFIX, 1),
            REVIEW_LECTURER2_PUBLISHED,
            "HIDE",
            "虚构演示：临时隐藏以检查公开列表。",
            review_time + timedelta(hours=2),
        )
        cursor.execute(
            "UPDATE course_comments SET moderation_status = 'VISIBLE', "
            "moderation_version = 2 WHERE id = %s",
            (REVIEW_LECTURER2_PUBLISHED,),
        )
        insert_moderation(
            cursor,
            summary,
            fixed_uuid(MODERATION_PREFIX, 2),
            REVIEW_LECTURER2_PUBLISHED,
            "RESTORE",
            "虚构演示：复核后恢复公开。",
            review_time + timedelta(hours=3),
        )
        insert_rating(
            cursor,
            summary,
            REVIEW_MULTI_HIDDEN,
            COURSE_PUBLISHED,
            USER_MULTI_ROLE,
            6,
            review_time + timedelta(minutes=20),
        )
        insert_comment(
            cursor,
            summary,
            REVIEW_MULTI_HIDDEN,
            COURSE_PUBLISHED,
            USER_MULTI_ROLE,
            "虚构评论：本条用于演示隐藏后不进入公开列表，不影响评分。",
            "VISIBLE",
            review_time + timedelta(minutes=20),
        )
        cursor.execute(
            "UPDATE course_comments SET moderation_status = 'HIDDEN', "
            "moderation_version = 1 WHERE id = %s",
            (REVIEW_MULTI_HIDDEN,),
        )
        insert_moderation(
            cursor,
            summary,
            fixed_uuid(MODERATION_PREFIX, 3),
            REVIEW_MULTI_HIDDEN,
            "HIDE",
            "虚构演示：隐藏评论不进入公开列表。",
            review_time + timedelta(hours=2),
        )

    if COURSE_SENSITIVE in created_courses:
        insert_rating(
            cursor,
            summary,
            REVIEW_EMPLOYEE_SENSITIVE,
            COURSE_SENSITIVE,
            USER_EMPLOYEE,
            8,
            review_time + timedelta(minutes=30),
        )
        insert_comment(
            cursor,
            summary,
            REVIEW_EMPLOYEE_SENSITIVE,
            COURSE_SENSITIVE,
            USER_EMPLOYEE,
            "虚构评论：敏感课程不显示学习辅助入口。",
            "VISIBLE",
            review_time + timedelta(minutes=30),
        )
        insert_comment_reply(
            cursor,
            summary,
            REPLY_SENSITIVE,
            REVIEW_EMPLOYEE_SENSITIVE,
            USER_LECTURER2,
            "虚构回复：学习辅助已按敏感课程策略禁用。",
            review_time + timedelta(hours=1),
        )


def insert_operation_log(
    cursor: Any,
    summary: Summary,
    log_index: int,
    operator_id: str,
    action: str,
    target_type: str,
    target_id: str,
    detail: dict[str, Any],
    created_at: datetime,
) -> None:
    log_id = fixed_uuid(OPERATION_LOG_PREFIX, log_index)
    require_absent(
        cursor,
        "SELECT 1 FROM operation_logs WHERE id = %s",
        (log_id,),
    )
    cursor.execute(
        """
        INSERT INTO operation_logs (
          id, operator_id, action, target_type, target_id,
          detail_json, created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            log_id,
            operator_id,
            action,
            target_type,
            target_id,
            json.dumps(detail, ensure_ascii=False),
            created_at,
        ),
    )
    summary.add("operation_logs", "CREATED")


def seed_operation_logs(
    cursor: Any,
    created_courses: set[str],
    times: SeedTimes,
    summary: Summary,
) -> None:
    if COURSE_PUBLISHED in created_courses:
        insert_operation_log(
            cursor,
            summary,
            1,
            USER_ADMIN,
            "COURSE_APPROVE",
            "course",
            COURSE_PUBLISHED,
            {"fromStatus": "PENDING_REVIEW", "toStatus": "PUBLISHED"},
            times.reviewed,
        )
    if COURSE_PUBLISHED in created_courses:
        insert_operation_log(
            cursor,
            summary,
            2,
            USER_ADMIN,
            "REVIEW_HIDE",
            "course_review",
            REVIEW_MULTI_HIDDEN,
            {"moderationStatus": "HIDDEN"},
            times.review_created + timedelta(hours=2),
        )
    if COURSE_OFFLINE in created_courses:
        insert_operation_log(
            cursor,
            summary,
            3,
            USER_ADMIN,
            "COURSE_OFFLINE",
            "course",
            COURSE_OFFLINE,
            {"fromStatus": "PUBLISHED", "toStatus": "OFFLINE"},
            times.offline,
        )


def make_times() -> SeedTimes:
    now = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
    submitted = now - timedelta(days=5)
    reviewed = submitted + timedelta(hours=1)
    published = reviewed + timedelta(minutes=5)
    return SeedTimes(
        course_created=now - timedelta(days=10),
        submitted=submitted,
        reviewed=reviewed,
        published=published,
        offline=published + timedelta(days=1),
        job_created=now - timedelta(days=6),
        review_created=now - timedelta(days=2),
        now=now,
    )


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def main() -> int:
    try:
        config = load_database_config()
        initial_password = required_env("ELP_DEMO_INITIAL_PASSWORD")
        connection = connect(config)
        summary = Summary()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci")
                cursor.execute("SET time_zone = '+00:00'")
                assert_server_baseline(cursor, config)
                times = make_times()
                seed_roles(cursor, summary)
                seed_categories(cursor, summary)
                seed_users(cursor, summary, initial_password)
                created_courses: set[str] = set()
                for course in COURSES:
                    if create_course(cursor, course, times, summary):
                        created_courses.add(course.id)
                seed_media(cursor, created_courses, times, summary)
                seed_learning(cursor, created_courses, times, summary)
                seed_ratings_and_comments(cursor, created_courses, times, summary)
                seed_operation_logs(cursor, created_courses, times, summary)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        emit(
            {
                "status": "CREATED" if summary.created_count else "ALREADY_PRESENT",
                "database": config.database,
                "counts": summary.as_dict(),
                "notes": [
                    "仅使用固定 UUID 和虚构业务数据",
                    "已有账号口令与已有课程及追加式历史未被更新",
                    "敏感课程未写入学习辅助内容、AI 日志或 AI 类媒体任务",
                ],
            }
        )
        return 0
    except DemoError as exc:
        emit({"status": "ERROR", "code": exc.code})
        return 1
    except pymysql.MySQLError:
        emit({"status": "ERROR", "code": "DEMO_DATABASE_ERROR"})
        return 1
    except Exception:  # noqa: BLE001 - 只输出固定脱敏错误码
        emit({"status": "ERROR", "code": "DEMO_SEED_FAILED"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
