"""P0-04B 课程管理测试夹具与种子助手（一次性 MariaDB 13.0.2 隔离库 ``elp_w3b_test``）。

契约测试不使用 SQLite 模拟：canonical SQL（表、52 个触发器、视图、引用数据）通过
``app.db.sql_baseline.execute_baseline`` 安装到 ``elp_w3b_test``，课程状态机、内容锁、
结构冻结、敏感课程 AI 写入拒绝和幂等唯一键全部由真实数据库执行。连接前先校验目标库名，
绝不触碰 ``elp``、``elp_demo_test`` 或 ``elp_w1_test``。

清库只在 fixture 内进行（``TRUNCATE`` 加临时关闭外键检查），用于隔离一次性测试库；
业务代码与断言都不使用 ``FOREIGN_KEY_CHECKS``，分类启用、结构冻结和内容锁全部由
canonical 约束与触发器验证。种子只走 canonical 允许的路径，例如锁定状态的课程必须先有
启用章节与 ``READY`` 视频才能推进状态。
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, create_engine, make_url, select, text
from sqlalchemy.orm import Session, sessionmaker

# 不设置 DATABASE_URL 默认值：其它并行工作包（如 P0-04A）用自己的隔离库环境变量，
# 本卡只在 ``isolated_engine()`` 中校验环境变量确实指向 ``elp_w3b_test``。
os.environ.setdefault("MINIO_ACCESS_KEY", "test-access")
os.environ.setdefault("MINIO_SECRET_KEY", "w1-test-only-secret")
os.environ.setdefault("TRUSTED_HOSTS", "testserver,localhost,127.0.0.1")
os.environ.setdefault("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from app.api.v1 import management_courses, management_dashboard  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.db.sql_baseline import execute_baseline  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.auth import login_rate_limiter  # noqa: E402
from app.services.password import hash_password  # noqa: E402

TEST_DATABASE_NAME = "elp_w3b_test"
DEFAULT_TEST_DATABASE_URL = (
    f"mariadb+pymysql://root@127.0.0.1:13306/{TEST_DATABASE_NAME}?charset=utf8mb4"
)
TEST_PASSWORD = "InitialPass123"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)
TEST_SIGNING_SECRET = "w1-test-only-secret"

ROLE_SEEDS = {
    "admin": ("00000000-0000-4000-8000-000000000001", "管理员"),
    "lecturer": ("00000000-0000-4000-8000-000000000002", "讲师"),
    "employee": ("00000000-0000-4000-8000-000000000003", "员工"),
}
LECTURER_A = "course-lecturer-a"
LECTURER_B = "course-lecturer-b"
ADMIN = "course-admin"
EMPLOYEE = "course-employee"
MULTI_ROLE = "course-boss"
SEED_USERNAMES = (LECTURER_A, LECTURER_B, ADMIN, EMPLOYEE, MULTI_ROLE)
USER_ROLES: dict[str, tuple[str, ...]] = {
    LECTURER_A: ("lecturer",),
    LECTURER_B: ("lecturer",),
    ADMIN: ("admin",),
    EMPLOYEE: ("employee",),
    MULTI_ROLE: ("admin", "lecturer"),
}

# 一次性测试库的清表顺序（外键方向：子表在前）。TRUNCATE 不触发课程状态机守卫，
# 因此只在 fixture 内配合 FOREIGN_KEY_CHECKS 使用；业务代码的分类启用校验仍走参数化 SQL，
# 任何测试都不依赖该开关，也不得用它绕过课程约束。
CLEANUP_TABLES = (
    "quiz_answers",
    "quiz_options",
    "quiz_questions",
    "quiz_attempts",
    "quizzes",
    "course_comment_moderation_records",
    "course_comments",
    "course_ratings",
    "progress_events",
    "video_progress",
    "learning_sessions",
    "course_learning_records",
    "learning_assist_contents",
    "ai_question_logs",
    "media_jobs",
    "idempotency_keys",
    "operation_logs",
    "course_audit_records",
    "videos",
    "course_chapters",
    "courses",
    "course_categories",
    "sessions",
    "user_roles",
    "users",
    "roles",
)

LEARNING_TABLES = (
    "learning_sessions",
    "course_learning_records",
    "video_progress",
    "progress_events",
)

DASHBOARD_PATH = "/api/v1/management/dashboard"
COURSES_PATH = "/api/v1/management/courses"

# §5.5/§9.3：管理响应只允许数量字段，不允许任何完成百分比字段。
PERCENTAGE_KEY_MARKERS = ("percent", "completionrate", "progresspercent")


# ---------------------------------------------------------------------------
# 夹具
# ---------------------------------------------------------------------------


@contextmanager
def isolated_engine() -> Iterator[Engine]:
    """连接并校验一次性 ``elp_w3b_test``；缺表时安装 canonical 基线。"""
    url = os.environ.get("DATABASE_URL") or DEFAULT_TEST_DATABASE_URL
    parsed = make_url(url)
    if parsed.database != TEST_DATABASE_NAME or not parsed.drivername.startswith("mariadb"):
        raise RuntimeError(
            "P0-04B tests must target the isolated MariaDB "
            f"{TEST_DATABASE_NAME} database, got "
            f"{parsed.render_as_string(hide_password=False)}"
        )
    test_engine = create_engine(url, pool_pre_ping=True)
    with test_engine.begin() as connection:
        installed = connection.exec_driver_sql("SHOW TABLES LIKE 'courses'").first()
        if installed is None:
            execute_baseline(connection)
    try:
        yield test_engine
    finally:
        test_engine.dispose()


@contextmanager
def isolated_database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    """每个测试前清库并重新播种角色与账号，返回独立会话工厂。"""
    truncate_test_database(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_reference_data(session)
    yield factory


def build_application(database: sessionmaker[Session]) -> FastAPI:
    settings = Settings(
        app_env="test",
        database_url=os.environ.get("DATABASE_URL") or DEFAULT_TEST_DATABASE_URL,
        minio_access_key="test-access",
        minio_secret_key=TEST_SIGNING_SECRET,
        session_cookie_secure=True,
        session_cookie_samesite="lax",
        session_ttl_seconds=3600,
        trusted_hosts=["testserver", "localhost", "127.0.0.1"],
        cors_allowed_origins=["http://localhost:5173"],
    )
    app = create_app(settings)
    app.include_router(management_dashboard.router, prefix="/api/v1")
    app.include_router(management_courses.router, prefix="/api/v1")

    def override_get_db() -> Iterator[Session]:
        with database() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    return app


@contextmanager
def anonymous_client(application: FastAPI) -> Iterator[TestClient]:
    """未登录客户端，用于验证 401 与未注册路由。"""
    login_rate_limiter.clear()
    with TestClient(application, base_url="https://testserver") as test_client:
        yield test_client


@contextmanager
def actor_factory(application: FastAPI) -> Iterator[ActorFactory]:
    login_rate_limiter.clear()
    factory = ActorFactory(application)
    try:
        yield factory
    finally:
        factory.close()
        login_rate_limiter.clear()


# ---------------------------------------------------------------------------
# 登录助手
# ---------------------------------------------------------------------------


@dataclass
class Actor:
    """已登录角色：独立 TestClient、会话 CSRF Token 与用户 ID。"""

    username: str
    user_id: str
    csrf: str
    client: TestClient

    def headers(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"X-CSRF-Token": self.csrf}
        if extra:
            headers.update(extra)
        return headers


@dataclass
class ActorFactory:
    app: FastAPI
    _opened: list[TestClient] = field(default_factory=list)

    def login(self, username: str) -> Actor:
        """按 API §2.2 走公开 CSRF + 登录链路，拿到登录后 CSRF Token。"""
        login_rate_limiter.clear()
        test_client = TestClient(self.app, base_url="https://testserver")
        test_client.__enter__()
        self._opened.append(test_client)
        csrf_response = test_client.get("/api/v1/auth/csrf")
        assert csrf_response.status_code == 200, csrf_response.text
        pre_csrf = csrf_response.json()["data"]["csrfToken"]
        response = test_client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": TEST_PASSWORD},
            headers={"X-CSRF-Token": pre_csrf},
        )
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        return Actor(
            username=username,
            user_id=str(data["user"]["id"]),
            csrf=str(data["csrfToken"]),
            client=test_client,
        )

    def close(self) -> None:
        while self._opened:
            opened = self._opened.pop()
            opened.__exit__(None, None, None)


# ---------------------------------------------------------------------------
# 种子助手（全部走 canonical 约束与触发器）
# ---------------------------------------------------------------------------


def truncate_test_database(engine: Engine) -> None:
    """清空一次性测试库；只用于 fixture，不属于业务写路径。"""
    with engine.begin() as connection:
        connection.exec_driver_sql("SET FOREIGN_KEY_CHECKS = 0")
        try:
            for table in CLEANUP_TABLES:
                connection.exec_driver_sql(f"TRUNCATE TABLE `{table}`")
        finally:
            connection.exec_driver_sql("SET FOREIGN_KEY_CHECKS = 1")


def seed_reference_data(session: Session) -> None:
    for code, (role_id, name) in ROLE_SEEDS.items():
        session.execute(
            text("INSERT INTO roles (id, code, name) VALUES (:id, :code, :name)"),
            {"id": role_id, "code": code, "name": name},
        )
    session.add_all(
        [
            User(
                id=str(uuid4()),
                username=username,
                password_hash=TEST_PASSWORD_HASH,
                display_name=f"示例 {username}",
                status="ENABLED",
                must_change_password=False,
                version=0,
            )
            for username in SEED_USERNAMES
        ]
    )
    session.flush()
    users = {
        user.username: user
        for user in session.scalars(select(User).where(User.username.in_(SEED_USERNAMES)))
    }
    roles = {role.code: role for role in session.scalars(select(Role))}
    for username, codes in USER_ROLES.items():
        users[username].roles = [roles[code] for code in codes]
    session.commit()


def seed_category(
    db: Session,
    *,
    name: str = "技术基础",
    enabled: bool = True,
    sort_order: int = 10,
) -> str:
    category_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO course_categories (id, name, sort_order, enabled, version)"
            " VALUES (:id, :name, :sort_order, :enabled, 0)"
        ),
        {"id": category_id, "name": name, "sort_order": sort_order, "enabled": int(enabled)},
    )
    db.commit()
    return category_id


def user_id_of(db: Session, username: str) -> str:
    row = db.execute(
        text("SELECT id FROM users WHERE username = :username"), {"username": username}
    ).first()
    assert row is not None
    return str(row[0])


def seed_course(
    db: Session,
    *,
    lecturer_id: str,
    category_id: str,
    title: str = "示例课程",
    summary: str = "课程简介",
    status: str = "DRAFT",
    sensitivity: str = "NORMAL",
    submitted_at: datetime | None = None,
    video_status: str = "READY",
    with_curriculum: bool | None = None,
) -> dict[str, Any]:
    """插入课程并按 canonical 状态机推进。

    ``PENDING_REVIEW``/``PUBLISHED``/``OFFLINE``/``REJECTED`` 需要章节与 ``READY`` 视频
    才能通过数据库发布门槛，因此这些状态自动补齐一套目录；``DRAFT`` 默认不带目录。
    """
    now = naive_now()
    course_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO courses (id, lecturer_id, category_id, title, summary, status,"
            " sensitivity, approved_version, version, cover_status, cover_object_key,"
            " source_video_id, submitted_at, reviewed_at, rejection_reason, published_at,"
            " created_at, updated_at)"
            " VALUES (:id, :lecturer_id, :category_id, :title, :summary, 'DRAFT',"
            " :sensitivity, NULL, 0, 'PENDING', NULL, NULL, NULL, NULL, NULL, NULL,"
            " :created_at, :updated_at)"
        ),
        {
            "id": course_id,
            "lecturer_id": lecturer_id,
            "category_id": category_id,
            "title": title,
            "summary": summary,
            "sensitivity": sensitivity,
            "created_at": now - timedelta(minutes=10),
            "updated_at": now - timedelta(minutes=10),
        },
    )
    db.commit()

    need_curriculum = (status != "DRAFT") if with_curriculum is None else with_curriculum
    curriculum: dict[str, Any] = {"chapterId": None, "videoId": None}
    if need_curriculum:
        curriculum = seed_curriculum(db, course_id=course_id, video_status=video_status)
    if status != "DRAFT":
        move_course_status(db, course_id=course_id, status=status, submitted_at=submitted_at)
    return {
        "courseId": course_id,
        "chapterId": curriculum["chapterId"],
        "videoId": curriculum["videoId"],
        "status": status,
        "sensitivity": sensitivity,
        "version": course_version(db, course_id),
    }


def seed_curriculum(
    db: Session,
    *,
    course_id: str,
    chapter_title: str = "第一章",
    video_title: str = "第一节",
    video_status: str = "READY",
    chapter_enabled: bool = True,
    video_enabled: bool = True,
    chapter_sort_order: int = 1,
    duration_sec: int = 600,
) -> dict[str, Any]:
    """插入章节与视频；数据库触发器随之递增父课程 ``version``。"""
    now = naive_now()
    chapter_id = str(uuid4())
    video_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO course_chapters (id, course_id, title, sort_order, enabled, version,"
            " created_at, updated_at)"
            " VALUES (:id, :course_id, :title, :sort_order, :enabled, 0, :now, :now)"
        ),
        {
            "id": chapter_id,
            "course_id": course_id,
            "title": chapter_title,
            "sort_order": chapter_sort_order,
            "enabled": int(chapter_enabled),
            "now": now,
        },
    )
    db.commit()
    db.execute(
        text(
            "INSERT INTO videos (id, chapter_id, title, object_key, file_name, size_bytes,"
            " content_type, duration_sec, width, height, status, is_required, enabled,"
            " sort_order, version, failure_reason, created_at, updated_at)"
            " VALUES (:id, :chapter_id, :title, :object_key, :file_name, 1048576,"
            " 'video/mp4', :duration_sec, :width, :height, :status, 0, :enabled, 1, 0,"
            " :failure_reason, :now, :now)"
        ),
        {
            "id": video_id,
            "chapter_id": chapter_id,
            "title": video_title,
            "object_key": f"raw/{video_id}.mp4",
            "file_name": f"{video_title}.mp4",
            "duration_sec": duration_sec if video_status == "READY" else None,
            "width": 1920 if video_status == "READY" else None,
            "height": 1080 if video_status == "READY" else None,
            "status": video_status,
            "enabled": int(video_enabled),
            "failure_reason": "元数据缺失" if video_status == "FAILED" else None,
            "now": now,
        },
    )
    db.commit()
    return {"chapterId": chapter_id, "videoId": video_id}


def move_course_status(
    db: Session,
    *,
    course_id: str,
    status: str,
    submitted_at: datetime | None = None,
    rejection_reason: str | None = None,
) -> None:
    """沿 canonical 状态机推进：DRAFT -> PENDING_REVIEW -> PUBLISHED/REJECTED -> OFFLINE。"""
    now = naive_now()
    submitted = submitted_at or now - timedelta(minutes=5)
    if status == "DRAFT":
        return
    db.execute(
        text(
            "UPDATE courses SET status='PENDING_REVIEW', cover_status='PLACEHOLDER',"
            " submitted_at=:submitted_at WHERE id=:course_id"
        ),
        {"course_id": course_id, "submitted_at": submitted},
    )
    db.commit()
    if status == "PENDING_REVIEW":
        return
    if status == "REJECTED":
        db.execute(
            text(
                "UPDATE courses SET status='REJECTED', reviewed_at=:reviewed_at,"
                " rejection_reason=:reason WHERE id=:course_id"
            ),
            {
                "course_id": course_id,
                "reviewed_at": now - timedelta(minutes=1),
                "reason": rejection_reason or "视频无法播放，请重新上传。",
            },
        )
        db.commit()
        return
    db.execute(
        text(
            "UPDATE courses SET status='PUBLISHED', reviewed_at=:reviewed_at,"
            " published_at=:published_at, approved_version=version WHERE id=:course_id"
        ),
        {
            "course_id": course_id,
            "reviewed_at": now - timedelta(minutes=1),
            "published_at": now - timedelta(seconds=30),
        },
    )
    db.commit()
    if status == "OFFLINE":
        db.execute(
            text("UPDATE courses SET status='OFFLINE' WHERE id=:course_id"),
            {"course_id": course_id},
        )
        db.commit()


def seed_learning_session(
    db: Session,
    *,
    user_id: str,
    course_id: str,
    video_id: str,
    expires_in: timedelta = timedelta(hours=1),
) -> str:
    session_id = str(uuid4())
    now = naive_now()
    db.execute(
        text(
            "INSERT INTO learning_sessions (id, user_id, course_id, session_key,"
            " current_video_id, status, superseded_by, started_at, last_activity_at,"
            " expires_at)"
            " VALUES (:id, :user_id, :course_id, :session_key, :video_id, 'ACTIVE', NULL,"
            " :started_at, :started_at, :expires_at)"
        ),
        {
            "id": session_id,
            "user_id": user_id,
            "course_id": course_id,
            "session_key": str(uuid4()),
            "video_id": video_id,
            "started_at": now,
            "expires_at": now + expires_in,
        },
    )
    db.commit()
    return session_id


def seed_course_learning_record(db: Session, *, user_id: str, course_id: str) -> str:
    record_id = str(uuid4())
    now = naive_now()
    db.execute(
        text(
            "INSERT INTO course_learning_records (id, user_id, course_id, status,"
            " started_at, last_learned_at, completed_at, version, created_at, updated_at)"
            " VALUES (:id, :user_id, :course_id, 'NOT_STARTED', NULL, NULL, NULL, 0,"
            " :now, :now)"
        ),
        {"id": record_id, "user_id": user_id, "course_id": course_id, "now": now},
    )
    db.commit()
    return record_id


def seed_video_progress(
    db: Session,
    *,
    user_id: str,
    course_id: str,
    video_id: str,
    status: str = "COMPLETED",
    duration_sec: int = 600,
    valid_watched_sec: int = 600,
) -> str:
    progress_id = str(uuid4())
    now = naive_now()
    db.execute(
        text(
            "INSERT INTO video_progress (id, user_id, course_id, video_id, position_sec,"
            " duration_sec, valid_watched_sec, status, completed_at, last_sequence,"
            " last_watched_at, version, created_at, updated_at)"
            " VALUES (:id, :user_id, :course_id, :video_id, :position_sec, :duration_sec,"
            " :valid_watched_sec, :status, :completed_at, 1, :now, 0, :now, :now)"
        ),
        {
            "id": progress_id,
            "user_id": user_id,
            "course_id": course_id,
            "video_id": video_id,
            "position_sec": duration_sec if status == "COMPLETED" else 0,
            "duration_sec": duration_sec,
            "valid_watched_sec": valid_watched_sec,
            "status": status,
            "completed_at": now if status == "COMPLETED" else None,
            "now": now,
        },
    )
    db.commit()
    return progress_id


def seed_rating(
    db: Session,
    *,
    course_id: str,
    user_id: str,
    rating: int = 5,
) -> str:
    rating_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO course_ratings (id, course_id, user_id, rating)"
            " VALUES (:id, :course_id, :user_id, :rating)"
        ),
        {
            "id": rating_id,
            "course_id": course_id,
            "user_id": user_id,
            "rating": rating,
        },
    )
    db.commit()
    return rating_id


def seed_comment(
    db: Session,
    *,
    course_id: str,
    user_id: str,
    content: str = "课程内容清楚",
    moderation_status: str = "VISIBLE",
) -> str:
    comment_id = str(uuid4())
    now = naive_now()
    db.execute(
        text(
            "INSERT INTO course_comments"
            " (id, course_id, user_id, parent_id, content, moderation_status,"
            "  moderation_version, version, created_at, updated_at)"
            " VALUES (:id, :course_id, :user_id, NULL, :content, :moderation_status, 0, 0,"
            " :now, :now)"
        ),
        {
            "id": comment_id,
            "course_id": course_id,
            "user_id": user_id,
            "content": content,
            "moderation_status": moderation_status,
            "now": now,
        },
    )
    db.commit()
    return comment_id


def seed_comment_reply(db: Session, *, comment_id: str, lecturer_id: str) -> str:
    reply_id = str(uuid4())
    now = naive_now()
    db.execute(
        text(
            "INSERT INTO course_comments"
            " (id, course_id, user_id, parent_id, content, moderation_status,"
            "  moderation_version, version, created_at, updated_at)"
            " SELECT :id, course_id, :lecturer_id, :comment_id, '感谢反馈。', 'VISIBLE', 0, 0,"
            "        :now, :now FROM course_comments WHERE id = :comment_id"
        ),
        {"id": reply_id, "comment_id": comment_id, "lecturer_id": lecturer_id, "now": now},
    )
    db.commit()
    return reply_id


def seed_learning_assist(
    db: Session,
    *,
    course_id: str,
    status: str = "READY",
    source_version: int = 1,
) -> None:
    ready_like = status in {"READY", "EMPTY"}
    db.execute(
        text(
            "INSERT INTO learning_assist_contents (course_id, status, summary,"
            " predefined_qa_json, source_version, generated_at, failure_reason, version,"
            " created_at, updated_at)"
            " VALUES (:course_id, :status, :summary, NULL, :source_version, :generated_at,"
            " :failure_reason, 0, :now, :now)"
        ),
        {
            "course_id": course_id,
            "status": status,
            "summary": "课程摘要" if status == "READY" else None,
            "source_version": source_version,
            "generated_at": naive_now() if ready_like else None,
            "failure_reason": "生成失败" if status == "FAILED" else None,
            "now": naive_now(),
        },
    )
    db.commit()


def seed_ai_question_log(db: Session, *, course_id: str, user_id: str) -> str:
    log_id = str(uuid4())
    db.execute(
        text(
            "INSERT INTO ai_question_logs (id, user_id, course_id, question, answer,"
            " citations_json, degraded, status, created_at)"
            " VALUES (:id, :user_id, :course_id, '示例问题', '示例回答', NULL, 0, 'SUCCESS',"
            " :now)"
        ),
        {"id": log_id, "user_id": user_id, "course_id": course_id, "now": naive_now()},
    )
    db.commit()
    return log_id


def seed_media_job(
    db: Session,
    *,
    course_id: str,
    job_type: str,
    video_id: str | None = None,
    status: str = "PENDING",
    content_version: int = 1,
) -> str:
    """按 ``media_jobs`` 作用域约束插入任务；``FAILED`` 等终态由数据库禁止复活。"""
    job_id = str(uuid4())
    if job_type in {"VIDEO_METADATA", "ASR"}:
        assert video_id is not None, f"{job_type} 任务必须绑定视频"
        job_course_id: str | None = None
        resource_id = video_id
    elif job_type == "COVER_EXTRACT":
        assert video_id is not None, "COVER_EXTRACT 任务必须绑定来源视频"
        job_course_id = course_id
        resource_id = course_id
    else:
        job_course_id = course_id
        resource_id = course_id
    now = naive_now()
    started = status in {"RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"}
    terminal = status in {"SUCCEEDED", "CANCELLED", "FAILED"}
    db.execute(
        text(
            "INSERT INTO media_jobs (id, type, course_id, video_id, resource_id,"
            " content_version, stage, status, attempt_count, max_attempts, available_at,"
            " last_error, started_at, finished_at, created_at, updated_at)"
            " VALUES (:id, :type, :course_id, :video_id, :resource_id, :content_version,"
            " NULL, :status, :attempt_count, 3, :available_at, NULL, :started_at,"
            " :finished_at, :now, :now)"
        ),
        {
            "id": job_id,
            "type": job_type,
            "course_id": job_course_id,
            "video_id": video_id,
            "resource_id": resource_id,
            "content_version": content_version,
            "status": status,
            "attempt_count": 1 if started else 0,
            "available_at": now,
            "started_at": now if started else None,
            "finished_at": now if terminal else None,
            "now": now,
        },
    )
    db.commit()
    return job_id


def course_version(db: Session, course_id: str) -> int:
    reload(db)
    row = db.execute(
        text("SELECT version FROM courses WHERE id = :course_id"), {"course_id": course_id}
    ).first()
    assert row is not None
    return int(row[0])


def reload(db: Session) -> None:
    """结束测试会话的 REPEATABLE READ 快照，使后续 SELECT 能看到请求进程写入的数据。"""
    db.rollback()


def table_count(db: Session, table: str, *, where: str = "", params: Any = None) -> int:
    assert table in CLEANUP_TABLES or table in LEARNING_TABLES, f"unknown table {table}"
    reload(db)
    statement = "SELECT COUNT(*) FROM " + table
    if where:
        statement = f"{statement} WHERE {where}"
    row = db.execute(text(statement), dict(params or {})).first()
    assert row is not None
    return int(row[0])


def learning_table_counts(db: Session) -> dict[str, int]:
    return {table: table_count(db, table) for table in LEARNING_TABLES}


def naive_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


# ---------------------------------------------------------------------------
# HTTP 助手
# ---------------------------------------------------------------------------


def create_course(
    actor: Actor,
    *,
    category_id: str,
    title: str = "示例课程",
    summary: str = "课程简介",
    sensitivity: str | None = None,
    lecturer_id: str | None = None,
    idempotency_key: str | None = "course-create-key",
    extra_headers: Mapping[str, str] | None = None,
) -> Response:
    body: dict[str, Any] = {"title": title, "categoryId": category_id, "summary": summary}
    if sensitivity is not None:
        body["sensitivity"] = sensitivity
    if lecturer_id is not None:
        body["lecturerId"] = lecturer_id
    headers = actor.headers(extra_headers)
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    return actor.client.post(COURSES_PATH, json=body, headers=headers)


def patch_course(actor: Actor, course_id: str, payload: Mapping[str, Any]) -> Response:
    return actor.client.patch(
        f"{COURSES_PATH}/{course_id}", json=dict(payload), headers=actor.headers()
    )


def get_course(actor: Actor, course_id: str) -> Response:
    return actor.client.get(f"{COURSES_PATH}/{course_id}")


def preview_course(actor: Actor, course_id: str) -> Response:
    return actor.client.get(f"{COURSES_PATH}/{course_id}/preview")


def list_courses(actor: Actor, params: Mapping[str, Any] | None = None) -> Response:
    return actor.client.get(COURSES_PATH, params=dict(params or {}))


def read_dashboard(actor: Actor) -> Response:
    return actor.client.get(DASHBOARD_PATH)


def assert_ok(response: Response, *, status_code: int = 200) -> Any:
    assert response.status_code == status_code, response.text
    payload = response.json()
    assert payload["code"] == "OK", payload
    assert payload["message"] == "success"
    assert payload["requestId"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"
    return payload["data"]


def assert_error(response: Response, status_code: int, code: str) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    payload = response.json()
    assert payload["code"] == code, payload
    assert payload["requestId"] == response.headers["x-request-id"]
    assert response.headers["cache-control"] == "no-store"
    return payload


def iter_keys(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, nested in value.items():
            yield key
            yield from iter_keys(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from iter_keys(nested)


def assert_no_percentage(value: Any) -> None:
    offenders = [
        key
        for key in set(iter_keys(value))
        if any(marker in key.lower() for marker in PERCENTAGE_KEY_MARKERS)
    ]
    assert not offenders, f"forbidden percentage-like keys: {sorted(offenders)}"


def sequence_hint(values: Sequence[str]) -> str:
    return ", ".join(values)
