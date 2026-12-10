"""Add nodes.backup_copy_username and nodes.backup_copy_public_key: copying database backups between Macs.

backup_copy_username: the macOS user the Mac runs Trinity as; Mac #1 copies backups to it over ssh.
backup_copy_public_key: set on Mac #1 only, the ssh key it copies backups with; the other Macs let it
in, restricted to dropping backup files.
Both are sent by setup-mac.sh with the Mac's agent token.

Revision: 0013
Follows: 0012
Created: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0013'
down_revision: str | None = '0012'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('nodes', sa.Column('backup_copy_username', sa.Text(), nullable=True))
    op.add_column('nodes', sa.Column('backup_copy_public_key', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('nodes', 'backup_copy_public_key')
    op.drop_column('nodes', 'backup_copy_username')
