"""CloudWatch alarms, and the topic that emails them to `alarmEmails`.

Each alarm watches one figure AWS already collects, except the API's error
lines, which a log metric filter counts. An alarm emails when it goes into
ALARM and again when it's back to OK. A blip doesn't fire one: each condition
has to last (see the thresholds below).

Health counts with no data mean nothing is reporting, which counts as down.
Error counts have data only when an error happens, so no data means none.
"""

import hashlib

import pulumi
import pulumi_aws as aws
from pydantic import BaseModel, ConfigDict

from deploy.compute import Cluster
from deploy.loadbalancer import LoadBalancer

# Where the error-line count is filed, beside AWS's own metrics.
LOG_NAMESPACE = "DraftDetective"
# The same lines the dashboard's error table lists: Python's log format.
ERROR_LINES_PATTERN = '?" - ERROR - " ?" - CRITICAL - " ?Traceback'

UNHEALTHY_MINUTES = 3
SERVER_ERRORS_PER_5_MINUTES = 5
MEMORY_PERCENT = 85  # idle is under 10%; sixteen PDF conversions reach about 15%
CPU_PERCENT = 90  # conversions fill it for a minute or two; only a long run matters
# RDS grows its disk when under 10% is free, up to dbMaxAllocatedStorageGb, so
# this fires when growing didn't keep up or the disk reached its maximum.
DB_FREE_BYTES = 1024**3
DB_CPU_PERCENT = 80


class AlarmInputs(BaseModel):
    """The stack's resources the alarms watch, and who hears about them."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str
    emails: list[str]
    load_balancer: LoadBalancer
    cluster: Cluster
    database: aws.rds.Instance
    log_group: aws.cloudwatch.LogGroup


class Alarm(BaseModel):
    """One condition: a figure, how it's summed up, and for how long it must hold."""

    key: str
    description: str
    namespace: str
    metric: str
    dimensions: dict[str, pulumi.Output[str] | str]
    statistic: str
    comparison: str
    threshold: float
    period: int = 300
    periods: int = 1
    missing_data: str = "notBreaching"

    model_config = ConfigDict(arbitrary_types_allowed=True)


def create_alarms(inputs: AlarmInputs) -> aws.sns.Topic:
    topic = aws.sns.Topic(f"{inputs.name}-alarms", name=f"{inputs.name}-alarms")
    for email in inputs.emails:
        # Named by a hash, so reordering the list doesn't re-send confirmations.
        digest = hashlib.sha256(email.lower().encode()).hexdigest()[:8]
        aws.sns.TopicSubscription(
            f"{inputs.name}-alarms-{digest}",
            topic=topic.arn,
            protocol="email",
            endpoint=pulumi.Output.secret(email),
        )
    for alarm in _alarms(inputs):
        _create(inputs.name, alarm, topic)
    _server_errors(inputs, topic)
    return topic


def _alarms(inputs: AlarmInputs) -> list[Alarm]:
    lb = inputs.load_balancer
    rds: dict[str, pulumi.Output[str] | str] = {
        "DBInstanceIdentifier": inputs.database.identifier
    }
    return [
        *[
            Alarm(
                key=f"{key}-down",
                description=f"No healthy {what} container for {UNHEALTHY_MINUTES} minutes",
                namespace="AWS/ApplicationELB",
                metric="HealthyHostCount",
                dimensions={"LoadBalancer": lb.alb.arn_suffix, "TargetGroup": target},
                statistic="Minimum",
                comparison="LessThanThreshold",
                threshold=1,
                period=60,
                periods=UNHEALTHY_MINUTES,
                missing_data="breaching",
            )
            for key, what, target in [
                ("api", "API", lb.api_target.arn_suffix),
                ("web", "website", lb.frontend_target.arn_suffix),
            ]
        ],
        Alarm(
            key="log-errors",
            description="ERROR, CRITICAL or traceback lines in the app's logs",
            namespace=LOG_NAMESPACE,
            metric=_log_errors_metric(inputs),
            dimensions={},
            statistic="Sum",
            comparison="GreaterThanOrEqualToThreshold",
            threshold=1,
        ),
        Alarm(
            key="memory",
            description=f"Containers above {MEMORY_PERCENT}% of the instance's memory for 10 minutes",
            namespace="AWS/ECS",
            metric="MemoryUtilization",
            dimensions={"ClusterName": inputs.cluster.cluster.name},
            statistic="Average",
            comparison="GreaterThanThreshold",
            threshold=MEMORY_PERCENT,
            periods=2,
        ),
        Alarm(
            key="cpu",
            description=f"Instance CPU above {CPU_PERCENT}% for 15 minutes",
            namespace="AWS/EC2",
            metric="CPUUtilization",
            dimensions={"AutoScalingGroupName": inputs.cluster.instances.name},
            statistic="Average",
            comparison="GreaterThanThreshold",
            threshold=CPU_PERCENT,
            periods=3,
        ),
        Alarm(
            key="db-disk",
            description="Database disk under 1 GB free",
            namespace="AWS/RDS",
            metric="FreeStorageSpace",
            dimensions=rds,
            statistic="Minimum",
            comparison="LessThanThreshold",
            threshold=DB_FREE_BYTES,
        ),
        Alarm(
            key="db-cpu",
            description=f"Database CPU above {DB_CPU_PERCENT}% for 15 minutes",
            namespace="AWS/RDS",
            metric="CPUUtilization",
            dimensions=rds,
            statistic="Average",
            comparison="GreaterThanThreshold",
            threshold=DB_CPU_PERCENT,
            periods=3,
        ),
    ]


