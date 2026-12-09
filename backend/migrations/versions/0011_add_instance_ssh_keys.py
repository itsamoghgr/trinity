"""Add instance_ssh_keys: which of the owner's SSH keys may log in to each instance.

Instances that exist already get all of their owner's current keys, as they had until now.

Revision: 0011
Follows: 0010
Created: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0011'
down_revision: str | None = '0010'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'instance_ssh_keys',
        sa.Column('instance_id', sa.Uuid(), nullable=False),
        sa.Column('ssh_key_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(
            ['instance_id'], ['instances.id'], name=op.f('fk_instance_ssh_keys_instance_id_instances'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['ssh_key_id'], ['ssh_keys.id'], name=op.f('fk_instance_ssh_keys_ssh_key_id_ssh_keys'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('instance_id', 'ssh_key_id', name=op.f('pk_instance_ssh_keys')),
    )
    op.create_index(op.f('ix_instance_ssh_keys_ssh_key_id'), 'instance_ssh_keys', ['ssh_key_id'], unique=False)
    op.execute(
        """
        INSERT INTO instance_ssh_keys (instance_id, ssh_key_id)
        SELECT instances.id, ssh_keys.id
        FROM instances
        JOIN ssh_keys ON ssh_keys.user_id = instances.owner_user_id
        WHERE instances.deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_instance_ssh_keys_ssh_key_id'), table_name='instance_ssh_keys')
    op.drop_table('instance_ssh_keys')
