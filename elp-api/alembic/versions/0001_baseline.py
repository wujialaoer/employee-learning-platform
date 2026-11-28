from collections.abc import Sequence

from alembic import op
from app.db.sql_baseline import execute_baseline

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    execute_baseline(op.get_bind())


def downgrade() -> None:
    raise NotImplementedError("The canonical SQL baseline is irreversible")
