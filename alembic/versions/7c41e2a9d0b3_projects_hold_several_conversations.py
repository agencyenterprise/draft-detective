"""projects hold several conversations: only a live report must have a project

5d8337761fc7 tied a project to live reports alone: a thread had a project exactly
when it was a live report. A project may hold other conversations too, and several
of them, so the constraint now only requires a live report to have one.

Revision ID: 7c41e2a9d0b3
Revises: 5d8337761fc7
Create Date: 2026-12-18 10:05:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '7c41e2a9d0b3'
down_revision: Union[str, None] = '5d8337761fc7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint('ck_chat_threads_live_report_project', 'chat_threads', type_='check')
    op.create_check_constraint(
        'ck_chat_threads_live_report_project',
        'chat_threads',
        "kind <> 'live_report' OR project_id IS NOT NULL",
    )


def downgrade() -> None:
    # Conversations of another kind can't keep a project under the old rule.
    op.execute("UPDATE chat_threads SET project_id = NULL WHERE kind <> 'live_report'")
    op.drop_constraint('ck_chat_threads_live_report_project', 'chat_threads', type_='check')
    op.create_check_constraint(
        'ck_chat_threads_live_report_project',
        'chat_threads',
        "(kind = 'live_report') = (project_id IS NOT NULL)",
    )
