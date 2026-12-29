"""workflow runs: record each run's config and the user it runs for

Revision ID: c4d81e6a92f7
Revises: 5450ca83fe23
Create Date: 2026-12-29 19:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c4d81e6a92f7'
down_revision: Union[str, None] = '5450ca83fe23'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('workflow_runs', sa.Column('started_by_user_id', sa.UUID(), nullable=True))
    op.add_column('workflow_runs', sa.Column('config_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_foreign_key(
        'workflow_runs_started_by_user_id_fkey', 'workflow_runs', 'users',
        ['started_by_user_id'], ['id'], ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint('workflow_runs_started_by_user_id_fkey', 'workflow_runs', type_='foreignkey')
    op.drop_column('workflow_runs', 'config_json')
    op.drop_column('workflow_runs', 'started_by_user_id')
