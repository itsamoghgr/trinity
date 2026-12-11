"""API keys for the language model gateway, and a record of every request to it.

- api_keys: a person's keys for /v1 (OpenAI-compatible). Only a SHA-256 hash is kept; the key itself is
  shown once. A key stops working when it expires, is revoked (deleted), or its owner is disabled or loses
  language_models.use.
- language_model_requests: one row per gateway request: who, with which key, which model, tokens in and
  out, how long it took, and how it ended.

Revision: 0019
Follows: 0018
Created: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0019'
down_revision: str | None = '0018'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('api_keys',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('visible_prefix', sa.Text(), nullable=False),
    sa.Column('key_hash', sa.Text(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_api_keys_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_api_keys')),
    sa.UniqueConstraint('key_hash', name=op.f('uq_api_keys_key_hash'))
    )
    op.create_index(op.f('ix_api_keys_user_id'), 'api_keys', ['user_id'], unique=False)

    op.create_table('language_model_requests',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('api_key_id', sa.UUID(), nullable=True),
    sa.Column('language_model_id', sa.UUID(), nullable=True),
    sa.Column('hugging_face_repository', sa.Text(), nullable=False),
    sa.Column('outcome', sa.Text(), nullable=False),
    sa.Column('prompt_tokens', sa.Integer(), nullable=True),
    sa.Column('completion_tokens', sa.Integer(), nullable=True),
    sa.Column('duration_in_milliseconds', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint(
        "outcome IN ('answered', 'failed', 'cancelled')",
        name=op.f('ck_language_model_requests_outcome_allowed_values'),
    ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_language_model_requests_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['api_key_id'], ['api_keys.id'], name=op.f('fk_language_model_requests_api_key_id_api_keys'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['language_model_id'], ['language_models.id'], name=op.f('fk_language_model_requests_language_model_id_language_models'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_language_model_requests'))
    )
    op.create_index(op.f('ix_language_model_requests_user_id'), 'language_model_requests', ['user_id'], unique=False)
    op.create_index(op.f('ix_language_model_requests_created_at'), 'language_model_requests', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_language_model_requests_created_at'), table_name='language_model_requests')
    op.drop_index(op.f('ix_language_model_requests_user_id'), table_name='language_model_requests')
    op.drop_table('language_model_requests')
    op.drop_index(op.f('ix_api_keys_user_id'), table_name='api_keys')
    op.drop_table('api_keys')
