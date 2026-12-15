"""Departures from the first stop of each trip (US-17).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-14 21:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('departures',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('service_date', sa.Date(), nullable=False),
    sa.Column('feed_version_id', sa.Integer(), nullable=True),
    sa.Column('trip_id', sa.Text(), nullable=False),
    sa.Column('route_id', sa.Text(), nullable=False),
    sa.Column('stop_id', sa.Text(), nullable=False),
    sa.Column('stop_sequence', sa.SmallInteger(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('delay_seconds', sa.Integer(), nullable=False),
    sa.Column('vehicle_id', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['feed_version_id'], ['feed_versions.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('service_date', 'trip_id')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('departures')
