"""Control language models from the portal: a switch per Mac, what its exo reports, and the Hugging Face token.

- nodes.runs_language_models: set by an admin in the portal; the Mac's node-agent starts or stops exo to match.
- nodes.inference_engine_state, inference_engine_version, inference_engine_problem: what the node-agent
  reports about exo in every heartbeat. NULL until it reports (older node-agents never do).
- system_settings.hugging_face_token: for gated models. Set in Settings › System, never shown again;
  it replaces HUGGING_FACE_TOKEN in deploy/.env.

Revision: 0017
Follows: 0016
Created: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0017'
down_revision: str | None = '0016'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'nodes', sa.Column('runs_language_models', sa.Boolean(), server_default=sa.text('false'), nullable=False)
    )
    op.add_column('nodes', sa.Column('inference_engine_state', sa.Text(), nullable=True))
    op.add_column('nodes', sa.Column('inference_engine_version', sa.Text(), nullable=True))
    op.add_column('nodes', sa.Column('inference_engine_problem', sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f('ck_nodes_inference_engine_state_allowed_values'),
        'nodes',
        "inference_engine_state IN ('not_installed', 'off', 'starting', 'running', 'failed')",
    )
    op.add_column('system_settings', sa.Column('hugging_face_token', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('system_settings', 'hugging_face_token')
    op.drop_constraint(op.f('ck_nodes_inference_engine_state_allowed_values'), 'nodes', type_='check')
    op.drop_column('nodes', 'inference_engine_problem')
    op.drop_column('nodes', 'inference_engine_version')
    op.drop_column('nodes', 'inference_engine_state')
    op.drop_column('nodes', 'runs_language_models')
