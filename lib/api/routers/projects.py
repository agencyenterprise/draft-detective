import logging
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from lib.api.auth import get_current_user, get_current_user_optional
from lib.api.models import (
    CreateProjectRequest,
    CreateRevisionResponse,
    LinkReferenceFileRequest,
    LinkReferenceFileResponse,
    WorkflowProgressResponse,
)
from lib.api.services.stored_file_response import stored_file_response
from lib.api.temp_file_response import TempFileResponse
from lib.models.file import FilePublic, FileRole
from lib.models.project import AccessLevel, Project
from lib.models.user import User
from lib.models.workflow_run import WorkflowRunType
from lib.services.docx.export_files import is_export
from lib.services.docx.service import (
    DocxManipulatorType,
    UnsupportedMainFileError,
    generate_docx,
)
from lib.services.file_artifacts_service.file_artifacts_service import (
    MainFileNotFoundError,
)
from lib.services.files.service import get_files_by_project_id
from lib.services.projects.revisions import (
    RevisionListItem,
    RevisionNotFoundError,
    list_project_revisions,
    resolve_revision,
)
from lib.services.projects.service import (
    MAX_PROJECT_PAGE_SIZE,
    ProjectCreated,
    ProjectListPage,
    UpdateProjectRequest,
    create_new_revision,
    create_project,
    delete_project,
    delete_project_file_with_cleanup,
    get_project_access,
    get_project_files,
    get_user_projects,
    update_user_project,
)
from lib.services.projects.zip import DEFAULT_DOWNLOAD_ROLES, create_project_files_zip
from lib.services.references.service import MatchSource, add_file_to_reference
from lib.services.uuid_utils import ensure_uuid
from lib.services.workflow_runs.progress import get_project_workflow_progress
from lib.workflows.models import SeverityEnum

router = APIRouter(tags=["projects"])
logger = logging.getLogger(__name__)


