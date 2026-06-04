"""add waveform columns to scenario practice turns

Revision ID: 20260603_02
Revises: 20260603_01
Create Date: 2026-06-03
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260603_02"
down_revision = "20260603_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scenario_practice_turns",
        sa.Column("waveform_user", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "scenario_practice_turns",
        sa.Column("waveform_reference", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "scenario_practice_turns",
        sa.Column("reference_audio_file_url", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("scenario_practice_turns", "reference_audio_file_url")
    op.drop_column("scenario_practice_turns", "waveform_reference")
    op.drop_column("scenario_practice_turns", "waveform_user")
