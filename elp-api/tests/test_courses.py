"""P0-04B 课程管理后端契约测试（API 设计 §3.1、§3.2、§9.2～§9.4、§9.6、§16）。

运行在一次性 MariaDB 13.0.2 隔离库 ``elp_w3b_test``（见 ``test_courses_support``）：
状态机、内容锁、结构冻结与敏感课程 AI 写入拒绝都由真实数据库执行。覆盖范围：

- 五类角色（讲师本人/他人、纯管理员、管理员+讲师、员工）与未登录、CSRF、强制改密；
- 教学工作台只统计本人课程；管理列表筛选、分页与数量口径；
- 创建、编辑、详情、预览的归属与状态权限矩阵、乐观锁 ``version``；
- ``sensitivity`` 在全部响应中出现，敏感课程学习辅助派生 ``DISABLED`` 并清理生成内容；
- 预览不创建学习会话、不写进度、不计入学习统计；
- 所有响应都不含课程完成百分比。
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.models.user import User
from tests.test_courses_support import (
    ADMIN,
    DASHBOARD_PATH,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    MULTI_ROLE,
    ActorFactory,
    actor_factory,
    anonymous_client,
    assert_error,
    assert_no_percentage,
    assert_ok,
    build_application,
    course_version,
    create_course,
    get_course,
    isolated_database,
    isolated_engine,
    learning_table_counts,
    list_courses,
    naive_now,
    patch_course,
    preview_course,
    read_dashboard,
    reload,
    seed_ai_question_log,
    seed_category,
    seed_comment,
    seed_comment_reply,
    seed_course,
    seed_course_learning_record,
    seed_curriculum,
    seed_learning_assist,
    seed_learning_session,
    seed_media_job,
    seed_video_progress,
    table_count,
    user_id_of,
)

COURSE_ITEM_FIELDS = {
    "courseId",
    "courseTitle",
    "status",
    "sensitivity",
    "category",
    "lecturer",
    "cover",
    "validVideoCount",
    "completedVideoRecordCount",
    "learnerCount",
    "submittedAt",
    "reviewedAt",
    "rejectionReason",
    "version",
    "updatedAt",
    "capabilities",
}

DETAIL_FIELDS = {
    "id",
    "title",
    "categoryId",
    "category",
    "summary",
    "sensitivity",
    "lecturer",
    "status",
    "version",
    "rejectionReason",
    "cover",
    "chapters",
    "videos",
    "learningAssist",
    "quiz",
    "capabilities",
    "submittedAt",
    "reviewedAt",
    "createdAt",
    "updatedAt",
}

PREVIEW_FIELDS = {
    "id",
    "title",
    "summary",
    "categoryId",
    "category",
    "sensitivity",
    "status",
    "version",
    "lecturer",
    "cover",
    "chapters",
    "videos",
    "learningAssist",
    "auditRecords",
    "rejectionReason",
    "capabilities",
    "validVideoCount",
    "completedVideoRecordCount",
    "visibleToLearner",
    "submittedAt",
    "reviewedAt",
    "publishedAt",
}

PLACEHOLDER_URL = "/api/v1/files/course-covers/placeholder"


# ---------------------------------------------------------------------------
# 认证与模块权限
# ---------------------------------------------------------------------------


def test_management_endpoints_require_authentication(client: TestClient) -> None:
    assert_error(client.get(DASHBOARD_PATH), 401, "UNAUTHENTICATED")
    assert_error(client.get("/api/v1/management/courses"), 401, "UNAUTHENTICATED")
    assert_error(
        client.get("/api/v1/management/courses/00000000-0000-4000-8000-0000000000aa"),
        401,
        "UNAUTHENTICATED",
    )
    assert_error(
        client.post(
            "/api/v1/management/courses",
            json={
                "title": "示例课程",
                "categoryId": "00000000-0000-4000-8000-0000000000aa",
                "summary": "课程简介",
            },
        ),
        401,
        "UNAUTHENTICATED",
    )


def test_management_write_requires_csrf_token(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    response = lecturer.client.post(
        "/api/v1/management/courses",
        json={"title": "示例课程", "categoryId": category_id, "summary": "课程简介"},
        headers={"Idempotency-Key": "csrf-missing-key"},
    )
    assert_error(response, 403, "CSRF_TOKEN_MISSING")
    assert table_count(db, "courses") == 0
    assert table_count(db, "idempotency_keys") == 0


def test_employee_cannot_enter_course_management_module(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    category_id = seed_category(db)
    assert_error(read_dashboard(employee), 403, "FORBIDDEN")
    assert_error(list_courses(employee), 403, "FORBIDDEN")
    assert_error(create_course(employee, category_id=category_id), 403, "FORBIDDEN")
    seeded = seed_course(db, lecturer_id=user_id_of(db, LECTURER_A), category_id=category_id)
    assert_error(get_course(employee, seeded["courseId"]), 403, "FORBIDDEN")
    assert_error(preview_course(employee, seeded["courseId"]), 403, "FORBIDDEN")
    assert table_count(db, "courses") == 1


def test_pure_admin_uses_platform_dashboard_contract(actors: Any, db: Session) -> None:
    """纯管理员使用平台工作台，不能进入讲师本人工作台。"""
    admin = actors.login(ADMIN)
    assert_error(read_dashboard(admin), 403, "FORBIDDEN")
    response = admin.client.get("/api/v1/admin/dashboard")
    assert_ok(response)
    assert "pendingReviewCount" in response.json()["data"]["summary"]
    assert_ok(list_courses(admin))


def test_multi_role_user_gets_own_lecturer_dashboard(actors: Any, db: Session) -> None:
    boss = actors.login(MULTI_ROLE)
    category_id = seed_category(db)
    seed_course(db, lecturer_id=boss.user_id, category_id=category_id)
    other = seed_course(
        db, lecturer_id=user_id_of(db, LECTURER_A), category_id=category_id, title="他人课程"
    )
    data = assert_ok(read_dashboard(boss))
    assert data["summary"]["courseCount"] == 1
    assert [item["courseTitle"] for item in data["recentCourses"]] == ["示例课程"]
    assert_ok(list_courses(boss))
    assert data["summary"]["pendingReviewCount"] == 0
    assert other["status"] == "DRAFT"


def test_force_change_password_blocks_management(actors: Any, db: Session) -> None:
    employee_row = db.get(User, user_id_of(db, EMPLOYEE))
    assert employee_row is not None
    employee_row.must_change_password = True
    db.commit()

    employee = actors.login(EMPLOYEE)
    assert_error(read_dashboard(employee), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED")
    assert_error(list_courses(employee), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED")
    assert_error(
        create_course(employee, category_id=seed_category(db)),
        403,
        "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED",
    )


# ---------------------------------------------------------------------------
# §9.2 教学工作台
# ---------------------------------------------------------------------------


def test_dashboard_counts_only_own_courses(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    other_id = user_id_of(db, LECTURER_B)
    category_id = seed_category(db)
    own_titles = set()
    for status in ("DRAFT", "PENDING_REVIEW", "PUBLISHED", "REJECTED", "OFFLINE"):
        seed_course(
            db,
            lecturer_id=lecturer.user_id,
            category_id=category_id,
            status=status,
            title=f"本人{status}",
        )
        own_titles.add(f"本人{status}")
    for status in ("DRAFT", "PUBLISHED"):
        seed_course(
            db,
            lecturer_id=other_id,
            category_id=category_id,
            status=status,
            title=f"他人{status}",
        )

    data = assert_ok(read_dashboard(lecturer))
    assert data["summary"] == {
        "courseCount": 5,
        "draftCount": 1,
        "pendingReviewCount": 1,
        "publishedCount": 1,
        "rejectedCount": 1,
        "pendingReplyCount": 0,
    }
    assert {item["courseTitle"] for item in data["recentCourses"]} == own_titles
    assert_no_percentage(data)


def test_dashboard_pending_reply_counts_visible_unanswered_own_comments(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    own = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id, title="本人课程")
    other = seed_course(db, lecturer_id=user_id_of(db, LECTURER_B), category_id=category_id)

    seed_comment(db, course_id=own["courseId"], user_id=user_id_of(db, EMPLOYEE))
    seed_comment(db, course_id=own["courseId"], user_id=user_id_of(db, ADMIN))
    answered = seed_comment(db, course_id=own["courseId"], user_id=user_id_of(db, LECTURER_B))
    seed_comment_reply(db, comment_id=answered, lecturer_id=lecturer.user_id)
    seed_comment(
        db,
        course_id=own["courseId"],
        user_id=user_id_of(db, MULTI_ROLE),
        moderation_status="HIDDEN",
    )
    seed_comment(db, course_id=other["courseId"], user_id=user_id_of(db, EMPLOYEE))

    data = assert_ok(read_dashboard(lecturer))
    assert data["summary"]["pendingReplyCount"] == 2
    assert data["summary"]["courseCount"] == 1
    assert table_count(
        db,
        "course_comments",
        where="parent_id IS NULL",
    ) == 5


def test_dashboard_recent_courses_order_and_fields(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    now = naive_now()
    for index in range(6):
        seeded = seed_course(
            db,
            lecturer_id=lecturer.user_id,
            category_id=category_id,
            title=f"课程{index}",
        )
        db.execute(
            text("UPDATE courses SET updated_at = :moment WHERE id = :course_id"),
            {"moment": now + timedelta(minutes=index), "course_id": seeded["courseId"]},
        )
        db.commit()

    data = assert_ok(read_dashboard(lecturer))
    assert [item["courseTitle"] for item in data["recentCourses"]] == [
        "课程5",
        "课程4",
        "课程3",
        "课程2",
        "课程1",
    ]
    item = data["recentCourses"][0]
    assert set(item) == COURSE_ITEM_FIELDS
    assert item["sensitivity"] == "NORMAL"
    assert item["cover"] == {"status": "PENDING", "url": PLACEHOLDER_URL}
    assert item["validVideoCount"] == 0
    assert item["completedVideoRecordCount"] == 0
    assert item["learnerCount"] == 0
    assert item["submittedAt"] is None
    assert_no_percentage(data)


# ---------------------------------------------------------------------------
# §9.3 我的课程与全部课程
# ---------------------------------------------------------------------------


def test_lecturer_list_forces_own_scope_and_ignores_lecturer_id(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    other_id = user_id_of(db, LECTURER_B)
    category_id = seed_category(db)
    mine = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id, title="我的课程")
    seed_course(db, lecturer_id=other_id, category_id=category_id, title="他人课程")

    data = assert_ok(list_courses(lecturer, {"lecturerId": other_id, "keyword": "课程"}))
    assert data["total"] == 1
    assert [item["courseTitle"] for item in data["items"]] == ["我的课程"]
    assert data["items"][0]["courseId"] == mine["courseId"]
    assert_no_percentage(data)


def test_admin_list_filters_and_pagination(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    lecturer_b = user_id_of(db, LECTURER_B)
    enabled_category = seed_category(db, name="启用分类")
    other_category = seed_category(db, name="另一分类")
    for index in range(3):
        seed_course(
            db,
            lecturer_id=admin.user_id,
            category_id=enabled_category,
            title=f"筛选课程{index}",
        )
    seed_course(
        db,
        lecturer_id=lecturer_b,
        category_id=other_category,
        title="他人待审课程",
        status="PENDING_REVIEW",
        submitted_at=naive_now() - timedelta(days=2),
    )

    everything = assert_ok(list_courses(admin))
    assert everything["total"] == 4
    assert everything["page"] == 1
    assert everything["pageSize"] == 20
    assert everything["totalPages"] == 1

    by_lecturer = assert_ok(list_courses(admin, {"lecturerId": lecturer_b}))
    assert [item["courseTitle"] for item in by_lecturer["items"]] == ["他人待审课程"]

    by_category = assert_ok(list_courses(admin, {"categoryId": other_category}))
    assert by_category["total"] == 1

    by_status = assert_ok(list_courses(admin, {"status": "DRAFT"}))
    assert by_status["total"] == 3

    by_keyword = assert_ok(list_courses(admin, {"keyword": "  筛选课程1  "}))
    assert by_keyword["total"] == 1

    window = assert_ok(
        list_courses(
            admin,
            {
                "submittedFrom": (naive_now() - timedelta(days=3)).isoformat(),
                "submittedTo": (naive_now() - timedelta(days=1)).isoformat(),
            },
        )
    )
    assert [item["courseTitle"] for item in window["items"]] == ["他人待审课程"]
    assert window["items"][0]["submittedAt"] is not None

    page_two = assert_ok(list_courses(admin, {"page": 2, "pageSize": 2}))
    assert page_two["totalPages"] == 2
    assert len(page_two["items"]) == 2
    beyond = assert_ok(list_courses(admin, {"page": 3, "pageSize": 2}))
    assert beyond["items"] == [] and beyond["total"] == 4

    empty = assert_ok(list_courses(admin, {"keyword": "不存在的课程名"}))
    assert empty == {"items": [], "total": 0, "page": 1, "pageSize": 20, "totalPages": 0}


def test_list_escapes_keyword_wildcards(actors: Any, db: Any) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id, title="课程_100%")
    seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id, title="课程x100y")

    data = assert_ok(list_courses(lecturer, {"keyword": "_100%"}))
    assert data["total"] == 1
    assert data["items"][0]["courseTitle"] == "课程_100%"


def test_list_rejects_unknown_filter_values(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seed_category(db)
    for params in (
        {"status": "NOT_A_STATUS"},
        {"page": 0},
        {"pageSize": 101},
        {"submittedFrom": "not-a-date"},
    ):
        response = list_courses(lecturer, params)
        assert response.status_code == 400, params
        assert response.json()["code"] == "VALIDATION_ERROR", params

    inverted = list_courses(
        lecturer,
        {
            "submittedFrom": naive_now().isoformat(),
            "submittedTo": (naive_now() - timedelta(days=1)).isoformat(),
        },
    )
    assert_error(inverted, 400, "VALIDATION_ERROR")


def test_list_reports_counts_not_percentages(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    employee_id = user_id_of(db, EMPLOYEE)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="PUBLISHED"
    )
    course_id = seeded["courseId"]
    seed_video_progress(db, user_id=employee_id, course_id=course_id, video_id=seeded["videoId"])
    seed_video_progress(
        db,
        user_id=user_id_of(db, ADMIN),
        course_id=course_id,
        video_id=seeded["videoId"],
        status="IN_PROGRESS",
        valid_watched_sec=120,
    )
    seed_learning_session(
        db, user_id=employee_id, course_id=course_id, video_id=seeded["videoId"]
    )

    item = assert_ok(list_courses(lecturer))["items"][0]
    assert item["validVideoCount"] == 1
    assert item["completedVideoRecordCount"] == 1
    assert item["learnerCount"] == 1
    assert item["status"] == "PUBLISHED"
    assert item["category"]["enabled"] is True
    assert item["capabilities"] == {
        "canEdit": False,
        "canSubmit": False,
        "canPreview": True,
        "canViewStats": True,
        "canManageQuiz": True,
    }
    assert_no_percentage(item)


# ---------------------------------------------------------------------------
# §9.4 创建课程
# ---------------------------------------------------------------------------


def test_lecturer_creates_draft_with_server_side_defaults(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    data = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title=" 新建课程 ",
            summary="课程简介",
            idempotency_key="create-defaults",
        ),
        status_code=201,
    )
    assert set(data) == DETAIL_FIELDS
    assert data["status"] == "DRAFT"
    assert data["version"] == 0
    assert data["sensitivity"] == "NORMAL"
    assert data["lecturer"]["id"] == lecturer.user_id
    assert data["categoryId"] == category_id
    assert data["title"] == "新建课程"
    assert data["cover"] == {"status": "PENDING", "url": PLACEHOLDER_URL}
    assert data["chapters"] == []
    assert data["videos"] == []
    assert data["learningAssist"] == {"status": "PENDING"}
    assert data["quiz"] is None
    assert data["submittedAt"] is None
    assert data["reviewedAt"] is None
    assert data["capabilities"] == {
        "canEdit": True,
        "canSubmit": True,
        "canPreview": True,
        "canViewStats": False,
        "canManageQuiz": True,
    }
    assert_no_percentage(data)

    reload(db)
    row = db.execute(
        text(
            "SELECT status, version, cover_status, cover_object_key, approved_version,"
            " submitted_at, reviewed_at, rejection_reason, published_at, lecturer_id,"
            " sensitivity FROM courses WHERE id = :course_id"
        ),
        {"course_id": data["id"]},
    ).first()
    assert row is not None
    assert tuple(row) == (
        "DRAFT",
        0,
        "PENDING",
        None,
        None,
        None,
        None,
        None,
        None,
        lecturer.user_id,
        "NORMAL",
    )
    assert table_count(db, "course_audit_records") == 0
    assert (
        table_count(
            db,
            "operation_logs",
            where="target_id = :course_id AND action = :action",
            params={"course_id": data["id"], "action": "COURSE_CREATE"},
        )
        == 1
    )


def test_create_validates_title_summary_and_sensitivity(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    cases = (
        {"title": "", "summary": "课程简介"},
        {"title": " " * 5, "summary": "课程简介"},
        {"title": "标" * 101, "summary": "课程简介"},
        {"title": "示例课程", "summary": ""},
        {"title": "示例课程", "summary": " " * 4},
        {"title": "示例课程", "summary": "简" * 5001},
    )
    for index, body in enumerate(cases):
        response = create_course(
            lecturer,
            category_id=category_id,
            title=body["title"],
            summary=body["summary"],
            idempotency_key=f"invalid-body-{index}",
        )
        assert response.status_code == 400, body
        payload = response.json()
        assert payload["code"] == "VALIDATION_ERROR", payload
        assert payload["errors"], payload
        assert {item["field"] for item in payload["errors"]} <= {"title", "summary"}
    assert table_count(db, "courses") == 0
    assert table_count(db, "idempotency_keys") == 0

    invalid_sensitivity = lecturer.client.post(
        "/api/v1/management/courses",
        json={
            "title": "示例课程",
            "categoryId": category_id,
            "summary": "课程简介",
            "sensitivity": "CONFIDENTIAL",
        },
        headers=lecturer.headers({"Idempotency-Key": "bad-sensitivity"}),
    )
    assert_error(invalid_sensitivity, 400, "VALIDATION_ERROR")
    assert table_count(db, "courses") == 0


def test_create_requires_existing_enabled_category(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    disabled = seed_category(db, name="停用分类", enabled=False)
    missing = "00000000-0000-4000-8000-0000000000fe"

    disabled_response = create_course(
        lecturer, category_id=disabled, idempotency_key="disabled-category"
    )
    assert_error(disabled_response, 400, "VALIDATION_ERROR")
    assert [item["field"] for item in disabled_response.json()["errors"] or []] == ["categoryId"]

    missing_response = create_course(lecturer, category_id=missing, idempotency_key="missing-cat")
    assert_error(missing_response, 400, "VALIDATION_ERROR")
    assert table_count(db, "courses") == 0


def test_sensitivity_returned_by_every_course_response(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    created = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="敏感课程",
            sensitivity="SENSITIVE",
            idempotency_key="sensitive-create",
        ),
        status_code=201,
    )
    assert created["sensitivity"] == "SENSITIVE"
    assert created["learningAssist"] == {"status": "DISABLED"}

    course_id = created["id"]
    assert get_course(lecturer, course_id).json()["data"]["sensitivity"] == "SENSITIVE"
    assert preview_course(lecturer, course_id).json()["data"]["sensitivity"] == "SENSITIVE"
    assert list_courses(lecturer).json()["data"]["items"][0]["sensitivity"] == "SENSITIVE"
    assert read_dashboard(lecturer).json()["data"]["recentCourses"][0]["sensitivity"] == "SENSITIVE"
    assert (
        patch_course(lecturer, course_id, {"title": "敏感改名", "version": 0}).json()["data"][
            "sensitivity"
        ]
        == "SENSITIVE"
    )


def test_admin_creates_course_for_assigned_lecturer(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    lecturer_b = user_id_of(db, LECTURER_B)
    employee = user_id_of(db, EMPLOYEE)
    category_id = seed_category(db)

    created = assert_ok(
        create_course(
            admin,
            category_id=category_id,
            title="代建课程",
            lecturer_id=lecturer_b,
            idempotency_key="admin-create-assign",
        ),
        status_code=201,
    )
    assert created["lecturer"]["id"] == lecturer_b
    assert created["capabilities"]["canEdit"] is True

    missing_assignee = create_course(admin, category_id=category_id, idempotency_key="no-assignee")
    assert_error(missing_assignee, 400, "VALIDATION_ERROR")
    assert [item["field"] for item in missing_assignee.json()["errors"] or []] == ["lecturerId"]

    for index, target in enumerate((employee, "00000000-0000-4000-8000-0000000000ee")):
        denied = create_course(
            admin,
            category_id=category_id,
            lecturer_id=target,
            idempotency_key=f"bad-assignee-{index}",
        )
        assert_error(denied, 400, "VALIDATION_ERROR")
    assert table_count(db, "courses") == 1


def test_lecturer_create_ignores_client_lecturer_id(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    created = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            lecturer_id=user_id_of(db, LECTURER_B),
            idempotency_key="lecturer-ignores-assignee",
        ),
        status_code=201,
    )
    assert created["lecturer"]["id"] == lecturer.user_id


# ---------------------------------------------------------------------------
# §9.4 详情与编辑
# ---------------------------------------------------------------------------


def test_detail_returns_full_edit_model(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        title="待完善课程",
        video_status="PROCESSING",
        with_curriculum=True,
    )

    data = assert_ok(get_course(lecturer, seeded["courseId"]))
    assert set(data) == DETAIL_FIELDS
    assert data["status"] == "DRAFT"
    assert data["rejectionReason"] is None
    assert data["category"] == {"id": category_id, "name": "技术基础", "enabled": True}
    assert data["chapters"][0]["enabled"] is True
    assert data["videos"][0]["status"] == "PROCESSING"
    assert data["videos"][0]["durationSec"] is None
    assert data["videos"][0]["width"] is None
    assert data["videos"][0]["fileName"].endswith(".mp4")
    assert data["capabilities"]["canEdit"] is True
    assert_no_percentage(data)


def test_detail_shows_rejection_reason_for_rejected_course(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="REJECTED"
    )

    data = assert_ok(get_course(lecturer, seeded["courseId"]))
    assert data["status"] == "REJECTED"
    assert data["rejectionReason"] == "视频无法播放，请重新上传。"
    assert data["capabilities"] == {
        "canEdit": True,
        "canSubmit": True,
        "canPreview": True,
        "canViewStats": False,
        "canManageQuiz": True,
    }


def test_detail_hides_other_lecturers_courses(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    other_id = user_id_of(db, LECTURER_B)
    category_id = seed_category(db)
    hidden = seed_course(db, lecturer_id=other_id, category_id=category_id, title="他人草稿")
    published = seed_course(
        db, lecturer_id=other_id, category_id=category_id, title="他人已发布", status="PUBLISHED"
    )

    assert_error(get_course(lecturer, hidden["courseId"]), 404, "COURSE_NOT_FOUND")
    assert_error(preview_course(lecturer, hidden["courseId"]), 404, "COURSE_NOT_FOUND")
    assert_error(get_course(lecturer, published["courseId"]), 403, "FORBIDDEN")
    assert_error(
        patch_course(lecturer, published["courseId"], {"title": "越权改名", "version": 0}),
        403,
        "FORBIDDEN",
    )
    assert table_count(db, "operation_logs") == 0
    assert_error(
        get_course(lecturer, "00000000-0000-4000-8000-0000000000dd"), 404, "COURSE_NOT_FOUND"
    )

    employee = actors.login(EMPLOYEE)
    assert_error(get_course(employee, published["courseId"]), 403, "FORBIDDEN")
    assert_error(preview_course(employee, published["courseId"]), 403, "FORBIDDEN")

    admin = actors.login(ADMIN)
    assert_ok(get_course(admin, hidden["courseId"]))
    assert_ok(preview_course(admin, published["courseId"]))


def test_patch_status_matrix(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    category_id = seed_category(db)
    other_category = seed_category(db, name="另一分类")

    expectations = {
        "DRAFT": {lecturer.username: (200, None), admin.username: (200, None)},
        "REJECTED": {lecturer.username: (200, None), admin.username: (200, None)},
        "PENDING_REVIEW": {
            lecturer.username: (409, "COURSE_CONTENT_LOCKED"),
            admin.username: (409, "COURSE_CONTENT_LOCKED"),
        },
        "PUBLISHED": {
            lecturer.username: (409, "COURSE_CONTENT_LOCKED"),
            admin.username: (409, "COURSE_CONTENT_LOCKED"),
        },
        "OFFLINE": {lecturer.username: (403, None), admin.username: (200, None)},
    }
    for status, cases in expectations.items():
        seeded = seed_course(
            db,
            lecturer_id=lecturer.user_id,
            category_id=category_id,
            status=status,
            title=f"{status}课程",
        )
        course_id = seeded["courseId"]
        for username, (expected_status, expected_code) in cases.items():
            version = course_version(db, course_id)
            actor = lecturer if username == lecturer.username else admin
            response = patch_course(
                actor,
                course_id,
                {
                    "title": f"{status}改名{username}",
                    "categoryId": other_category,
                    "version": version,
                },
            )
            if expected_status == 200:
                data = assert_ok(response)
                assert data["title"] == f"{status}改名{username}"
                assert data["version"] == version + 1
                assert data["categoryId"] == other_category
            else:
                payload = assert_error(response, expected_status, expected_code or "FORBIDDEN")
                if expected_code == "COURSE_CONTENT_LOCKED":
                    assert payload["data"] == {"version": version, "status": status}
                assert course_version(db, course_id) == version


def test_patch_requires_current_version(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id)
    course_id = seeded["courseId"]
    # 章节/视频变更由数据库触发器递增父课程 version，编辑必须使用最新版本。
    seed_curriculum(db, course_id=course_id, chapter_title="第二章", chapter_sort_order=2)
    current = course_version(db, course_id)
    assert current == 2

    stale = patch_course(lecturer, course_id, {"title": "过期改名", "version": current - 1})
    payload = assert_error(stale, 409, "VERSION_CONFLICT")
    assert payload["data"]["version"] == current
    assert course_version(db, course_id) == current

    fresh = assert_ok(patch_course(lecturer, course_id, {"title": "最新改名", "version": current}))
    assert fresh["version"] == current + 1
    assert course_version(db, course_id) == current + 1


def test_course_title_update_reschedules_learning_assist(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        with_curriculum=True,
    )
    course_id = seeded["courseId"]
    before = course_version(db, course_id)
    seed_learning_assist(db, course_id=course_id, status="READY", source_version=before)
    old_job_id = seed_media_job(
        db,
        course_id=course_id,
        job_type="LEARNING_ASSIST",
        status="PENDING",
        content_version=before,
    )

    data = assert_ok(patch_course(lecturer, course_id, {"title": "课程新标题", "version": before}))
    reload(db)
    rows = db.execute(
        text(
            "SELECT id, status, content_version FROM media_jobs"
            " WHERE course_id = :course_id AND type = 'LEARNING_ASSIST' ORDER BY created_at"
        ),
        {"course_id": course_id},
    ).all()
    assert data["version"] == before + 1
    assert rows[0][0] == old_job_id
    assert rows[0][1] == "CANCELLED"
    assert rows[1][1] == "PENDING"
    assert rows[1][2] == data["version"]
    content = db.execute(
        text(
            "SELECT status, source_version, summary FROM learning_assist_contents"
            " WHERE course_id = :course_id"
        ),
        {"course_id": course_id},
    ).one()
    assert content[0] == "PENDING"
    assert content[1] == data["version"]
    assert content[2] is None


def test_reads_do_not_advance_version_and_stale_followup_patch_conflicts(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    created = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="版本时序课程",
            summary="课程简介",
            idempotency_key="stale-after-reads",
        ),
        status_code=201,
    )
    course_id = str(created["id"])

    assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="版本时序课程",
            summary="课程简介",
            idempotency_key="stale-after-reads",
        ),
        status_code=201,
    )
    assert_ok(get_course(lecturer, course_id))
    assert_ok(preview_course(lecturer, course_id))
    assert course_version(db, course_id) == 0

    updated = assert_ok(patch_course(lecturer, course_id, {"title": "首次改名", "version": 0}))
    assert updated["version"] == 1
    assert course_version(db, course_id) == 1

    payload = assert_error(
        patch_course(lecturer, course_id, {"title": "过期改名", "version": 0}),
        409,
        "VERSION_CONFLICT",
    )
    assert payload["data"] == {"version": 1, "status": "DRAFT"}
    assert course_version(db, course_id) == 1


def test_patch_without_content_change_keeps_version(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id)
    version = course_version(db, seeded["courseId"])

    data = assert_ok(
        patch_course(
            lecturer,
            seeded["courseId"],
            {
                "title": "示例课程",
                "summary": "课程简介",
                "categoryId": category_id,
                "sensitivity": "NORMAL",
                "version": version,
            },
        )
    )
    assert data["version"] == version
    assert table_count(db, "operation_logs") == 0


def test_admin_patch_offline_writes_immutable_audit_record(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="OFFLINE"
    )
    version = course_version(db, seeded["courseId"])

    data = assert_ok(
        patch_course(admin, seeded["courseId"], {"title": "下架后修改", "version": version})
    )
    assert data["status"] == "OFFLINE"
    assert data["version"] == version + 1

    reload(db)
    row = db.execute(
        text(
            "SELECT action, from_status, to_status, course_version, operator_id, reason"
            " FROM course_audit_records WHERE course_id = :course_id"
        ),
        {"course_id": seeded["courseId"]},
    ).first()
    assert row is not None
    assert tuple(row) == ("EDIT", "OFFLINE", "OFFLINE", version + 1, admin.user_id, None)
    assert (
        table_count(
            db,
            "operation_logs",
            where="action = :action",
            params={"action": "COURSE_UPDATE"},
        )
        == 1
    )


def test_lecturer_patch_does_not_write_audit_record(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id)
    version = course_version(db, seeded["courseId"])

    assert_ok(patch_course(lecturer, seeded["courseId"], {"title": "草稿改名", "version": version}))
    assert table_count(db, "course_audit_records") == 0
    assert (
        table_count(
            db,
            "operation_logs",
            where="action = :action",
            params={"action": "COURSE_UPDATE"},
        )
        == 1
    )


def test_admin_can_reassign_lecturer(actors: Any, db: Session) -> None:
    admin = actors.login(ADMIN)
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = user_id_of(db, LECTURER_B)
    employee_id = user_id_of(db, EMPLOYEE)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer_a.user_id, category_id=category_id)
    version = course_version(db, seeded["courseId"])

    data = assert_ok(
        patch_course(admin, seeded["courseId"], {"lecturerId": lecturer_b, "version": version})
    )
    assert data["lecturer"]["id"] == lecturer_b
    assert data["version"] == version + 1

    invalid = patch_course(
        admin, seeded["courseId"], {"lecturerId": employee_id, "version": version + 1}
    )
    assert_error(invalid, 400, "VALIDATION_ERROR")

    # 改派后原讲师不再可见该课程，新讲师传入的 lecturerId 被服务端忽略。
    assert_error(get_course(lecturer_a, seeded["courseId"]), 404, "COURSE_NOT_FOUND")
    new_owner = actors.login(LECTURER_B)
    ignored = patch_course(
        new_owner, seeded["courseId"], {"lecturerId": lecturer_a.user_id, "version": version + 1}
    )
    assert assert_ok(ignored)["lecturer"]["id"] == lecturer_b


def test_patch_allows_disabled_category_only_when_unchanged(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    disabled = seed_category(db, name="停用分类", enabled=False)
    seeded = seed_course(db, lecturer_id=lecturer.user_id, category_id=disabled)
    course_id = seeded["courseId"]
    version = course_version(db, course_id)

    data = assert_ok(
        patch_course(lecturer, course_id, {"title": "保留停用分类", "version": version})
    )
    assert data["categoryId"] == disabled
    assert data["category"]["enabled"] is False

    keeping = patch_course(
        lecturer,
        course_id,
        {"categoryId": disabled, "title": "再次改名", "version": data["version"]},
    )
    assert_ok(keeping)

    other_disabled = seed_category(db, name="另一个停用分类", enabled=False)
    denied = patch_course(
        lecturer,
        course_id,
        {"categoryId": other_disabled, "version": course_version(db, course_id)},
    )
    assert_error(denied, 400, "VALIDATION_ERROR")
    assert [item["field"] for item in denied.json()["errors"] or []] == ["categoryId"]

    unknown = patch_course(
        lecturer, course_id, {"categoryId": "00000000-0000-4000-8000-0000000000fd"}
    )
    assert_error(unknown, 400, "VALIDATION_ERROR")


def test_switching_to_sensitive_cancels_jobs_and_purges_generated_content(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    employee_id = user_id_of(db, EMPLOYEE)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id)
    course_id = seeded["courseId"]
    curriculum = seed_curriculum(db, course_id=course_id)
    seed_learning_assist(db, course_id=course_id, status="READY")
    seed_ai_question_log(db, course_id=course_id, user_id=employee_id)
    assist_job = seed_media_job(db, course_id=course_id, job_type="LEARNING_ASSIST")
    asr_job = seed_media_job(
        db, course_id=course_id, job_type="ASR", video_id=curriculum["videoId"]
    )
    metadata_job = seed_media_job(
        db, course_id=course_id, job_type="VIDEO_METADATA", video_id=curriculum["videoId"]
    )
    version = course_version(db, course_id)

    data = assert_ok(
        patch_course(lecturer, course_id, {"sensitivity": "SENSITIVE", "version": version})
    )
    assert data["sensitivity"] == "SENSITIVE"
    assert data["learningAssist"] == {"status": "DISABLED"}

    reload(db)
    statuses = {
        job_id: str(
            db.execute(
                text("SELECT status FROM media_jobs WHERE id = :job_id"), {"job_id": job_id}
            ).scalar()
        )
        for job_id in (assist_job, asr_job, metadata_job)
    }
    assert statuses[assist_job] == "CANCELLED"
    assert statuses[asr_job] == "CANCELLED"
    assert statuses[metadata_job] == "PENDING"
    assert table_count(db, "learning_assist_contents") == 0
    assert table_count(db, "ai_question_logs") == 0
    cleanup_detail = db.execute(
        text(
            "SELECT detail_json FROM operation_logs"
            " WHERE action = 'COURSE_SENSITIVE_CLEANUP' AND target_id = :course_id"
        ),
        {"course_id": course_id},
    ).scalar_one()
    cleanup_keys = set(json.loads(str(cleanup_detail))["derivedObjectKeys"])
    assert f"derived/{course_id}/{curriculum['videoId']}/transcript.json" in cleanup_keys
    assert f"derived/{course_id}/summary.json" in cleanup_keys

    restored = assert_ok(
        patch_course(lecturer, course_id, {"sensitivity": "NORMAL", "version": data["version"]})
    )
    assert restored["learningAssist"] == {"status": "PENDING"}
    assert restored["sensitivity"] == "NORMAL"
    reload(db)
    latest_asr = db.execute(
        text(
            "SELECT status FROM media_jobs WHERE video_id=:video_id AND type='ASR'"
            " ORDER BY created_at DESC, id DESC LIMIT 1"
        ),
        {"video_id": curriculum["videoId"]},
    ).scalar_one()
    latest_assist = db.execute(
        text(
            "SELECT status, content_version FROM media_jobs"
            " WHERE course_id=:course_id AND type='LEARNING_ASSIST'"
            " ORDER BY created_at DESC, id DESC LIMIT 1"
        ),
        {"course_id": course_id},
    ).one()
    assert latest_asr == "PENDING"
    assert tuple(latest_assist) == ("PENDING", restored["version"])


def test_sensitive_course_blocks_ai_writes_at_database_level(db: Session, actors: Any) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, sensitivity="SENSITIVE"
    )

    with pytest.raises(Exception) as raised:
        db.execute(
            text(
                "INSERT INTO learning_assist_contents (course_id, status, summary,"
                " source_version, version, created_at, updated_at)"
                " VALUES (:course_id, 'READY', '摘要', 1, 0, UTC_TIMESTAMP(6), UTC_TIMESTAMP(6))"
            ),
            {"course_id": seeded["courseId"]},
        )
        db.commit()
    assert "SENSITIVE_AI_FORBIDDEN" in str(raised.value)
    db.rollback()
    assert table_count(db, "learning_assist_contents") == 0
    assert seeded["sensitivity"] == "SENSITIVE"


def test_learning_history_freezes_structure_but_not_course_metadata(
    actors: Any, db: Session
) -> None:
    """已有学习记录只冻结章节/视频结构，课程标题等作者内容仍按状态权限可改。"""
    lecturer = actors.login(LECTURER_A)
    employee_id = user_id_of(db, EMPLOYEE)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="REJECTED"
    )
    course_id = seeded["courseId"]
    seed_course_learning_record(db, user_id=employee_id, course_id=course_id)
    version = course_version(db, course_id)

    data = assert_ok(patch_course(lecturer, course_id, {"title": "仍可改标题", "version": version}))
    assert data["title"] == "仍可改标题"
    assert data["version"] == version + 1

    with pytest.raises(Exception) as raised:
        db.execute(
            text("DELETE FROM course_chapters WHERE id = :chapter_id"),
            {"chapter_id": seeded["chapterId"]},
        )
        db.commit()
    assert "COURSE_HAS_LEARNING_HISTORY" in str(raised.value)
    db.rollback()


# ---------------------------------------------------------------------------
# §9.6 课程预览
# ---------------------------------------------------------------------------


def test_preview_returns_catalog_and_does_not_touch_learning_data(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="PUBLISHED"
    )
    seed_media_job(db, course_id=seeded["courseId"], job_type="LEARNING_ASSIST")
    before_learning = learning_table_counts(db)
    before_logs = table_count(db, "operation_logs")
    before_sessions = table_count(db, "sessions")

    data = assert_ok(preview_course(lecturer, seeded["courseId"]))
    assert set(data) == PREVIEW_FIELDS
    assert data["status"] == "PUBLISHED"
    assert data["sensitivity"] == "NORMAL"
    assert data["visibleToLearner"] is True
    assert data["cover"] == {"status": "PLACEHOLDER", "url": PLACEHOLDER_URL}
    assert data["chapters"][0]["title"] == "第一章"
    assert data["videos"][0]["status"] == "READY"
    assert data["videos"][0]["durationSec"] == 600
    assert data["learningAssist"] == {"status": "PENDING"}
    assert data["auditRecords"] == []
    assert data["validVideoCount"] == 1
    assert data["completedVideoRecordCount"] == 0
    assert data["capabilities"] == {
        "canEdit": False,
        "canSubmit": False,
        "canPreview": True,
        "canViewStats": True,
        "canManageQuiz": True,
    }
    assert_no_percentage(data)

    assert learning_table_counts(db) == before_learning
    assert table_count(db, "operation_logs") == before_logs
    assert table_count(db, "sessions") == before_sessions
    assert table_count(db, "media_jobs") == 1


def test_preview_shows_rejection_and_audit_history(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    admin_id = user_id_of(db, ADMIN)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="REJECTED"
    )
    version = course_version(db, seeded["courseId"])
    db.execute(
        text(
            "INSERT INTO course_audit_records (id, course_id, operator_id, action,"
            " from_status, to_status, reason, course_version, request_id, created_at)"
            " VALUES (:id, :course_id, :operator_id, 'REJECT', 'PENDING_REVIEW', 'REJECTED',"
            " '视频无法播放', :version, 'req-preview', UTC_TIMESTAMP(6))"
        ),
        {
            "id": "00000000-0000-4000-8000-0000000000aa",
            "course_id": seeded["courseId"],
            "operator_id": admin_id,
            "version": version,
        },
    )
    db.commit()

    data = assert_ok(preview_course(lecturer, seeded["courseId"]))
    assert data["rejectionReason"] == "视频无法播放，请重新上传。"
    record = data["auditRecords"][0]
    assert record["action"] == "REJECT"
    assert record["fromStatus"] == "PENDING_REVIEW"
    assert record["toStatus"] == "REJECTED"
    assert record["operator"]["id"] == admin_id
    assert record["courseVersion"] == version


def test_preview_only_lists_enabled_curriculum_entries(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, with_curriculum=True
    )
    hidden = seed_curriculum(
        db,
        course_id=seeded["courseId"],
        chapter_title="停用章",
        chapter_sort_order=2,
        chapter_enabled=False,
    )

    detail = assert_ok(get_course(lecturer, seeded["courseId"]))
    preview = assert_ok(preview_course(lecturer, seeded["courseId"]))
    assert len(detail["chapters"]) == 2
    assert len(preview["chapters"]) == 1
    assert preview["chapters"][0]["id"] == seeded["chapterId"]
    assert all(video["chapterId"] != hidden["chapterId"] for video in preview["videos"])
    assert len(detail["videos"]) == 2


@pytest.mark.parametrize(
    ("username", "expected_status", "expected_code"),
    [
        (LECTURER_B, 404, "COURSE_NOT_FOUND"),
        (EMPLOYEE, 403, "FORBIDDEN"),
    ],
)
def test_preview_of_hidden_course(
    actors: Any, db: Session, username: str, expected_status: int, expected_code: str
) -> None:
    category_id = seed_category(db)
    seeded = seed_course(
        db, lecturer_id=user_id_of(db, LECTURER_A), category_id=category_id, title="他人草稿"
    )
    actor = actors.login(username)
    assert_error(preview_course(actor, seeded["courseId"]), expected_status, expected_code)


def test_preview_of_sensitive_course_disables_learning_assist(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        sensitivity="SENSITIVE",
    )
    data = assert_ok(preview_course(lecturer, seeded["courseId"]))
    assert data["sensitivity"] == "SENSITIVE"
    assert data["learningAssist"] == {"status": "DISABLED"}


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


@pytest.fixture
def application(database: sessionmaker[Session]) -> FastAPI:
    """本卡路由挂载在局部应用上；``router.py`` 的注册由主代理集成。"""
    return build_application(database)


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


@pytest.fixture
def client(application: FastAPI) -> Iterator[TestClient]:
    """未登录客户端，用于验证 401 与未注册路由。"""
    with anonymous_client(application) as test_client:
        yield test_client
