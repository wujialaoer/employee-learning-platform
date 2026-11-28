from collections.abc import Sequence

from alembic import op
from app.db.sql_baseline import execute_trigger_replacements

revision: str = "0003_media_job_terminal_slots"
down_revision: str | None = "0002_curriculum_freeze"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MEDIA_DEDUPE_TRIGGERS = ("trg_media_jobs_dedupe_bi", "trg_media_jobs_dedupe_bu")


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        "ALTER TABLE media_jobs"
        " MODIFY active_video_slot TINYINT(1) GENERATED ALWAYS AS"
        " (IF(status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
        " AND video_id IS NOT NULL, 1, NULL)) STORED,"
        " MODIFY active_course_slot TINYINT(1) GENERATED ALWAYS AS"
        " (IF(status IN ('PENDING', 'RUNNING', 'RETRY_WAIT')"
        " AND course_id IS NOT NULL, 1, NULL)) STORED"
    )
    execute_trigger_replacements(op.get_bind(), MEDIA_DEDUPE_TRIGGERS)


def downgrade() -> None:
    raise NotImplementedError("Canonical media terminal-slot correction is irreversible")
