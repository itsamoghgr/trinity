"""Add creating progress to instances: the node-agent's current step, the image download percentage,
and when the status last changed (the portal shows how long the current step has taken).

Revision: 0006
Follows: 0005
Created: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('instances', sa.Column('status_changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False))
    op.add_column('instances', sa.Column('creation_step', sa.Text(), nullable=True))
    op.add_column('instances', sa.Column('download_percent', sa.Integer(), nullable=True))
    # Existing instances: the best guess for when their status last changed.
    op.execute("UPDATE instances SET status_changed_at = updated_at")


def downgrade() -> None:
    op.drop_column('instances', 'download_percent')
    op.drop_column('instances', 'creation_step')
    op.drop_column('instances', 'status_changed_at')
