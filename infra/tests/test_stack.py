"""Builds the whole stack against Pulumi's mocks: no AWS account, no Pulumi CLI.

The mocks record every resource with its resolved inputs, and the tests check
the decisions that matter: what is reachable from where, what never leaves a
secret, and that ARNs follow the account's partition (GovCloud's differs).
"""

import json
from typing import Any

import pytest
from pydantic import ValidationError

from deploy.cdn import VPC_ORIGIN_UNSUPPORTED_ZONES
from deploy.network import _subnet_cidrs, check_zones
from deploy.settings import StackSettings
from tests.stack_build import CLOUDFRONT_CIDRS, PARTITION, TAGS
from tests.stack_build import containers as _containers
from tests.stack_build import of_type as _of_type


def test_database_is_private(resources: list) -> None:
    (db,) = _of_type(resources, "aws:rds/instance:Instance")
    assert db["publiclyAccessible"] is False
    assert db["storageEncrypted"] is True


def test_one_fixed_instance(resources: list) -> None:
    (group,) = _of_type(resources, "aws:autoscaling/group:Group")
    assert (group["minSize"], group["maxSize"], group["desiredCapacity"]) == (1, 1, 1)


def test_launched_instance_and_disk_carry_the_default_tags(resources: list) -> None:
    (template,) = _of_type(resources, "aws:ec2/launchTemplate:LaunchTemplate")
    tagged = {
        spec["resourceType"]: spec["tags"] for spec in template["tagSpecifications"]
    }
    assert set(tagged) == {"instance", "volume"}
    assert all(tags.items() >= TAGS.items() for tags in tagged.values())
    (group,) = _of_type(resources, "aws:autoscaling/group:Group")
    propagated = {t["key"]: t["value"] for t in group["tags"] if t["propagateAtLaunch"]}
    assert propagated.items() >= TAGS.items()


def test_a_new_aws_image_does_not_change_the_template(resources: list) -> None:
    (template,) = _of_type(resources, "aws:ec2/launchTemplate:LaunchTemplate")
    assert template["imageId"] == (
        "resolve:ssm:/aws/service/ecs/optimized-ami/amazon-linux-2023/arm64/recommended/image_id"
    )


def test_tasks_carry_the_service_tags(resources: list) -> None:
    (service,) = _of_type(resources, "aws:ecs/service:Service")
    assert service["propagateTags"] == "SERVICE"


def test_tags_are_optional() -> None:
    assert StackSettings(name="dd-test").tags == {}


def test_a_stack_missing_a_required_tag_refuses_to_run() -> None:
    with pytest.raises(ValidationError, match="Missing required tags: CostCenter"):
        StackSettings(
            name="dd-test", tags={"Owner": "someone"}, required_tags=["CostCenter"]
        )


def test_containers_cannot_borrow_the_instance_role(resources: list) -> None:
    (template,) = _of_type(resources, "aws:ec2/launchTemplate:LaunchTemplate")
    assert template["metadataOptions"]["httpTokens"] == "required"
    assert template["metadataOptions"]["httpPutResponseHopLimit"] == 1


def test_secret_values_stay_out_of_the_task_definition(resources: list) -> None:
    (task,) = _of_type(resources, "aws:ecs/taskDefinition:TaskDefinition")
    assert "generated-secret" not in task["containerDefinitions"]


def test_pulumi_never_writes_the_app_keys(resources: list) -> None:
    names = {s["name"] for s in _of_type(resources, "aws:secretsmanager/secret:Secret")}
    assert names == {"dd-test/generated", "dd-test/app-secrets"}
    (version,) = _of_type(resources, "aws:secretsmanager/secretVersion:SecretVersion")
    assert version["secretId"] == "dd-test-generated-id"
    secret_string = version["secretString"]  # a secret: the mocks wrap its value
    if isinstance(secret_string, dict):
        secret_string = secret_string["value"]
    assert set(json.loads(secret_string)) == {
        "AUTH_SECRET",
        "AUTH_URL",
        "DATABASE_URL",
    }


