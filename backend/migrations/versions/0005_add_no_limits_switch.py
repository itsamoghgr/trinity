"""Add has_no_limits to roles and to user_quota_overrides: a switch that turns off all four limits.

Revision: 0005
Follows: 0004
Created: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('roles', sa.Column('has_no_limits', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('user_quota_overrides', sa.Column('has_no_limits', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade() -> None:
    op.drop_column('user_quota_overrides', 'has_no_limits')
    op.drop_column('roles', 'has_no_limits')
