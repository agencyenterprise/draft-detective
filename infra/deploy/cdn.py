"""CloudFront in front of the load balancer: HTTPS without a domain of our own.

Each app gets its own distribution and its own https://<id>.cloudfront.net
address, on AWS's certificate. Sign-in and the MCP server both need HTTPS: the
MCP server won't even start on a plain-HTTP address.

Nothing is cached: every request goes to the load balancer with the viewer's
headers, cookies and query string, Host included, so redirects the apps build
point back at CloudFront and not at the load balancer, which refuses them.
CloudFront adds the secret header the load balancer checks (see loadbalancer.py).

CloudFront reaches the load balancer, which is internal, through VPC origins:
network interfaces CloudFront places in the private subnets, so requests and
their tokens and documents travel AWS's network, never the public internet. A
VPC origin targets one port, so each app has its own. Creating or changing one
takes up to 15 minutes. VPC origins don't work in a few availability zones, so
the network skips them (VPC_ORIGIN_UNSUPPORTED_ZONES).

CloudFront gives up on a request when the origin sends nothing for 60 seconds
(the most it allows without a quota increase); streamed responses are fine.
CloudFront doesn't exist in GovCloud: there the stack needs a domain and an ACM
certificate on the load balancer instead.
"""

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

from deploy.loadbalancer import ORIGIN_HEADER, LoadBalancer
from deploy.security import API_PORT, FRONTEND_PORT

ORIGIN_READ_TIMEOUT_SECONDS = 60
_ALL_METHODS = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]


class Cdn(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    frontend: aws.cloudfront.Distribution
    api: aws.cloudfront.Distribution

    @property
    def frontend_url(self) -> pulumi.Output[str]:
        return pulumi.Output.concat("https://", self.frontend.domain_name)

    @property
    def api_url(self) -> pulumi.Output[str]:
        return pulumi.Output.concat("https://", self.api.domain_name)


# Zone IDs where CloudFront can't place a VPC origin, from AWS's "Supported AWS
# Regions for VPC origins". IDs, not names: names map to different zones in each
# account.
VPC_ORIGIN_UNSUPPORTED_ZONES = ["use1-az3", "usw1-az2", "apne1-az3", "cac1-az3"]

# Every status CloudFront's error caching applies to.
_ERROR_CODES = (400, 403, 404, 405, 414, 416, 500, 501, 502, 503, 504)


def _vpc_origin(
    name: str, load_balancer: LoadBalancer, port: int
) -> aws.cloudfront.VpcOrigin:
    # Plain HTTP inside the VPC: the load balancer has no certificate, and the
    # hop never leaves AWS's network.
    return aws.cloudfront.VpcOrigin(
        name,
        vpc_origin_endpoint_config=aws.cloudfront.VpcOriginVpcOriginEndpointConfigArgs(
            name=name,
            arn=load_balancer.alb.arn,
            http_port=port,
            https_port=443,
            origin_protocol_policy="http-only",
            origin_ssl_protocols=aws.cloudfront.VpcOriginVpcOriginEndpointConfigOriginSslProtocolsArgs(
                items=["TLSv1.2"], quantity=1
            ),
        ),
    )


def _origin(
    name: str, load_balancer: LoadBalancer, port: int, secret: pulumi.Output[str]
) -> aws.cloudfront.DistributionOriginArgs:
    return aws.cloudfront.DistributionOriginArgs(
        origin_id="load-balancer",
        domain_name=load_balancer.alb.dns_name,
        vpc_origin_config=aws.cloudfront.DistributionOriginVpcOriginConfigArgs(
            vpc_origin_id=_vpc_origin(name, load_balancer, port).id,
            origin_read_timeout=ORIGIN_READ_TIMEOUT_SECONDS,
        ),
        custom_headers=[
            aws.cloudfront.DistributionOriginCustomHeaderArgs(
                name=ORIGIN_HEADER, value=secret
            )
        ],
    )


def _distribution(
    name: str, origin: aws.cloudfront.DistributionOriginArgs, comment: str
) -> aws.cloudfront.Distribution:
    no_cache = aws.cloudfront.get_cache_policy_output(name="Managed-CachingDisabled")
    all_viewer = aws.cloudfront.get_origin_request_policy_output(
        name="Managed-AllViewer"
    )
    return aws.cloudfront.Distribution(
        name,
        enabled=True,
        comment=comment,
        price_class="PriceClass_100",  # North America and Europe edges only
        http_version="http2and3",
        is_ipv6_enabled=True,
        origins=[origin],
        default_cache_behavior=aws.cloudfront.DistributionDefaultCacheBehaviorArgs(
            target_origin_id=origin.origin_id,
            viewer_protocol_policy="redirect-to-https",
            allowed_methods=_ALL_METHODS,
            cached_methods=["GET", "HEAD"],
            cache_policy_id=no_cache.id.apply(lambda i: i or ""),
            origin_request_policy_id=all_viewer.id.apply(lambda i: i or ""),
            compress=True,
        ),
        restrictions=aws.cloudfront.DistributionRestrictionsArgs(
            geo_restriction=aws.cloudfront.DistributionRestrictionsGeoRestrictionArgs(
                restriction_type="none"
            )
        ),
        viewer_certificate=aws.cloudfront.DistributionViewerCertificateArgs(
            cloudfront_default_certificate=True
        ),
        # CloudFront caches error responses for 10 s whatever the cache policy:
        # one user's 403 could be served to the next. Cache none.
        custom_error_responses=[
            aws.cloudfront.DistributionCustomErrorResponseArgs(
                error_code=code, error_caching_min_ttl=0
            )
            for code in _ERROR_CODES
        ],
    )


def create_cdn(name: str, load_balancer: LoadBalancer) -> Cdn:
    secret = load_balancer.origin_secret
    if secret is None:
        raise ValueError("The load balancer must be built for CloudFront")
    return Cdn(
        frontend=_distribution(
            f"{name}-web",
            _origin(f"{name}-web", load_balancer, FRONTEND_PORT, secret),
            f"Draft Detective {name} frontend",
        ),
        api=_distribution(
            f"{name}-api",
            _origin(f"{name}-api", load_balancer, API_PORT, secret),
            f"Draft Detective {name} API",
        ),
    )