def test_each_key_comes_from_its_secret(resources: list) -> None:
    refs = {s["name"]: s["valueFrom"] for s in _containers(resources)["api"]["secrets"]}
    assert refs["DATABASE_URL"].endswith("dd-test-generated:DATABASE_URL::")
    assert refs["OPENAI_API_KEY"].endswith("dd-test-app-secrets:OPENAI_API_KEY::")


def test_yaml_scalars_become_env_text() -> None:
    settings = StackSettings.model_validate(
        {
            "name": "dd-test",
            "frontend_build_args": {"FLAG": True, "COUNT": 3, "NAME": "x"},
        }
    )
    assert settings.frontend_build_args == {"FLAG": "true", "COUNT": "3", "NAME": "x"}


@pytest.mark.parametrize(
    ("keys", "error"),
    [(["openai_key"], "environment variable names"), (["DATABASE_URL"], "generates")],
)
def test_bad_secret_keys_are_refused(keys: list[str], error: str) -> None:
    with pytest.raises(ValidationError, match=error):
        StackSettings(name="dd-test", app_secret_keys=keys)


def test_frontend_gets_only_sign_in_secrets(resources: list) -> None:
    containers = _containers(resources)
    frontend = {s["name"] for s in containers["frontend"]["secrets"]}
    api = {s["name"] for s in containers["api"]["secrets"]}
    assert frontend == {"AUTH_SECRET", "AUTH_URL", "AUTH_GOOGLE_ID"}
    assert {"OPENAI_API_KEY", "DATABASE_URL"} <= api


def test_api_waits_for_migrations(resources: list) -> None:
    containers = _containers(resources)
    assert containers["migrate"]["command"][-2:] == ["upgrade", "head"]
    assert containers["api"]["dependsOn"] == [
        {"containerName": "migrate", "condition": "SUCCESS"}
    ]


def test_managed_policies_follow_the_partition(resources: list) -> None:
    arns = [
        inputs["policyArn"]
        for inputs in _of_type(
            resources, "aws:iam/rolePolicyAttachment:RolePolicyAttachment"
        )
    ]
    assert arns
    assert all(arn.startswith(f"arn:{PARTITION}:iam::aws:policy/") for arn in arns)


def test_private_subnets_reach_s3_without_the_nat_gateway(resources: list) -> None:
    (endpoint,) = _of_type(resources, "aws:ec2/vpcEndpoint:VpcEndpoint")
    assert endpoint["vpcEndpointType"] == "Gateway"
    assert endpoint["serviceName"] == "com.amazonaws.us-gov-west-1.s3"
    assert endpoint["routeTableIds"] == ["dd-test-private-id"]


def test_load_balancer_listens_on_frontend_and_api_ports(resources: list) -> None:
    ports = sorted(i["port"] for i in _of_type(resources, "aws:lb/listener:Listener"))
    assert ports == [80, 8000]


def test_load_balancer_admits_only_cloudfront(resources: list) -> None:
    rules = [
        rule
        for rule in _of_type(
            resources, "aws:vpc/securityGroupIngressRule:SecurityGroupIngressRule"
        )
        if rule["securityGroupId"] == "dd-test-alb-id"
    ]
    assert [r.get("prefixListId") for r in rules] == ["pl-cloudfront"]
    assert not any(r.get("cidrIpv4") for r in rules)


def test_load_balancer_is_internal_behind_cloudfront(resources: list) -> None:
    (alb,) = _of_type(resources, "aws:lb/loadBalancer:LoadBalancer")
    assert alb["internal"] is True
    assert alb["subnets"] == ["dd-test-private-0-id", "dd-test-private-1-id"]


