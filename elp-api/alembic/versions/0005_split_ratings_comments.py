from collections.abc import Sequence

from sqlalchemy import text

from alembic import op
from app.db.sql_baseline import (
    execute_trigger_replacements,
    resolve_baseline_dir,
    select_create_table_statements,
    split_sql_statements,
)

revision: str = "0005_split_ratings_comments"
down_revision: str | None = "0004_course_readiness_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TRIGGERS = (
    "trg_course_comments_reply_owner_bi",
    "trg_course_comments_reply_owner_bu",
    "trg_course_comment_moderation_append_only_bu",
    "trg_course_comment_moderation_append_only_bd",
)

# 旧表 course_reviews 的 CHECK 约束是 1～5 分。本迁移用 canonical 当前的 CREATE TABLE 建新表，
# 新表 CHECK 已经是 1～10；0006 以“CHECK 子句含 between 1 and 5”识别旧量纲，到那时会直接跳过
# 放大。因此量纲必须在拷贝时一次换算，否则旧评分会原值落入 1～10 量表被读成一半。
LEGACY_BACKFILL_STATEMENTS = (
    "INSERT INTO course_ratings (id, course_id, user_id, rating, created_at)"
    " SELECT id, course_id, user_id, rating * 2, created_at FROM course_reviews",
    "INSERT INTO course_comments"
    " (id, course_id, user_id, parent_id, content, moderation_status,"
    "  moderation_version, version, created_at, updated_at)"
    " SELECT id, course_id, user_id, NULL, content, moderation_status,"
    "        moderation_version, version, created_at, updated_at"
    " FROM course_reviews",
    "INSERT INTO course_comments"
    " (id, course_id, user_id, parent_id, content, moderation_status,"
    "  moderation_version, version, created_at, updated_at)"
    " SELECT UUID(), parent.course_id, reply.lecturer_id, reply.review_id,"
    "        reply.content, 'VISIBLE', 0, reply.version, reply.created_at, reply.updated_at"
    " FROM review_replies reply"
    " JOIN course_comments parent ON parent.id = reply.review_id",
    "INSERT INTO course_comment_moderation_records"
    " (id, comment_id, operator_id, action, reason, request_id, created_at)"
    " SELECT id, review_id, operator_id, action, reason, request_id, created_at"
    " FROM review_moderation_records",
)


def upgrade() -> None:
    connection = op.get_bind()
    exists = connection.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.tables"
            " WHERE table_schema = DATABASE() AND table_name = 'course_comments'"
        )
    ).scalar_one()
    if exists:
        return

    for statement in (
        "DROP VIEW IF EXISTS v_course_reviews_public",
        "DROP VIEW IF EXISTS v_lecturer_pending_replies",
        "DROP VIEW IF EXISTS v_course_catalog",
        "DROP TRIGGER IF EXISTS trg_review_replies_owner_bi",
        "DROP TRIGGER IF EXISTS trg_review_replies_owner_bu",
        "DROP TRIGGER IF EXISTS trg_review_moderation_append_only_bu",
        "DROP TRIGGER IF EXISTS trg_review_moderation_append_only_bd",
    ):
        connection.exec_driver_sql(statement)

    for statement in select_create_table_statements(
        ("course_ratings", "course_comments", "course_comment_moderation_records")
    ):
        connection.exec_driver_sql(statement)

    for statement in LEGACY_BACKFILL_STATEMENTS:
        connection.exec_driver_sql(statement)

    for table in ("review_replies", "review_moderation_records", "course_reviews"):
        connection.exec_driver_sql(f"DROP TABLE {table}")

    execute_trigger_replacements(connection, NEW_TRIGGERS)
    views_file = resolve_baseline_dir() / "schema/03_views.sql"
    for statement in split_sql_statements(views_file.read_text(encoding="utf-8")):
        connection.exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("The rating/comment split migration is irreversible")
