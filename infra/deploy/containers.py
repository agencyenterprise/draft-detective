"""The container definitions of the app's one ECS task.

Three containers share the task, on the instance's Docker bridge network:

- migrate: runs `alembic upgrade head` and exits, before the api starts.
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
from deploy.loadbalancer import IDLE_TIMEOUT_SECONDS
from deploy.settings import FRONTEND_SECRET_KEYS, StackSettings

API_CONTAINER_PORT = 8000
FRONTEND_CONTAINER_PORT = 3000
UPLOADS_VOLUME = "uploads"
UPLOADS_PATH = "/app/uploads"
# The longest ECS waits for a container to stop after SIGTERM, on EC2.
STOP_TIMEOUT_SECONDS = 120
# Both servers close an idle connection after 5 s by default, while the load
# balancer keeps it for IDLE_TIMEOUT_SECONDS: it then reuses one the server has
# just closed and answers 502. AWS: keep the target's timeout the longer one.
KEEP_ALIVE_SECONDS = IDLE_TIMEOUT_SECONDS + 15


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
    trusted_proxies: pulumi.Output[str]

    def api_env(self) -> list[dict[str, pulumi.Input[str]]]:
        return _env(
            {
                "FILE_UPLOADS_MOUNT_PATH": UPLOADS_PATH,
                "WORKERS": str(self.settings.api_workers),
                "UVICORN_TIMEOUT_KEEP_ALIVE": str(KEEP_ALIVE_SECONDS),
                # Read the user's address from X-Forwarded-For past the load
                # balancer and CloudFront, so request logs show it rather than
                # the load balancer's.
                "FORWARDED_ALLOW_IPS": self.trusted_proxies,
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
            {
                "NODE_ENV": "production",
                "API_INTERNAL_URL": "http://api:8000",
                # Next's standalone server reads it in milliseconds.
                "KEEP_ALIVE_TIMEOUT": str(KEEP_ALIVE_SECONDS * 1000),
            }
        ),
        "secrets": frontend_secrets,
        "dependsOn": [{"containerName": "api", "condition": "START"}],
        "logConfiguration": _logging(inputs.log_group, inputs.region, "frontend"),
    }
    return [migrate, api, frontend]