@router.post(
    "/api/projects", response_model=ProjectCreated, status_code=status.HTTP_201_CREATED
)
async def create_project_endpoint(
    request: CreateProjectRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Create a project.

    This endpoint creates the project first, then files are uploaded
    separately via the /api/upload endpoints.
    """
    try:
        project = await create_project(
            title=request.title,
            user=current_user,
            group_by_severity=request.group_by_severity,
            kind=request.kind,
        )
        return ProjectCreated(project=project, access_level=AccessLevel.WRITE)
    except Exception as e:
        logger.error("Failed to create project: %s", e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create project",
        ) from e


@router.get("/api/projects", response_model=ProjectListPage)
async def list_projects_endpoint(
    search: str | None = Query(
        default=None,
        description="Only projects whose title contains every whitespace-separated term",
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=MAX_PROJECT_PAGE_SIZE,
        description="Maximum number of projects to return",
    ),
    offset: int = Query(
        default=0, ge=0, description="Number of projects to skip for pagination"
    ),
    current_user: User = Depends(get_current_user),
):
    """List the current user's projects, newest activity first, one page at a time."""
    return await get_user_projects(
        user=current_user, search=search, limit=limit, offset=offset
    )


@router.patch("/api/project/{project_id}", response_model=Project)
async def update_project_endpoint(
    project_id: str,
    request: UpdateProjectRequest,
    current_user: User = Depends(get_current_user),
):
    """Update a project with the provided fields"""
    return await update_user_project(project_id, request, user=current_user)


@router.delete("/api/project/{project_id}")
async def delete_project_endpoint(
    project_id: str, current_user: User = Depends(get_current_user)
):
    """Delete a project and all associated results"""
    await delete_project(project_id, user=current_user)
    return {"message": "Project deleted successfully", "id": project_id}


@router.get("/api/projects/{project_id}/docx/download")
async def download_project_docx(
    project_id: str,
    share_token: str | None = Query(
        default=None,
        description="Share token to include share links in comments",
    ),
    severities: list[SeverityEnum] | None = Query(
        default=None,
        description="Filter issues by severity levels",
    ),
    workflow_types: list[WorkflowRunType] | None = Query(
        default=None,
        description="Filter issues by workflow types",
    ),
    docx_type: DocxManipulatorType | Literal["original"] = Query(
        default="original",
        description="Docx type",
    ),
    include_passing: bool = Query(
        default=False,
        description="Include passing issues (severity=none) in the export",
    ),
    include_edits: bool = Query(
        default=True,
        description=(
            "Apply the issues' proposed edits as Word tracked changes, so they "
            "can be accepted or rejected in Word. Comment exports only. Every "
            "edit is described in its issue's comment either way."
        ),
    ),
    revision: int | None = Query(
        default=None,
        description=(
            "Which revision of the main document to export, with the issues of "
            "that revision. Defaults to the project's current revision."
        ),
    ),
    current_user: User | None = Depends(get_current_user_optional),
):
    """Download DOCX with AI comments. Always regenerates from scratch."""

    await get_project_access(project_id, current_user, share_token)

    try:
        file_path, filename = await generate_docx(
            project_id=project_id,
            share_token=share_token,
            severities=severities,
            workflow_types=workflow_types,
            docx_type=docx_type,
            include_passing=include_passing,
            include_edits=include_edits,
            revision=revision,
        )
    except (
        RevisionNotFoundError,
        MainFileNotFoundError,
        UnsupportedMainFileError,
    ) as e:
        # The caller's request, not ours, and its message names nothing on the
        # server: the frontend shows it to the user.
        logger.warning("Rejected DOCX export for project %s: %s", project_id, e)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        # The message can carry server paths (a missing upload names where it
        # was stored): it goes to the log only.
        logger.error("Failed to generate DOCX: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to generate DOCX") from e

    media_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    # An "original" download is the stored upload itself, which must survive it.
    if not is_export(file_path):
        return await stored_file_response(
            file_path, media_type=media_type, filename=filename
        )
    return TempFileResponse(path=file_path, media_type=media_type, filename=filename)


@router.get("/api/project/{project_id}/files", response_model=list[FilePublic])
async def list_project_files_endpoint(
    project_id: str,
    current_user: User | None = Depends(get_current_user_optional),
    share_token: str | None = Query(
        default=None,
        description="Share token for shared projects. If not provided, the current user must be the owner of the project.",
    ),
):
    """Get all files for a project"""

    await get_project_access(project_id, current_user, share_token)
    return await get_project_files(project_id)


@router.delete("/api/project/{project_id}/files/{file_id}")
async def delete_project_file_endpoint(
    project_id: str,
    file_id: str,
    current_user: User = Depends(get_current_user),
):
    """Delete a file from a project and unlink it from any references."""

    project, _ = await get_project_access(
        project_id, user=current_user, required_level=AccessLevel.WRITE
    )

    deleted_count, _ = await delete_project_file_with_cleanup(
        project_id, file_id, revision=project.current_revision
    )

    if deleted_count == 0:
        raise HTTPException(status_code=404, detail="File not found in project")

    return {"message": "File deleted successfully", "file_id": file_id}


@router.post(
    "/api/project/{project_id}/references/{reference_id}/files",
    response_model=LinkReferenceFileResponse,
)
async def link_reference_file_endpoint(
    project_id: str,
    reference_id: str,
    request: LinkReferenceFileRequest,
    current_user: User = Depends(get_current_user),
):
    """Link an already-uploaded supporting file to an extracted reference.

    The app can already do this at upload time, by putting a `reference_id` in
    the TUS metadata. This is the same operation for a file that is already in
    the project, so a user can correct or supply a match without re-uploading.

    The link is recorded as `MANUAL_UPLOAD`, which takes precedence over
    whatever the automatic matcher decided. Re-posting for the same reference
    replaces the previous match rather than adding a second one.
    """
    project, _ = await get_project_access(
        project_id, user=current_user, required_level=AccessLevel.WRITE
    )

    # Compare as UUIDs, not as text: File.id is a real uuid.UUID, so matching
    # the raw string would reject an equivalent spelling (e.g. upper-case) and
    # report a malformed id as "not found". ensure_uuid raises 400 instead.
    #
    # reference_id is deliberately left as-is: ExtractedReference.id is an
    # opaque str, not a UUID, so exact matching is the right check there and
    # the service already does it.
    file_uuid = ensure_uuid(request.file_id, "file ID")

    # The service validates reference_id against the extraction state, but not
    # the file, so check it here: it has to be a supporting file of this
    # project's current revision.
    supporting_files = await get_files_by_project_id(
        project_id,
        roles=[FileRole.SUPPORT],
        revision=project.current_revision,
    )
    if file_uuid not in {f.id for f in supporting_files}:
        raise HTTPException(
            status_code=404,
            detail="Supporting file not found in this project's current revision",
        )

    linked = await add_file_to_reference(
        project_id=project_id,
        file_id=str(file_uuid),
        reference_id=reference_id,
        source=MatchSource.MANUAL_UPLOAD,
        revision=project.current_revision,
    )
    if not linked:
        # add_file_to_reference returns False when the reference is unknown for
        # this revision, when references have not been extracted yet, or when
        # the stored file matches no longer validate (it won't overwrite them).
        raise HTTPException(
            status_code=409,
            detail=(
                "Could not link the file to that reference. The reference is "
                "unknown for the current revision, reference extraction has "
                "not run yet, or the stored reference links can no longer be "
                "read."
            ),
        )

    # Echo the canonical spelling that was stored, not whatever was sent.
    return LinkReferenceFileResponse(reference_id=reference_id, file_id=str(file_uuid))


@router.get("/api/project/{project_id}/files/download-all")
async def download_all_project_files(
    project_id: str,
    current_user: User | None = Depends(get_current_user_optional),
    share_token: str | None = Query(
        default=None,
        description="Share token for shared projects. If not provided, the current user must be the owner of the project.",
    ),
    roles: list[FileRole] | None = Query(
        default=list(DEFAULT_DOWNLOAD_ROLES),
        description="Filter files by role(s). If not provided, main and support files are included by default.",
    ),
):
    """Download all project files as a ZIP archive"""

    # Verify project access
    project, _ = await get_project_access(project_id, current_user, share_token)

    # Create zip file using service
    zip_buffer, _ = await create_project_files_zip(project_id, roles=roles)

    # Generate filename from project title
    project_title = project.title or "project"

    # Sanitize filename (remove invalid characters)
    safe_title = "".join(
        c for c in project_title if c.isalnum() or c in (" ", "-", "_")
    ).strip()

    if not safe_title:
        safe_title = "project"

    zip_filename = f"{safe_title}_files.zip"

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": _attachment_disposition(zip_filename)},
    )