def test_cloudfront_reaches_the_load_balancer_inside_the_vpc(resources: list) -> None:
    ports = {
        name: inputs["vpcOriginEndpointConfig"]["httpPort"]
        for kind, name, inputs in resources
        if kind == "aws:cloudfront/vpcOrigin:VpcOrigin"
    }
    assert ports == {"dd-test-web": 80, "dd-test-api": 8000}
    origins = {
        name: inputs["origins"]
        for kind, name, inputs in resources
        if kind == "aws:cloudfront/distribution:Distribution"
    }
    # Each distribution reaches its own app's port: web to :80, api to :8000.
    for name, (origin,) in origins.items():
        assert "customOriginConfig" not in origin
        assert origin["vpcOriginConfig"]["vpcOriginId"] == f"{name}-id"
    assert set(origins) == set(ports)


ZONE_IDS = {"zone-a": "use1-az1", "zone-b": "use1-az3", "zone-c": "use1-az4"}


def test_zones_vpc_origins_cant_use_are_refused() -> None:
    with pytest.raises(ValueError, match="don't support"):
        check_zones(["zone-a", "zone-b"], ZONE_IDS, VPC_ORIGIN_UNSUPPORTED_ZONES)
    assert check_zones(
        ["zone-a", "zone-c"], ZONE_IDS, VPC_ORIGIN_UNSUPPORTED_ZONES
    ) == ["zone-a", "zone-c"]
    # Without CloudFront the load balancer is public: any zone will do.
    assert check_zones(["zone-a", "zone-b"], ZONE_IDS, []) == ["zone-a", "zone-b"]


def test_zones_must_exist_and_be_two() -> None:
    with pytest.raises(ValueError, match="needs 2"):
        check_zones(["zone-a"], ZONE_IDS, [])
    with pytest.raises(ValueError, match="Not available"):
        check_zones(["zone-a", "zone-x"], ZONE_IDS, [])


def test_requests_without_cloudfronts_header_are_refused(resources: list) -> None:
    listeners = _of_type(resources, "aws:lb/listener:Listener")
    assert all(
        listener["defaultActions"][0]["fixedResponse"]["statusCode"] == "403"
        for listener in listeners
    )
    rules = _of_type(resources, "aws:lb/listenerRule:ListenerRule")
    sent = {
        header["value"]
        for dist in _of_type(resources, "aws:cloudfront/distribution:Distribution")
        for origin in dist["origins"]
        for header in origin["customHeaders"]
    }
    required = {
        value
        for rule in rules
        for condition in rule["conditions"]
        for value in condition["httpHeader"]["values"]
    }
    assert len(rules) == 2
    assert sent == required == {"generated-secret"}


def test_servers_outlast_the_load_balancers_idle_timeout(resources: list) -> None:
    (alb,) = _of_type(resources, "aws:lb/loadBalancer:LoadBalancer")
    containers = _containers(resources)
    api = {e["name"]: e["value"] for e in containers["api"]["environment"]}
    web = {e["name"]: e["value"] for e in containers["frontend"]["environment"]}
    assert int(api["UVICORN_TIMEOUT_KEEP_ALIVE"]) > alb["idleTimeout"]
    assert int(web["KEEP_ALIVE_TIMEOUT"]) > alb["idleTimeout"] * 1000


def test_api_trusts_forwarded_addresses_from_the_vpc_and_cloudfront(
    resources: list,
) -> None:
    (vpc,) = _of_type(resources, "aws:ec2/vpc:Vpc")
    api = {e["name"]: e["value"] for e in _containers(resources)["api"]["environment"]}
    trusted = api["FORWARDED_ALLOW_IPS"].split(",")
    assert trusted == [vpc["cidrBlock"], *CLOUDFRONT_CIDRS]


def test_app_is_told_its_https_addresses(resources: list) -> None:
    containers = _containers(resources)
    env = {e["name"]: e["value"] for e in containers["api"]["environment"]}
    assert env["FRONTEND_URL"] == "https://dd-test-web.cloudfront.net"
    assert env["MCP_BASE_URL"] == "https://dd-test-api.cloudfront.net/mcp"
    (frontend_image,) = [
        i for t, n, i in resources if n == "dd-test-frontend" and "Image" in t
    ]
    assert (
        frontend_image["buildArgs"]["NEXT_PUBLIC_API_URL"]
        == "https://dd-test-api.cloudfront.net"
    )


