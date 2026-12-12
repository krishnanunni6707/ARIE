"""Add scholarly paper search cache and saved papers."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261212_02"
down_revision: Union[str, None] = "20261212_01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "search_cache",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_table(
        "saved_papers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("external_id", sa.String(length=500), nullable=True),
        sa.Column("doi", sa.String(length=500), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("authors", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("venue", sa.String(length=1000), nullable=True),
        sa.Column("abstract", sa.Text(), nullable=True),
        sa.Column("citation_count", sa.Integer(), nullable=True),
        sa.Column("oa_pdf_url", sa.String(length=2000), nullable=True),
        sa.Column("url", sa.String(length=2000), nullable=True),
        sa.Column(
            "referenced_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("doi_key", sa.String(length=500), nullable=True),
        sa.Column("title_year_key", sa.String(length=64), nullable=True),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_saved_papers_project_doi",
        "saved_papers",
        ["project_id", "doi_key"],
        unique=True,
    )
    op.create_index(
        "uq_saved_papers_project_title_year",
        "saved_papers",
        ["project_id", "title_year_key"],
        unique=True,
    )
    op.create_index("ix_saved_papers_project_id", "saved_papers", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_saved_papers_project_id", table_name="saved_papers")
    op.drop_index("uq_saved_papers_project_title_year", table_name="saved_papers")
    op.drop_index("uq_saved_papers_project_doi", table_name="saved_papers")
    op.drop_table("saved_papers")
    op.drop_table("search_cache")
