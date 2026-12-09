"""Let a Mac be removed once its instances are deleted: deleted instances keep their history, without the Mac.

Before this, any instance row, even a deleted one, blocked removing its Mac (ON DELETE RESTRICT).
Removing a Mac that still has instances is refused by NodeService, not by the database.

Revision: 0007
Follows: 0006
Created: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint('fk_instances_node_id_nodes', 'instances', type_='foreignkey')
    op.create_foreign_key(
        'fk_instances_node_id_nodes', 'instances', 'nodes', ['node_id'], ['id'], ondelete='SET NULL'
    )


def downgrade() -> None:
    op.drop_constraint('fk_instances_node_id_nodes', 'instances', type_='foreignkey')
    op.create_foreign_key(
        'fk_instances_node_id_nodes', 'instances', 'nodes', ['node_id'], ['id'], ondelete='RESTRICT'
    )
