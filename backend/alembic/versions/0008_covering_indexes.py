"""Statistics computed from the indexes alone (NFR-04).

Building the indexes takes minutes with months of arrivals. On the production
server they are built before the new version is deployed, with CREATE INDEX
CONCURRENTLY (see deploy/README.md), and only checked for here: a backend that
takes minutes to start would be taken for a broken one and rolled back.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-14 15:30:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index('ix_arrivals_line_stats', 'arrivals', ['route_id', 'service_date'], if_not_exists=True,
    postgresql_include=['delay_seconds', 'scheduled_at', 'feed_version_id', 'trip_id'])
    op.create_index('ix_arrivals_stop_stats', 'arrivals', ['stop_id', 'service_date'], if_not_exists=True,
    postgresql_include=['route_id', 'delay_seconds', 'scheduled_at', 'feed_version_id', 'trip_id'])
    op.create_index('ix_arrivals_rankings', 'arrivals', ['service_date', 'route_id', 'stop_id'], if_not_exists=True,
    postgresql_include=['delay_seconds'])
    op.drop_index('ix_arrivals_route_day', table_name='arrivals')
    op.drop_index('ix_arrivals_stop_day', table_name='arrivals')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_index('ix_arrivals_stop_day', 'arrivals', ['stop_id', 'service_date'])
    op.create_index('ix_arrivals_route_day', 'arrivals', ['route_id', 'service_date'])
    op.drop_index('ix_arrivals_rankings', table_name='arrivals')
    op.drop_index('ix_arrivals_stop_stats', table_name='arrivals')
    op.drop_index('ix_arrivals_line_stats', table_name='arrivals')
