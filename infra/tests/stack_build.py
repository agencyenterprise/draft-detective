"""The stack, built once against Pulumi's mocks, for every test to inspect.

The mocks record every resource with its resolved inputs. No AWS account and no
Pulumi CLI are involved.
"""

import json
from typing import Any

import pulumi

from deploy.settings import load_settings
from deploy.stack import create_stack

PARTITION = "aws-us-gov"
CLOUDFRONT_CIDRS = ["198.51.100.0/24", "203.0.113.0/24"]
APP_SECRET_KEYS = ["OPENAI_API_KEY", "AUTH_GOOGLE_ID"]
TAGS = {"CostCenter": "example"}
ALARM_EMAILS = ["ops@example.com", "oncall@example.org"]


class RecordingMocks(pulumi.runtime.Mocks):
    def __init__(self) -> None:
        self.resources: list[tuple[str, str, dict[str, Any]]] = []

    def new_resource(self, args: pulumi.runtime.MockResourceArgs) -> tuple[str, dict]:
        self.resources.append((args.typ, args.name, dict(args.inputs)))
        outputs = {
            **args.inputs,
            "arn": f"arn:{PARTITION}:mock:::{args.name}",
            "name": args.inputs.get("name", args.name),
            "dnsName": "alb.example.com",
            "repositoryUrl": f"123.dkr.ecr.example.com/{args.name}",
            "registryId": "123",
            "ref": f"123.dkr.ecr.example.com/{args.name}@sha256:abc",
            "endpoint": "db.example.com:5432",
            "address": "db.example.com",
            "result": "generated-secret",
            "latestVersion": 1,
            "domainName": f"{args.name}.cloudfront.net",
            "arnSuffix": f"app/{args.name}/abc",
            "identifier": args.inputs.get("identifier", args.name),
        }
        return f"{args.name}-id", outputs

    def call(self, args: pulumi.runtime.MockCallArgs) -> tuple[dict, list]:
        results: dict[str, dict[str, Any]] = {
            "aws:index/getAvailabilityZones:getAvailabilityZones": {
                "names": ["zone-a", "zone-b", "zone-c"],
                "zoneIds": ["za1", "za2", "za3"],
            },
            "aws:index/getPartition:getPartition": {"partition": PARTITION},
            "aws:index/getRegion:getRegion": {"region": "us-gov-west-1"},
            "aws:cloudfront/getCachePolicy:getCachePolicy": {"id": "no-cache"},
            "aws:cloudfront/getOriginRequestPolicy:getOriginRequestPolicy": {
                "id": "all-viewer"
            },
            "aws:ec2/getManagedPrefixList:getManagedPrefixList": {
                "id": "pl-cloudfront",
                "entries": [{"cidr": c} for c in CLOUDFRONT_CIDRS],
            },
            "aws:ecr/getAuthorizationToken:getAuthorizationToken": {
                "userName": "AWS",
                "password": "token",
            },
        }
        return results.get(args.token, {}), []


MOCKS = RecordingMocks()
pulumi.runtime.set_mocks(MOCKS, project="draft-detective", stack="test", preview=False)
pulumi.runtime.set_config("draft-detective:appSecretKeys", json.dumps(APP_SECRET_KEYS))
pulumi.runtime.set_config("aws:defaultTags", json.dumps({"tags": TAGS}))
pulumi.runtime.set_config("draft-detective:alarmEmails", json.dumps(ALARM_EMAILS))


@pulumi.runtime.test
def _build() -> pulumi.Output:
    return pulumi.Output.from_input(create_stack(load_settings())["frontendUrl"])


def build() -> list[tuple[str, str, dict[str, Any]]]:
    """Every resource the stack creates: its type, name and inputs."""
    _build()
    return MOCKS.resources


def of_type(resources: list, typ: str) -> list[dict[str, Any]]:
    return [inputs for kind, _, inputs in resources if kind == typ]


def containers(resources: list) -> dict[str, dict[str, Any]]:
    (task,) = of_type(resources, "aws:ecs/taskDefinition:TaskDefinition")
    return {c["name"]: c for c in json.loads(task["containerDefinitions"])}