def _attachment_disposition(filename: str) -> str:
    """A Content-Disposition header for ``filename``, as Starlette's FileResponse
    builds one: headers are Latin-1, so a name quoting would change goes in the
    RFC 5987 ``filename*`` form instead (a title in Chinese would otherwise fail
    the response)."""
    quoted = quote(filename)
    if quoted != filename:
        return f"attachment; filename*=utf-8''{quoted}"
    return f'attachment; filename="{filename}"'


@router.get(
    "/api/project/{project_id}/workflow-progress",
    response_model=list[WorkflowProgressResponse],
)
async def get_project_workflow_progress_endpoint(
    project_id: str,
    revision: int | None = Query(
        default=None,
        description="Revision number. Defaults to the project's current revision.",
    ),
    current_user: User | None = Depends(get_current_user_optional),
    share_token: str | None = Query(
        default=None,
        description="Share token for shared projects.",
    ),
):
    """Get all workflow progress entries for a project."""

    project, _ = await get_project_access(project_id, current_user, share_token)
    resolved_revision = resolve_revision(project, revision)
    progress_list = await get_project_workflow_progress(
        project.id, revision=resolved_revision
    )
    return [WorkflowProgressResponse.model_validate(p) for p in progress_list]


@router.post(
    "/api/project/{project_id}/revisions",
    response_model=CreateRevisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_revision_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
):
    """
    Create a new revision for a project.

    Archives active issues from the current revision, cancels running workflows,
    and increments the revision counter. The new main document should be uploaded
    via the TUS upload endpoint after this call.
    """
    new_revision, previous_types = await create_new_revision(project_id, current_user)
    return CreateRevisionResponse(
        revision=new_revision,
        previous_workflow_types=previous_types,
    )


@router.get(
    "/api/project/{project_id}/revisions",
    response_model=list[RevisionListItem],
)
async def list_revisions_endpoint(
    project_id: str,
    current_user: User | None = Depends(get_current_user_optional),
    share_token: str | None = Query(
        default=None,
        description="Share token for shared projects.",
    ),
):
    """List all revisions for a project with their main file info."""
    project, _ = await get_project_access(project_id, current_user, share_token)
    return await list_project_revisions(project)
