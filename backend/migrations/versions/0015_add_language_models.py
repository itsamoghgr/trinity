"""Add language_models: the model library, Hugging Face models checked and pinned to one revision.

Revision: 0015
Follows: 0014
Created: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0015'
down_revision: str | None = '0014'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('language_models',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('hugging_face_repository', sa.Text(), nullable=False),
    sa.Column('revision', sa.Text(), nullable=False),
    sa.Column('weights_size_in_bytes', sa.BigInteger(), nullable=False),
    sa.Column('estimated_memory_in_gigabytes', sa.Integer(), nullable=False),
    sa.Column('architecture', sa.Text(), nullable=False),
    sa.Column('quantization_bits', sa.Integer(), nullable=True),
    sa.Column('context_length', sa.Integer(), nullable=True),
    sa.Column('license', sa.Text(), nullable=True),
    sa.Column('is_gated', sa.Boolean(), nullable=False),
    sa.Column('added_by_user_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('estimated_memory_in_gigabytes > 0', name=op.f('ck_language_models_estimated_memory_in_gigabytes_positive')),
    sa.CheckConstraint('weights_size_in_bytes > 0', name=op.f('ck_language_models_weights_size_in_bytes_positive')),
    sa.ForeignKeyConstraint(['added_by_user_id'], ['users.id'], name=op.f('fk_language_models_added_by_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_language_models')),
    sa.UniqueConstraint('hugging_face_repository', name=op.f('uq_language_models_hugging_face_repository'))
    )
    op.create_index(op.f('ix_language_models_added_by_user_id'), 'language_models', ['added_by_user_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_language_models_added_by_user_id'), table_name='language_models')
    op.drop_table('language_models')
