"""Seeds the runs the same-type queue tests order, claim and prepare."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, update
from sqlmodel import col

from lib.config.database import get_async_db_session
from lib.models.project import Project
from lib.models.user import User, UserRole
from lib.models.workflow_run import WorkflowRun, WorkflowRunStatus
from lib.workflows.models import WorkflowRunType

RUN_TYPE = WorkflowRunType.REFERENCE_DOWNLOADER
BASE_TIME = datetime(2026, 1, 1, tzinfo=UTC)


class Seeder:
    """Creates a user, a project and its runs, and deletes them afterwards."""

    def __init__(self) -> None:
        self.user_id = uuid.uuid4()
        self.project_id = uuid.uuid4()

    async def setup(self) -> None:
        async with get_async_db_session() as session:
            session.add(
                User(
                    id=self.user_id,
                    email=f"lock-order-{self.user_id}@example.com",
                    name="Lock Order Tester",
                    role=UserRole.USER,
                    show_experimental_features=False,
                )
            )
            await session.commit()
        async with get_async_db_session() as session:
            session.add(
                Project(id=self.project_id, title="Lock order", user_id=self.user_id)
            )
            await session.commit()

    async def run(
        self,
        status: WorkflowRunStatus,
        minutes_ago: int,
        *,
        run_type: WorkflowRunType = RUN_TYPE,
        revision: int = 1,
        independent_run: bool = False,
    ) -> str:
        run_id = uuid.uuid4()
        async with get_async_db_session() as session:
            session.add(
                WorkflowRun(
                    id=run_id,
                    project_id=self.project_id,
                    type=run_type,
                    langgraph_thread_id=str(uuid.uuid4()),
                    status=status,
                    revision=revision,
                    created_at=BASE_TIME - timedelta(minutes=minutes_ago),
                    independent_run=independent_run,
                )
            )
            await session.commit()
        return str(run_id)

    async def set(self, run_id: str, **values: object) -> None:
        async with get_async_db_session() as session:
            await session.execute(
                update(WorkflowRun)
                .where(col(WorkflowRun.id) == run_id)
                .values(**values)
            )
            await session.commit()

    async def delete(self, run_id: str) -> None:
        async with get_async_db_session() as session:
            await session.execute(
                delete(WorkflowRun).where(col(WorkflowRun.id) == run_id)
            )
            await session.commit()

    async def get(self, run_id: str) -> WorkflowRun:
        async with get_async_db_session() as session:
            run = await session.get(WorkflowRun, uuid.UUID(run_id))
            assert run is not None
            return run

    async def status(self, run_id: str) -> WorkflowRunStatus:
        return (await self.get(run_id)).status

    async def cleanup(self) -> None:
        # workflow_runs go with the project via the FK's ON DELETE CASCADE.
        async with get_async_db_session() as session:
            project = await session.get(Project, self.project_id)
            if project:
                await session.delete(project)
                await session.commit()
            user = await session.get(User, self.user_id)
            if user:
                await session.delete(user)
                await session.commit()
