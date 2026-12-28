"""A CloudWatch dashboard: is the app up, how busy is it, how full is the instance.

Every figure comes from metrics AWS already collects (the load balancer,
CloudFront, EC2, ECS with Container Insights, RDS, EFS), plus a table of the
API's latest error lines from its logs. Nothing new is measured, so the
dashboard costs only itself: free for an account's first three, then a few
dollars a month (see the README).
"""

import json

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

from deploy.cdn import Cdn
from deploy.compute import Cluster
from deploy.dashboard_widgets import DashboardIds, dashboard_body
from deploy.loadbalancer import LoadBalancer


class DashboardInputs(BaseModel):
    """The stack's resources the dashboard charts."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str
    region: str
    load_balancer: LoadBalancer
    cdn: Cdn | None
    cluster: Cluster
    service: aws.ecs.Service
    database: aws.rds.Instance
    uploads: aws.efs.FileSystem
    log_group: aws.cloudwatch.LogGroup


def create_dashboard(inputs: DashboardInputs) -> aws.cloudwatch.Dashboard:
    cdn = inputs.cdn
    ids = pulumi.Output.all(
        region=inputs.region,
        alb=inputs.load_balancer.alb.arn_suffix,
        api_target=inputs.load_balancer.api_target.arn_suffix,
        frontend_target=inputs.load_balancer.frontend_target.arn_suffix,
        cluster=inputs.cluster.cluster.name,
        service=inputs.service.name,
        instances=inputs.cluster.instances.name,
        database=inputs.database.identifier,
        uploads=inputs.uploads.id,
        log_group=inputs.log_group.name,
        frontend_cdn=cdn.frontend.id if cdn else None,
        api_cdn=cdn.api.id if cdn else None,
    )
    return aws.cloudwatch.Dashboard(
        inputs.name,
        # Dashboard names are account-wide, unlike the stack's other names: the
        # region keeps same-named stacks in two regions from sharing one.
        dashboard_name=f"{inputs.name}-{inputs.region}",
        dashboard_body=ids.apply(
            lambda values: json.dumps(dashboard_body(DashboardIds(**values)))
        ),
    )
