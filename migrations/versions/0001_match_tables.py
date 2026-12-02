"""create match tables

Revision ID: 0001_match_tables
Revises:
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_match_tables"
down_revision = None
branch_labels = None
depends_on = None


def _audited_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "match_snapshot",
        *_audited_columns(),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("generated_at", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("run_id", name="uq_match_snapshot_run_id"),
    )
    op.create_index("ix_match_snapshot_org_id", "match_snapshot", ["org_id"])
    op.create_index("ix_match_snapshot_site_id", "match_snapshot", ["site_id"])

    op.create_table(
        "match_factor",
        *_audited_columns(),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("factor", sa.String(64), nullable=False),
        sa.Column("contribution", sa.Numeric(10, 2), nullable=False),
        sa.Column("template_key", sa.String(64), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("capability_ref", sa.Integer(), nullable=True),
        sa.Column("tag_ref", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["snapshot_id"], ["match_snapshot.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_match_factor_org_id", "match_factor", ["org_id"])
    op.create_index("ix_match_factor_site_id", "match_factor", ["site_id"])
    op.create_index("ix_match_factor_snapshot_id", "match_factor", ["snapshot_id"])

    op.create_table(
        "match_reason",
        *_audited_columns(),
        sa.Column("snapshot_id", sa.Uuid(), nullable=False),
        sa.Column("factor", sa.String(64), nullable=False),
        sa.Column("contribution", sa.Numeric(10, 2), nullable=False),
        sa.Column("rank_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["snapshot_id"], ["match_snapshot.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_match_reason_org_id", "match_reason", ["org_id"])
    op.create_index("ix_match_reason_site_id", "match_reason", ["site_id"])
    op.create_index("ix_match_reason_snapshot_id", "match_reason", ["snapshot_id"])
    op.create_unique_constraint(
        "uq_match_reason_replay_once", "match_reason", ["snapshot_id", "rank_index"]
    )


def downgrade() -> None:
    op.drop_table("match_reason")
    op.drop_table("match_factor")
    op.drop_table("match_snapshot")
