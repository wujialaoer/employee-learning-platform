from collections.abc import Sequence

from alembic import op
from app.db.sql_baseline import execute_trigger_replacements

revision: str = "0002_curriculum_freeze"
down_revision: str | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CURRICULUM_FREEZE_TRIGGERS = (
    "trg_chapters_delete_guard_bd",
    "trg_videos_delete_guard_bd",
    "trg_chapters_course_status_bi",
    "trg_chapters_course_status_bu",
    "trg_chapters_course_status_bd",
    "trg_videos_chapter_status_bi",
    "trg_videos_chapter_status_bu",
    "trg_videos_chapter_status_bd",
)


def upgrade() -> None:
    execute_trigger_replacements(op.get_bind(), CURRICULUM_FREEZE_TRIGGERS)


def downgrade() -> None:
    raise NotImplementedError("Canonical curriculum-freeze trigger replacement is irreversible")
