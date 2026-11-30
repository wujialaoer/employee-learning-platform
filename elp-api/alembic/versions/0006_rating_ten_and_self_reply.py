from collections.abc import Sequence

from sqlalchemy import text

from alembic import op
from app.db.sql_baseline import execute_trigger_replacements

revision: str = "0006_rating_ten_and_self_reply"
down_revision: str | None = "0005_split_ratings_comments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TRIGGERS = (
    "trg_course_comments_reply_owner_bi",
    "trg_course_comments_reply_owner_bu",
)


def upgrade() -> None:
    connection = op.get_bind()
    old_scale = connection.execute(
        text(
            "SELECT COUNT(*) FROM information_schema.CHECK_CONSTRAINTS"
            " WHERE CONSTRAINT_SCHEMA = DATABASE()"
            " AND TABLE_NAME = 'course_ratings'"
            " AND CONSTRAINT_NAME = 'ck_course_ratings_rating'"
            " AND LOWER(CHECK_CLAUSE) LIKE '%between 1 and 5%'"
        )
    ).scalar_one()
    if old_scale:
        connection.exec_driver_sql(
            "ALTER TABLE course_ratings DROP CONSTRAINT ck_course_ratings_rating"
        )
        connection.exec_driver_sql(
            "UPDATE course_ratings SET rating = rating * 2 WHERE rating BETWEEN 1 AND 5"
        )
        connection.exec_driver_sql(
            "ALTER TABLE course_ratings ADD CONSTRAINT ck_course_ratings_rating"
            " CHECK (rating BETWEEN 1 AND 10)"
        )
    execute_trigger_replacements(connection, NEW_TRIGGERS)


def downgrade() -> None:
    raise NotImplementedError("The ten-point rating and self-reply migration is irreversible")
