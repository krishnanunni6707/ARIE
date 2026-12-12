"""Add project drafts and manual planning tables."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261212_03"
down_revision: Union[str, None] = "20261212_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "project_drafts",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column(
            "title",
            sa.String(length=300),
            server_default="Untitled paper",
            nullable=False,
        ),
        sa.Column(
            "content",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text(
                """'{"type":"doc","content":[{"type":"paragraph"}]}'::jsonb"""
            ),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("project_id"),
    )
    op.create_table(
        "plan_stages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default="not_started", nullable=False
        ),
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("owner", sa.String(length=80), server_default="You", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('not_started', 'in_progress', 'completed')",
            name="ck_plan_stages_status",
        ),
        sa.CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_plan_stages_progress"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_plan_stages_project_id", "plan_stages", ["project_id"])
    op.create_table(
        "plan_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("stage_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="todo", nullable=False),
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("owner", sa.String(length=80), server_default="You", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('todo', 'in_progress', 'done')", name="ck_plan_tasks_status"
        ),
        sa.CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_plan_tasks_progress"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["stage_id"], ["plan_stages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_plan_tasks_project_id", "plan_tasks", ["project_id"])
    op.create_index("ix_plan_tasks_stage_id", "plan_tasks", ["stage_id"])


def downgrade() -> None:
    op.drop_index("ix_plan_tasks_stage_id", table_name="plan_tasks")
    op.drop_index("ix_plan_tasks_project_id", table_name="plan_tasks")
    op.drop_table("plan_tasks")
    op.drop_index("ix_plan_stages_project_id", table_name="plan_stages")
    op.drop_table("plan_stages")
    op.drop_table("project_drafts")
