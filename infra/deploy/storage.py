"""EFS for uploaded files, mounted into the API container at /app/uploads.

The access point makes every file belong to uid 1000, the `app` user the API
image runs as (see the repo's Dockerfile).
"""

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

from deploy.settings import StackSettings

APP_UID = 1000


class Uploads(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    file_system: aws.efs.FileSystem
    access_point: aws.efs.AccessPoint
    mount_targets: list[aws.efs.MountTarget]


def create_uploads(
    settings: StackSettings,
    subnet_ids: list[pulumi.Output[str]],
    security_group_id: pulumi.Input[str],
) -> Uploads:
    name = settings.name
    file_system = aws.efs.FileSystem(
        f"{name}-uploads",
        encrypted=True,
        lifecycle_policies=[
            aws.efs.FileSystemLifecyclePolicyArgs(transition_to_ia="AFTER_30_DAYS")
        ],
        tags={"Name": f"{name}-uploads"},
        opts=pulumi.ResourceOptions(protect=settings.protect_data),
    )
    aws.efs.BackupPolicy(
        f"{name}-uploads",
        file_system_id=file_system.id,
        backup_policy=aws.efs.BackupPolicyBackupPolicyArgs(
            status="ENABLED" if settings.protect_data else "DISABLED"
        ),
    )
    mount_targets = [
        aws.efs.MountTarget(
            f"{name}-uploads-{index}",
            file_system_id=file_system.id,
            subnet_id=subnet_id,
            security_groups=[security_group_id],
        )
        for index, subnet_id in enumerate(subnet_ids)
    ]
    access_point = aws.efs.AccessPoint(
        f"{name}-uploads",
        file_system_id=file_system.id,
        posix_user=aws.efs.AccessPointPosixUserArgs(uid=APP_UID, gid=APP_UID),
        root_directory=aws.efs.AccessPointRootDirectoryArgs(
            path="/uploads",
            creation_info=aws.efs.AccessPointRootDirectoryCreationInfoArgs(
                owner_uid=APP_UID, owner_gid=APP_UID, permissions="755"
            ),
        ),
        tags={"Name": f"{name}-uploads"},
    )
    return Uploads(
        file_system=file_system,
        access_point=access_point,
        mount_targets=mount_targets,
    )
