from collections.abc import Sequence

from sqlalchemy import text

from alembic import op
from app.db.sql_baseline import (
    execute_trigger_replacements,
    resolve_baseline_dir,
    split_sql_statements,
)

revision: str = "0008_contract_1222_core"
down_revision: str | None = "0007_open_comment_replies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DROPPED_TRIGGERS = (
    "trg_learning_assist_sensitive_bi",
    "trg_learning_assist_sensitive_bu",
    "trg_ai_question_logs_sensitive_bi",
    "trg_ai_question_logs_sensitive_bu",
    "trg_quiz_questions_active_attempt_bd",
    "trg_quiz_options_active_attempt_bd",
    "trg_quiz_questions_scope_bu",
    "trg_quiz_options_scope_bu",
    "trg_quiz_answers_submitted_bi",
    "trg_quiz_attempts_snapshot_bu",
    "trg_quiz_attempts_submit_bu",
    "trg_quiz_answers_attempt_scope_bu",
    "trg_quiz_answers_submitted_bd",
    "trg_quiz_attempts_submitted_bd",
)

DROPPED_TABLES = (
    "quiz_answers",
    "quiz_attempts",
    "quiz_options",
    "quiz_questions",
    "quizzes",
    "ai_question_logs",
    "learning_assist_contents",
)

UPDATED_TRIGGERS = (
    "trg_courses_status_bu",
    "trg_course_comments_reply_owner_bi",
    "trg_course_comments_reply_owner_bu",
    "trg_media_jobs_dedupe_bi",
    "trg_media_jobs_dedupe_bu",
)


def upgrade() -> None:
    connection = op.get_bind()

    connection.exec_driver_sql("DROP VIEW IF EXISTS v_available_quizzes")

    for trigger in DROPPED_TRIGGERS:
        connection.exec_driver_sql(f"DROP TRIGGER IF EXISTS {trigger}")

    for table in DROPPED_TABLES:
        connection.exec_driver_sql(f"DROP TABLE IF EXISTS {table}")

    has_sensitivity = connection.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.COLUMNS"
            " WHERE TABLE_SCHEMA = DATABASE()"
            " AND TABLE_NAME = 'courses' AND COLUMN_NAME = 'sensitivity'"
        )
    ).scalar_one()
    if has_sensitivity:
        # 先替换课程状态触发器再删列，避免旧触发器残留对 sensitivity 的引用。
        execute_trigger_replacements(connection, ("trg_courses_status_bu",))
        connection.exec_driver_sql("ALTER TABLE courses DROP COLUMN sensitivity")

    media_type = connection.execute(
        text(
            "SELECT COLUMN_TYPE FROM information_schema.COLUMNS"
            " WHERE TABLE_SCHEMA = DATABASE()"
            " AND TABLE_NAME = 'media_jobs' AND COLUMN_NAME = 'type'"
        )
    ).scalar_one_or_none()
    if media_type != "enum('VIDEO_METADATA','COVER_EXTRACT')":
        connection.exec_driver_sql(
            "DELETE FROM media_jobs WHERE type NOT IN ('VIDEO_METADATA', 'COVER_EXTRACT')"
        )
        for constraint_name in ("ck_media_jobs_scope", "ck_media_jobs_content_scope"):
            exists = connection.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS"
                    " WHERE CONSTRAINT_SCHEMA = DATABASE()"
                    " AND TABLE_NAME = 'media_jobs'"
                    " AND CONSTRAINT_NAME = :name"
                ),
                {"name": constraint_name},
            ).scalar_one()
            if exists:
                connection.exec_driver_sql(
                    f"ALTER TABLE media_jobs DROP CONSTRAINT {constraint_name}"
                )
        connection.exec_driver_sql(
            "ALTER TABLE media_jobs"
            " MODIFY COLUMN type ENUM('VIDEO_METADATA','COVER_EXTRACT') NOT NULL,"
            " ADD CONSTRAINT ck_media_jobs_scope CHECK ("
            "  (type = 'VIDEO_METADATA' AND course_id IS NULL"
            "   AND video_id IS NOT NULL AND resource_id = video_id)"
            "  OR (type = 'COVER_EXTRACT' AND course_id IS NOT NULL"
            "   AND video_id IS NOT NULL AND resource_id = course_id)"
            " ),"
            " ADD CONSTRAINT ck_media_jobs_content_scope CHECK ("
            "  (type = 'VIDEO_METADATA' AND course_id IS NULL)"
            "  OR (type = 'COVER_EXTRACT' AND course_id IS NOT NULL)"
            " )"
        )

    execute_trigger_replacements(connection, UPDATED_TRIGGERS)

    views_file = resolve_baseline_dir() / "schema/03_views.sql"
    for statement in split_sql_statements(views_file.read_text(encoding="utf-8")):
        connection.exec_driver_sql(statement)


def downgrade() -> None:
    raise NotImplementedError("The 1222 core scope contraction migration is irreversible")
