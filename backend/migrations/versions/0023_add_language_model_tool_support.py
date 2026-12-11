"""Whether each language model takes tools (function calling): read from its chat template when it is added.
A model whose template has no place for tools makes exo fail on a request that brings them, so the gateway
refuses those requests first.

Models added earlier have none (unknown): the gateway reads it from Hugging Face on their next request.

Revision: 0023
Follows: 0022
Created: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0023'
down_revision: str | None = '0022'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('language_models', sa.Column('supports_tools', sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column('language_models', 'supports_tools')
