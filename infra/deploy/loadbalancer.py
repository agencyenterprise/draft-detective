"""The load balancer, plain HTTP, usually behind CloudFront (see cdn.py).

Without a domain the frontend and the API can't share a host: both serve paths
under /api (the frontend's sign-in routes, the API's endpoints). So each gets its
own listener port, :80 for the frontend and :8000 for the API.

Behind CloudFront the load balancer is internal: it sits in the private subnets
with no public address, and CloudFront reaches it through VPC origins (see
cdn.py), so traffic between them never crosses the public internet. Its listeners
forward only requests that carry the secret header our distributions add, and
answer 403 to anything else: the security group admits every CloudFront
distribution's traffic, not just ours. Without CloudFront it is internet-facing,
in the public subnets, open to allowedCidrs.
"""

import pulumi
import pulumi_aws as aws
import pulumi_random as random
from pydantic import BaseModel, ConfigDict

from deploy.security import API_PORT, FRONTEND_PORT

# Long uploads and model calls hold requests open; ALB's default is 60 s.
IDLE_TIMEOUT_SECONDS = 300
ORIGIN_HEADER = "X-Origin-Verify"


class LoadBalancer(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    alb: aws.lb.LoadBalancer
    frontend_target: aws.lb.TargetGroup
    api_target: aws.lb.TargetGroup
    # The listeners and their rules: the service must wait for all of them.
    listeners: list[pulumi.CustomResource]
    # The header value CloudFront must send; None when the listeners take anyone.
    origin_secret: pulumi.Output[str] | None = None

    @property
    def frontend_url(self) -> pulumi.Output[str]:
        return pulumi.Output.concat("http://", self.alb.dns_name)

    @property
    def api_url(self) -> pulumi.Output[str]:
        return pulumi.Output.concat("http://", self.alb.dns_name, f":{API_PORT}")


def _target_group(name: str, vpc_id: pulumi.Input[str]) -> aws.lb.TargetGroup:
    return aws.lb.TargetGroup(
        name,
        vpc_id=vpc_id,
        target_type="instance",
        port=80,  # ECS registers each task on its own mapped port
        protocol="HTTP",
        deregistration_delay=30,
        health_check=aws.lb.TargetGroupHealthCheckArgs(
            path="/api/health",
            matcher="200",
            interval=15,
            healthy_threshold=2,
            unhealthy_threshold=3,
        ),
    )


def _forward(target: aws.lb.TargetGroup) -> aws.lb.ListenerDefaultActionArgs:
    return aws.lb.ListenerDefaultActionArgs(type="forward", target_group_arn=target.arn)


_FORBIDDEN = aws.lb.ListenerDefaultActionArgs(
    type="fixed-response",
    fixed_response=aws.lb.ListenerDefaultActionFixedResponseArgs(
        content_type="text/plain", status_code="403", message_body="Forbidden"
    ),
)


def _listener(
    name: str,
    alb: aws.lb.LoadBalancer,
    port: int,
    target: aws.lb.TargetGroup,
    origin_secret: pulumi.Output[str] | None,
) -> list[pulumi.CustomResource]:
    listener = aws.lb.Listener(
        name,
        load_balancer_arn=alb.arn,
        port=port,
        protocol="HTTP",
        default_actions=[_FORBIDDEN if origin_secret is not None else _forward(target)],
    )
    if origin_secret is None:
        return [listener]
    rule = aws.lb.ListenerRule(
        name,
        listener_arn=listener.arn,
        priority=1,
        conditions=[
            aws.lb.ListenerRuleConditionArgs(
                http_header=aws.lb.ListenerRuleConditionHttpHeaderArgs(
                    http_header_name=ORIGIN_HEADER, values=[origin_secret]
                )
            )
        ],
        actions=[
            aws.lb.ListenerRuleActionArgs(type="forward", target_group_arn=target.arn)
        ],
    )
    return [listener, rule]


def create_load_balancer(
    name: str,
    vpc_id: pulumi.Input[str],
    subnet_ids: list[pulumi.Output[str]],
    security_group_id: pulumi.Input[str],
    behind_cloudfront: bool,
) -> LoadBalancer:
    origin_secret = (
        random.RandomPassword(f"{name}-origin-secret", length=40, special=False).result
        if behind_cloudfront
        else None
    )
    alb = aws.lb.LoadBalancer(
        name,
        load_balancer_type="application",
        internal=behind_cloudfront,
        subnets=subnet_ids,
        security_groups=[security_group_id],
        idle_timeout=IDLE_TIMEOUT_SECONDS,
        drop_invalid_header_fields=True,
        # A target group serves one load balancer, so a replacement (such as a
        # change between internal and internet-facing) must free them first.
        opts=pulumi.ResourceOptions(delete_before_replace=True),
    )
    frontend_target = _target_group(f"{name}-web", vpc_id)
    api_target = _target_group(f"{name}-api", vpc_id)
    listeners = [
        *_listener(f"{name}-web", alb, FRONTEND_PORT, frontend_target, origin_secret),
        *_listener(f"{name}-api", alb, API_PORT, api_target, origin_secret),
    ]
    return LoadBalancer(
        alb=alb,
        frontend_target=frontend_target,
        api_target=api_target,
        listeners=listeners,
        origin_secret=origin_secret,
    )
