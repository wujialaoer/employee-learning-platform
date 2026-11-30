"""P0-04B 创建课程幂等契约测试（API 设计 §2.5、§16）。

作用域为“用户 + 接口路径 + 幂等键”：相同键与相同请求体返回首次结果，相同键与不同请求体
返回 ``409 IDEMPOTENCY_CONFLICT``，清单内写操作缺少 ``Idempotency-Key`` 返回
``400 INVALID_REQUEST`` 且不执行业务写入，记录保留期至少 24 小时。
幂等实现位于 ``app.services/courses.py``（共享 ``services/idempotency.py`` 归 P0-06B），
测试运行在一次性 MariaDB 13.0.2 隔离库 ``elp_w3b_test``，由数据库唯一键
``uk_idempotency_scope`` 兜底并发。
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, local
from typing import Any

import pymysql
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError as SQLAlchemyOperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.services.courses import CourseService
from tests.test_courses_support import (
    ADMIN,
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    anonymous_client,
    assert_error,
    assert_ok,
    build_application,
    create_course,
    isolated_database,
    isolated_engine,
    reload,
    seed_category,
    seed_course,
    table_count,
    user_id_of,
)

FIRST_BODY = {"title": "幂等课程", "summary": "课程简介"}


def idempotency_rows(db: Session) -> list[tuple[str, str, Any, Any]]:
    reload(db)
    rows = db.execute(
        text(
            "SELECT path, idempotency_key, created_at, expires_at FROM idempotency_keys"
            " ORDER BY idempotency_key"
        )
    ).all()
    return [(str(row[0]), str(row[1]), row[2], row[3]) for row in rows]


def test_missing_idempotency_key_returns_400_without_business_write(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    response = create_course(lecturer, category_id=category_id, idempotency_key=None, **FIRST_BODY)
    assert_error(response, 400, "INVALID_REQUEST")
    assert table_count(db, "courses") == 0
    assert table_count(db, "idempotency_keys") == 0
    assert table_count(db, "operation_logs") == 0


def test_blank_or_oversized_idempotency_key_is_rejected(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    for index, key in enumerate(("   ", "k" * 129)):
        response = create_course(
            lecturer, category_id=category_id, idempotency_key=key, **FIRST_BODY
        )
        assert_error(response, 400, "INVALID_REQUEST")
        assert index < 2
    assert table_count(db, "courses") == 0


def test_same_key_and_same_body_replays_first_result(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    first = assert_ok(
        create_course(
            lecturer, category_id=category_id, idempotency_key="same-key", **FIRST_BODY
        ),
        status_code=201,
    )
    replay = assert_ok(
        create_course(
            lecturer, category_id=category_id, idempotency_key="same-key", **FIRST_BODY
        ),
        status_code=201,
    )

    assert replay == first
    assert table_count(db, "courses") == 1
    assert table_count(db, "idempotency_keys") == 1
    # 重放不重复写操作日志，也不重复创建课程。
    assert (
        table_count(
            db,
            "operation_logs",
            where="action = :action",
            params={"action": "COURSE_CREATE"},
        )
        == 1
    )


def test_replay_precedes_current_category_and_lecturer_state_validation(
    actors: ActorFactory, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    first = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            idempotency_key="replay-before-state",
            **FIRST_BODY,
        ),
        status_code=201,
    )
    db.execute(
        text("UPDATE course_categories SET enabled=0, version=version+1 WHERE id=:id"),
        {"id": category_id},
    )
    db.commit()

    replay = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            idempotency_key="replay-before-state",
            **FIRST_BODY,
        ),
        status_code=201,
    )
    assert replay == first
    conflict = create_course(
        lecturer,
        category_id=category_id,
        title="不同请求",
        summary="课程简介",
        idempotency_key="replay-before-state",
    )
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT")

    admin = actors.login(ADMIN)
    target_id = user_id_of(db, LECTURER_A)
    admin_category_id = seed_category(db, name="管理员代建分类", sort_order=20)
    admin_first = assert_ok(
        create_course(
            admin,
            category_id=admin_category_id,
            lecturer_id=target_id,
            title="管理员代建",
            summary="课程简介",
            idempotency_key="replay-before-lecturer-state",
        ),
        status_code=201,
    )
    db.execute(
        text("UPDATE users SET status='DISABLED', version=version+1 WHERE id=:id"),
        {"id": target_id},
    )
    db.commit()
    admin_replay = assert_ok(
        create_course(
            admin,
            category_id=admin_category_id,
            lecturer_id=target_id,
            title="管理员代建",
            summary="课程简介",
            idempotency_key="replay-before-lecturer-state",
        ),
        status_code=201,
    )
    assert admin_replay == admin_first


def test_concurrent_first_claims_return_one_first_snapshot(
    actors: ActorFactory, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    first_actor = actors.login(LECTURER_A)
    second_actor = actors.login(LECTURER_A)
    category_id = seed_category(db)
    barrier = Barrier(2)
    thread_state = local()
    original_replay = CourseService._replay_or_conflict

    def synchronized_replay(self: CourseService, user_id: str, key: str, fingerprint: str):
        if not getattr(thread_state, "entered", False):
            thread_state.entered = True
            barrier.wait(timeout=10)
        return original_replay(self, user_id, key, fingerprint)

    monkeypatch.setattr(CourseService, "_replay_or_conflict", synchronized_replay)

    def claim(actor: Any):
        return create_course(
            actor,
            category_id=category_id,
            idempotency_key="concurrent-first-claim",
            **FIRST_BODY,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(claim, first_actor)
        second_future = pool.submit(claim, second_actor)
        responses = [first_future.result(timeout=20), second_future.result(timeout=20)]

    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json()["data"] == responses[1].json()["data"]
    assert table_count(db, "courses") == 1
    assert table_count(db, "idempotency_keys") == 1
    assert table_count(db, "operation_logs", where="action='COURSE_CREATE'") == 1


def test_deadlock_is_retried_and_rechecked_without_duplicate_course(
    actors: ActorFactory, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    original_store = CourseService._store_idempotency
    calls = 0

    def deadlock_once(self: CourseService, **kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            original = pymysql.err.OperationalError(
                1213, "Deadlock found when trying to get lock; try restarting transaction"
            )
            raise SQLAlchemyOperationalError("INSERT idempotency_keys", {}, original)
        original_store(self, **kwargs)

    monkeypatch.setattr(CourseService, "_store_idempotency", deadlock_once)
    response = create_course(
        lecturer,
        category_id=category_id,
        idempotency_key="deadlock-retry",
        **FIRST_BODY,
    )
    assert_ok(response, status_code=201)
    assert calls == 2
    assert table_count(db, "courses") == 1
    assert table_count(db, "idempotency_keys") == 1
    assert table_count(db, "operation_logs", where="action='COURSE_CREATE'") == 1


def test_same_key_with_different_body_returns_conflict(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    first = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="第一次",
            summary="课程简介",
            idempotency_key="conflict-key",
        ),
        status_code=201,
    )
    conflict = create_course(
        lecturer,
        category_id=category_id,
        title="第二次",
        summary="课程简介",
        idempotency_key="conflict-key",
    )
    payload = assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT")
    assert payload["data"] is None
    assert table_count(db, "courses") == 1

    recheck = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="第一次",
            summary="课程简介",
            idempotency_key="conflict-key",
        ),
        status_code=201,
    )
    assert recheck["id"] == first["id"]


def test_whitespace_only_body_difference_still_replays(actors: Any, db: Session) -> None:
    """幂等指纹基于服务端规范化请求体：首尾空格差异不产生新课程。"""
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    first = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="规范化课程",
            summary="课程简介",
            idempotency_key="normalized-body",
        ),
        status_code=201,
    )
    replay = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            title="  规范化课程  ",
            summary="课程简介 ",
            idempotency_key="normalized-body",
        ),
        status_code=201,
    )
    assert replay == first
    assert table_count(db, "courses") == 1


def test_different_keys_create_separate_courses(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    for key in ("key-a", "key-b"):
        assert_ok(
            create_course(lecturer, category_id=category_id, idempotency_key=key, **FIRST_BODY),
            status_code=201,
        )
    assert table_count(db, "courses") == 2
    assert table_count(db, "idempotency_keys") == 2


def test_idempotency_scope_is_per_user(actors: Any, db: Session) -> None:
    lecturer_a = actors.login(LECTURER_A)
    lecturer_b = actors.login(LECTURER_B)
    category_id = seed_category(db)

    first = assert_ok(
        create_course(
            lecturer_a, category_id=category_id, idempotency_key="shared-key", **FIRST_BODY
        ),
        status_code=201,
    )
    second = assert_ok(
        create_course(
            lecturer_b, category_id=category_id, idempotency_key="shared-key", **FIRST_BODY
        ),
        status_code=201,
    )
    assert first["id"] != second["id"]
    assert first["lecturer"]["id"] == lecturer_a.user_id
    assert second["lecturer"]["id"] == lecturer_b.user_id
    assert table_count(db, "idempotency_keys") == 2


def test_ignored_client_lecturer_id_is_idempotently_equivalent(
    actors: Any, db: Session
) -> None:
    """讲师请求体的 ``lecturerId`` 被服务端忽略，因此参与幂等指纹的是规范化后的请求。"""
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    first = assert_ok(
        create_course(
            lecturer, category_id=category_id, idempotency_key="normalized-key", **FIRST_BODY
        ),
        status_code=201,
    )
    replay = assert_ok(
        create_course(
            lecturer,
            category_id=category_id,
            lecturer_id=user_id_of(db, LECTURER_B),
            idempotency_key="normalized-key",
            **FIRST_BODY,
        ),
        status_code=201,
    )
    assert replay == first
    assert table_count(db, "courses") == 1


def test_idempotency_record_is_retained_for_at_least_24_hours(
    actors: Any, db: Session
) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    assert_ok(
        create_course(lecturer, category_id=category_id, idempotency_key="retention", **FIRST_BODY),
        status_code=201,
    )
    rows = idempotency_rows(db)
    assert rows == [("/management/courses", "retention", rows[0][2], rows[0][3])]
    assert (rows[0][3] - rows[0][2]) >= timedelta(hours=24)


def test_expired_idempotency_record_is_replaced_by_new_request(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)

    first = assert_ok(
        create_course(lecturer, category_id=category_id, idempotency_key="expire-me", **FIRST_BODY),
        status_code=201,
    )
    created_at = datetime.fromisoformat(first["createdAt"].replace("Z", "+00:00"))
    anchor = created_at.astimezone(UTC).replace(tzinfo=None)
    # 保留 ``ck_idempotency_expiry``（expires_at > created_at）只把整条记录推到过去。
    db.execute(
        text(
            "UPDATE idempotency_keys SET created_at = :created_at, expires_at = :expires_at"
            " WHERE idempotency_key = :key"
        ),
        {
            "created_at": anchor - timedelta(hours=26),
            "expires_at": anchor - timedelta(hours=25),
            "key": "expire-me",
        },
    )
    db.commit()

    fresh = assert_ok(
        create_course(lecturer, category_id=category_id, idempotency_key="expire-me", **FIRST_BODY),
        status_code=201,
    )
    assert fresh["id"] != first["id"]
    assert table_count(db, "courses") == 2
    assert table_count(db, "idempotency_keys") == 1


def test_failed_creation_does_not_claim_the_idempotency_key(actors: Any, db: Session) -> None:
    """校验失败不占用幂等键：修正请求体后同一把键仍可创建课程。"""
    lecturer = actors.login(LECTURER_A)
    enabled = seed_category(db, name="启用分类")
    disabled = seed_category(db, name="停用分类", enabled=False)

    denied = create_course(
        lecturer,
        category_id=disabled,
        title="失败尝试",
        summary="课程简介",
        idempotency_key="reuse-after-failure",
    )
    assert_error(denied, 400, "VALIDATION_ERROR")
    assert table_count(db, "idempotency_keys") == 0

    accepted = assert_ok(
        create_course(
            lecturer,
            category_id=enabled,
            title="失败尝试",
            summary="课程简介",
            idempotency_key="reuse-after-failure",
        ),
        status_code=201,
    )
    assert accepted["categoryId"] == enabled
    assert table_count(db, "idempotency_keys") == 1


def test_idempotency_key_is_not_required_outside_the_api_list(
    actors: Any, db: Session
) -> None:
    """§2.5 清单之外的写操作不新增幂等要求：``PATCH`` 无幂等键也可执行。"""
    lecturer = actors.login(LECTURER_A)
    category_id = seed_category(db)
    seeded = seed_course(db, lecturer_id=lecturer.user_id, category_id=category_id)

    response = lecturer.client.patch(
        f"/api/v1/management/courses/{seeded['courseId']}",
        json={"title": "无需幂等键", "version": seeded["version"]},
        headers=lecturer.headers(),
    )
    assert assert_ok(response)["title"] == "无需幂等键"
    assert table_count(db, "idempotency_keys") == 0


def test_employee_cannot_use_idempotent_create(actors: Any, db: Session) -> None:
    employee = actors.login(EMPLOYEE)
    category_id = seed_category(db)
    response = create_course(
        employee, category_id=category_id, idempotency_key="employee-key", **FIRST_BODY
    )
    assert_error(response, 403, "FORBIDDEN")
    assert table_count(db, "idempotency_keys") == 0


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


def test_request_fingerprint_is_keyed_hmac_not_bare_sha256() -> None:
    """D-045 M2：指纹为 HMAC-SHA256，库中 request_hash 不可被候选请求体离线验证。"""
    import hashlib
    import json

    from app.services.idempotency import request_fingerprint

    payload = {"temporaryPassword": "candidate-secret"}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    bare = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    digest = request_fingerprint(payload, key="key-one")
    assert digest != bare
    assert digest == request_fingerprint(payload, key="key-one")
    assert digest != request_fingerprint(payload, key="key-two")
    # 未显式传键时使用部署签名密钥，同一环境内稳定。
    assert request_fingerprint(payload) == request_fingerprint(payload)


def test_replay_deletes_expired_record_and_treats_as_new_request(
    db: Session, actors: ActorFactory
) -> None:
    """D-045 M3：超过保留期的幂等记录删除后按新请求处理，不返回陈旧快照。"""
    from datetime import timedelta

    from sqlalchemy import text as sql_text

    from app.core.security import utc_now
    from app.services.idempotency import replay

    lecturer = actors.login(LECTURER_A)
    expired_at = utc_now() - timedelta(minutes=1)
    db.execute(
        sql_text(
            "INSERT INTO idempotency_keys"
            " (id, user_id, path, idempotency_key, request_hash, response_snapshot,"
            "  created_at, expires_at)"
            " VALUES (:id, :user_id, :path, :key, :hash, :snapshot, :created, :expires)"
        ),
        {
            "id": "00000000-0000-4000-8000-0000000000aa",
            "user_id": lecturer.user_id,
            "path": "/management/courses",
            "key": "expired-key",
            "hash": "stale-hash",
            "snapshot": '{"data": {"stale": true}, "httpStatus": 201}',
            "created": expired_at - timedelta(hours=24),
            "expires": expired_at,
        },
    )
    db.commit()

    assert replay(
        db,
        user_id=lecturer.user_id,
        path="/management/courses",
        key="expired-key",
        fingerprint="anything",
    ) is None
    remaining = db.execute(
        sql_text(
            "SELECT COUNT(*) FROM idempotency_keys WHERE idempotency_key = 'expired-key'"
        )
    ).scalar_one()
    assert remaining == 0
