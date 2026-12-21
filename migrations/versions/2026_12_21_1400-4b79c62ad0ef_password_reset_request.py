"""Добавить запросы восстановления пароля"""

import sqlalchemy as sa
from alembic import op

revision = "4b79c62ad0ef"
down_revision = "7543315aa92f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создать таблицу действующих запросов сброса пароля."""
    op.create_table(
        "password_reset_request",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("token_hash", sa.LargeBinary(32), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    """Удалить таблицу запросов сброса пароля."""
    op.drop_table("password_reset_request")
