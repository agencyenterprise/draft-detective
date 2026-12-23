"""The ECS task definition and the service that keeps one copy running.

A deploy starts the new task beside the old one (200% maximum), waits until the
load balancer finds it healthy, then stops the old one. The instance must fit
both tasks' memory reservations for that moment. A deploy that never gets
healthy rolls back on its own (the circuit breaker).

A deploy still interrupts runs in flight on the old task: it gets
STOP_TIMEOUT_SECONDS after SIGTERM, and workflow runs it was serving fail.
"""

import pulumi
import pulumi_aws as aws

from deploy.containers import (
    API_CONTAINER_PORT,
    FRONTEND_CONTAINER_PORT,
    UPLOADS_VOLUME,
    ContainerInputs,
    container_definitions,
)
from deploy.iam import execution_role, task_role
from deploy.loadbalancer import LoadBalancer
from deploy.storage import Uploads


def _uploads_volume(uploads: Uploads) -> aws.ecs.TaskDefinitionVolumeArgs:
    return aws.ecs.TaskDefinitionVolumeArgs(
        name=UPLOADS_VOLUME,
        efs_volume_configuration=aws.ecs.TaskDefinitionVolumeEfsVolumeConfigurationArgs(
            file_system_id=uploads.file_system.id,
            transit_encryption="ENABLED",
            authorization_config=aws.ecs.TaskDefinitionVolumeEfsVolumeConfigurationAuthorizationConfigArgs(
                access_point_id=uploads.access_point.id, iam="DISABLED"
            ),
        ),
    )


def create_service(
    inputs: ContainerInputs,
    cluster: aws.ecs.Cluster,
    uploads: Uploads,
    load_balancer: LoadBalancer,
) -> aws.ecs.Service:
    name = inputs.settings.name
    task = aws.ecs.TaskDefinition(
        name,
        family=name,
        network_mode="bridge",
        requires_compatibilities=["EC2"],
        execution_role_arn=execution_role(name, inputs.secrets.arns).arn,
        task_role_arn=task_role(name).arn,
        container_definitions=pulumi.Output.json_dumps(container_definitions(inputs)),
        volumes=[_uploads_volume(uploads)],
        runtime_platform=aws.ecs.TaskDefinitionRuntimePlatformArgs(
            operating_system_family="LINUX",
            cpu_architecture=inputs.settings.architecture.upper(),  # ARM64, X86_64
        ),
    )
    return aws.ecs.Service(
        name,
        cluster=cluster.arn,
        task_definition=task.arn,
        desired_count=1,
        launch_type="EC2",
        deployment_minimum_healthy_percent=100,
        deployment_maximum_percent=200,
        deployment_circuit_breaker=aws.ecs.ServiceDeploymentCircuitBreakerArgs(
            enable=True, rollback=True
        ),
        # Migrations and the first start take a while before health checks count.
        health_check_grace_period_seconds=180,
        load_balancers=[
            aws.ecs.ServiceLoadBalancerArgs(
                target_group_arn=load_balancer.frontend_target.arn,
                container_name="frontend",
                container_port=FRONTEND_CONTAINER_PORT,
            ),
            aws.ecs.ServiceLoadBalancerArgs(
                target_group_arn=load_balancer.api_target.arn,
                container_name="api",
                container_port=API_CONTAINER_PORT,
            ),
        ],
        # Tasks carry the service's tags, the cost tags among them.
        propagate_tags="SERVICE",
        enable_ecs_managed_tags=True,
        wait_for_steady_state=True,
        opts=pulumi.ResourceOptions(
            depends_on=[*load_balancer.listeners, *uploads.mount_targets]
        ),
    )
