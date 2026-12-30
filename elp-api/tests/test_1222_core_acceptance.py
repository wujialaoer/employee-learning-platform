"""任务书 1222 七项核心功能验收测试集（BE-01 ～ BE-14）。

逐项覆盖《吴振禾毕业论文（设计）任务书1222.docx》规定的 7 项核心测试正反向场景：
1. 登录认证与首次登录强制改密（BE-01、BE-02）
2. 角色权限与资源归属校验（含越权访问拦截）（BE-03、BE-04）
3. 课程审核（提交/通过/驳回）与下架/重新上架流转（BE-05、BE-06）
4. 私有视频按权限播放（含未授权/未发布/已下架访问拦截）（BE-07、BE-08）
5. 学习进度记录（最后播放位置、断点续播）与按章节/课程汇总（BE-09、BE-10）
6. 评价隐藏与恢复（公开列表、多层回复联动、平均评分排除与重计）（BE-11、BE-12）
7. 学习统计口径（管理员全量、讲师仅本人课程、无课程完成百分比）（BE-13、BE-14）
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from io import BytesIO
from typing import Any
from uuid import uuid4

import pytest
from botocore.response import StreamingBody
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import video_stream as stream_api
from app.core.security import utc_now
from app.models.user import User
from app.services.video_stream import VideoStream
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    TEST_PASSWORD,
    ActorFactory,
    actor_factory,
    anonymous_client,
    assert_error,
    assert_no_percentage,
    assert_ok,
    build_application,
    course_version,
    isolated_database,
    isolated_engine,
    move_course_status,
    seed_category,
    seed_course,
    seed_curriculum,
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
def application(database: sessionmaker[Session]) -> FastAPI:
    return build_application(database)


@pytest.fixture
def actors(application: FastAPI) -> Iterator[ActorFactory]:
    with actor_factory(application) as factory:
        yield factory


@pytest.fixture
def client(application: FastAPI) -> Iterator[Any]:
    with anonymous_client(application) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# 一、登录认证与首次登录强制改密（BE-01、BE-02）
# ---------------------------------------------------------------------------


def test_be01_login_with_csrf_and_force_change_password_blocks_business_apis(
    client: Any, db: Session
) -> None:
    """BE-01：预置账号需先获取预登录 CSRF 后登录；强制改密前拦截所有业务接口。"""
    employee = db.get(User, user_id_of(db, EMPLOYEE))
    assert employee is not None
    employee.must_change_password = True
    db.commit()

    # 缺少 CSRF 令牌直接登录被拒
    missing_csrf = client.post(
        "/api/v1/auth/login",
        json={"username": EMPLOYEE, "password": TEST_PASSWORD},
    )
    assert_error(missing_csrf, 403, "CSRF_TOKEN_MISSING")

    csrf_token = assert_ok(client.get("/api/v1/auth/csrf"))["csrfToken"]
    logged = assert_ok(
        client.post(
            "/api/v1/auth/login",
            json={"username": EMPLOYEE, "password": TEST_PASSWORD},
            headers={"X-CSRF-Token": csrf_token},
        )
    )
    assert logged["user"]["mustChangePassword"] is True
    assert logged["csrfToken"] != csrf_token

    # 未改密前：允许 GET /users/me，拦截业务接口
    assert_ok(client.get("/api/v1/users/me"))
    assert_error(client.get("/api/v1/courses"), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED")
    assert_error(
        client.get("/api/v1/me/learning/dashboard"), 403, "FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED"
    )


def test_be02_password_change_invalidates_old_session_and_unlocks_apis(
    application: FastAPI, db: Session
) -> None:
    """BE-02：完成首次改密后轮换会话与 CSRF，旧会话失效且业务接口恢复访问。"""
    employee = db.get(User, user_id_of(db, EMPLOYEE))
    assert employee is not None
    employee.must_change_password = True
    db.commit()

    with anonymous_client(application) as c1, anonymous_client(application) as c2:
        t1 = assert_ok(c1.get("/api/v1/auth/csrf"))["csrfToken"]
        s1 = assert_ok(
            c1.post(
                "/api/v1/auth/login",
                json={"username": EMPLOYEE, "password": TEST_PASSWORD},
                headers={"X-CSRF-Token": t1},
            )
        )
        t2 = assert_ok(c2.get("/api/v1/auth/csrf"))["csrfToken"]
        assert_ok(
            c2.post(
                "/api/v1/auth/login",
                json={"username": EMPLOYEE, "password": TEST_PASSWORD},
                headers={"X-CSRF-Token": t2},
            )
        )

        # 修改密码后，当前客户端 c1 获得新会话并解锁课程中心，旧会话 c2 立即失效
        changed = assert_ok(
            c1.post(
                "/api/v1/users/me/password",
                json={"currentPassword": TEST_PASSWORD, "newPassword": "NewPassword2026"},
                headers={"X-CSRF-Token": s1["csrfToken"]},
            )
        )
        assert changed["csrfToken"] != s1["csrfToken"]
        assert_ok(c1.get("/api/v1/courses"))
        assert_error(c2.get("/api/v1/users/me"), 401, "UNAUTHENTICATED")


# ---------------------------------------------------------------------------
# 二、角色权限与资源归属校验（含越权访问拦截）（BE-03、BE-04）
# ---------------------------------------------------------------------------


def test_be03_role_permission_isolation_and_csrf_enforcement(actors: Any, db: Session) -> None:
    """BE-03：服务端校验角色模块权限与 CSRF；管理员不自动拥有学员权限。"""
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    lecturer = actors.login(LECTURER_A)

    # 员工禁止访问讲师/管理员模块
    assert_error(employee.client.get("/api/v1/management/courses"), 403, "FORBIDDEN")
    assert_error(employee.client.get("/api/v1/admin/course-audits"), 403, "FORBIDDEN")
    assert_error(employee.client.get("/api/v1/admin/comments"), 403, "FORBIDDEN")
    # 管理员不自动拥有学员权限
    assert_error(admin.client.get("/api/v1/courses"), 403, "FORBIDDEN")
    assert_error(admin.client.get("/api/v1/me/learning/dashboard"), 403, "FORBIDDEN")
    # 讲师禁止访问管理员模块
    assert_error(lecturer.client.get("/api/v1/admin/dashboard"), 403, "FORBIDDEN")
    assert_error(lecturer.client.get("/api/v1/admin/categories"), 403, "FORBIDDEN")
    # 写接口无 CSRF 直接拦截
    category_id = seed_category(db)
    assert_error(
        lecturer.client.post(
            "/api/v1/management/courses",
            json={"title": "无CSRF", "categoryId": category_id, "summary": "简介"},
            headers={"Idempotency-Key": str(uuid4())},
        ),
        403,
        "CSRF_TOKEN_MISSING",
    )


def test_be04_lecturer_ownership_isolation_and_404_vs_403_boundary(
    actors: Any, db: Session
) -> None:
    """BE-04：讲师仅可管理本人课程，他人草稿返回 404 防枚举，他人已发布课程按学员访问。"""
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    category_id = seed_category(db)
    draft = seed_course(
        db, lecturer_id=lecturer_a.user_id, category_id=category_id, status="DRAFT"
    )
    published = seed_course(
        db, lecturer_id=lecturer_a.user_id, category_id=category_id, status="PUBLISHED"
    )

    # 他人草稿不可见 -> 404
    assert_error(
        lecturer_b.client.get(f"/api/v1/management/courses/{draft['courseId']}"),
        404,
        "COURSE_NOT_FOUND",
    )
    assert_error(
        lecturer_b.client.get(f"/api/v1/courses/{draft['courseId']}"),
        404,
        "COURSE_NOT_FOUND",
    )
    # 他人已发布课程：管理端越权 -> 403；学员端正常浏览 -> 200 且 canManageCourse=False
    assert_error(
        lecturer_b.client.get(f"/api/v1/management/courses/{published['courseId']}"),
        403,
        "FORBIDDEN",
    )
    detail = assert_ok(lecturer_b.client.get(f"/api/v1/courses/{published['courseId']}"))
    assert detail["viewerCapabilities"]["canLearn"] is True
    assert detail["viewerCapabilities"]["canManageCourse"] is False


# ---------------------------------------------------------------------------
# 三、课程审核（提交/通过/驳回）与下架/重新上架流转（BE-05、BE-06）
# ---------------------------------------------------------------------------


def test_be05_course_submit_reject_resubmit_approve_offline_republish_lifecycle(
    actors: Any, db: Session
) -> None:
    """BE-05：完整验证 草稿→提交审核→驳回(原因必填)→修改重提→通过发布→下架→直接重新上架。"""
    lecturer = actors.login(LECTURER_A)
    admin = actors.login(ADMIN)
    category_id = seed_category(db, name="流转分类")
    seeded = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        status="DRAFT",
        with_curriculum=True,
    )
    course_id = seeded["courseId"]
    db.execute(
        text("UPDATE courses SET cover_status = 'PLACEHOLDER' WHERE id = :id"),
        {"id": course_id},
    )
    db.commit()
    ver = course_version(db, course_id)

    # 1. 提交审核
    submitted = assert_ok(
        lecturer.client.post(
            f"/api/v1/management/courses/{course_id}/submit",
            json={"version": ver},
            headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    assert submitted["status"] == "PENDING_REVIEW"

    # 2. 驳回必须填原因，空原因返回 400
    assert_error(
        admin.client.post(
            f"/api/v1/admin/courses/{course_id}/audit/decision",
            json={"action": "REJECT", "reason": "   ", "version": ver},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        ),
        400,
        "VALIDATION_ERROR",
    )
    rejected = assert_ok(
        admin.client.post(
            f"/api/v1/admin/courses/{course_id}/audit/decision",
            json={"action": "REJECT", "reason": "请补充简介细节", "version": ver},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    assert rejected["status"] == "REJECTED"
    assert rejected["rejectionReason"] == "请补充简介细节"

    # 3. 讲师修改并重新提交 -> 管理员审核通过
    edited = assert_ok(
        lecturer.client.patch(
            f"/api/v1/management/courses/{course_id}",
            json={"summary": "已补充完整课程简介", "version": ver},
            headers=lecturer.headers(),
        )
    )
    new_ver = edited["version"]
    assert_ok(
        lecturer.client.post(
            f"/api/v1/management/courses/{course_id}/submit",
            json={"version": new_ver},
            headers=lecturer.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    approved = assert_ok(
        admin.client.post(
            f"/api/v1/admin/courses/{course_id}/audit/decision",
            json={"action": "APPROVE", "version": new_ver},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    assert approved["status"] == "PUBLISHED"

    # 4. 下架与未改内容直接重新上架
    offline = assert_ok(
        admin.client.patch(
            f"/api/v1/admin/courses/{course_id}/status",
            json={"action": "OFFLINE", "reason": "例行核查", "version": new_ver},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    assert offline["status"] == "OFFLINE"
    republished = assert_ok(
        admin.client.patch(
            f"/api/v1/admin/courses/{course_id}/status",
            json={"action": "REPUBLISH", "version": new_ver},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    assert republished["status"] == "PUBLISHED"

    # 5. 审核记录只追加，记录全部 6 个状态变更动作
    audit_detail = assert_ok(admin.client.get(f"/api/v1/admin/courses/{course_id}/audit"))
    actions = [rec["action"] for rec in audit_detail["auditRecords"]]
    assert {"SUBMIT", "REJECT", "APPROVE", "OFFLINE", "REPUBLISH"} <= set(actions)


def test_be06_empty_draft_delete_allowed_and_nonempty_or_published_rejected(
    actors: Any, db: Session
) -> None:
    """BE-06：空草稿允许物理删除，含章节草稿返回 409 COURSE_NOT_EMPTY，已发布返回 409。"""
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    empty_draft = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        status="DRAFT",
        with_curriculum=False,
    )
    nonempty_draft = seed_course(
        db,
        lecturer_id=lecturer.user_id,
        category_id=category_id,
        status="DRAFT",
        with_curriculum=True,
    )
    published = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=category_id, status="PUBLISHED"
    )

    deleted = assert_ok(
        lecturer.client.delete(
            f"/api/v1/management/courses/{empty_draft['courseId']}",
            headers=lecturer.headers(),
        )
    )
    assert deleted["deleted"] is True
    assert_error(
        lecturer.client.delete(
            f"/api/v1/management/courses/{nonempty_draft['courseId']}",
            headers=lecturer.headers(),
        ),
        409,
        "COURSE_NOT_EMPTY",
    )
    assert_error(
        lecturer.client.delete(
            f"/api/v1/management/courses/{published['courseId']}",
            headers=lecturer.headers(),
        ),
        409,
        "INVALID_STATE_TRANSITION",
    )


# ---------------------------------------------------------------------------
# 四、私有视频按权限播放（含未授权/未发布/已下架访问拦截）（BE-07、BE-08）
# ---------------------------------------------------------------------------


def test_be07_private_video_range_stream_for_authorized_learner(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BE-07：已登录学员访问已发布课程视频返回 206 Partial Content 与精确字节。"""
    employee = actors.login(EMPLOYEE)
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        status="PUBLISHED",
    )
    chunk = b"0123456789"
    monkeypatch.setattr(
        stream_api,
        "open_video_stream",
        lambda *_args, **_kwargs: VideoStream(
            body=StreamingBody(BytesIO(chunk), len(chunk)),
            status_code=206,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": "10",
                "Content-Range": "bytes 0-9/100",
                "Content-Type": "video/mp4",
                "ETag": '"etag-be07"',
                "Cache-Control": "private, no-cache",
            },
        ),
    )

    resp = employee.client.get(
        f"/api/v1/courses/{seeded['courseId']}/videos/{seeded['videoId']}/stream",
        headers={"Range": "bytes=0-9"},
    )
    assert resp.status_code == 206
    assert resp.content == chunk
    assert resp.headers["content-range"] == "bytes 0-9/100"


