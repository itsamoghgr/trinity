"""Create roles, permissions and users, and add the permission list and the admin and employee roles.

Revision: 0001
Follows: 
Created: 2026-12-09 02:28:02.696739
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Copied here on purpose, not imported from the code: a migration must keep doing exactly
# what it did when it was written, even after the code's permission list changes.
PERMISSIONS = [
    ("access_requests.review", "Approve or reject access requests"),
    ("audit_logs.view", "Read the audit log"),
    ("instance_images.manage", "Add or disable base images for instances"),
    ("instances.create", "Create and manage your own instances"),
    ("instances.manage_all", "Start, stop or delete anyone's instances"),
    ("instances.view_all", "See everyone's instances"),
    ("nodes.manage", "Manage the Mac Studios"),
    ("nodes.view", "See the Mac Studios and their free capacity"),
    ("quotas.manage", "Change quotas for roles and users"),
    ("roles.manage", "Create and edit roles, their permissions and per-user overrides"),
    ("users.manage", "Edit, disable or enable users and create invite links"),
    ("users.view", "See the user list"),
]

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('permissions',
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('key', name=op.f('pk_permissions'))
    )
    op.create_table('roles',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), server_default='', nullable=False),
    sa.Column('is_system_role', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('default_maximum_instances', sa.Integer(), nullable=False),
    sa.Column('default_maximum_cpu_cores', sa.Integer(), nullable=False),
    sa.Column('default_maximum_memory_in_gigabytes', sa.Integer(), nullable=False),
    sa.Column('default_maximum_disk_in_gigabytes', sa.Integer(), nullable=False),
    sa.Column('instance_lifetime_in_days', sa.Integer(), nullable=True),
    sa.Column('deletion_grace_period_in_days', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('default_maximum_cpu_cores >= 0', name=op.f('ck_roles_default_maximum_cpu_cores_not_negative')),
    sa.CheckConstraint('default_maximum_disk_in_gigabytes >= 0', name=op.f('ck_roles_default_maximum_disk_in_gigabytes_not_negative')),
    sa.CheckConstraint('default_maximum_instances >= 0', name=op.f('ck_roles_default_maximum_instances_not_negative')),
    sa.CheckConstraint('default_maximum_memory_in_gigabytes >= 0', name=op.f('ck_roles_default_maximum_memory_in_gigabytes_not_negative')),
    sa.CheckConstraint('deletion_grace_period_in_days >= 0', name=op.f('ck_roles_deletion_grace_period_in_days_not_negative')),
    sa.CheckConstraint('instance_lifetime_in_days IS NULL OR instance_lifetime_in_days > 0', name=op.f('ck_roles_instance_lifetime_in_days_positive')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_roles')),
    sa.UniqueConstraint('name', name=op.f('uq_roles_name'))
    )
    op.create_table('role_permissions',
    sa.Column('role_id', sa.UUID(), nullable=False),
    sa.Column('permission_key', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['permission_key'], ['permissions.key'], name=op.f('fk_role_permissions_permission_key_permissions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_role_permissions_role_id_roles'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('role_id', 'permission_key', name=op.f('pk_role_permissions'))
    )
    op.create_table('users',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('email', sa.Text(), nullable=False),
    sa.Column('full_name', sa.Text(), nullable=False),
    sa.Column('role_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Text(), server_default='invited', nullable=False),
    sa.Column('invited_by_user_id', sa.UUID(), nullable=True),
    sa.Column('disabled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('invited', 'active', 'disabled')", name=op.f('ck_users_status_allowed_values')),
    sa.ForeignKeyConstraint(['invited_by_user_id'], ['users.id'], name=op.f('fk_users_invited_by_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_users_role_id_roles'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_index(op.f('ix_users_role_id'), 'users', ['role_id'], unique=False)
    op.create_table('user_permission_overrides',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('permission_key', sa.Text(), nullable=False),
    sa.Column('effect', sa.Text(), nullable=False),
    sa.Column('created_by_user_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("effect IN ('grant', 'deny')", name=op.f('ck_user_permission_overrides_effect_allowed_values')),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], name=op.f('fk_user_permission_overrides_created_by_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['permission_key'], ['permissions.key'], name=op.f('fk_user_permission_overrides_permission_key_permissions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_permission_overrides_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'permission_key', name=op.f('pk_user_permission_overrides'))
    )
    op.create_table('user_quota_overrides',
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('maximum_instances', sa.Integer(), nullable=True),
    sa.Column('maximum_cpu_cores', sa.Integer(), nullable=True),
    sa.Column('maximum_memory_in_gigabytes', sa.Integer(), nullable=True),
    sa.Column('maximum_disk_in_gigabytes', sa.Integer(), nullable=True),
    sa.Column('updated_by_user_id', sa.UUID(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('maximum_cpu_cores >= 0', name=op.f('ck_user_quota_overrides_maximum_cpu_cores_not_negative')),
    sa.CheckConstraint('maximum_disk_in_gigabytes >= 0', name=op.f('ck_user_quota_overrides_maximum_disk_in_gigabytes_not_negative')),
    sa.CheckConstraint('maximum_instances >= 0', name=op.f('ck_user_quota_overrides_maximum_instances_not_negative')),
    sa.CheckConstraint('maximum_memory_in_gigabytes >= 0', name=op.f('ck_user_quota_overrides_maximum_memory_in_gigabytes_not_negative')),
    sa.ForeignKeyConstraint(['updated_by_user_id'], ['users.id'], name=op.f('fk_user_quota_overrides_updated_by_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_quota_overrides_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_user_quota_overrides'))
    )

    # ── Starting data ────────────────────────────────────────────────────────
    permissions_table = sa.table("permissions", sa.column("key", sa.Text), sa.column("description", sa.Text))
    op.bulk_insert(permissions_table, [{"key": key, "description": description} for key, description in PERMISSIONS])

    # admin: every permission, instances never expire. employee: creates their own instances, 30-day lifetime.
    op.execute(
        """
        INSERT INTO roles (
            name, description, is_system_role,
            default_maximum_instances, default_maximum_cpu_cores,
            default_maximum_memory_in_gigabytes, default_maximum_disk_in_gigabytes,
            instance_lifetime_in_days, deletion_grace_period_in_days
        ) VALUES
            ('admin', 'Full access to everything in Trinity.', true, 3, 8, 16, 200, NULL, 7),
            ('employee', 'Creates and manages their own instances.', true, 3, 8, 16, 200, 30, 7)
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_key)
        SELECT roles.id, permissions.key FROM roles CROSS JOIN permissions WHERE roles.name = 'admin'
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_key)
        SELECT roles.id, 'instances.create' FROM roles WHERE roles.name = 'employee'
        """
    )


def downgrade() -> None:
    op.drop_table('user_quota_overrides')
    op.drop_table('user_permission_overrides')
    op.drop_index(op.f('ix_users_role_id'), table_name='users')
    op.drop_table('users')
    op.drop_table('role_permissions')
    op.drop_table('roles')
    op.drop_table('permissions')