@pytest.mark.parametrize(
    ("instance_type", "architecture"),
    [
        ("m7g.xlarge", "arm64"),
        ("c7gd.large", "arm64"),
        ("t4g.medium", "arm64"),
        ("m7i.xlarge", "x86_64"),
        ("c6in.large", "x86_64"),
        ("g5.xlarge", "x86_64"),
    ],
)
def test_architecture_follows_the_instance_type(
    instance_type: str, architecture: str
) -> None:
    settings = StackSettings(name="dd-test", instance_type=instance_type)
    assert settings.architecture == architecture


def test_cloudfront_caches_no_error_response(resources: list) -> None:
    for distribution in _of_type(resources, "aws:cloudfront/distribution:Distribution"):
        responses = distribution["customErrorResponses"]
        assert {r["errorCode"] for r in responses} >= {403, 404, 500, 502, 503, 504}
        assert all(r["errorCachingMinTtl"] == 0 for r in responses)


def test_subnets_fit_a_small_vpc() -> None:
    assert _subnet_cidrs("10.40.0.0/16")[:2] == ["10.40.0.0/20", "10.40.16.0/20"]
    assert _subnet_cidrs("10.40.0.0/19") == [
        "10.40.0.0/21",
        "10.40.8.0/21",
        "10.40.16.0/21",
        "10.40.24.0/21",
    ]


def test_a_vpc_too_small_for_its_subnets_is_refused() -> None:
    with pytest.raises(ValueError, match="too small"):
        _subnet_cidrs("10.40.0.0/26")


def _dashboard(resources: list) -> dict[str, Any]:
    (dashboard,) = _of_type(resources, "aws:cloudwatch/dashboard:Dashboard")
    return json.loads(dashboard["dashboardBody"])


def _metric_lines(body: dict[str, Any]) -> list[list[Any]]:
    return [
        line
        for widget in body["widgets"]
        if widget["type"] == "metric"
        for line in widget["properties"]["metrics"]
    ]


def test_dashboard_charts_this_stacks_resources(resources: list) -> None:
    (alb,) = [
        name
        for kind, name, _ in resources
        if kind == "aws:lb/loadBalancer:LoadBalancer"
    ]
    (log_group,) = _of_type(resources, "aws:cloudwatch/logGroup:LogGroup")
    body = _dashboard(resources)
    dimensions = {
        value
        for line in _metric_lines(body)
        for value in line[2:]
        if isinstance(value, str)
    }
    assert f"app/{alb}/abc" in dimensions
    (errors,) = [w for w in body["widgets"] if w["type"] == "log"]
    assert errors["properties"]["query"].startswith(f"SOURCE '{log_group['name']}'")


def test_dashboard_reads_cloudfront_metrics_where_cloudfront_files_them(
    resources: list,
) -> None:
    widgets = _dashboard(resources)["widgets"]
    cloudfront = [
        w
        for w in widgets
        if w["type"] == "metric"
        and w["properties"]["metrics"][0][0] == "AWS/CloudFront"
    ]
    assert cloudfront and all(
        w["properties"]["region"] == "us-east-1" for w in cloudfront
    )


def test_dashboard_stays_within_the_free_tiers_50_metrics(resources: list) -> None:
    assert len(_metric_lines(_dashboard(resources))) <= 50


def test_dashboard_name_is_unique_across_regions(resources: list) -> None:
    (dashboard,) = _of_type(resources, "aws:cloudwatch/dashboard:Dashboard")
    assert dashboard["dashboardName"].endswith("-us-gov-west-1")


def test_container_insights_stays_off(resources: list) -> None:
    (cluster,) = _of_type(resources, "aws:ecs/cluster:Cluster")
    assert cluster["settings"] == [{"name": "containerInsights", "value": "disabled"}]
    assert "ECS/ContainerInsights" not in json.dumps(_dashboard(resources))
