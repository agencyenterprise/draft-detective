"""The VPC: two public subnets for the NAT gateway (and the load balancer when
it isn't behind CloudFront), two private ones for the instance, the database,
the uploads file system and, behind CloudFront, the load balancer.

The load balancer and RDS both require subnets in two availability zones. The
instance lives in one of them. A single NAT gateway gives the private subnets
their outbound internet (model APIs, sign-in providers); a second one would only
buy resilience to an AZ outage, which one instance can't use anyway.

S3 traffic from the private subnets (ECR's image layers among it) goes through a
free S3 gateway endpoint instead of the NAT gateway, which charges by the GB.
"""

import ipaddress

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

AZ_COUNT = 2


class Network(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    vpc: aws.ec2.Vpc
    public_subnets: list[aws.ec2.Subnet]
    private_subnets: list[aws.ec2.Subnet]

    @property
    def public_subnet_ids(self) -> list[pulumi.Output[str]]:
        return [subnet.id for subnet in self.public_subnets]

    @property
    def private_subnet_ids(self) -> list[pulumi.Output[str]]:
        return [subnet.id for subnet in self.private_subnets]


# The smallest subnet a load balancer accepts.
_SMALLEST_SUBNET_PREFIX = 27


def _subnet_cidrs(vpc_cidr: str) -> list[str]:
    """Split the VPC into four subnets, /20s where it is big enough: the first two
    public, the next two private."""
    vpc = ipaddress.ip_network(vpc_cidr)
    prefix = max(20, vpc.prefixlen + 2)
    if prefix > _SMALLEST_SUBNET_PREFIX:
        raise ValueError(
            f"vpcCidr {vpc_cidr} is too small for four subnets of at least "
            f"/{_SMALLEST_SUBNET_PREFIX}: use /{_SMALLEST_SUBNET_PREFIX - 2} or larger"
        )
    blocks = vpc.subnets(new_prefix=prefix)
    return [str(next(blocks)) for _ in range(AZ_COUNT * 2)]


def _subnet(
    name: str, vpc: aws.ec2.Vpc, cidr: str, az: str, public: bool
) -> aws.ec2.Subnet:
    return aws.ec2.Subnet(
        name,
        vpc_id=vpc.id,
        cidr_block=cidr,
        availability_zone=az,
        map_public_ip_on_launch=False,
        tags={"Name": name, "tier": "public" if public else "private"},
    )


def _route_table(
    name: str, vpc: aws.ec2.Vpc, subnets: list[aws.ec2.Subnet], route: dict
) -> aws.ec2.RouteTable:
    table = aws.ec2.RouteTable(
        name,
        vpc_id=vpc.id,
        routes=[aws.ec2.RouteTableRouteArgs(cidr_block="0.0.0.0/0", **route)],
        tags={"Name": name},
    )
    for index, subnet in enumerate(subnets):
        aws.ec2.RouteTableAssociation(
            f"{name}-{index}", subnet_id=subnet.id, route_table_id=table.id
        )
    return table


def _s3_endpoint(name: str, vpc: aws.ec2.Vpc, table: aws.ec2.RouteTable) -> None:
    aws.ec2.VpcEndpoint(
        name,
        vpc_id=vpc.id,
        service_name=f"com.amazonaws.{aws.get_region().region}.s3",
        vpc_endpoint_type="Gateway",
        route_table_ids=[table.id],
        tags={"Name": name},
    )


def check_zones(
    zones: list[str], zone_ids: dict[str, str], unsupported_ids: list[str]
) -> list[str]:
    """Refuse zones that don't exist or that the load balancer can't use.

    Zones are never swapped silently: a subnet's zone can't change in place, so
    picking new ones would replace the subnets under a running stack.
    """
    if len(zones) != AZ_COUNT:
        raise ValueError(f"availabilityZones needs {AZ_COUNT} zones, got {zones}")
    if unknown := [zone for zone in zones if zone not in zone_ids]:
        raise ValueError(f"Not available zones here: {unknown}")
    if unsupported := [zone for zone in zones if zone_ids[zone] in unsupported_ids]:
        raise ValueError(
            f"CloudFront VPC origins don't support {unsupported}. For a new stack, "
            f"pick two of {sorted(zone_ids)} with: pulumi config set --path "
            "'availabilityZones[0]' <zone> (and [1]). A running stack's subnets "
            "can't move to other zones in place: rebuild the stack (back up the "
            "database and uploads first), or stay on the previous infra/ version."
        )
    return zones


def _zones(chosen: list[str], unsupported_ids: list[str]) -> list[str]:
    available = aws.get_availability_zones(state="available")
    zone_ids = dict(zip(available.names, available.zone_ids, strict=True))
    zones = chosen or list(available.names[:AZ_COUNT])
    return check_zones(zones, zone_ids, unsupported_ids)


def create_network(
    name: str, vpc_cidr: str, zones: list[str], unsupported_zone_ids: list[str]
) -> Network:
    vpc = aws.ec2.Vpc(
        name,
        cidr_block=vpc_cidr,
        enable_dns_hostnames=True,
        enable_dns_support=True,
        tags={"Name": name},
    )
    zones = _zones(zones, unsupported_zone_ids)
    cidrs = _subnet_cidrs(vpc_cidr)
    public = [
        _subnet(f"{name}-public-{i}", vpc, cidrs[i], az, public=True)
        for i, az in enumerate(zones)
    ]
    private = [
        _subnet(f"{name}-private-{i}", vpc, cidrs[AZ_COUNT + i], az, public=False)
        for i, az in enumerate(zones)
    ]

    gateway = aws.ec2.InternetGateway(name, vpc_id=vpc.id, tags={"Name": name})
    nat_ip = aws.ec2.Eip(f"{name}-nat", domain="vpc", tags={"Name": f"{name}-nat"})
    nat = aws.ec2.NatGateway(
        name,
        subnet_id=public[0].id,
        allocation_id=nat_ip.id,
        tags={"Name": name},
        opts=pulumi.ResourceOptions(depends_on=[gateway]),
    )
    _route_table(f"{name}-public", vpc, public, {"gateway_id": gateway.id})
    private_table = _route_table(
        f"{name}-private", vpc, private, {"nat_gateway_id": nat.id}
    )
    _s3_endpoint(f"{name}-s3", vpc, private_table)
    return Network(vpc=vpc, public_subnets=public, private_subnets=private)
