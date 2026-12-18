"""live report projects: projects.kind and chat_threads.project_id

A live report is a project of kind 'live_report': it holds the report, its files and
its images, and the project list leaves it out. Conversations can belong to a
project (``chat_threads.project_id``); a live report's agent talks in one of them.
The live reports made before this were conversations alone, holding only their
document's text. They are test data and are deleted, with their checkpoints, rather
than carried.

Revision ID: 5d8337761fc7
Revises: 446149b6c0e2
Create Date: 2026-12-17 15:38:14.038697

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5d8337761fc7'
down_revision: Union[str, None] = '446149b6c0e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_LIVE_REPORTS = "SELECT id FROM chat_threads WHERE kind = 'live_report'"


def _delete_old_live_reports() -> None:
    """Every live report conversation, with its checkpoints. The checkpointer's
    tables have no foreign keys, and LangGraph creates them at startup, so a fresh
    database may not have them yet."""

    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
        op.execute(
            f"""
            DO $$ BEGIN
              IF to_regclass('{table}') IS NOT NULL THEN
                DELETE FROM {table}
                WHERE thread_id IN (SELECT id::text FROM ({_LIVE_REPORTS}) AS live);
              END IF;
            END $$;
            """
        )
    # The shared conversation row takes the thread with it (ON DELETE CASCADE).
    op.execute(f"DELETE FROM conversations WHERE id IN ({_LIVE_REPORTS})")


def upgrade() -> None:
    _delete_old_live_reports()
    op.add_column('projects', sa.Column('kind', sa.String(), server_default='review', nullable=False))
    op.add_column('chat_threads', sa.Column('project_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_chat_threads_project_id'), 'chat_threads', ['project_id'], unique=False)
    op.create_foreign_key('chat_threads_project_id_fkey', 'chat_threads', 'projects', ['project_id'], ['id'], ondelete='CASCADE')


def downgrade() -> None:
    op.drop_constraint('chat_threads_project_id_fkey', 'chat_threads', type_='foreignkey')
    op.drop_index(op.f('ix_chat_threads_project_id'), table_name='chat_threads')
    op.drop_column('chat_threads', 'project_id')
    # Without a kind, a live report's project would show in the project list. Its
    # conversations stay: they hold the report's text.
    op.execute("DELETE FROM projects WHERE kind = 'live_report'")
    op.drop_column('projects', 'kind')
