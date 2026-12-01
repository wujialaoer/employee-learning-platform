from collections.abc import Sequence

from alembic import op
from app.db.sql_baseline import execute_trigger_replacements

# 触发器语句体统一取自 preparation/database/schema/02_constraints_indexes.sql（AGENTS §5.3
# 要求不得并行维护两套结构）。因此在全新库上 0001 已安装同一语句，0006/0007 成为幂等重放；
# 只有从旧库升级时才会真正替换。修改该触发器会同时影响这两个迁移的语义，属预期的单一事实源。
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
