"""People's own accounts on the Macs themselves (macOS, over ssh), and requests for them.

Permissions:
    mac_accounts.use      log in to the Macs themselves with ssh, with their own macOS account (admin gets it)
    mac_accounts.manage   approve requests for it, take it away, delete locked accounts' files (admin gets it)

Tables:
- mac_accounts: one per person who has (or had) mac_accounts.use: their macOS username, the same on every
  Mac, and when they lost access and when the locked account's files are deleted.
- mac_accounts_on_nodes: each account as each Mac last reported it (locked or not, memory, disk, problem).
- mac_account_node_reports: when each Mac last reported its accounts, and a problem stopping it.
- mac_access_requests: people asking for mac_accounts.use; one waiting request per person.

Revision: 0021
Follows: 0020
Created: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Copied here on purpose, not imported from the code: a migration must keep doing exactly
# what it did when it was written, even after the code's permission list changes.
PERMISSIONS = [
    ("mac_accounts.use", "Log in to the Macs themselves with ssh, with their own macOS account"),
    ("mac_accounts.manage", "Approve requests for accounts on the Macs, take access away, and delete locked accounts"),
]

revision: str = '0021'
down_revision: str | None = '0020'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    permissions_table = sa.table("permissions", sa.column("key", sa.Text), sa.column("description", sa.Text))
    op.bulk_insert(permissions_table, [{"key": key, "description": description} for key, description in PERMISSIONS])
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_key)
        SELECT roles.id, permissions.key FROM roles CROSS JOIN permissions
        WHERE roles.name = 'admin' AND permissions.key LIKE 'mac_accounts.%'
        """
    )

    op.create_table('mac_accounts',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('username', sa.Text(), nullable=False),
    sa.Column('access_ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('files_deleted_after', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_mac_accounts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_mac_accounts')),
    sa.UniqueConstraint('user_id', name=op.f('uq_mac_accounts_user_id')),
    sa.UniqueConstraint('username', name=op.f('uq_mac_accounts_username'))
    )

    op.create_table('mac_accounts_on_nodes',
    sa.Column('mac_account_id', sa.UUID(), nullable=False),
    sa.Column('node_id', sa.UUID(), nullable=False),
    sa.Column('state', sa.Text(), nullable=False),
    sa.Column('memory_in_megabytes', sa.Integer(), server_default='0', nullable=False),
    sa.Column('disk_in_megabytes', sa.Integer(), nullable=True),
    sa.Column('problem', sa.Text(), nullable=True),
    sa.Column('reported_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("state IN ('active', 'locked', 'missing')", name=op.f('ck_mac_accounts_on_nodes_state_allowed_values')),
    sa.ForeignKeyConstraint(['mac_account_id'], ['mac_accounts.id'], name=op.f('fk_mac_accounts_on_nodes_mac_account_id_mac_accounts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], name=op.f('fk_mac_accounts_on_nodes_node_id_nodes'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('mac_account_id', 'node_id', name=op.f('pk_mac_accounts_on_nodes'))
    )

    op.create_table('mac_account_node_reports',
    sa.Column('node_id', sa.UUID(), nullable=False),
    sa.Column('problem', sa.Text(), nullable=True),
    sa.Column('reported_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], name=op.f('fk_mac_account_node_reports_node_id_nodes'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('node_id', name=op.f('pk_mac_account_node_reports'))
    )

    op.create_table('mac_access_requests',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('reason', sa.Text(), server_default='', nullable=False),
    sa.Column('status', sa.Text(), server_default='pending', nullable=False),
    sa.Column('reviewed_by_user_id', sa.UUID(), nullable=True),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name=op.f('ck_mac_access_requests_status_allowed_values')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_mac_access_requests_user_id_users'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['reviewed_by_user_id'], ['users.id'], name=op.f('fk_mac_access_requests_reviewed_by_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_mac_access_requests'))
    )
    op.create_index(op.f('ix_mac_access_requests_user_id'), 'mac_access_requests', ['user_id'], unique=False)
    op.create_index(op.f('ix_mac_access_requests_status'), 'mac_access_requests', ['status'], unique=False)
    op.create_index(
        'uq_mac_access_requests_user_id_while_pending', 'mac_access_requests', ['user_id'],
        unique=True, postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index('uq_mac_access_requests_user_id_while_pending', table_name='mac_access_requests')
    op.drop_index(op.f('ix_mac_access_requests_status'), table_name='mac_access_requests')
    op.drop_index(op.f('ix_mac_access_requests_user_id'), table_name='mac_access_requests')
    op.drop_table('mac_access_requests')
    op.drop_table('mac_account_node_reports')
    op.drop_table('mac_accounts_on_nodes')
    op.drop_table('mac_accounts')
    # Taking the permissions away also takes them away from every role and user that had them.
    op.execute("DELETE FROM user_permission_overrides WHERE permission_key LIKE 'mac_accounts.%'")
    op.execute("DELETE FROM role_permissions WHERE permission_key LIKE 'mac_accounts.%'")
    op.execute("DELETE FROM permissions WHERE key LIKE 'mac_accounts.%'")
