"""Add the language model permissions and system_settings: settings admins change for all of Trinity.

Permissions:
    language_models.use      chat with models and make API keys (admin and employee get it)
    language_models.add      add models from Hugging Face to the library (admin gets it)
    language_models.manage   remove models, load and unload them, change model settings (admin gets it)

system_settings has exactly one row. Its first setting, language_model_idle_unload_minutes, is how long a
model may go without requests before Trinity unloads it and frees its memory: 5760 minutes (4 days) to
start with, NULL for never.

Revision: 0014
Follows: 0013
Created: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Copied here on purpose, not imported from the code: a migration must keep doing exactly
# what it did when it was written, even after the code's permission list changes.
PERMISSIONS = [
    ("language_models.use", "Chat with language models and create API keys for them"),
    ("language_models.add", "Add language models from Hugging Face to the library"),
    ("language_models.manage", "Remove, load and unload language models, and change their settings"),
]
FOUR_DAYS_IN_MINUTES = 4 * 24 * 60

revision: str = '0014'
down_revision: str | None = '0013'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    permissions_table = sa.table("permissions", sa.column("key", sa.Text), sa.column("description", sa.Text))
    op.bulk_insert(permissions_table, [{"key": key, "description": description} for key, description in PERMISSIONS])
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_key)
        SELECT roles.id, permissions.key FROM roles CROSS JOIN permissions
        WHERE roles.name = 'admin' AND permissions.key LIKE 'language_models.%'
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_key)
        SELECT roles.id, 'language_models.use' FROM roles WHERE roles.name = 'employee'
        """
    )

    op.create_table('system_settings',
    sa.Column('id', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('language_model_idle_unload_minutes', sa.Integer(), nullable=True),
    sa.Column('updated_by_user_id', sa.UUID(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('id = 1', name=op.f('ck_system_settings_only_one_row')),
    sa.CheckConstraint(
        'language_model_idle_unload_minutes IS NULL OR language_model_idle_unload_minutes > 0',
        name=op.f('ck_system_settings_language_model_idle_unload_minutes_positive'),
    ),
    sa.ForeignKeyConstraint(['updated_by_user_id'], ['users.id'], name=op.f('fk_system_settings_updated_by_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_system_settings'))
    )
    op.execute(f"INSERT INTO system_settings (id, language_model_idle_unload_minutes) VALUES (1, {FOUR_DAYS_IN_MINUTES})")


def downgrade() -> None:
    op.drop_table('system_settings')
    # Taking the permissions away also takes them away from every role and user that had them.
    op.execute("DELETE FROM user_permission_overrides WHERE permission_key LIKE 'language_models.%'")
    op.execute("DELETE FROM role_permissions WHERE permission_key LIKE 'language_models.%'")
    op.execute("DELETE FROM permissions WHERE key LIKE 'language_models.%'")
