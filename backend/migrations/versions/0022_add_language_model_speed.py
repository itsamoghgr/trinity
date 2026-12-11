"""How fast the language models answer: the time to the first token of every gateway request, and each chat
answer's tokens and times, so the portal can show tokens per second. Chat answers also keep the model's
thinking (reasoning) and how long it thought.

Earlier requests and answers have none of these: they show no speed.

Revision: 0022
Follows: 0021
Created: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0022'
down_revision: str | None = '0021'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'language_model_requests', sa.Column('time_to_first_token_in_milliseconds', sa.Integer(), nullable=True)
    )
    op.add_column('conversation_messages', sa.Column('reasoning', sa.Text(), nullable=True))
    op.add_column(
        'conversation_messages', sa.Column('thinking_duration_in_milliseconds', sa.Integer(), nullable=True)
    )
    op.add_column('conversation_messages', sa.Column('prompt_tokens', sa.Integer(), nullable=True))
    op.add_column('conversation_messages', sa.Column('completion_tokens', sa.Integer(), nullable=True))
    op.add_column(
        'conversation_messages', sa.Column('time_to_first_token_in_milliseconds', sa.Integer(), nullable=True)
    )
    op.add_column('conversation_messages', sa.Column('duration_in_milliseconds', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('conversation_messages', 'duration_in_milliseconds')
    op.drop_column('conversation_messages', 'time_to_first_token_in_milliseconds')
    op.drop_column('conversation_messages', 'completion_tokens')
    op.drop_column('conversation_messages', 'prompt_tokens')
    op.drop_column('conversation_messages', 'thinking_duration_in_milliseconds')
    op.drop_column('conversation_messages', 'reasoning')
    op.drop_column('language_model_requests', 'time_to_first_token_in_milliseconds')
