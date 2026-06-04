"""add pitch foundation tables

Revision ID: 20260421_01
Revises:
Create Date: 2026-04-21
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20260421_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pitch_patterns",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("surface_form", sa.String(), nullable=False),
        sa.Column("reading_kana", sa.String(), nullable=False),
        sa.Column("jlpt_level", sa.String(), nullable=False),
        sa.Column("accent_type", sa.String(), nullable=False),
        sa.Column("drop_position", sa.Integer(), nullable=False),
        sa.Column("hl_pattern", sa.String(), nullable=True),
        sa.Column("mora_count", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(), nullable=False, server_default="kanjium"),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("surface_form", "reading_kana", name="uq_surface_reading"),
    )

    op.create_table(
        "pitch_analysis_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("audio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("audio_records.id"), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("transcript", sa.String(), nullable=True),
        sa.Column("normalized_reading", sa.String(), nullable=True),
        sa.Column("detected_accent_type", sa.String(), nullable=True),
        sa.Column("expected_accent_type", sa.String(), nullable=True),
        sa.Column("detected_hl_pattern", sa.String(), nullable=True),
        sa.Column("expected_hl_pattern", sa.String(), nullable=True),
        sa.Column("match_percent", sa.Float(), nullable=True),
        sa.Column("pitch_score", sa.Float(), nullable=True),
        sa.Column("error_details_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("contour_data_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("mora_segments_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "scoring_breakdowns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("audio_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("audio_records.id"), nullable=True),
        sa.Column("rule_pitch_score", sa.Float(), nullable=True),
        sa.Column("dolphin_soe_score", sa.Float(), nullable=True),
        sa.Column("fluency_score", sa.Float(), nullable=True),
        sa.Column("asr_confidence_score", sa.Float(), nullable=True),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("weights_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("scoring_breakdowns")
    op.drop_table("pitch_analysis_records")
    op.drop_table("pitch_patterns")
