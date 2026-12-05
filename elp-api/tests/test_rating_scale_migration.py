"""0005 旧评分回填的量纲换算回归（CR-16）。

旧库的 ``course_reviews`` 约束为 1～5 分；拆分迁移用 canonical 当前的建表语句建
``course_ratings``（CHECK 已是 1～10），0006 不会再识别出旧量纲，所以放大必须在 0005 的
回填语句里完成。
"""

from __future__ import annotations

import importlib.util
import inspect
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from tests.test_courses_support import isolated_database, isolated_engine

MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "0005_split_ratings_comments.py"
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


def _load_migration() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "migration_0005_split_ratings_comments", MIGRATION_FILE
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_legacy_backfill_moves_ratings_onto_the_ten_point_scale(db: Session) -> None:
    migration = _load_migration()
    statements: tuple[str, ...] = migration.LEGACY_BACKFILL_STATEMENTS
    backfill = [item for item in statements if item.startswith("INSERT INTO course_ratings")]
    assert len(backfill) == 1
    # 升级路径必须消费同一组语句，避免测试与迁移各写一份而漂移。
    assert "LEGACY_BACKFILL_STATEMENTS" in inspect.getsource(migration.upgrade)

    # 会话级临时表遮蔽同名基表，列与 CHECK 取自拆分前后的 canonical 定义，会话结束自动销毁。
    db.execute(
        text(
            "CREATE TEMPORARY TABLE course_reviews ("
            " id CHAR(36) NOT NULL PRIMARY KEY, course_id CHAR(36) NOT NULL,"
            " user_id CHAR(36) NOT NULL, rating TINYINT UNSIGNED NOT NULL,"
            " created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),"
            " CONSTRAINT ck_legacy_review_rating CHECK (rating BETWEEN 1 AND 5))"
        )
    )
    db.execute(
        text(
            "CREATE TEMPORARY TABLE course_ratings ("
            " id CHAR(36) NOT NULL PRIMARY KEY, course_id CHAR(36) NOT NULL,"
            " user_id CHAR(36) NOT NULL, rating TINYINT UNSIGNED NOT NULL,"
            " created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),"
            " CONSTRAINT ck_new_rating CHECK (rating BETWEEN 1 AND 10))"
        )
    )
    for score in (1, 2, 3, 4, 5):
            params = {
                "id": str(uuid4()),
                "course_id": str(uuid4()),
                "user_id": str(uuid4()),
                "rating": score,
            }
            db.execute(
                text(
                    "INSERT INTO course_reviews (id, course_id, user_id, rating)"
                    " VALUES (:id, :course_id, :user_id, :rating)"
                ),
                params,
            )

    db.execute(text(backfill[0]))

    ratings = db.execute(text("SELECT rating FROM course_ratings ORDER BY rating")).scalars().all()
    assert ratings == [2, 4, 6, 8, 10]