def _log_errors_metric(inputs: AlarmInputs) -> str:
    """Count the error lines in the stack's logs, and return the count's name."""
    metric = f"{inputs.name}-log-errors"
    aws.cloudwatch.LogMetricFilter(
        metric,
        log_group_name=inputs.log_group.name,
        pattern=ERROR_LINES_PATTERN,
        metric_transformation=aws.cloudwatch.LogMetricFilterMetricTransformationArgs(
            namespace=LOG_NAMESPACE, name=metric, value="1"
        ),
    )
    return metric


def _create(name: str, alarm: Alarm, topic: aws.sns.Topic) -> None:
    aws.cloudwatch.MetricAlarm(
        f"{name}-{alarm.key}",
        name=f"{name}-{alarm.key}",
        alarm_description=alarm.description,
        namespace=alarm.namespace,
        metric_name=alarm.metric,
        dimensions=alarm.dimensions or None,
        statistic=alarm.statistic,
        comparison_operator=alarm.comparison,
        threshold=alarm.threshold,
        period=alarm.period,
        evaluation_periods=alarm.periods,
        treat_missing_data=alarm.missing_data,
        alarm_actions=[topic.arn],
        ok_actions=[topic.arn],
    )


def _server_errors(inputs: AlarmInputs, topic: aws.sns.Topic) -> None:
    """5xx answers, the containers' and the load balancer's own, added up."""
    lb = {"LoadBalancer": inputs.load_balancer.alb.arn_suffix}

    def count(query_id: str, metric: str) -> aws.cloudwatch.MetricAlarmMetricQueryArgs:
        return aws.cloudwatch.MetricAlarmMetricQueryArgs(
            id=query_id,
            metric=aws.cloudwatch.MetricAlarmMetricQueryMetricArgs(
                namespace="AWS/ApplicationELB",
                metric_name=metric,
                dimensions=lb,
                stat="Sum",
                period=300,
            ),
        )

    aws.cloudwatch.MetricAlarm(
        f"{inputs.name}-5xx",
        name=f"{inputs.name}-5xx",
        alarm_description=f"{SERVER_ERRORS_PER_5_MINUTES} or more server errors (5xx) in 5 minutes",
        comparison_operator="GreaterThanOrEqualToThreshold",
        threshold=SERVER_ERRORS_PER_5_MINUTES,
        evaluation_periods=1,
        treat_missing_data="notBreaching",
        metric_queries=[
            count("app", "HTTPCode_Target_5XX_Count"),
            count("lb", "HTTPCode_ELB_5XX_Count"),
            aws.cloudwatch.MetricAlarmMetricQueryArgs(
                id="total",
                # A missing operand counts as zero. FILL would also invent a
                # zero for the newest slot, before a late count arrives.
                expression="app + lb",
                label="Server errors",
                return_data=True,
            ),
        ],
        alarm_actions=[topic.arn],
        ok_actions=[topic.arn],
    )
