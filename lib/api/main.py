"""
FastAPI application entry point

This module sets up the FastAPI application, middleware, and registers routers.
Business logic is organized in separate routers under api/routers/.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastmcp.utilities.lifespan import combine_lifespans

from lib.agents.checkpointer import close_checkpointer_pool
from lib.api.cors import add_cors_middleware
from lib.api.mcp.helpers import build_tus_url
from lib.api.mcp.middlewares import MCPTrailingSlashMiddleware
from lib.api.mcp.server import mcp_app, mcp_auth
from lib.api.redirect_middleware import RelativeSlashRedirectMiddleware
from lib.api.routers import (
    about,
    admin_dashboard,
    annotations,
    chat,
    feedback,
    files,
    health,
    issues,
    live_report_maps,
    live_reports,
    logs,
    project_views,
    projects,
    public,
    reasoning_maps,
    review_assistant,
    share,
    users,
    workflow_types,
    workflows,
)
from lib.api.routers.microsoft import routes as microsoft_routes
from lib.api.routers.tus_upload import tus_router
from lib.api.tus_middleware import (
    TusPublicLocationMiddleware,
    TusTerminationMiddleware,
)
from lib.config.env import config
from lib.config.logger import setup_logger
from lib.services.docx.export_files import start_export_sweep
from lib.services.workflow_runs.reaper import run_reaper_loop

setup_logger()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run the workflow reaper; stop it and close the checkpointer pool on shutdown."""
    # Storing a file expects the folder to exist.
    os.makedirs(config.FILE_UPLOADS_MOUNT_PATH, exist_ok=True)
    start_export_sweep()
    reaper_task = asyncio.create_task(run_reaper_loop(), name="workflow-reaper")
    try:
        yield
    finally:
        reaper_task.cancel()
        try:
            await reaper_task
        except asyncio.CancelledError:
            pass
        # The agent checkpointer holds its own psycopg pool, opened lazily by the first
        # run that asks for one. Closing it here is what stops a reload from leaking
        # connections; a process that never opened it has nothing to close.
        await close_checkpointer_pool()


app = FastAPI(
    title="AI Analyst API",
    lifespan=combine_lifespans(lifespan, mcp_app.lifespan),
)

# OAuth discovery routes must be at the origin root per RFC 8414 / RFC 9728.
# The MCP app is mounted at /mcp, but clients look for .well-known at /.
for route in mcp_auth.get_well_known_routes(mcp_path="/"):
    app.routes.insert(0, route)

app.mount("/mcp", mcp_app)

app.add_middleware(RelativeSlashRedirectMiddleware)
app.add_middleware(MCPTrailingSlashMiddleware)
app.add_middleware(TusTerminationMiddleware)
app.add_middleware(TusPublicLocationMiddleware, tus_url=build_tus_url())

# CORS, with unhandled errors answered inside it so a 500 still carries CORS headers
add_cors_middleware(app)

# Gzip middleware
app.add_middleware(GZipMiddleware)

# Register routers
app.include_router(health.router)
app.include_router(about.router)
app.include_router(admin_dashboard.router)
app.include_router(annotations.router)
app.include_router(chat.router)
app.include_router(live_reports.router)
app.include_router(live_report_maps.router)
app.include_router(reasoning_maps.router)
app.include_router(workflows.router)
app.include_router(workflow_types.router)
app.include_router(files.router)
app.include_router(feedback.router)
app.include_router(logs.router)
app.include_router(issues.router)
app.include_router(projects.router)
app.include_router(project_views.router)
app.include_router(review_assistant.router)
app.include_router(share.router)
app.include_router(public.router)
app.include_router(tus_router)
app.include_router(users.router)
app.include_router(microsoft_routes.router)
