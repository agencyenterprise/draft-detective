import json
import os
from typing import Literal, cast

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationInfo, field_validator

load_dotenv()

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
_LOG_LEVEL_ALIASES = {"WARN": "WARNING", "FATAL": "CRITICAL"}

# Images taken out of documents, in this folder of the uploads folder.
EXTRACTED_IMAGES_DIRNAME = "extracted_images"


def _log_level(value: str | None) -> LogLevel | None:
    """LOG_LEVEL in capitals, with Python's aliases; unset or empty is None.

    The model rejects any other name.
    """
    name = (value or "").strip().upper()
    return cast(LogLevel, _LOG_LEVEL_ALIASES.get(name, name)) if name else None


def _working_dir(variable: str, folder: str) -> str:
    """The folder ``variable`` names; unset or empty, ``folder`` inside the uploads folder."""
    uploads = os.getenv("FILE_UPLOADS_MOUNT_PATH", "uploads")
    return os.getenv(variable) or os.path.join(uploads, folder)


class Config(BaseModel):
    OPENAI_API_KEY: str | None

    # Logging Configuration
    LOG_RICH_HANDLER: bool = Field(
        default=False,
        description="Whether to use the rich handler for logging (recommended for development only)",
    )
    LOG_LEVEL: LogLevel | None = Field(
        default=None,
        description=(
            "Lowest level the app's own code and the request log write. Unset, the "
            "app logs at INFO and the request log follows uvicorn's --log-level"
        ),
    )

    # Langfuse Configuration
    LANGFUSE_SECRET_KEY: str | None = None
    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_HOST: str | None = None

    # Langgraph Configuration
    LANGGRAPH_MAX_CONCURRENCY: int = Field(
        default=30,
        description="The maximum number of concurrent langgraph nodes to execute in parallel",
    )

    # Database Configuration
    DATABASE_URL: str

    # Authentication
    AUTH_SECRET: str = Field(
        description="The secret key for the authentication. This is used to sign and verify JWT tokens. Shared by the frontend and backend.",
    )

    # MCP / OAuth Authentication
    AUTH_GOOGLE_ID: str | None = None
    AUTH_GOOGLE_SECRET: str | None = None
    AUTH_MICROSOFT_ENTRA_ID_ID: str | None = None
    AUTH_MICROSOFT_ENTRA_ID_SECRET: str | None = None
    AUTH_MICROSOFT_ENTRA_ID_ISSUER: str | None = None
    MCP_BASE_URL: str = Field(
        default="http://localhost:8000/mcp",
        description="Public URL of the MCP server (must include /mcp path)",
    )
    MCP_CIMD_ENABLED: bool = Field(
        default=False,
        description="Whether to enable CIMD for MCP OAuth providers. Disable if clients are behind VPNs that cannot reach the CIMD endpoint.",
    )

    # The Teams bot. Its own app registration, separate from the Graph one: a
    # different purpose, a different secret to rotate, and a different blast radius
    # if either leaks.
    TEAMS_BOT_APP_ID: str | None = None
    TEAMS_BOT_APP_PASSWORD: str | None = None
    TEAMS_BOT_TENANT_ID: str | None = Field(
        default=None,
        description=(
            "Set for a single-tenant bot; leave unset for a multi-tenant one. It "
            "must match how the Azure Bot resource was created or tokens will be "
            "issued for the wrong authority."
        ),
    )
    TEAMS_USER_AUTH_CONNECTION: str | None = Field(
        default=None,
        description=(
            "Name of the OAuth connection configured on the Azure Bot resource. "
            "Required: the bot reads every document as the person who asked, with "
            "the token this connection signs them in for, so it can reach nothing "
            "they could not."
        ),
    )

    # File uploads
    FILE_UPLOADS_MOUNT_PATH: str

    # Files the database doesn't point to. Each kind has its own folder, inside
    # the uploads folder unless set.
    LOG_DIR: str = Field(
        description=(
            "The app's daily log files, which the admin Logs page reads. Every "
            "API process must share it for the page to show all of them"
        ),
    )
    DOCX_EXPORT_DIR: str = Field(
        description="Word exports and the scratch space used to write them",
    )
    # After the folders it is checked against: a validator sees only earlier fields.
    TUS_WORKING_DIR: str = Field(
        description=(
            "Partial resumable uploads. Keep it on storage that every API process "
            "shares and that survives a restart, or uploads can't resume"
        ),
    )

    # Frontend URL for share links
    FRONTEND_URL: str = Field(
        default="http://localhost:3000",
        description="Base URL for the frontend application (used for share links)",
    )

    # Per-model API key overrides (JSON dict mapping model name → API key)
    # Example: {"gpt-5-mini-2025-08-07": "sk-xxx", "gpt-4.1-2025-04-14": "sk-yyy"}
    MODEL_API_KEYS: dict[str, str] = Field(
        default_factory=dict,
        description="Per-model API key overrides. Keys are model names (e.g. Azure deployment IDs).",
    )

    ALLOW_WORKFLOW_MODEL_OVERRIDE: bool = Field(
        default=False,
        description=(
            "Whether a workflow start request may name the model its agents run on. "
            "Any model is accepted once this is on. Meant for evals comparing "
            "models; off by default so API and MCP callers cannot move a deploy "
            "onto a pricier model or one its gateway does not serve."
        ),
    )

    # Jina Reader (https://r.jina.ai) turns web pages into markdown for the
    # reference downloader. Optional: without a key requests are anonymous, which
    # Jina rate-limits per source IP and which Cloudflare may challenge for
    # datacenter egress addresses. With a key, limits are tracked per key instead.
    JINA_API_KEY: str | None = Field(
        default=None,
        description="Jina AI API key sent as a bearer token to the Reader API. Optional.",
    )

    # Rate limiter configuration (shared across workers via Postgres)
    RATE_LIMITER_REQUESTS_PER_SECOND: float = Field(
        default=2,
        description="Average LLM requests-per-second cap enforced globally across workers",
    )
    RATE_LIMITER_MAX_BUCKET_SIZE: float = Field(
        default=1,
        description="Maximum burst size (token bucket ceiling); must be >= 1",
    )
    RATE_LIMITER_CHECK_EVERY_N_SECONDS: float = Field(
        default=0.25,
        description="Polling interval when the bucket is empty and the caller is blocking",
    )

    @field_validator("TUS_WORKING_DIR")
    @classmethod
    def _keep_partial_uploads_apart(cls, value: str, info: ValidationInfo) -> str:
        """Refuse to start with partial uploads in a folder that holds other files.

        The TUS router deletes old files in its folder, and any file there that a
        signed-in user names: files that must survive can't be among them.
        """
        uploads = info.data["FILE_UPLOADS_MOUNT_PATH"]
        taken = {
            "FILE_UPLOADS_MOUNT_PATH": uploads,
            "LOG_DIR": info.data["LOG_DIR"],
            "DOCX_EXPORT_DIR": info.data["DOCX_EXPORT_DIR"],
            "the extracted images' folder": os.path.join(
                uploads, EXTRACTED_IMAGES_DIRNAME
            ),
        }
        for name, folder in taken.items():
            if os.path.realpath(value) == os.path.realpath(folder):
                raise ValueError(f"can't be the same folder as {name}")
        return value


