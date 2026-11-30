"""空草稿课程删除与状态/依赖/权限约束测试。"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import (
    EMPLOYEE,
    LECTURER_A,
    LECTURER_B,
    ActorFactory,
    actor_factory,
    assert_error,
    assert_ok,
    build_application,
    isolated_database,
    isolated_engine,
    reload,
    seed_category,
    seed_course,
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


def draft(db: Session, lecturer: str = LECTURER_A, **kwargs: Any) -> dict[str, Any]:
    return seed_course(
        db,
        lecturer_id=user_id_of(db, lecturer),
        category_id=seed_category(db, name=f"删除分类-{kwargs.pop('name', '默认')}"),
        status="DRAFT",
        **kwargs,
    )


def test_owner_can_delete_empty_draft(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    seeded = draft(db)
    path = f"/api/v1/management/courses/{seeded['courseId']}"

    data = assert_ok(lecturer.client.delete(path, headers=lecturer.headers()))
    assert data == {"courseId": seeded["courseId"], "deleted": True}
    assert_error(lecturer.client.get(path), 404, "COURSE_NOT_FOUND")
    reload(db)
    assert db.scalar(
        text("SELECT id FROM courses WHERE id=:id"), {"id": seeded["courseId"]}
    ) is None
    assert db.scalar(
        text("SELECT COUNT(*) FROM operation_logs WHERE target_id=:id AND action='COURSE_DELETE'"),
        {"id": seeded["courseId"]},
    ) == 1


def test_delete_rejects_non_draft_and_non_empty_draft(actors: Any, db: Session) -> None:
    lecturer = actors.login(LECTURER_A)
    rejected = seed_course(
        db,
        lecturer_id=user_id_of(db, LECTURER_A),
        category_id=seed_category(db, name="删除驳回分类"),
        status="REJECTED",
    )
    non_empty = draft(db, name="非空", with_curriculum=True)

    assert_error(
        lecturer.client.delete(
            f"/api/v1/management/courses/{rejected['courseId']}",
            headers=lecturer.headers(),
        ),
        409,
        "INVALID_STATE_TRANSITION",
    )
    assert_error(
        lecturer.client.delete(
            f"/api/v1/management/courses/{non_empty['courseId']}",
            headers=lecturer.headers(),
        ),
        409,
        "COURSE_NOT_EMPTY",
    )


def test_delete_hides_other_lecturer_draft_and_requires_csrf(actors: Any, db: Session) -> None:
    owner = actors.login(LECTURER_A)
    other = actors.login(LECTURER_B)
    employee = actors.login(EMPLOYEE)
    seeded = draft(db)
    path = f"/api/v1/management/courses/{seeded['courseId']}"

    assert_error(other.client.delete(path, headers=other.headers()), 404, "COURSE_NOT_FOUND")
    assert_error(employee.client.delete(path, headers=employee.headers()), 403, "FORBIDDEN")
    assert_error(owner.client.delete(path), 403, "CSRF_TOKEN_MISSING")
