"""The alarms: what each watches, what no data means, and who hears about them."""

from typing import Any

import pytest
from pydantic import ValidationError

from deploy.settings import StackSettings
from tests.stack_build import ALARM_EMAILS, of_type

ALARM = "aws:cloudwatch/metricAlarm:MetricAlarm"
SUBSCRIPTION = "aws:sns/topicSubscription:TopicSubscription"


def _alarms(resources: list) -> dict[str, dict[str, Any]]:
    return {alarm["name"]: alarm for alarm in of_type(resources, ALARM)}


def _plain(value: Any) -> Any:
    """A secret's value: the mocks wrap it in a dict that marks it secret."""
    return value["value"] if isinstance(value, dict) else value


def test_every_alarm_emails_on_alarm_and_on_recovery(resources: list) -> None:
    (topic,) = of_type(resources, "aws:sns/topic:Topic")
    alarms = _alarms(resources)
    assert set(alarms) == {
        f"dd-test-{key}"
        for key in [
            "api-down",
            "web-down",
            "5xx",
            "log-errors",
            "memory",
            "cpu",
            "db-disk",
            "db-cpu",
        ]
    }
    topic_arn = f"arn:aws-us-gov:mock:::{topic['name']}"
    for alarm in alarms.values():
        assert alarm["alarmActions"] == [topic_arn]
        assert alarm["okActions"] == [topic_arn]


def test_each_health_alarm_watches_its_own_target(resources: list) -> None:
    alarms = _alarms(resources)
    targets = {
        name: alarms[name]["dimensions"]["TargetGroup"]
        for name in ["dd-test-api-down", "dd-test-web-down"]
    }
    assert targets == {
        "dd-test-api-down": "app/dd-test-api/abc",
        "dd-test-web-down": "app/dd-test-web/abc",
    }


def test_no_data_counts_as_down_for_health_and_as_fine_for_errors(
    resources: list,
) -> None:
    missing = {name: a["treatMissingData"] for name, a in _alarms(resources).items()}
    assert missing.pop("dd-test-api-down") == "breaching"
    assert missing.pop("dd-test-web-down") == "breaching"
    assert set(missing.values()) == {"notBreaching"}


def test_server_errors_add_up_the_apps_and_the_load_balancers(
    resources: list,
) -> None:
    queries = {q["id"]: q for q in _alarms(resources)["dd-test-5xx"]["metricQueries"]}
    assert queries["total"]["expression"] == "app + lb"
    assert queries["app"]["metric"]["metricName"] == "HTTPCode_Target_5XX_Count"
    assert queries["lb"]["metric"]["metricName"] == "HTTPCode_ELB_5XX_Count"


def test_error_lines_are_counted_from_the_stacks_logs(resources: list) -> None:
    (log_filter,) = of_type(resources, "aws:cloudwatch/logMetricFilter:LogMetricFilter")
    (log_group,) = of_type(resources, "aws:cloudwatch/logGroup:LogGroup")
    assert log_filter["logGroupName"] == log_group["name"]
    counted = log_filter["metricTransformation"]
    alarm = _alarms(resources)["dd-test-log-errors"]
    assert (alarm["namespace"], alarm["metricName"]) == (
        counted["namespace"],
        counted["name"],
    )


def test_one_subscription_per_email_kept_secret(resources: list) -> None:
    subscriptions = of_type(resources, SUBSCRIPTION)
    endpoints = [s["endpoint"] for s in subscriptions]
    assert all(isinstance(endpoint, dict) for endpoint in endpoints)  # secret
    assert sorted(_plain(e) for e in endpoints) == sorted(ALARM_EMAILS)
    assert {s["protocol"] for s in subscriptions} == {"email"}


def test_alarm_emails_are_optional() -> None:
    assert StackSettings(name="dd-test").alarm_emails == []


def test_alarm_emails_drop_repeats_and_spaces() -> None:
    settings = StackSettings(
        name="dd-test", alarm_emails=[" ops@example.com", "OPS@example.com"]
    )
    assert len(settings.alarm_emails) == 1
    assert settings.alarm_emails[0].lower() == "ops@example.com"


def test_the_spelling_kept_does_not_depend_on_order() -> None:
    def kept(emails: list[str]) -> list[str]:
        return StackSettings(name="dd-test", alarm_emails=emails).alarm_emails

    spellings = ["ops@example.com", "OPS@example.com"]
    assert kept(spellings) == kept(list(reversed(spellings)))


def test_a_bad_email_is_refused_without_echoing_it() -> None:
    with pytest.raises(ValidationError) as refused:
        StackSettings(name="dd-test", alarm_emails=["not-an-address"])
    assert "1 of alarmEmails" in str(refused.value)
    assert "not-an-address" not in str(refused.value)
