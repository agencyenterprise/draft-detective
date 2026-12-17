"""one live report per project: chat_threads.project_id is unique

A live report and its project go together: deleting either deletes the other. Two
live reports on one project would make deleting one delete both.

Revision ID: 7c41e2a9d0b3
Revises: 5d8337761fc7
Create Date: 2026-12-17 18:05:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '7c41e2a9d0b3'
down_revision: Union[str, None] = '5d8337761fc7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_index(op.f('ix_chat_threads_project_id'), table_name='chat_threads')
    op.create_index(op.f('ix_chat_threads_project_id'), 'chat_threads', ['project_id'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_chat_threads_project_id'), table_name='chat_threads')
    op.create_index(op.f('ix_chat_threads_project_id'), 'chat_threads', ['project_id'], unique=False)
