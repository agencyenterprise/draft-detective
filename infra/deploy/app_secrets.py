"""The app's secrets, in two Secrets Manager secrets, each a JSON object.

- `<name>/generated`: what the stack makes and owns: AUTH_SECRET, AUTH_URL and
  DATABASE_URL. Pulumi writes it on every `pulumi up`.
- `<name>/app-secrets`: the app's keys (model APIs, sign-in, Langfuse). Pulumi
  creates it empty and never reads or writes its value: people edit it in the
  AWS console. The `appSecretKeys` config lists the keys the containers get.

ECS reads each key into the container's environment at start
(`<secret arn>:<KEY>::`), so no secret lands in the task definition. A key in
`appSecretKeys` that the secret lacks stops the task from starting.
"""

import pulumi
import pulumi_aws as aws
import pulumi_random as random
from pydantic import BaseModel, ConfigDict

from deploy.settings import GENERATED_SECRET_KEYS, StackSettings


class AppSecrets(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    generated: aws.secretsmanager.Secret
    managed: aws.secretsmanager.Secret
    managed_keys: list[str]

    @property
    def keys(self) -> list[str]:
        return sorted({*GENERATED_SECRET_KEYS, *self.managed_keys})

    @property
    def arns(self) -> list[pulumi.Output[str]]:
        return [self.generated.arn, self.managed.arn]

    def refs(self, keys: list[str]) -> list[dict[str, pulumi.Input[str]]]:
        """ECS `secrets` entries for these keys."""
        return [
            {
                "name": key,
                "valueFrom": pulumi.Output.concat(
                    (
                        self.generated if key in GENERATED_SECRET_KEYS else self.managed
                    ).arn,
                    f":{key}::",
                ),
            }
            for key in keys
        ]


def _secret(
    settings: StackSettings, suffix: str, description: str
) -> aws.secretsmanager.Secret:
    return aws.secretsmanager.Secret(
        f"{settings.name}-{suffix}",
        name=f"{settings.name}/{suffix}",
        description=description,
        recovery_window_in_days=7 if settings.protect_data else 0,
    )


def create_app_secrets(
    settings: StackSettings,
    database_url: pulumi.Output[str],
    frontend_url: pulumi.Output[str],
) -> AppSecrets:
    auth_secret = random.RandomPassword(
        f"{settings.name}-auth-secret", length=48, special=False
    )
    values: dict[str, pulumi.Input[str]] = {
        "AUTH_SECRET": auth_secret.result,
        # Auth.js builds its OAuth callback from this and refuses other hosts.
        "AUTH_URL": frontend_url,
        "DATABASE_URL": database_url,
    }
    generated = _secret(
        settings, "generated", "Draft Detective secrets the stack generates"
    )
    aws.secretsmanager.SecretVersion(
        f"{settings.name}-generated",
        secret_id=generated.id,
        # Secret, since database_url and the generated values are.
        secret_string=pulumi.Output.json_dumps(values),
    )
    managed = _secret(
        settings,
        "app-secrets",
        "Draft Detective app keys, one environment variable per key. Edit the "
        "values here; Pulumi never reads or writes them. Only keys listed in the "
        "stack's appSecretKeys reach the app. Restart the ECS service to apply "
        "a change (Update, Force new deployment).",
    )
    return AppSecrets(
        generated=generated, managed=managed, managed_keys=settings.app_secret_keys
    )
