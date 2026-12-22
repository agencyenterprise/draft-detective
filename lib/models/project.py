import uuid
from datetime import date, datetime
from enum import Enum

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, true
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlmodel import Field, SQLModel, String


class FeedbackVisibility(str, Enum):
    PRIVATE = "private"
    ISSUE_ONLY = "issue_only"
    FULL_PROJECT = "full_project"


class AccessLevel(str, Enum):
    READ = "read"
    WRITE = "write"


class ProjectKind(str, Enum):
    """What a project is for, which decides where the app lists it."""

    # A document under review: the projects page, its assessments and issues.
    REVIEW = "review"
    # The document a live report works on (``chat_threads.project_id``). It has the
    # same files, sharing and workflows, but the project list leaves it out: the
    # /live-reports page lists live reports.
    LIVE_REPORT = "live_report"


class Project(SQLModel, table=True):
    __tablename__ = "projects"
    __table_args__ = (
        Index(
            "ix_projects_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
    )

    id: uuid.UUID = Field(
        sa_column=Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        description="The unique identifier for the project",
    )
    title: str = Field(
        sa_column=Column(String, nullable=False), description="The title of the project"
    )
    user_id: uuid.UUID = Field(
        default=None,
        sa_column=Column(
            UUID(as_uuid=True),
            ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        description="The user who created the project",
    )
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), default=datetime.utcnow, nullable=False
        ),
        description="The timestamp when the project was created",
    )
    last_updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.utcnow,
            onupdate=datetime.utcnow,
            nullable=False,
        ),
        description="The timestamp when the project was last updated",
    )
    publication_date: date = Field(
        sa_column=Column(Date, nullable=True),
        description="The publication date of the report",
    )
    feedback_visibility: FeedbackVisibility | None = Field(
        sa_column=Column(
            SQLAlchemyEnum(FeedbackVisibility, name="feedbackvisibility"),
            nullable=True,
        ),
        default=None,
        description="Controls what feedback information is shared with administrators",
    )
    kind: ProjectKind = Field(
        default=ProjectKind.REVIEW,
        sa_column=Column(
            String,
            nullable=False,
            default=ProjectKind.REVIEW.value,
            server_default=ProjectKind.REVIEW.value,
        ),
        description="What the project is for; fixed when it is created",
    )
    current_revision: int = Field(
        sa_column=Column(Integer, nullable=False, default=1),
        default=1,
        description="The current (latest) revision number for this project",
    )
    group_by_severity: bool = Field(
        sa_column=Column(Boolean, nullable=False, default=True, server_default=true()),
        default=True,
        description=(
            "Whether the app and the Word export present issues by severity. "
            "Display only: issues keep their severity either way."
        ),
    )
