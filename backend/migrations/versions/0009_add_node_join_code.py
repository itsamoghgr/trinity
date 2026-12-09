"""Add node_join_codes: the one code that lets a Mac add itself to Trinity (setup-mac.sh node).

The backend fills the row the first time the code is needed, from NODE_JOIN_CODE in deploy/.env.

Revision: 0009
Follows: 0008
Created: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0009'
down_revision: str | None = '0008'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'node_join_codes',
        sa.Column('id', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('code', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('id = 1', name=op.f('ck_node_join_codes_only_one_row')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_node_join_codes')),
    )


def downgrade() -> None:
    op.drop_table('node_join_codes')