config = Config(
    OPENAI_API_KEY=os.getenv("OPENAI_API_KEY"),
    LOG_RICH_HANDLER=os.getenv("LOG_RICH_HANDLER", "false").lower() == "true",
    LOG_LEVEL=_log_level(os.getenv("LOG_LEVEL")),
    LANGFUSE_HOST=os.getenv("LANGFUSE_HOST"),
    LANGFUSE_SECRET_KEY=os.getenv("LANGFUSE_SECRET_KEY"),
    LANGFUSE_PUBLIC_KEY=os.getenv("LANGFUSE_PUBLIC_KEY"),
    LANGGRAPH_MAX_CONCURRENCY=int(os.getenv("LANGGRAPH_MAX_CONCURRENCY", "30")),
    FILE_UPLOADS_MOUNT_PATH=os.getenv("FILE_UPLOADS_MOUNT_PATH", "uploads"),
    TUS_WORKING_DIR=_working_dir("TUS_WORKING_DIR", "tus"),
    LOG_DIR=_working_dir("LOG_DIR", "logs"),
    DOCX_EXPORT_DIR=_working_dir("DOCX_EXPORT_DIR", "processed_docx"),
    FRONTEND_URL=os.getenv("FRONTEND_URL", "http://localhost:3000"),
    DATABASE_URL=os.environ["DATABASE_URL"],
    AUTH_SECRET=os.environ["AUTH_SECRET"],
    AUTH_GOOGLE_ID=os.getenv("AUTH_GOOGLE_ID"),
    AUTH_GOOGLE_SECRET=os.getenv("AUTH_GOOGLE_SECRET"),
    AUTH_MICROSOFT_ENTRA_ID_ID=os.getenv("AUTH_MICROSOFT_ENTRA_ID_ID"),
    AUTH_MICROSOFT_ENTRA_ID_SECRET=os.getenv("AUTH_MICROSOFT_ENTRA_ID_SECRET"),
    AUTH_MICROSOFT_ENTRA_ID_ISSUER=os.getenv("AUTH_MICROSOFT_ENTRA_ID_ISSUER"),
    MCP_BASE_URL=os.getenv("MCP_BASE_URL", "http://localhost:8000/mcp"),
    MCP_CIMD_ENABLED=os.getenv("MCP_CIMD_ENABLED", "false").lower() == "true",
    RATE_LIMITER_REQUESTS_PER_SECOND=float(
        os.getenv("RATE_LIMITER_REQUESTS_PER_SECOND", "2")
    ),
    RATE_LIMITER_MAX_BUCKET_SIZE=float(os.getenv("RATE_LIMITER_MAX_BUCKET_SIZE", "1")),
    RATE_LIMITER_CHECK_EVERY_N_SECONDS=float(
        os.getenv("RATE_LIMITER_CHECK_EVERY_N_SECONDS", "0.25")
    ),
    MODEL_API_KEYS=json.loads(os.getenv("MODEL_API_KEYS", "{}")),
    ALLOW_WORKFLOW_MODEL_OVERRIDE=os.getenv(
        "ALLOW_WORKFLOW_MODEL_OVERRIDE", "false"
    ).lower()
    == "true",
    JINA_API_KEY=os.getenv("JINA_API_KEY") or None,
    TEAMS_BOT_APP_ID=os.getenv("TEAMS_BOT_APP_ID"),
    TEAMS_BOT_APP_PASSWORD=os.getenv("TEAMS_BOT_APP_PASSWORD"),
    TEAMS_BOT_TENANT_ID=os.getenv("TEAMS_BOT_TENANT_ID"),
    TEAMS_USER_AUTH_CONNECTION=os.getenv("TEAMS_USER_AUTH_CONNECTION"),
)


def get_model_api_key(model_name: str) -> str | None:
    """Return the API key configured for a specific model name, or None."""
    return config.MODEL_API_KEYS.get(model_name)
