from collections.abc import Sequence

from alembic import op
from app.db.sql_baseline import execute_trigger_replacements

revision: str = "0004_course_readiness_scope"
down_revision: str | None = "0003_media_job_terminal_slots"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COURSE_READINESS_TRIGGERS = ("trg_courses_ready_bi", "trg_courses_status_bu")


def upgrade() -> None:
    execute_trigger_replacements(op.get_bind(), COURSE_READINESS_TRIGGERS)


def downgrade() -> None:
    raise NotImplementedError("Canonical course-readiness trigger replacement is irreversible")
