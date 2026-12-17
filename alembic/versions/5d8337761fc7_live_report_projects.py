"""live report projects: projects.kind and chat_threads.project_id

A live report keeps its document in a project, marked kind = 'live_report' so the
project list leaves it out; its thread points at that project, and every live
report has one. The live reports made before this kept only their document's text
and are test data: they are deleted, with their checkpoints, rather than carried.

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


def _delete_live_reports() -> None:
    """Every live report, with its checkpoints. The checkpointer's tables have no
    foreign keys, and LangGraph creates them at startup, so a fresh database may not
    have them yet."""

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
    _delete_live_reports()

    op.add_column('projects', sa.Column('kind', sa.String(), server_default='review', nullable=False))
    op.add_column('chat_threads', sa.Column('project_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_chat_threads_project_id'), 'chat_threads', ['project_id'], unique=False)
    # A project with a live report on it isn't deleted from under it: deleting it
    # deletes the live report first (``projects.service.delete_project``).
    op.create_foreign_key('chat_threads_project_id_fkey', 'chat_threads', 'projects', ['project_id'], ['id'], ondelete='RESTRICT')
    op.create_check_constraint(
        'ck_chat_threads_live_report_project',
        'chat_threads',
        "(kind = 'live_report') = (project_id IS NOT NULL)",
    )


def downgrade() -> None:
    # The live reports deleted on the way up don't come back. Those made since keep
    # working without their project: their first turn holds the document's text.
    op.drop_constraint('ck_chat_threads_live_report_project', 'chat_threads', type_='check')
    op.drop_constraint('chat_threads_project_id_fkey', 'chat_threads', type_='foreignkey')
    op.drop_index(op.f('ix_chat_threads_project_id'), table_name='chat_threads')
    op.drop_column('chat_threads', 'project_id')
    # Without a kind, a live report's project would show in the project list.
    op.execute("DELETE FROM projects WHERE kind = 'live_report'")
    op.drop_column('projects', 'kind')
