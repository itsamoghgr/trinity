"""Language models on the Macs: their copies on each Mac's disk, and the models loaded in memory.

- language_model_copies: one row per model and Mac that should have it on disk (every Mac with language
  models switched on). The Mac's node-agent reports how its download or Thunderbolt copy is going.
- language_model_loads: a model loaded by exo, on one or more Macs. One at a time per model.
- language_model_load_shares: how much memory a loaded model holds on each of its Macs, also counted in
  nodes.language_model_memory_in_gigabytes, which instances and models share (first come, first served).
- nodes.thunderbolt_address: the Mac's address on the Thunderbolt cables, where the other Macs copy models from.
- nodes.inference_engine_node_id: exo's own id for the Mac, which its placements and state use.

Revision: 0018
Follows: 0017
Created: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0018'
down_revision: str | None = '0017'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'nodes',
        sa.Column('language_model_memory_in_gigabytes', sa.Integer(), server_default=sa.text('0'), nullable=False),
    )
    op.create_check_constraint(
        op.f('ck_nodes_language_model_memory_in_gigabytes_not_negative'),
        'nodes',
        'language_model_memory_in_gigabytes >= 0',
    )
    op.add_column('nodes', sa.Column('thunderbolt_address', sa.Text(), nullable=True))
    op.add_column('nodes', sa.Column('inference_engine_node_id', sa.Text(), nullable=True))

    op.create_table('language_model_copies',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('language_model_id', sa.UUID(), nullable=False),
    sa.Column('node_id', sa.UUID(), nullable=False),
    sa.Column('state', sa.Text(), server_default='waiting', nullable=False),
    sa.Column('source', sa.Text(), nullable=True),
    sa.Column('source_node_id', sa.UUID(), nullable=True),
    sa.Column('bytes_done', sa.BigInteger(), server_default=sa.text('0'), nullable=False),
    sa.Column('bytes_total', sa.BigInteger(), nullable=True),
    sa.Column('problem', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint(
        "state IN ('waiting', 'downloading', 'copying', 'ready', 'failed')",
        name=op.f('ck_language_model_copies_state_allowed_values'),
    ),
    sa.CheckConstraint(
        "source IN ('hugging_face', 'mac')", name=op.f('ck_language_model_copies_source_allowed_values')
    ),
    sa.ForeignKeyConstraint(['language_model_id'], ['language_models.id'], name=op.f('fk_language_model_copies_language_model_id_language_models'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], name=op.f('fk_language_model_copies_node_id_nodes'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_node_id'], ['nodes.id'], name=op.f('fk_language_model_copies_source_node_id_nodes'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_language_model_copies')),
    sa.UniqueConstraint('language_model_id', 'node_id', name=op.f('uq_language_model_copies_language_model_id'))
    )
    op.create_index(op.f('ix_language_model_copies_node_id'), 'language_model_copies', ['node_id'], unique=False)

    op.create_table('language_model_loads',
    sa.Column('id', sa.UUID(), server_default=sa.text('uuidv7()'), nullable=False),
    sa.Column('language_model_id', sa.UUID(), nullable=False),
    sa.Column('exo_instance_id', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default='loading', nullable=False),
    sa.Column('sharding', sa.Text(), nullable=False),
    sa.Column('instance_kind', sa.Text(), nullable=False),
    sa.Column('layers_loaded', sa.Integer(), nullable=True),
    sa.Column('total_layers', sa.Integer(), nullable=True),
    sa.Column('loaded_by_user_id', sa.UUID(), nullable=True),
    sa.Column('loaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint(
        "state IN ('loading', 'ready')", name=op.f('ck_language_model_loads_state_allowed_values')
    ),
    sa.ForeignKeyConstraint(['language_model_id'], ['language_models.id'], name=op.f('fk_language_model_loads_language_model_id_language_models'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['loaded_by_user_id'], ['users.id'], name=op.f('fk_language_model_loads_loaded_by_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_language_model_loads')),
    sa.UniqueConstraint('language_model_id', name=op.f('uq_language_model_loads_language_model_id')),
    sa.UniqueConstraint('exo_instance_id', name=op.f('uq_language_model_loads_exo_instance_id'))
    )

    op.create_table('language_model_load_shares',
    sa.Column('load_id', sa.UUID(), nullable=False),
    sa.Column('node_id', sa.UUID(), nullable=False),
    sa.Column('memory_in_gigabytes', sa.Integer(), nullable=False),
    sa.CheckConstraint(
        'memory_in_gigabytes > 0', name=op.f('ck_language_model_load_shares_memory_in_gigabytes_positive')
    ),
    sa.ForeignKeyConstraint(['load_id'], ['language_model_loads.id'], name=op.f('fk_language_model_load_shares_load_id_language_model_loads'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['node_id'], ['nodes.id'], name=op.f('fk_language_model_load_shares_node_id_nodes'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('load_id', 'node_id', name=op.f('pk_language_model_load_shares'))
    )
    op.create_index(op.f('ix_language_model_load_shares_node_id'), 'language_model_load_shares', ['node_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_language_model_load_shares_node_id'), table_name='language_model_load_shares')
    op.drop_table('language_model_load_shares')
    op.drop_table('language_model_loads')
    op.drop_index(op.f('ix_language_model_copies_node_id'), table_name='language_model_copies')
    op.drop_table('language_model_copies')
    op.drop_column('nodes', 'inference_engine_node_id')
    op.drop_column('nodes', 'thunderbolt_address')
    op.drop_constraint(
        op.f('ck_nodes_language_model_memory_in_gigabytes_not_negative'), 'nodes', type_='check'
    )
    op.drop_column('nodes', 'language_model_memory_in_gigabytes')
