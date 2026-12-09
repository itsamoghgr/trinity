"""Add instance_open_ports: the TCP ports the owner opened in a bridged instance's firewall.

Revision: 0012
Follows: 0011
Created: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0012'
down_revision: str | None = '0011'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'instance_open_ports',
        sa.Column('instance_id', sa.Uuid(), nullable=False),
        sa.Column('port', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('port BETWEEN 1 AND 65535 AND port <> 22', name=op.f('ck_instance_open_ports_port_allowed')),
        sa.ForeignKeyConstraint(
            ['instance_id'], ['instances.id'], name=op.f('fk_instance_open_ports_instance_id_instances'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('instance_id', 'port', name=op.f('pk_instance_open_ports')),
    )


def downgrade() -> None:
    op.drop_table('instance_open_ports')
