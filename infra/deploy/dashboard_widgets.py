"""What the dashboard shows: its sections, charts and the metrics behind them.

Metrics are filed under the names and ids AWS gives the stack's resources:
DashboardIds holds them once Pulumi knows them.
"""

from typing import Any

from pydantic import BaseModel

# CloudFront publishes its metrics in us-east-1 only, under Region=Global.
CLOUDFRONT_REGION = "us-east-1"
ALB = "AWS/ApplicationELB"
ERROR_LINES = r"/ - (ERROR|CRITICAL) - |Traceback/"


class DashboardIds(BaseModel):
    """The names and ids the metrics are filed under, once Pulumi knows them."""

    region: str
    alb: str
    api_target: str
    frontend_target: str
    cluster: str
    service: str
    instances: str
    database: str
    uploads: str
    log_group: str
    frontend_cdn: str | None = None
    api_cdn: str | None = None


def _text(markdown: str) -> dict[str, Any]:
    return {
        "type": "text",
        "width": 24,
        "height": 1,
        "properties": {"markdown": markdown},
    }


def _graph(
    title: str,
    metrics: list[list[Any]],
    region: str,
    stat: str = "Sum",
    period: int = 300,
) -> dict[str, Any]:
    return {
        "type": "metric",
        "width": 8,
        "height": 6,
        "properties": {
            "title": title,
            "region": region,
            "metrics": metrics,
            "stat": stat,
            "period": period,
            "view": "timeSeries",
        },
    }


def _targets(ids: DashboardIds, metric: str, **options: Any) -> list[list[Any]]:
    """One line per app, from its target group on the load balancer."""
    return [
        [
            ALB,
            metric,
            "TargetGroup",
            target,
            "LoadBalancer",
            ids.alb,
            {"label": app, **options},
        ]
        for app, target in (("API", ids.api_target), ("Website", ids.frontend_target))
    ]


def _up(ids: DashboardIds) -> list[dict[str, Any]]:
    widgets = [
        _text("## Is it up?"),
        _graph(
            "Healthy containers",
            _targets(ids, "HealthyHostCount"),
            ids.region,
            "Minimum",
            60,
        ),
        _graph(
            "Server errors (5xx)",
            [
                *_targets(ids, "HTTPCode_Target_5XX_Count"),
                [
                    ALB,
                    "HTTPCode_ELB_5XX_Count",
                    "LoadBalancer",
                    ids.alb,
                    {"label": "Load balancer"},
                ],
            ],
            ids.region,
        ),
    ]
    if ids.frontend_cdn and ids.api_cdn:
        cdn = [
            [
                "AWS/CloudFront",
                "5xxErrorRate",
                "DistributionId",
                dist,
                "Region",
                "Global",
                {"label": app},
            ]
            for app, dist in (("API", ids.api_cdn), ("Website", ids.frontend_cdn))
        ]
        widgets.append(
            _graph(
                "Errors users see (% of requests)", cdn, CLOUDFRONT_REGION, "Average"
            )
        )
    return widgets


def _traffic(ids: DashboardIds) -> list[dict[str, Any]]:
    return [
        _text("## Traffic"),
        _graph("Requests", _targets(ids, "RequestCount"), ids.region),
        _graph(
            "Response time, median (s)",
            _targets(ids, "TargetResponseTime"),
            ids.region,
            "p50",
        ),
        _graph(
            "Response time, slowest 5% (s)",
            _targets(ids, "TargetResponseTime"),
            ids.region,
            "p95",
        ),
    ]


def _capacity(ids: DashboardIds) -> list[dict[str, Any]]:
    ecs, insights = (
        ["ClusterName", ids.cluster],
        ["ServiceName", ids.service, "ClusterName", ids.cluster],
    )
    return [
        _text("## Instance"),
        _graph(
            "CPU (%)",
            [
                [
                    "AWS/EC2",
                    "CPUUtilization",
                    "AutoScalingGroupName",
                    ids.instances,
                    {"label": "Instance"},
                ]
            ],
            ids.region,
            "Average",
        ),
        _graph(
            "Memory the containers use (% of the instance's)",
            [["AWS/ECS", "MemoryUtilization", *ecs, {"label": "Containers"}]],
            ids.region,
            "Maximum",
        ),
        _graph(
            "Tasks running",
            [
                [
                    "ECS/ContainerInsights",
                    "RunningTaskCount",
                    *insights,
                    {"label": "Running"},
                ],
                [
                    "ECS/ContainerInsights",
                    "DesiredTaskCount",
                    *insights,
                    {"label": "Wanted"},
                ],
            ],
            ids.region,
            "Maximum",
            60,
        ),
    ]


def _storage(ids: DashboardIds) -> list[dict[str, Any]]:
    rds = ["DBInstanceIdentifier", ids.database]
    return [
        _text("## Database and uploads"),
        _graph(
            "Database CPU (%)",
            [["AWS/RDS", "CPUUtilization", *rds]],
            ids.region,
            "Average",
        ),
        _graph(
            "Database connections",
            [["AWS/RDS", "DatabaseConnections", *rds]],
            ids.region,
            "Maximum",
        ),
        _graph(
            "Free space (bytes)",
            [
                ["AWS/RDS", "FreeStorageSpace", *rds, {"label": "Database disk"}],
                ["AWS/RDS", "FreeableMemory", *rds, {"label": "Database memory"}],
            ],
            ids.region,
            "Minimum",
        ),
    ]


def _errors(ids: DashboardIds) -> list[dict[str, Any]]:
    query = (
        f"SOURCE '{ids.log_group}' | fields @timestamp, @logStream, @message"
        f" | filter @message like {ERROR_LINES} | sort @timestamp desc | limit 50"
    )
    uploads = [
        [
            "AWS/EFS",
            "StorageBytes",
            "FileSystemId",
            ids.uploads,
            "StorageClass",
            "Total",
        ]
    ]
    return [
        _text("## Errors and uploads"),
        {
            "type": "log",
            "width": 16,
            "height": 8,
            "properties": {
                "title": "Latest error lines",
                "region": ids.region,
                "query": query,
                "view": "table",
            },
        },
        _graph("Uploads stored (bytes)", uploads, ids.region, "Maximum", 3600),
    ]


def dashboard_body(ids: DashboardIds) -> dict[str, Any]:
    return {
        "widgets": [
            *_up(ids),
            *_traffic(ids),
            *_capacity(ids),
            *_storage(ids),
            *_errors(ids),
        ]
    }
