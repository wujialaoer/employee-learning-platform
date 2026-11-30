from collections.abc import Sequence

from alembic import op
from app.db.sql_baseline import execute_trigger_replacements

revision: str = "0007_open_comment_replies"
down_revision: str | None = "0006_rating_ten_and_self_reply"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_TRIGGERS = (
    "trg_course_comments_reply_owner_bi",
    "trg_course_comments_reply_owner_bu",
)


def upgrade() -> None:
    execute_trigger_replacements(op.get_bind(), NEW_TRIGGERS)


def downgrade() -> None:
    raise NotImplementedError("The open comment reply migration is irreversible")
