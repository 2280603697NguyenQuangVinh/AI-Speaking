"""scenario practice sessions and turns

Revision ID: 20260603_01
Revises: 20260421_01
Create Date: 2026-06-03
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260603_01"
down_revision = "20260421_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scenario_practice_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("scenario_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="active"),
        sa.Column("conversation_score", sa.Integer(), nullable=True),
        sa.Column("prosody_score", sa.Integer(), nullable=True),
        sa.Column("overall_score", sa.Integer(), nullable=True),
        sa.Column("overall_feedback_vi", sa.Text(), nullable=True),
        sa.Column("result_json", postgresql.JSONB(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_scenario_practice_sessions_user", "scenario_practice_sessions", ["user_id"])
    op.create_index("ix_scenario_practice_sessions_status", "scenario_practice_sessions", ["status"])

    op.create_table(
        "scenario_practice_turns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scenario_practice_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("exchange_index", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("audio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("audio_records.id"), nullable=True),
        sa.Column("sentence_type", sa.String(), nullable=True),
        sa.Column("semantic_score", sa.Float(), nullable=True),
        sa.Column("semantic_ok", sa.Boolean(), nullable=True),
        sa.Column("semantic_feedback_vi", sa.Text(), nullable=True),
        sa.Column("prosody_score", sa.Float(), nullable=True),
        sa.Column("prosody_confidence", sa.Float(), nullable=True),
        sa.Column("low_confidence", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("f0_user", postgresql.JSONB(), nullable=True),
        sa.Column("f0_reference", postgresql.JSONB(), nullable=True),
        sa.Column("prosody_feedback_vi", sa.Text(), nullable=True),
        sa.Column("reference_source", sa.String(), nullable=True),
        sa.Column("method", sa.String(), nullable=True),
        sa.Column("user_audio_file_url", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_scenario_practice_turns_session",
        "scenario_practice_turns",
        ["session_id", "exchange_index"],
    )


def downgrade() -> None:
    op.drop_table("scenario_practice_turns")
    op.drop_table("scenario_practice_sessions")