def test_be08_unauthorized_unpublished_and_offline_video_stream_returns_zero_bytes(
    client: Any, actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BE-08：未登录、无学员权限、未发布草稿与已下架课程均被拦截且绝不触发对象读取。"""
    called = False

    def _forbid_storage(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal called
        called = True
        raise AssertionError("storage must not be touched for unauthorized stream")

    monkeypatch.setattr(stream_api, "open_video_stream", _forbid_storage)

    employee = actors.login(EMPLOYEE)
    admin = actors.login(ADMIN)
    category_id = seed_category(db)
    published = seed_course(
        db, lecturer_id=user_id_of(db, LECTURER_A), category_id=category_id, status="PUBLISHED"
    )
    draft = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=category_id,
        status="DRAFT",
        with_curriculum=True,
    )
    offline = seed_course(
        db, lecturer_id=user_id_of(db, LECTURER_A), category_id=category_id, status="OFFLINE"
    )

    # 未登录 -> 401
    r_anon = client.get(
        f"/api/v1/courses/{published['courseId']}/videos/{published['videoId']}/stream"
    )
    assert_error(r_anon, 401, "UNAUTHENTICATED")
    # 纯管理员无 course:learn -> 403
    r_admin = admin.client.get(
        f"/api/v1/courses/{published['courseId']}/videos/{published['videoId']}/stream"
    )
    assert_error(r_admin, 403, "FORBIDDEN")
    # 未发布草稿 -> 404
    r_draft = employee.client.get(
        f"/api/v1/courses/{draft['courseId']}/videos/{draft['videoId']}/stream"
    )
    assert_error(r_draft, 404, "COURSE_NOT_FOUND")
    # 已下架课程 -> 404
    r_offline = employee.client.get(
        f"/api/v1/courses/{offline['courseId']}/videos/{offline['videoId']}/stream"
    )
    assert_error(r_offline, 404, "COURSE_NOT_FOUND")
    assert called is False


# ---------------------------------------------------------------------------
# 五、学习进度记录（最后播放位置、断点续播）与按章节/课程汇总（BE-09、BE-10）
# ---------------------------------------------------------------------------


def test_be09_progress_checkpoint_resume_idempotency_and_sequence_conflict(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BE-09：记录最后播放位置与断点续播，校验重复事件幂等、超前序号 409 与旧会话替代。"""
    employee = actors.login(EMPLOYEE)
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        status="PUBLISHED",
    )
    course_id, video_id = seeded["courseId"], seeded["videoId"]
    session_key = str(uuid4())
    session = assert_ok(
        employee.client.post(
            f"/api/v1/courses/{course_id}/learning-sessions",
            json={"sessionKey": session_key, "videoId": video_id},
            headers=employee.headers(),
        )
    )
    now = utc_now() + timedelta(seconds=5)
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: now)

    url = f"/api/v1/courses/{course_id}/videos/{video_id}/progress"
    # 首事件建立服务端时钟基准
    seed_ev = {
        "sessionId": session["sessionId"],
        "eventId": str(uuid4()),
        "sequence": 1,
        "positionSec": 0,
        "watchedDeltaSec": 0,
        "clientOccurredAt": now.isoformat(),
    }
    assert_ok(employee.client.put(url, json=seed_ev, headers=employee.headers()))

    now += timedelta(seconds=25)
    ev_id = str(uuid4())
    body = {
        "sessionId": session["sessionId"],
        "eventId": ev_id,
        "sequence": 2,
        "positionSec": 25,
        "watchedDeltaSec": 25,
        "clientOccurredAt": now.isoformat(),
    }
    first = assert_ok(employee.client.put(url, json=body, headers=employee.headers()))
    assert first["processingResult"] == "APPLIED"
    assert first["positionSec"] == 25
    assert first["validWatchedSec"] == 25
    assert first["nextSequence"] == 3

    # 重复 eventId 幂等重放不重复累计
    replay = assert_ok(employee.client.put(url, json=body, headers=employee.headers()))
    assert replay == first

    # 超前序号返回 409 SEQUENCE_CONFLICT
    ahead = {**body, "eventId": str(uuid4()), "sequence": 6, "positionSec": 35}
    assert_error(
        employee.client.put(url, json=ahead, headers=employee.headers()),
        409,
        "SEQUENCE_CONFLICT",
    )

    # 再次进入（新会话）可获取断点续播位置 25 秒，旧会话提交返回 409 SESSION_SUPERSEDED
    resumed = assert_ok(
        employee.client.post(
            f"/api/v1/courses/{course_id}/learning-sessions",
            json={"sessionKey": str(uuid4()), "videoId": video_id},
            headers=employee.headers(),
        )
    )
    assert resumed["playback"]["recommendedStartSec"] == 25
    assert resumed["nextSequence"] == 3
    old_event = {**body, "eventId": str(uuid4()), "sequence": 3, "positionSec": 30}
    assert_error(
        employee.client.put(url, json=old_event, headers=employee.headers()),
        409,
        "SESSION_SUPERSEDED",
    )


