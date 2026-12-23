"""Security groups: who may talk to whom.

CloudFront (or allowedCidrs) -> load balancer :80 (frontend), :8000 (API)
load balancer                -> instance, on the ephemeral ports ECS maps containers to
instance                     -> database :5432, uploads file system :2049, internet
"""

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

FRONTEND_PORT = 80
API_PORT = 8000
# ECS bridge networking maps each container to a host port in this range.
EPHEMERAL_PORTS = (32768, 65535)
CLOUDFRONT_PREFIX_LIST = "com.amazonaws.global.cloudfront.origin-facing"


def trusted_proxies(vpc_cidr: str, behind_cloudfront: bool) -> pulumi.Output[str]:
    """The addresses the API trusts to report a client's address (X-Forwarded-For).

    The load balancer is inside the VPC. CloudFront, VPC origins included, reaches
    it from CloudFront's origin-facing addresses, which the load balancer appends
    to the header after the viewer's own.
    """
    if not behind_cloudfront:
        return pulumi.Output.from_input(vpc_cidr)
    prefix_list = aws.ec2.get_managed_prefix_list_output(name=CLOUDFRONT_PREFIX_LIST)
    return prefix_list.entries.apply(
        lambda entries: ",".join([vpc_cidr, *(entry.cidr for entry in entries)])
    )


class SecurityGroups(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    load_balancer: aws.ec2.SecurityGroup
    instance: aws.ec2.SecurityGroup
    database: aws.ec2.SecurityGroup
    file_system: aws.ec2.SecurityGroup


def _group(
    name: str, vpc_id: pulumi.Input[str], description: str
) -> aws.ec2.SecurityGroup:
    return aws.ec2.SecurityGroup(
        name, vpc_id=vpc_id, description=description, tags={"Name": name}
    )


def _allow_all_egress(name: str, group: aws.ec2.SecurityGroup) -> None:
    aws.vpc.SecurityGroupEgressRule(
        f"{name}-egress",
        security_group_id=group.id,
        ip_protocol="-1",
        cidr_ipv4="0.0.0.0/0",
    )


def _allow_from_group(
    name: str,
    group: aws.ec2.SecurityGroup,
    source: aws.ec2.SecurityGroup,
    ports: tuple[int, int],
) -> None:
    aws.vpc.SecurityGroupIngressRule(
        name,
        security_group_id=group.id,
        referenced_security_group_id=source.id,
        ip_protocol="tcp",
        from_port=ports[0],
        to_port=ports[1],
    )


def _allow_public(
    name: str,
    group: aws.ec2.SecurityGroup,
    allowed_cidrs: list[str],
    behind_cloudfront: bool,
) -> None:
    if behind_cloudfront:
        # CloudFront's origin-facing address list, which its VPC origins also use
        # (AWS's docs: "Restrict access with VPC origins"). It counts as ~55 rules
        # of the group's 60, so it gets one rule for both listener ports. Only
        # :80 and :8000 listen.
        prefix_list = aws.ec2.get_managed_prefix_list_output(
            name=CLOUDFRONT_PREFIX_LIST
        )
        aws.vpc.SecurityGroupIngressRule(
            f"{name}-alb-cloudfront",
            security_group_id=group.id,
            prefix_list_id=prefix_list.id,
            ip_protocol="tcp",
            from_port=FRONTEND_PORT,
            to_port=API_PORT,
        )
        return
    for index, cidr in enumerate(allowed_cidrs):
        for port in (FRONTEND_PORT, API_PORT):
            aws.vpc.SecurityGroupIngressRule(
                f"{name}-alb-{port}-{index}",
                security_group_id=group.id,
                cidr_ipv4=cidr,
                ip_protocol="tcp",
                from_port=port,
                to_port=port,
            )


def create_security_groups(
    name: str,
    vpc_id: pulumi.Input[str],
    allowed_cidrs: list[str],
    behind_cloudfront: bool,
) -> SecurityGroups:
    groups = SecurityGroups(
        load_balancer=_group(f"{name}-alb", vpc_id, "Draft Detective load balancer"),
        instance=_group(f"{name}-instance", vpc_id, "Draft Detective ECS instance"),
        database=_group(f"{name}-db", vpc_id, "Draft Detective database"),
        file_system=_group(f"{name}-efs", vpc_id, "Draft Detective uploads"),
    )
    _allow_public(name, groups.load_balancer, allowed_cidrs, behind_cloudfront)
    _allow_all_egress(f"{name}-alb", groups.load_balancer)
    _allow_all_egress(f"{name}-instance", groups.instance)
    _allow_from_group(
        f"{name}-instance-from-alb",
        groups.instance,
        groups.load_balancer,
        EPHEMERAL_PORTS,
    )
    _allow_from_group(
        f"{name}-db-from-instance", groups.database, groups.instance, (5432, 5432)
    )
    _allow_from_group(
        f"{name}-efs-from-instance", groups.file_system, groups.instance, (2049, 2049)
    )
    return groups
