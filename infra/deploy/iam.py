"""IAM roles for the instance and the ECS tasks.

Managed policy ARNs are built from the account's partition: GovCloud's are
arn:aws-us-gov:..., not arn:aws:..., and a hard-coded ARN fails there.
"""

import json

import pulumi
import pulumi_aws as aws


def _partition() -> str:
    return aws.get_partition().partition


def _managed(policy: str) -> str:
    return f"arn:{_partition()}:iam::aws:policy/{policy}"


def _assume_role(service: str) -> str:
    return json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": service},
                    "Action": "sts:AssumeRole",
                }
            ],
        }
    )


def _role(name: str, service: str, policies: list[str]) -> aws.iam.Role:
    role = aws.iam.Role(name, assume_role_policy=_assume_role(service))
    for index, policy in enumerate(policies):
        aws.iam.RolePolicyAttachment(
            f"{name}-{index}", role=role.name, policy_arn=_managed(policy)
        )
    return role


def instance_profile(name: str) -> aws.iam.InstanceProfile:
    """Lets the instance join the ECS cluster and accept SSM sessions."""
    role = _role(
        f"{name}-instance",
        "ec2.amazonaws.com",
        [
            "service-role/AmazonEC2ContainerServiceforEC2Role",
            "AmazonSSMManagedInstanceCore",
        ],
    )
    return aws.iam.InstanceProfile(f"{name}-instance", role=role.name)


def execution_role(name: str, secret_arns: list[pulumi.Output[str]]) -> aws.iam.Role:
    """Lets ECS pull images, write logs and read the app's secrets at task start."""
    role = _role(
        f"{name}-execution",
        "ecs-tasks.amazonaws.com",
        ["service-role/AmazonECSTaskExecutionRolePolicy"],
    )
    aws.iam.RolePolicy(
        f"{name}-execution-secrets",
        role=role.id,
        policy=pulumi.Output.json_dumps(
            {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": "secretsmanager:GetSecretValue",
                        "Resource": secret_arns,
                    }
                ],
            }
        ),
    )
    return role


def task_role(name: str) -> aws.iam.Role:
    """The containers' own AWS identity. It holds no permissions yet: the app
    reaches models over HTTPS with API keys, not through AWS APIs."""
    return _role(f"{name}-task", "ecs-tasks.amazonaws.com", [])