def test_be10_chapter_course_rollup_completion_never_reverts_and_no_percentages(
    actors: Any, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BE-10：两章节视频完成汇总至课程 COMPLETED，完成后重播不回退，全响应无完成百分比。"""
    employee = actors.login(EMPLOYEE)
    category_id = seed_category(db)
    seeded = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=category_id,
        status="DRAFT",
        with_curriculum=False,
    )
    course_id = seeded["courseId"]
    ch1 = seed_curriculum(
        db,
        course_id=course_id,
        chapter_title="第一章",
        video_title="第一节",
        chapter_sort_order=1,
        duration_sec=10,
    )
    v1 = ch1["videoId"]
    ch2 = seed_curriculum(
        db,
        course_id=course_id,
        chapter_title="第二章",
        video_title="第二节",
        chapter_sort_order=2,
        duration_sec=10,
    )
    v2 = ch2["videoId"]
    move_course_status(db, course_id=course_id, status="PUBLISHED")

    session = assert_ok(
        employee.client.post(
            f"/api/v1/courses/{course_id}/learning-sessions",
            json={"sessionKey": str(uuid4()), "videoId": v1},
            headers=employee.headers(),
        )
    )
    now = utc_now() + timedelta(seconds=5)
    monkeypatch.setattr("app.services.progress_events.utc_now", lambda: now)

    # 完成第一章视频 v1（首事件时钟锚点 + 有效观看 9/10 >= 0.90）-> 课程 IN_PROGRESS，1/2
    assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/videos/{v1}/progress",
            json={
                "sessionId": session["sessionId"],
                "eventId": str(uuid4()),
                "sequence": 1,
                "positionSec": 0,
                "watchedDeltaSec": 0,
                "clientOccurredAt": now.isoformat(),
            },
            headers=employee.headers(),
        )
    )
    now += timedelta(seconds=10)
    r1 = assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/videos/{v1}/progress",
            json={
                "sessionId": session["sessionId"],
                "eventId": str(uuid4()),
                "sequence": 2,
                "positionSec": 9,
                "watchedDeltaSec": 9,
                "clientOccurredAt": now.isoformat(),
            },
            headers=employee.headers(),
        )
    )
    assert r1["status"] == "COMPLETED"
    assert r1["completed"] is True
    assert_no_percentage(r1)

    mid_detail = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}"))
    assert mid_detail["learning"]["status"] == "IN_PROGRESS"
    assert mid_detail["learning"]["completedVideoCount"] == 1
    assert mid_detail["learning"]["totalVideoCount"] == 2
    assert mid_detail["chapters"][0]["videos"][0]["status"] == "COMPLETED"
    assert mid_detail["chapters"][1]["videos"][0]["status"] == "NOT_STARTED"
    assert_no_percentage(mid_detail)

    # 完成后再次从头观看 v1，状态不回退
    now += timedelta(seconds=5)
    r1_replay = assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/videos/{v1}/progress",
            json={
                "sessionId": session["sessionId"],
                "eventId": str(uuid4()),
                "sequence": 3,
                "positionSec": 2,
                "watchedDeltaSec": 2,
                "clientOccurredAt": now.isoformat(),
            },
            headers=employee.headers(),
        )
    )
    assert r1_replay["status"] == "COMPLETED"
    assert r1_replay["completed"] is True

    # 完成第二章视频 v2 -> 课程汇总为 COMPLETED，2/2
    assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/videos/{v2}/progress",
            json={
                "sessionId": session["sessionId"],
                "eventId": str(uuid4()),
                "sequence": 1,
                "positionSec": 0,
                "watchedDeltaSec": 0,
                "clientOccurredAt": now.isoformat(),
            },
            headers=employee.headers(),
        )
    )
    now += timedelta(seconds=10)
    r2 = assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/videos/{v2}/progress",
            json={
                "sessionId": session["sessionId"],
                "eventId": str(uuid4()),
                "sequence": 2,
                "positionSec": 10,
                "watchedDeltaSec": 10,
                "clientOccurredAt": now.isoformat(),
            },
            headers=employee.headers(),
        )
    )
    assert r2["status"] == "COMPLETED"
    assert r2["completed"] is True
    assert_no_percentage(r2)

    # 课程详情与我的学习均同步为 COMPLETED / REVIEW 且无百分比
    detail = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}"))
    assert detail["learning"]["status"] == "COMPLETED"
    assert detail["learning"]["completedVideoCount"] == 2
    assert detail["learning"]["totalVideoCount"] == 2
    assert detail["learning"]["action"] == "REVIEW"
    assert detail["chapters"][1]["videos"][0]["status"] == "COMPLETED"
    assert_no_percentage(detail)

    my_learning = assert_ok(employee.client.get("/api/v1/me/learning/courses?tab=completed"))
    assert my_learning["total"] == 1
    assert my_learning["items"][0]["status"] == "COMPLETED"
    assert my_learning["items"][0]["completedVideoCount"] == 2
    assert my_learning["items"][0]["totalVideoCount"] == 2
    assert my_learning["items"][0]["action"] == "REVIEW"
    assert my_learning["items"][0]["category"]["id"] == category_id
    assert_no_percentage(my_learning)


# ---------------------------------------------------------------------------
# 六、评价隐藏与恢复（公开列表、多层回复联动、平均评分排除与重计）（BE-11、BE-12）
# ---------------------------------------------------------------------------


def test_be11_rating_comment_multilevel_replies_and_lecturer_badge(
    actors: Any, db: Session
) -> None:
    """BE-11：1～10 分一次性评分、多条评论、全员无限多层回复与本人课程讲师回复标识。"""
    employee = actors.login(EMPLOYEE)
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    seeded = seed_course(
        db, lecturer_id=lecturer_a.user_id, category_id=seed_category(db), status="PUBLISHED"
    )
    course_id = seeded["courseId"]

    # 评分 1～10 一次性提交
    assert_error(
        employee.client.put(
            f"/api/v1/courses/{course_id}/rating",
            json={"rating": 11},
            headers=employee.headers(),
        ),
        400,
        "VALIDATION_ERROR",
    )
    rated = assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/rating",
            json={"rating": 9},
            headers=employee.headers(),
        )
    )
    assert rated["myRating"] == 9
    assert_error(
        employee.client.put(
            f"/api/v1/courses/{course_id}/rating",
            json={"rating": 5},
            headers=employee.headers(),
        ),
        409,
        "RATING_ALREADY_EXISTS",
    )

    # 同一用户可发多条评论，且支持 3 层嵌套回复与讲师标识
    c1 = assert_ok(
        employee.client.post(
            f"/api/v1/courses/{course_id}/comments",
            json={"content": "第一条评论"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    assert_ok(
        employee.client.post(
            f"/api/v1/courses/{course_id}/comments",
            json={"content": "第二条评论"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    r1 = assert_ok(
        lecturer_a.client.post(
            f"/api/v1/management/comments/{c1['id']}/replies",
            json={"content": "讲师一层回复"},
            headers=lecturer_a.headers(),
        ),
        status_code=201,
    )
    assert r1["isLecturerReply"] is True
    r2 = assert_ok(
        employee.client.post(
            f"/api/v1/management/comments/{r1['id']}/replies",
            json={"content": "学员二层追问"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    assert r2["isLecturerReply"] is False
    r3 = assert_ok(
        lecturer_b.client.post(
            f"/api/v1/management/comments/{r2['id']}/replies",
            json={"content": "他课讲师三层补充"},
            headers=lecturer_b.headers(),
        ),
        status_code=201,
    )
    assert r3["isLecturerReply"] is False

    public = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}/comments"))
    assert public["total"] == 2
    target = next(item for item in public["items"] if item["id"] == c1["id"])
    assert target["replies"][0]["isLecturerReply"] is True
    assert target["replies"][0]["replies"][0]["replies"][0]["content"] == "他课讲师三层补充"


def test_be12_hide_and_restore_sync_public_subtree_and_average_rating(
    actors: Any, db: Session
) -> None:
    """BE-12：隐藏评价后公开列表与多层回复子树一并隐藏且排除该用户评分；恢复后双双回归。"""
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    lecturer = actors.login(LECTURER_A)
    seeded = seed_course(
        db, lecturer_id=lecturer.user_id, category_id=seed_category(db), status="PUBLISHED"
    )
    course_id = seeded["courseId"]

    assert_ok(
        employee.client.put(
            f"/api/v1/courses/{course_id}/rating",
            json={"rating": 4},
            headers=employee.headers(),
        )
    )
    assert_ok(
        lecturer.client.put(
            f"/api/v1/courses/{course_id}/rating",
            json={"rating": 10},
            headers=lecturer.headers(),
        )
    )
    root = assert_ok(
        employee.client.post(
            f"/api/v1/courses/{course_id}/comments",
            json={"content": "需处置评价"},
            headers=employee.headers(),
        ),
        status_code=201,
    )
    reply = assert_ok(
        lecturer.client.post(
            f"/api/v1/management/comments/{root['id']}/replies",
            json={"content": "讲师回复"},
            headers=lecturer.headers(),
        ),
        status_code=201,
    )
    assert_ok(
        employee.client.post(
            f"/api/v1/management/comments/{reply['id']}/replies",
            json={"content": "二层子回复"},
            headers=employee.headers(),
        ),
        status_code=201,
    )

    # 隐藏前：评分数 2，均分 7.0
    before = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}/rating"))
    assert before["summary"]["ratingCount"] == 2
    assert before["summary"]["averageRating"] == 7.0

    # 管理员隐藏（空原因被拒）
    assert_error(
        admin.client.post(
            f"/api/v1/admin/comments/{root['id']}/moderation",
            json={"action": "HIDE", "reason": "  ", "version": 0},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        ),
        400,
        "VALIDATION_ERROR",
    )
    assert_ok(
        admin.client.post(
            f"/api/v1/admin/comments/{root['id']}/moderation",
            json={"action": "HIDE", "reason": "不实信息", "version": 0},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        )
    )

    # 隐藏后：公开列表 0 条、评分仅剩讲师 10.0、管理端仍可见完整多层回复
    assert assert_ok(employee.client.get(f"/api/v1/courses/{course_id}/comments"))["total"] == 0
    hidden_rating = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}/rating"))
    assert hidden_rating["summary"]["ratingCount"] == 1
    assert hidden_rating["summary"]["averageRating"] == 10.0
    admin_view = assert_ok(admin.client.get("/api/v1/admin/comments"))
    assert admin_view["items"][0]["moderationStatus"] == "HIDDEN"
    assert admin_view["items"][0]["replies"][0]["replies"][0]["content"] == "二层子回复"

    # 管理员恢复后：公开列表与多层回复恢复，均分重计为 7.0
    assert_ok(
        admin.client.post(
            f"/api/v1/admin/comments/{root['id']}/moderation",
            json={"action": "RESTORE", "reason": "核实无误", "version": 1},
            headers=admin.headers({"Idempotency-Key": str(uuid4())}),
        )
    )
    restored_public = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}/comments"))
    assert restored_public["total"] == 1
    assert restored_public["items"][0]["replies"][0]["replies"][0]["content"] == "二层子回复"
    restored_rating = assert_ok(employee.client.get(f"/api/v1/courses/{course_id}/rating"))
    assert restored_rating["summary"]["ratingCount"] == 2
    assert restored_rating["summary"]["averageRating"] == 7.0


# ---------------------------------------------------------------------------
# 七、学习统计口径（管理员全量、讲师仅本人课程、无课程完成百分比）（BE-13、BE-14）
# ---------------------------------------------------------------------------


def test_be13_statistics_admin_all_vs_lecturer_own_and_range_all(
    actors: Any, db: Session
) -> None:
    """BE-13：管理员看全量统计，讲师仅看本人课程（忽略越权 lecturerId），支持 range=all。"""
    admin = actors.login(ADMIN)
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    employee = actors.login(EMPLOYEE)
    cat = seed_category(db, name="统计口径分类")
    course_a = seed_course(db, lecturer_id=lecturer_a.user_id, category_id=cat, status="PUBLISHED")
    course_b = seed_course(db, lecturer_id=lecturer_b.user_id, category_id=cat, status="PUBLISHED")

    # 学员学习 course_a 并打 10 分，学习 course_b 并打 6 分
    for course, score in ((course_a, 10), (course_b, 6)):
        assert_ok(
            employee.client.post(
                f"/api/v1/courses/{course['courseId']}/learning-sessions",
                json={"sessionKey": str(uuid4()), "videoId": course["videoId"]},
                headers=employee.headers(),
            )
        )
        assert_ok(
            employee.client.put(
                f"/api/v1/courses/{course['courseId']}/rating",
                json={"rating": score},
                headers=employee.headers(),
            )
        )

    admin_overview = assert_ok(
        admin.client.get("/api/v1/management/statistics/overview", params={"range": "all"})
    )
    assert admin_overview["scope"] == "ALL_COURSES"
    assert admin_overview["metrics"]["learningSessionCount"] == 2
    assert admin_overview["metrics"]["ratingCount"] == 2
    assert admin_overview["metrics"]["averageRating"] == 8.0

    # 讲师 A 即使传 lecturerId=讲师 B，仍强制仅统计本人课程
    lec_a_overview = assert_ok(
        lecturer_a.client.get(
            "/api/v1/management/statistics/overview",
            params={"range": "all", "lecturerId": lecturer_b.user_id},
        )
    )
    assert lec_a_overview["scope"] == "OWN_COURSES"
    assert lec_a_overview["metrics"]["ratingCount"] == 1
    assert lec_a_overview["metrics"]["averageRating"] == 10.0

    lec_a_courses = assert_ok(
        lecturer_a.client.get("/api/v1/management/statistics/courses", params={"range": "all"})
    )
    assert [item["courseId"] for item in lec_a_courses["items"]] == [course_a["courseId"]]


def test_be14_statistics_never_exposes_completion_percentage_and_denies_employee(
    actors: Any, db: Session
) -> None:
    """BE-14：统计接口与课程统计表禁止输出任何完成百分比字段，且拒绝普通员工访问。"""
    admin = actors.login(ADMIN)
    employee = actors.login(EMPLOYEE)
    seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db),
        status="PUBLISHED",
    )

    assert_error(employee.client.get("/api/v1/management/statistics/overview"), 403, "FORBIDDEN")
    assert_error(employee.client.get("/api/v1/management/statistics/courses"), 403, "FORBIDDEN")

    overview = assert_ok(admin.client.get("/api/v1/management/statistics/overview"))
    courses = assert_ok(admin.client.get("/api/v1/management/statistics/courses"))
    assert_no_percentage(overview)
    assert_no_percentage(courses)
    # 范围外趋势与学员明细路由彻底不存在
    assert admin.client.get("/api/v1/management/statistics/trends").status_code == 404
    assert (
        admin.client.get(
            "/api/v1/management/statistics/courses/00000000-0000-4000-8000-000000000001/learners"
        ).status_code
        == 404
    )
