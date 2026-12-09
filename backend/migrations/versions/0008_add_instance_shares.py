"""Add instance_shares: the people an owner shared an instance with (they may log in over SSH).

Revision: 0008
Follows: 0007
Created: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'instance_shares',
        sa.Column('instance_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('shared_by_user_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(
            ['instance_id'], ['instances.id'], name=op.f('fk_instance_shares_instance_id_instances'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], name=op.f('fk_instance_shares_user_id_users'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['shared_by_user_id'], ['users.id'], name=op.f('fk_instance_shares_shared_by_user_id_users'),
            ondelete='SET NULL',
        ),
        sa.PrimaryKeyConstraint('instance_id', 'user_id', name=op.f('pk_instance_shares')),
    )
    op.create_index(op.f('ix_instance_shares_user_id'), 'instance_shares', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_instance_shares_user_id'), table_name='instance_shares')
    op.drop_table('instance_shares')
