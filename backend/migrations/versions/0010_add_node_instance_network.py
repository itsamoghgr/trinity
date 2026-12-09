"""Add nodes.instance_network: how instances on a Mac are reached.

"private": on Tart's network inside the Mac, through the trinity-jump account (ssh -J).
"bridged": each instance has its own address on the office network and is reached directly.
The Mac's node-agent reports it with every heartbeat.

Revision: 0010
Follows: 0009
Created: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0010'
down_revision: str | None = '0009'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('nodes', sa.Column('instance_network', sa.Text(), server_default='private', nullable=False))
    op.create_check_constraint(
        op.f('ck_nodes_instance_network_allowed_values'), 'nodes', "instance_network IN ('private', 'bridged')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f('ck_nodes_instance_network_allowed_values'), 'nodes', type_='check')
    op.drop_column('nodes', 'instance_network')
