"""
Health check and system metadata endpoints
"""

import logging

from fastapi import APIRouter, Response
from sqlalchemy import text

from lib.config.database import get_async_db_session
from lib.services.llm_health.models import LlmHealth
from lib.services.llm_health.service import llm_health_checker

router = APIRouter(tags=["health"])

logger = logging.getLogger(__name__)


@router.get("/api/health")
@router.head("/api/health")
async def read_health():
    """Health check endpoint — verifies database connectivity."""
    try:
        async with get_async_db_session() as session:
            await session.execute(text("SELECT 1"))
    except Exception as e:
        logger.error(f"Database unavailable: {e}", exc_info=True)
        return Response(status_code=503, content="Database unavailable")

    return {"status": "healthy"}


@router.get(
    "/api/health/llm",
    response_model=LlmHealth,
    responses={503: {"model": LlmHealth, "description": "A model failed its ping"}},
)
async def read_llm_health(response: Response) -> LlmHealth:
    """Pings every model ID the workflows use, through the deployment's LLM endpoint.

    Kept apart from /api/health, which the probes call every few seconds: this one
    makes a tiny paid request per model, cached for a few minutes. 503 when any
    model fails; skipped models (no deployment key) don't count as failures.
    """
    result = await llm_health_checker.check()
    if result.status == "unhealthy":
        response.status_code = 503
    return result
