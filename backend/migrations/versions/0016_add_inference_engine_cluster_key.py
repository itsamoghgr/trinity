"""Add system_settings.inference_engine_cluster_key: the secret that lets Trinity's Macs form one exo cluster.

exo turns it into the key that encrypts the traffic between Macs, so an exo outside Trinity (on the
office network, with the same version) cannot join. Made by the backend the first time a Mac asks for it,
handed only to Macs with their agent token, and never shown in the portal.

Revision: 0016
Follows: 0015
Created: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0016'
down_revision: str | None = '0015'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('system_settings', sa.Column('inference_engine_cluster_key', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('system_settings', 'inference_engine_cluster_key')
