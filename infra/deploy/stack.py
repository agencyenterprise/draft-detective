"""Wires the stack together and returns what `pulumi stack output` shows."""

import pulumi
import pulumi_aws as aws

from deploy.alarms import AlarmInputs, create_alarms
from deploy.app_secrets import create_app_secrets
from deploy.cdn import VPC_ORIGIN_UNSUPPORTED_ZONES, Cdn, create_cdn
from deploy.compute import create_cluster
from deploy.containers import ContainerInputs
from deploy.dashboard import DashboardInputs, create_dashboard
from deploy.database import create_database
from deploy.images import create_images
from deploy.loadbalancer import create_load_balancer
from deploy.network import create_network
from deploy.security import create_security_groups, trusted_proxies
from deploy.service import create_service
from deploy.settings import StackSettings
from deploy.storage import create_uploads


def create_stack(settings: StackSettings) -> dict[str, pulumi.Input[str]]:
    name = settings.name
    network = create_network(
        name,
        settings.vpc_cidr,
        settings.availability_zones,
        VPC_ORIGIN_UNSUPPORTED_ZONES if settings.cloud_front else [],
    )
    groups = create_security_groups(
        name, network.vpc.id, settings.allowed_cidrs, settings.cloud_front
    )
    private = network.private_subnet_ids

    database = create_database(settings, private, groups.database.id)
    uploads = create_uploads(settings, private, groups.file_system.id)
    # Behind CloudFront the load balancer is internal, in the private subnets.
    load_balancer = create_load_balancer(
        name,
        network.vpc.id,
        private if settings.cloud_front else network.public_subnet_ids,
        groups.load_balancer.id,
        behind_cloudfront=settings.cloud_front,
    )
    # The addresses users and browsers see: CloudFront's, or the load balancer's.
    public = create_cdn(name, load_balancer) if settings.cloud_front else load_balancer
    images = create_images(settings, public.api_url)
    secrets = create_app_secrets(settings, database.url, public.frontend_url)
    cluster = create_cluster(settings, private, groups.instance.id)

    log_group = aws.cloudwatch.LogGroup(
        name,
        name=f"/draft-detective/{name}",
        retention_in_days=settings.log_retention_days,
    )
    inputs = ContainerInputs(
        settings=settings,
        api_image=images.api.ref,
        frontend_image=images.frontend.ref,
        secrets=secrets,
        log_group=log_group.name,
        region=aws.get_region().region,
        frontend_url=public.frontend_url,
        api_url=public.api_url,
        trusted_proxies=trusted_proxies(settings.vpc_cidr, settings.cloud_front),
    )
    service = create_service(inputs, cluster.cluster, uploads, load_balancer)
    dashboard = create_dashboard(
        DashboardInputs(
            name=name,
            region=inputs.region,
            load_balancer=load_balancer,
            cdn=public if isinstance(public, Cdn) else None,
            cluster=cluster,
            service=service,
            database=database.instance,
            uploads=uploads.file_system,
            log_group=log_group,
        )
    )
    alarms = create_alarms(
        AlarmInputs(
            name=name,
            emails=settings.alarm_emails,
            load_balancer=load_balancer,
            cluster=cluster,
            database=database.instance,
            log_group=log_group,
        )
    )

    return {
        "frontendUrl": public.frontend_url,
        "apiUrl": public.api_url,
        "clusterName": cluster.cluster.name,
        "serviceName": service.name,
        "instanceGroupName": cluster.instances.name,
        "logGroupName": log_group.name,
        "dashboardName": dashboard.dashboard_name,
        "alarmTopicArn": alarms.arn,
        "databaseEndpoint": database.instance.address,
        "uploadsFileSystemId": uploads.file_system.id,
        "appSecretName": secrets.managed.name,
        "generatedSecretName": secrets.generated.name,
    }
