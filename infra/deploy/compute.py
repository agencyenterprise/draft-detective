"""The ECS cluster and its one EC2 instance, at a fixed size.

An Auto Scaling group of exactly one instance replaces it if it fails, and never
scales: scaling in or out mid-job kills long workflow runs. Size the instance
with `instanceType` once profiling says what heavy jobs need.

The provider's default tags don't reach what the group launches, so the
instance and its disk get the cost tags from the launch template.

Containers can't reach the instance metadata service (hop limit 1), so they
can't borrow the instance role. Shell access goes through SSM Session Manager;
no SSH port is open.
"""

import base64

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

from deploy.iam import instance_profile
from deploy.settings import StackSettings

# AWS's latest ECS-optimized image, read when an instance launches, not on each
# `pulumi up`: a new image doesn't replace the running instance on an unrelated
# deploy. The next launch picks it up; to roll it on purpose, see README.md.
_AMI_PARAMETERS = {
    "arm64": "/aws/service/ecs/optimized-ami/amazon-linux-2023/arm64/recommended/image_id",
    "x86_64": "/aws/service/ecs/optimized-ami/amazon-linux-2023/recommended/image_id",
}


class Cluster(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    cluster: aws.ecs.Cluster
    instances: aws.autoscaling.Group


def _user_data(cluster_name: pulumi.Output[str]) -> pulumi.Output[str]:
    return cluster_name.apply(
        lambda cluster: base64.b64encode(
            f"#!/bin/bash\necho ECS_CLUSTER={cluster} >> /etc/ecs/ecs.config\n".encode()
        ).decode()
    )


def _launch_template(
    settings: StackSettings,
    cluster: aws.ecs.Cluster,
    security_group_id: pulumi.Input[str],
) -> aws.ec2.LaunchTemplate:
    name = settings.name
    return aws.ec2.LaunchTemplate(
        name,
        image_id=f"resolve:ssm:{_AMI_PARAMETERS[settings.architecture]}",
        instance_type=settings.instance_type,
        iam_instance_profile=aws.ec2.LaunchTemplateIamInstanceProfileArgs(
            arn=instance_profile(name).arn
        ),
        vpc_security_group_ids=[security_group_id],
        user_data=_user_data(cluster.name),
        metadata_options=aws.ec2.LaunchTemplateMetadataOptionsArgs(
            http_tokens="required", http_put_response_hop_limit=1
        ),
        block_device_mappings=[
            aws.ec2.LaunchTemplateBlockDeviceMappingArgs(
                device_name="/dev/xvda",
                ebs=aws.ec2.LaunchTemplateBlockDeviceMappingEbsArgs(
                    volume_size=settings.root_volume_gb,
                    volume_type="gp3",
                    encrypted="true",
                    delete_on_termination="true",
                ),
            )
        ],
        tag_specifications=[
            aws.ec2.LaunchTemplateTagSpecificationArgs(
                resource_type=resource_type, tags={"Name": name, **settings.tags}
            )
            for resource_type in ("instance", "volume")
        ],
        update_default_version=True,
    )


def create_cluster(
    settings: StackSettings,
    subnet_ids: list[pulumi.Output[str]],
    security_group_id: pulumi.Input[str],
) -> Cluster:
    name = settings.name
    cluster = aws.ecs.Cluster(
        name,
        # Off: its metrics cost about $10 a month and nothing here needs them.
        # The dashboard and alarms use the ECS, EC2 and load balancer metrics
        # AWS publishes for free. Set explicitly, so an account default can't
        # turn it on.
        settings=[
            aws.ecs.ClusterSettingArgs(name="containerInsights", value="disabled")
        ],
    )
    template = _launch_template(settings, cluster, security_group_id)
    instances = aws.autoscaling.Group(
        name,
        min_size=1,
        max_size=1,
        desired_capacity=1,
        vpc_zone_identifiers=subnet_ids,
        health_check_type="EC2",
        launch_template=aws.autoscaling.GroupLaunchTemplateArgs(
            id=template.id, version=template.latest_version.apply(str)
        ),
        # A change to the template, such as a new instance type, replaces the
        # instance: a few minutes down.
        instance_refresh=aws.autoscaling.GroupInstanceRefreshArgs(
            strategy="Rolling",
            preferences=aws.autoscaling.GroupInstanceRefreshPreferencesArgs(
                min_healthy_percentage=0
            ),
        ),
        tags=[
            aws.autoscaling.GroupTagArgs(key=key, value=value, propagate_at_launch=True)
            for key, value in {"Name": name, **settings.tags}.items()
        ],
    )
    return Cluster(cluster=cluster, instances=instances)
