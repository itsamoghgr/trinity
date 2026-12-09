"""Create ssh_keys, nodes, instance_images and instances, and add the Ubuntu 24.04 base image.

Revision: 0002
Follows: 0001
Created: 2026-12-09 02:49:52.622771
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('instance_images',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('tart_image', sa.Text(), nullable=False),
    sa.Column('default_username', sa.Text(), nullable=False),
    sa.Column('minimum_disk_in_gigabytes', sa.Integer(), nullable=False),
    sa.Column('is_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_instance_images')),
    sa.UniqueConstraint('name', name=op.f('uq_instance_images_name'))
    )
    op.create_table('nodes',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('agent_url', sa.Text(), nullable=False),
    sa.Column('agent_token', sa.Text(), nullable=False),
    sa.Column('public_address', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), server_default='offline', nullable=False),
    sa.Column('total_cpu_cores', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('total_memory_in_gigabytes', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('total_disk_in_gigabytes', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('reserved_cpu_cores', sa.Integer(), server_default=sa.text('2'), nullable=False),
    sa.Column('reserved_memory_in_gigabytes', sa.Integer(), server_default=sa.text('8'), nullable=False),
    sa.Column('reserved_disk_in_gigabytes', sa.Integer(), server_default=sa.text('50'), nullable=False),
    sa.Column('allocated_cpu_cores', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('allocated_memory_in_gigabytes', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('allocated_disk_in_gigabytes', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('agent_version', sa.Text(), nullable=True),
    sa.Column('last_heartbeat_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('online', 'offline', 'maintenance')", name=op.f('ck_nodes_status_allowed_values')),
    sa.CheckConstraint('allocated_cpu_cores >= 0', name=op.f('ck_nodes_allocated_cpu_cores_not_negative')),
    sa.CheckConstraint('allocated_disk_in_gigabytes >= 0', name=op.f('ck_nodes_allocated_disk_in_gigabytes_not_negative')),
    sa.CheckConstraint('allocated_memory_in_gigabytes >= 0', name=op.f('ck_nodes_allocated_memory_in_gigabytes_not_negative')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_nodes')),
    sa.UniqueConstraint('name', name=op.f('uq_nodes_name'))
    )
    op.create_table('instances',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('owner_user_id', sa.UUID(), nullable=False),
    sa.Column('node_id', sa.UUID(), nullable=True),
    sa.Column('image_id', sa.UUID(), nullable=False),
    sa.Column('cpu_cores', sa.Integer(), nullable=False),
    sa.Column('memory_in_gigabytes', sa.Integer(), nullable=False),
    sa.Column('disk_in_gigabytes', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), server_default='pending', nullable=False),
    sa.Column('tart_vm_name', sa.Text(), nullable=False),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('failure_message', sa.Text(), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('restart_when_owner_enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('last_started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_stopped_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'creating', 'starting', 'running', 'stopping', 'stopped', 'deleting', 'deleted', 'failed')", name=op.f('ck_instances_status_allowed_values')),
    sa.CheckConstraint('cpu_cores > 0', name=op.f('ck_instances_cpu_cores_positive')),
    sa.CheckConstraint('disk_in_gigabytes > 0', name=op.f('ck_instances_disk_in_gigabytes_positive')),
    sa.CheckConstraint('memory_in_gigabytes > 0', name=op.f('ck_instances_memory_in_gigabytes_positive')),
    sa.ForeignKeyConstraint(['image_id'], ['instance_images.id'], name=op.f('fk_instances_image_id_instance_images'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], name=op.f('fk_instances_node_id_nodes'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['owner_user_id'], ['users.id'], name=op.f('fk_instances_owner_user_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_instances')),
    sa.UniqueConstraint('tart_vm_name', name=op.f('uq_instances_tart_vm_name'))
    )
    op.create_index(op.f('ix_instances_node_id'), 'instances', ['node_id'], unique=False)
    op.create_index(op.f('ix_instances_owner_user_id'), 'instances', ['owner_user_id'], unique=False)
    op.create_index('uq_instances_owner_user_id_name_not_deleted', 'instances', ['owner_user_id', 'name'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_table('ssh_keys',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('public_key', sa.Text(), nullable=False),
    sa.Column('fingerprint', sa.Text(), nullable=False),
    sa.Column('key_type', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_ssh_keys_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ssh_keys')),
    sa.UniqueConstraint('user_id', 'fingerprint', name='uq_ssh_keys_user_id_fingerprint')
    )
    op.create_index(op.f('ix_ssh_keys_user_id'), 'ssh_keys', ['user_id'], unique=False)

    # ── Starting data ────────────────────────────────────────────────────────
    # Tart's official Ubuntu image. Its built-in user is "admin".
    op.execute(
        """
        INSERT INTO instance_images (name, tart_image, default_username, minimum_disk_in_gigabytes)
        VALUES ('Ubuntu 24.04', 'ghcr.io/cirruslabs/ubuntu:24.04', 'admin', 20)
        """
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_ssh_keys_user_id'), table_name='ssh_keys')
    op.drop_table('ssh_keys')
    op.drop_index('uq_instances_owner_user_id_name_not_deleted', table_name='instances', postgresql_where=sa.text('deleted_at IS NULL'))
    op.drop_index(op.f('ix_instances_owner_user_id'), table_name='instances')
    op.drop_index(op.f('ix_instances_node_id'), table_name='instances')
    op.drop_table('instances')
    op.drop_table('nodes')
    op.drop_table('instance_images')
