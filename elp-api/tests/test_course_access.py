"""P0-04B 课程授权与数据库错误映射测试（API 设计 §3.1、§3.2、§5.3、§5.6、§5.7、§16、数据库触发器）。

覆盖两个层面：

1. ``app.services.course_access`` 纯逻辑：范围解析、能力标记、封面占位结构、学习辅助状态
   与 §16 错误映射表；
2. 真实 MariaDB 13.0.2 隔离库 ``elp_w3b_test`` 上的触发器 ``SIGNAL`` 与 CHECK 约束：
   通过共享写入口 ``app.services.courses.run_mapped_write`` 执行会被数据库拒绝的语句，
   断言映射结果与事务回滚，保证 P0-06A/P0-09B 复用同一口径。
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pymysql
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError as SQLAlchemyOperationalError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course
from app.models.role import Role
from app.models.user import User
from app.schemas.course import PLACEHOLDER_COVER_URL, CourseListQuery
from app.services.course_access import (
    ADMIN_EDITABLE_STATUSES,
    CONTENT_LOCKED_STATUSES,
    DB_SIGNAL_ERRORS,
    LECTURER_EDITABLE_STATUSES,
    CourseAccess,
    CourseFacts,
    assert_editable,
    capabilities,
    category_reference,
    cover_reference,
    extract_signal_code,
    learning_assist_status,
    load_visible_course,
    require_create_permission,
    require_dashboard_access,
    resolve_access,
    translate_db_error,
)
from app.services.courses import run_mapped_write
from app.services.session import AuthError, CurrentSession
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    MULTI_ROLE,
    course_version,
    isolated_database,
    isolated_engine,
    reload,
    seed_category,
    seed_course,
    seed_curriculum,
    seed_learning_assist,
    seed_learning_session,
    table_count,
    user_id_of,
)

# API §16 允许的业务码，映射表不得引入同义新码。
API_ERROR_CODES = {
    "VALIDATION_ERROR",
    "INVALID_REQUEST",
    "COURSE_NOT_FOUND",
    "FORBIDDEN",
    "VERSION_CONFLICT",
    "IDEMPOTENCY_CONFLICT",
    "COURSE_HAS_LEARNING_HISTORY",
    "COURSE_CONTENT_LOCKED",
    "INVALID_STATE_TRANSITION",
    "COURSE_NOT_READY",
    "AI_ASSISTANCE_DISABLED",
    "INTERNAL_ERROR",
    # 学习进度与测验域的 API §16 已定义码（触发表兜底映射需要）。
    "SEQUENCE_CONFLICT",
    "SESSION_SUPERSEDED",
    "QUIZ_SNAPSHOT_CONFLICT",
    "QUIZ_HAS_ACTIVE_ATTEMPTS",
    "QUIZ_ANSWER_INVALID",
    "QUIZ_SCORE_INVALID",
    "ATTEMPT_ALREADY_SUBMITTED",
    "ATTEMPT_ANSWERS_REQUIRED",
    "COURSE_NOT_PUBLISHED",
}


def signal_error(signal: str) -> SQLAlchemyOperationalError:
    """构造与 MariaDB ``SIGNAL SQLSTATE '45000'`` 完全同形的驱动异常。"""
    orig = pymysql.err.OperationalError(1644, signal, sqlstate="45000")
    return SQLAlchemyOperationalError("UPDATE courses SET ...", {}, orig)


def make_current(username: str, role_codes: tuple[str, ...]) -> CurrentSession:
    roles = [Role(id=f"role-{code}", code=code, name=code) for code in role_codes]
    user = User(
        id=f"user-{username}",
        username=username,
        password_hash="x",
        display_name=username,
        status="ENABLED",
        must_change_password=False,
        version=0,
    )
    user.roles = roles
    return CurrentSession(record=None, user=user, csrf_token="csrf")


def facts(**overrides: Any) -> CourseFacts:
    values: dict[str, Any] = {
        "id": "course-1",
        "lecturer_id": "user-course-lecturer-a",
        "status": "DRAFT",
        "sensitivity": "NORMAL",
        "version": 0,
        "cover_status": "PENDING",
        "published_at": None,
    }
    values.update(overrides)
    return CourseFacts(**values)


def access(scope: str = "own", *, user_id: str = "user-course-lecturer-a") -> CourseAccess:
    permissions = frozenset(
        {
            "profile:self",
            "course:create",
            "stats:own-courses",
            "quiz:manage:own",
            "course:manage:all" if scope == "all" else "course:manage:own",
        }
    )
    return CourseAccess(user_id=user_id, scope=scope, permissions=permissions)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 范围解析
# ---------------------------------------------------------------------------


def test_resolve_access_uses_role_permission_union() -> None:
    assert resolve_access(make_current(LECTURER_A, ("lecturer",))).scope == "own"
    assert resolve_access(make_current(ADMIN, ("admin",))).scope == "all"
    assert resolve_access(make_current(MULTI_ROLE, ("admin", "lecturer"))).scope == "all"


def test_resolve_access_rejects_accounts_without_management_permission() -> None:
    with pytest.raises(AuthError) as raised:
        resolve_access(make_current(EMPLOYEE, ("employee",)))
    assert (raised.value.status_code, raised.value.code) == (403, "FORBIDDEN")


def test_dashboard_requires_own_scope_only() -> None:
    """平台工作台 ``/admin/dashboard`` 属于 P0-18A，本卡不把管理员放进讲师工作台。"""
    assert require_dashboard_access(make_current(MULTI_ROLE, ("admin", "lecturer"))).scope == "own"
    with pytest.raises(AuthError) as raised:
        require_dashboard_access(make_current(ADMIN, ("admin",)))
    assert (raised.value.status_code, raised.value.code) == (403, "FORBIDDEN")


def test_create_permission_requires_course_create() -> None:
    assert require_create_permission(make_current(ADMIN, ("admin",))).can_create_courses is True
    with pytest.raises(AuthError) as raised:
        require_create_permission(make_current(EMPLOYEE, ("employee",)))
    assert (raised.value.status_code, raised.value.code) == (403, "FORBIDDEN")


# ---------------------------------------------------------------------------
# 状态权限与能力标记
# ---------------------------------------------------------------------------


def test_editable_status_sets_follow_the_contract() -> None:
    assert frozenset({"DRAFT", "REJECTED"}) == LECTURER_EDITABLE_STATUSES
    assert frozenset({"DRAFT", "REJECTED", "OFFLINE"}) == ADMIN_EDITABLE_STATUSES
    assert frozenset({"PENDING_REVIEW", "PUBLISHED"}) == CONTENT_LOCKED_STATUSES

    for status in ("DRAFT", "REJECTED"):
        assert_editable(access("own"), facts(status=status))
        assert_editable(access("all", user_id="user-course-admin"), facts(status=status))
    for status in ("PENDING_REVIEW", "PUBLISHED"):
        for actor in (access("own"), access("all", user_id="user-course-admin")):
            with pytest.raises(AuthError) as raised:
                assert_editable(actor, facts(status=status, version=7))
            error = raised.value
            assert (error.status_code, error.code) == (409, "COURSE_CONTENT_LOCKED")
            assert error.data == {"version": 7, "status": status}


def test_offline_course_is_locked_for_its_lecturer() -> None:
    with pytest.raises(AuthError) as raised:
        assert_editable(access("own"), facts(status="OFFLINE"))
    assert (raised.value.status_code, raised.value.code) == (403, "FORBIDDEN")


def test_foreign_course_is_hidden_from_management() -> None:
    with pytest.raises(AuthError) as raised:
        assert_editable(access("own"), facts(lecturer_id="someone-else", status="DRAFT"))
    assert (raised.value.status_code, raised.value.code) == (404, "COURSE_NOT_FOUND")


def test_capabilities_matrix() -> None:
    lecturer = access("own")
    admin = access("all", user_id="user-course-admin")
    expected: dict[str, dict[str, bool]] = {
        "DRAFT": {
            "canEdit": True,
            "canSubmit": True,
            "canPreview": True,
            "canViewStats": False,
            "canManageQuiz": True,
        },
        "PUBLISHED": {
            "canEdit": False,
            "canSubmit": False,
            "canPreview": True,
            "canViewStats": True,
            "canManageQuiz": True,
        },
        "OFFLINE": {
            "canEdit": False,
            "canSubmit": False,
            "canPreview": True,
            "canViewStats": True,
            "canManageQuiz": True,
        },
    }
    for status, want in expected.items():
        got = capabilities(
            lecturer,
            facts(status=status, published_at=None if status == "DRAFT" else _dt()),
        ).model_dump()
        assert got == want, status

    admin_offline = capabilities(
        admin, facts(status="OFFLINE", published_at=_dt(), lecturer_id="user-course-lecturer-a")
    )
    assert admin_offline.canEdit is True
    assert admin_offline.canSubmit is True
    assert admin_offline.canPreview is True


def test_capabilities_for_another_lecturers_course_are_empty() -> None:
    course = facts(lecturer_id="user-course-lecturer-b", status="DRAFT")
    flags = capabilities(access("own"), course)
    assert flags.canPreview is False
    assert flags.canEdit is False
    assert flags.canSubmit is False


# ---------------------------------------------------------------------------
# 封面占位与学习辅助派生
# ---------------------------------------------------------------------------


def test_cover_reference_uses_placeholder_until_p0_08c_signs_tokens() -> None:
    assert cover_reference(facts(cover_status="PENDING")).model_dump() == {
        "status": "PENDING",
        "url": PLACEHOLDER_COVER_URL,
    }
    assert cover_reference(facts(cover_status="PLACEHOLDER")).model_dump() == {
        "status": "PLACEHOLDER",
        "url": PLACEHOLDER_COVER_URL,
    }
    ready = cover_reference(facts(cover_status="READY"))
    assert ready.status == "READY"
    assert ready.url is None


def test_learning_assist_status_derivation() -> None:
    assert learning_assist_status("SENSITIVE", "READY") == "DISABLED"
    assert learning_assist_status("NORMAL", None) == "PENDING"
    assert learning_assist_status("NORMAL", "PROCESSING") == "PROCESSING"
    assert learning_assist_status("NORMAL", "READY") == "READY"
    assert learning_assist_status("NORMAL", "EMPTY") == "EMPTY"
    assert learning_assist_status("NORMAL", "FAILED") == "FAILED"
    assert learning_assist_status("NORMAL", "UNKNOWN") == "PENDING"


def test_category_reference_reads_parameterized_sql_columns() -> None:
    assert category_reference("cat-1", "技术基础", 1).model_dump() == {
        "id": "cat-1",
        "name": "技术基础",
        "enabled": True,
    }
    assert category_reference("cat-2", "停用分类", 0).enabled is False


def test_list_query_whitelist_and_range_validation() -> None:
    query = CourseListQuery(keyword="  安全  ", page=2, pageSize=50)
    assert query.keyword == "安全"
    assert query.pageSize == 50

    with pytest.raises(ValueError):
        CourseListQuery(page=0)
    with pytest.raises(ValueError):
        CourseListQuery(pageSize=101)
    with pytest.raises(ValueError):
        CourseListQuery(
            submittedFrom=_dt(hours=5),
            submittedTo=_dt(hours=1),
        )


def _dt(hours: int = 1) -> datetime:
    return datetime.now(UTC) + timedelta(hours=hours)


# ---------------------------------------------------------------------------
# §16 数据库 SIGNAL 映射
# ---------------------------------------------------------------------------


def test_signal_mapping_table_only_uses_documented_codes() -> None:
    assert {"COURSE_HAS_LEARNING_HISTORY", "COURSE_CONTENT_LOCKED"} <= set(DB_SIGNAL_ERRORS)
    for signal, (status, code) in DB_SIGNAL_ERRORS.items():
        assert code in API_ERROR_CODES, signal
        assert status in {400, 409, 422}, signal
    assert DB_SIGNAL_ERRORS["INVALID_COURSE_TRANSITION"] == (409, "INVALID_STATE_TRANSITION")
    assert DB_SIGNAL_ERRORS["INVALID_COURSE_STATUS"] == (409, "INVALID_STATE_TRANSITION")
    assert DB_SIGNAL_ERRORS["COURSE_VERSION_REQUIRED"] == (409, "VERSION_CONFLICT")
    assert DB_SIGNAL_ERRORS["COURSE_NOT_READY"] == (422, "COURSE_NOT_READY")


def test_translate_db_error_maps_signal_literals() -> None:
    mapped = translate_db_error(signal_error("COURSE_HAS_LEARNING_HISTORY"))
    assert mapped is not None
    assert (mapped.status_code, mapped.code) == (409, "COURSE_HAS_LEARNING_HISTORY")

    for signal, (status, code) in DB_SIGNAL_ERRORS.items():
        result = translate_db_error(signal_error(signal))
        assert result is not None, signal
        assert (result.status_code, result.code) == (status, code)

    assert extract_signal_code(signal_error("COURSE_CONTENT_LOCKED")) == "COURSE_CONTENT_LOCKED"
    assert translate_db_error(signal_error("SOMETHING_UNKNOWN")) is None


def test_sql_text_containing_token_is_not_mistaken_for_signal() -> None:
    """SQL 语句里出现同名占位文本不得被当成业务 SIGNAL，避免误映射掩盖真实故障。"""
    orig = pymysql.err.OperationalError(1054, "Unknown column 'x' in 'WHERE clause'")
    exc = SQLAlchemyOperationalError(
        "UPDATE courses SET title = 'COURSE_CONTENT_LOCKED' WHERE id = 1", {}, orig
    )
    assert translate_db_error(exc) is None
    assert extract_signal_code(exc) is None


def test_translate_db_error_does_not_invent_codes() -> None:
    unknown = SQLAlchemyOperationalError(
        "SELECT 1", {}, pymysql.err.OperationalError(1045, "Access denied", sqlstate="28000")
    )
    assert translate_db_error(unknown) is None
    assert extract_signal_code(unknown) is None


def test_learning_history_signal_is_mapped_end_to_end(db: Session) -> None:
    """真实触发器 SIGNAL -> 共享写入口 -> §16 业务错误，事务不留部分写入。"""
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id, status="PUBLISHED")
    seed_learning_session(
        db,
        user_id=user_id_of(db, EMPLOYEE),
        course_id=seeded["courseId"],
        video_id=seeded["videoId"],
    )
    before = course_version(db, seeded["courseId"])

    with pytest.raises(AuthError) as raised:
        run_mapped_write(
            db,
            "DELETE FROM course_chapters WHERE id = :chapter_id",
            {"chapter_id": seeded["chapterId"]},
        )
    error = raised.value
    assert (error.status_code, error.code) == (409, "COURSE_HAS_LEARNING_HISTORY")
    assert "SQL" not in error.message and "traceback" not in error.message.lower()
    db.rollback()
    assert course_version(db, seeded["courseId"]) == before
    assert table_count(db, "course_chapters") == 1


def test_content_lock_signal_is_mapped_end_to_end(db: Session) -> None:
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id, status="PUBLISHED")
    version = course_version(db, seeded["courseId"])

    with pytest.raises(AuthError) as raised:
        run_mapped_write(
            db,
            "UPDATE courses SET title = :title, version = version + 1 WHERE id = :course_id",
            {"title": "越权改名", "course_id": seeded["courseId"]},
        )
    assert (raised.value.status_code, raised.value.code) == (409, "COURSE_CONTENT_LOCKED")
    db.rollback()
    assert course_version(db, seeded["courseId"]) == version
    reload(db)
    title = db.execute(
        text("SELECT title FROM courses WHERE id = :course_id"), {"course_id": seeded["courseId"]}
    ).scalar()
    assert title == "示例课程"


def test_illegal_status_transition_signal_is_mapped_end_to_end(db: Session) -> None:
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id)

    with pytest.raises(AuthError) as raised:
        run_mapped_write(
            db,
            "UPDATE courses SET status = 'OFFLINE' WHERE id = :course_id",
            {"course_id": seeded["courseId"]},
        )
    assert (raised.value.status_code, raised.value.code) == (409, "INVALID_STATE_TRANSITION")
    db.rollback()
    assert course_version(db, seeded["courseId"]) == 0


def test_sensitive_ai_signal_is_mapped_end_to_end(db: Session) -> None:
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id)
    seed_learning_assist(db, course_id=seeded["courseId"], status="READY")

    with pytest.raises(AuthError) as raised:
        run_mapped_write(
            db,
            "UPDATE courses SET sensitivity = 'SENSITIVE', version = version + 1"
            " WHERE id = :course_id",
            {"course_id": seeded["courseId"]},
        )
    assert (raised.value.status_code, raised.value.code) == (409, "INVALID_STATE_TRANSITION")
    db.rollback()
    reload(db)
    assert db.execute(
        text("SELECT sensitivity FROM courses WHERE id=:id"), {"id": seeded["courseId"]}
    ).scalar() == "NORMAL"


def test_unknown_database_error_is_not_invented_as_business_code(db: Session) -> None:
    """未登记为业务 SIGNAL 的驱动错误继续抛出，由全局处理器回答 500，不伪造业务码。"""
    lecturer_id = user_id_of(db, LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_id, category_id=category_id)

    with pytest.raises(SQLAlchemyError) as raised:
        run_mapped_write(
            db,
            "UPDATE courses SET title = :title, version = version + 1 WHERE id = :course_id",
            {"title": "标" * 101, "course_id": seeded["courseId"]},
        )
    assert translate_db_error(raised.value) is None
    db.rollback()
    assert course_version(db, seeded["courseId"]) == 0


def test_load_visible_course_hides_foreign_non_public_courses(db: Session) -> None:
    lecturer_access = access("own", user_id=user_id_of(db, LECTURER_A))
    other_id = user_id_of(db, LECTURER_B)
    category_id = seed_category(db)
    hidden = seed_course(db, lecturer_id=other_id, category_id=category_id, title="他人草稿")
    published = seed_course(
        db, lecturer_id=other_id, category_id=category_id, title="他人已发布", status="PUBLISHED"
    )

    with pytest.raises(AuthError) as raised:
        load_visible_course(db, hidden["courseId"], lecturer_access)
    assert (raised.value.status_code, raised.value.code) == (404, "COURSE_NOT_FOUND")

    with pytest.raises(AuthError) as other:
        load_visible_course(db, published["courseId"], lecturer_access)
    assert (other.value.status_code, other.value.code) == (403, "FORBIDDEN")

    admin_access = access("all", user_id=user_id_of(db, ADMIN))
    assert load_visible_course(db, hidden["courseId"], admin_access).id == hidden["courseId"]


def test_load_visible_course_locks_the_row_for_update(db: Session) -> None:
    lecturer_access = access("own", user_id=user_id_of(db, LECTURER_A))
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=user_id_of(db, LECTURER_A), category_id=category_id, with_curriculum=True
    )
    seed_curriculum(db, course_id=seeded["courseId"], chapter_title="第二章", chapter_sort_order=2)

    course = load_visible_course(db, seeded["courseId"], lecturer_access, for_update=True)
    assert isinstance(course, Course)
    assert course.status == "DRAFT"
    db.rollback()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """一次性 MariaDB 13.0.2 隔离库夹具：只允许 ``elp_w3b_test``。"""
    with isolated_engine() as instance:
        yield instance


@pytest.fixture
def database(engine: Engine) -> Iterator[sessionmaker[Session]]:
    """每个测试前清库并重新播种角色与账号。"""
    with isolated_database(engine) as factory:
        yield factory


@pytest.fixture
def db(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as session:
        yield session
