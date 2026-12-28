"""The stack's settings, read once from Pulumi config.

Every value has a default that suits a small test stack. A real environment sets
`protectData` and narrows `allowedCidrs` (see README.md).

Tags are the exception: they live in the AWS provider's own config
(`aws:defaultTags`), which tags every resource the provider can. An account that
splits its bill by tag lists the keys every deploy must carry in `requiredTags`.
"""

import json
import re
from typing import Any

import pulumi
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# The API container gets every app secret; the frontend gets only these.
FRONTEND_SECRET_KEYS = frozenset(
    {
        "ADDIN_NAME",  # the Word add-in's name; not secret, but set in the same place
        "AUTH_SECRET",
        "AUTH_URL",
        "AUTH_GOOGLE_ID",
        "AUTH_GOOGLE_SECRET",
        "AUTH_MICROSOFT_ENTRA_ID_ID",
        "AUTH_MICROSOFT_ENTRA_ID_SECRET",
        "AUTH_MICROSOFT_ENTRA_ID_ISSUER",
    }
)

# The stack makes these itself (app_secrets.py); appSecretKeys can't name them.
GENERATED_SECRET_KEYS = frozenset({"AUTH_SECRET", "AUTH_URL", "DATABASE_URL"})
_ENV_VAR_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Graviton families carry a "g" after the generation number: m7g, c7gd, t4g.
_GRAVITON = re.compile(r"^[a-z]+\d+[a-z]*g[a-z]*\.")


class StackSettings(BaseModel):
    # A refused value can be a secret (alarmEmails): errors name it, never echo it.
    model_config = ConfigDict(hide_input_in_errors=True)

    name: str = Field(description="Prefix for resource names")
    vpc_cidr: str = "10.40.0.0/16"
    # The two zones for the subnets, by name. Empty: the region's first two.
    availability_zones: list[str] = Field(default_factory=list)
    # HTTPS through CloudFront; the load balancer then takes only CloudFront.
    cloud_front: bool = True
    # Who may reach the load balancer when it isn't behind CloudFront.
    allowed_cidrs: list[str] = Field(default_factory=lambda: ["0.0.0.0/0"])
    instance_type: str = "m7g.xlarge"
    root_volume_gb: int = 60
    api_workers: int = 4
    api_memory_reservation_mb: int = 4096
    frontend_memory_reservation_mb: int = 512
    db_instance_class: str = "db.t4g.small"
    db_allocated_storage_gb: int = 20
    db_max_allocated_storage_gb: int = 100
    db_engine_version: str = "16"
    protect_data: bool = False
    log_retention_days: int = 30
    # Who the alarms email. Set it as a secret (`pulumi config set --secret`):
    # the addresses stay encrypted in the stack's config and state.
    alarm_emails: list[str] = Field(default_factory=list)
    app_env: dict[str, str] = Field(default_factory=dict)
    # Names only: the values live in Secrets Manager (see app_secrets.py).
    app_secret_keys: list[str] = Field(default_factory=list)
    frontend_build_args: dict[str, str] = Field(default_factory=dict)
    tags: dict[str, str] = Field(
        default_factory=dict,
        description="aws:defaultTags, repeated where the provider can't add them",
    )
    required_tags: list[str] = Field(
        default_factory=list,
        description="Tag keys every deploy must carry, e.g. a cost allocation tag",
    )

    @model_validator(mode="after")
    def _has_required_tags(self) -> "StackSettings":
        missing = [key for key in self.required_tags if not self.tags.get(key)]
        if missing:
            raise ValueError(
                f"Missing required tags: {', '.join(missing)}. Set each with: "
                "pulumi config set --path 'aws:defaultTags.tags.<key>' <value>"
            )
        return self

    @field_validator("app_env", "frontend_build_args", mode="before")
    @classmethod
    def _values_as_text(cls, values: dict[str, Any]) -> dict[str, Any]:
        """YAML reads `true` and `3` as a bool and a number; env vars are text."""
        return {
            key: value if isinstance(value, str) else json.dumps(value)
            for key, value in values.items()
        }

    @field_validator("alarm_emails")
    @classmethod
    def _emails_look_like_emails(cls, emails: list[str]) -> list[str]:
        cleaned = [email.strip() for email in emails]
        if bad := [email for email in cleaned if not _EMAIL.match(email)]:
            raise ValueError(f"Not email addresses: {len(bad)} of alarmEmails")
        # One spelling per address, the same whatever the order: a changed
        # spelling would replace the subscription and ask to confirm again.
        by_address: dict[str, str] = {}
        for email in sorted(cleaned):
            by_address.setdefault(email.lower(), email)
        return sorted(by_address.values())

    @field_validator("app_secret_keys")
    @classmethod
    def _secret_keys_are_env_var_names(cls, keys: list[str]) -> list[str]:
        if bad := [key for key in keys if not _ENV_VAR_NAME.match(key)]:
            raise ValueError(f"Not environment variable names: {bad}")
        if generated := sorted(GENERATED_SECRET_KEYS.intersection(keys)):
            raise ValueError(f"The stack generates these itself: {generated}")
        return sorted(set(keys))

    @property
    def architecture(self) -> str:
        """The CPU architecture of the instance: arm64 or x86_64."""
        return "arm64" if _GRAVITON.match(self.instance_type) else "x86_64"

    @property
    def docker_platform(self) -> str:
        return "linux/arm64" if self.architecture == "arm64" else "linux/amd64"


def _config_key(field: str) -> str:
    """vpc_cidr -> vpcCidr: the stack config spells keys in camelCase."""
    head, *rest = field.split("_")
    return head + "".join(part.title() for part in rest)


def _read(config: pulumi.Config, key: str, annotation: Any) -> Any:
    if annotation is str:
        return config.get(key)
    if annotation is bool:
        return config.get_bool(key)
    if annotation is int:
        return config.get_int(key)
    return config.get_object(key)


def _default_tags() -> dict[str, str]:
    default_tags = pulumi.Config("aws").get_object("defaultTags") or {}
    return dict(default_tags.get("tags") or {})


def load_settings() -> StackSettings:
    """Read the stack's config into settings, keeping the defaults for unset keys."""
    config = pulumi.Config()
    values: dict[str, Any] = {
        "name": f"dd-{pulumi.get_stack()}",
        "tags": _default_tags(),
    }
    for field, info in StackSettings.model_fields.items():
        if field in values:
            continue
        value = _read(config, _config_key(field), info.annotation)
        if value is not None:
            values[field] = value
    return StackSettings.model_validate(values)
