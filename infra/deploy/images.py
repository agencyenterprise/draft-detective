"""ECR repositories and the two images, built and pushed by `pulumi up`.

Builds run on the machine running Pulumi, so it needs Docker. The images are
built for the instance's architecture: on Apple Silicon an arm64 (Graviton)
instance builds natively, while x86 builds go through emulation and are slow.

The task definition pins each image by digest, so a deploy happens only when an
image's content changed.
"""

from pathlib import Path

import pulumi
import pulumi_aws as aws
import pulumi_docker_build as docker_build
from pydantic import BaseModel, ConfigDict

from deploy.settings import StackSettings

REPO_ROOT = Path(__file__).resolve().parents[2]
KEEP_IMAGES = 10


class Images(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    api: docker_build.Image
    frontend: docker_build.Image


def _repository(name: str, protect_data: bool) -> aws.ecr.Repository:
    repository = aws.ecr.Repository(
        name,
        image_scanning_configuration=aws.ecr.RepositoryImageScanningConfigurationArgs(
            scan_on_push=True
        ),
        force_delete=not protect_data,
    )
    aws.ecr.LifecyclePolicy(
        name,
        repository=repository.name,
        policy=pulumi.Output.json_dumps(
            {
                "rules": [
                    {
                        "rulePriority": 1,
                        "description": f"Keep the last {KEEP_IMAGES} images",
                        "selection": {
                            "tagStatus": "any",
                            "countType": "imageCountMoreThan",
                            "countNumber": KEEP_IMAGES,
                        },
                        "action": {"type": "expire"},
                    }
                ]
            }
        ),
    )
    return repository


def _image(
    name: str,
    repository: aws.ecr.Repository,
    context: Path,
    platform: str,
    build_args: dict[str, pulumi.Input[str]],
) -> docker_build.Image:
    token = aws.ecr.get_authorization_token_output(registry_id=repository.registry_id)
    return docker_build.Image(
        name,
        context=docker_build.BuildContextArgs(location=str(context)),
        dockerfile=docker_build.DockerfileArgs(location=str(context / "Dockerfile")),
        platforms=[docker_build.Platform(platform)],
        build_args=build_args,
        push=True,
        tags=[pulumi.Output.concat(repository.repository_url, ":latest")],
        registries=[
            docker_build.RegistryArgs(
                address=repository.repository_url,
                username=token.user_name,
                password=token.password,
            )
        ],
    )


def create_images(settings: StackSettings, api_url: pulumi.Output[str]) -> Images:
    name = settings.name
    api_repo = _repository(f"{name}-api", settings.protect_data)
    frontend_repo = _repository(f"{name}-frontend", settings.protect_data)
    # The browser calls the API at this URL, fixed when the frontend is built.
    frontend_args: dict[str, pulumi.Input[str]] = {
        **settings.frontend_build_args,
        "NEXT_PUBLIC_API_URL": api_url,
    }
    return Images(
        api=_image(f"{name}-api", api_repo, REPO_ROOT, settings.docker_platform, {}),
        frontend=_image(
            f"{name}-frontend",
            frontend_repo,
            REPO_ROOT / "frontend",
            settings.docker_platform,
            frontend_args,
        ),
    )
