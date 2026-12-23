"""The container definitions of the app's one ECS task.

Three containers share the task, on the instance's Docker bridge network:

- migrate: runs `alembic upgrade head` and exits (the k8s init container's job).
- api: starts once migrate succeeds; uploads on EFS at /app/uploads.
- frontend: reaches the API's server-side routes at http://api:8000 via a link.

Both servers listen on a host port Docker picks; ECS registers it with the
load balancer. Memory is a soft reservation, not a hard cap: one job's spike
may borrow from the instance's headroom instead of the kernel killing the API.
"""

from typing import Any

import pulumi
from pydantic import BaseModel, ConfigDict

from deploy.app_secrets import AppSecrets
from deploy.settings import FRONTEND_SECRET_KEYS, StackSettings

API_CONTAINER_PORT = 8000
FRONTEND_CONTAINER_PORT = 3000
UPLOADS_VOLUME = "uploads"
UPLOADS_PATH = "/app/uploads"
# The longest ECS waits for a container to stop after SIGTERM, on EC2.
STOP_TIMEOUT_SECONDS = 120


def _env(values: dict[str, pulumi.Input[str]]) -> list[dict[str, pulumi.Input[str]]]:
    return [{"name": key, "value": value} for key, value in sorted(values.items())]


def _logging(log_group: pulumi.Input[str], region: str, prefix: str) -> dict[str, Any]:
    return {
        "logDriver": "awslogs",
        "options": {
            "awslogs-group": log_group,
            "awslogs-region": region,
            "awslogs-stream-prefix": prefix,
        },
    }


class ContainerInputs(BaseModel):
    """What the container definitions need from the rest of the stack."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    settings: StackSettings
    api_image: pulumi.Output[str]
    frontend_image: pulumi.Output[str]
    secrets: AppSecrets
    log_group: pulumi.Output[str]
    region: str
    frontend_url: pulumi.Output[str]
    api_url: pulumi.Output[str]

    def api_env(self) -> list[dict[str, pulumi.Input[str]]]:
        return _env(
            {
                "FILE_UPLOADS_MOUNT_PATH": UPLOADS_PATH,
                "WORKERS": str(self.settings.api_workers),
                "FRONTEND_URL": self.frontend_url,
                "MCP_BASE_URL": pulumi.Output.concat(self.api_url, "/mcp"),
                **self.settings.app_env,
            }
        )


def container_definitions(inputs: ContainerInputs) -> list[dict[str, Any]]:
    settings = inputs.settings
    keys = inputs.secrets.keys
    api_secrets = inputs.secrets.refs(keys)
    frontend_secrets = inputs.secrets.refs(
        [key for key in keys if key in FRONTEND_SECRET_KEYS]
    )
    migrate = {
        "name": "migrate",
        "image": inputs.api_image,
        "essential": False,
        "command": ["uv", "run", "alembic", "upgrade", "head"],
        "memoryReservation": 256,
        "environment": inputs.api_env(),
        "secrets": api_secrets,
        "logConfiguration": _logging(inputs.log_group, inputs.region, "migrate"),
    }
    api = {
        "name": "api",
        "image": inputs.api_image,
        "essential": True,
        "memoryReservation": settings.api_memory_reservation_mb,
        "portMappings": [{"containerPort": API_CONTAINER_PORT, "hostPort": 0}],
        "environment": inputs.api_env(),
        "secrets": api_secrets,
        "mountPoints": [
            {"sourceVolume": UPLOADS_VOLUME, "containerPath": UPLOADS_PATH}
        ],
        "dependsOn": [{"containerName": "migrate", "condition": "SUCCESS"}],
        "stopTimeout": STOP_TIMEOUT_SECONDS,
        "logConfiguration": _logging(inputs.log_group, inputs.region, "api"),
    }
    frontend = {
        "name": "frontend",
        "image": inputs.frontend_image,
        "essential": True,
        "memoryReservation": settings.frontend_memory_reservation_mb,
        "portMappings": [{"containerPort": FRONTEND_CONTAINER_PORT, "hostPort": 0}],
        "links": ["api"],
        "environment": _env(
            {"NODE_ENV": "production", "API_INTERNAL_URL": "http://api:8000"}
        ),
        "secrets": frontend_secrets,
        "dependsOn": [{"containerName": "api", "condition": "START"}],
        "logConfiguration": _logging(inputs.log_group, inputs.region, "frontend"),
    }
    return [migrate, api, frontend]
