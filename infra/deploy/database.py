"""RDS Postgres for the app. pgvector ships with RDS; the app's migrations run
CREATE EXTENSION as the master user, which RDS allows.

The connection string carries no sslmode: psycopg defaults to "prefer", which
satisfies RDS's rds.force_ssl on Postgres 15 and later.
"""

import pulumi
import pulumi_aws as aws
import pulumi_random as random
from pydantic import BaseModel, ConfigDict

from deploy.settings import StackSettings

DB_NAME = "ai_reviewer"
DB_USER = "ai_reviewer_user"


class Database(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    instance: aws.rds.Instance
    url: pulumi.Output[str]


def create_database(
    settings: StackSettings,
    subnet_ids: list[pulumi.Output[str]],
    security_group_id: pulumi.Input[str],
) -> Database:
    name = settings.name
    password = random.RandomPassword(f"{name}-db-password", length=32, special=False)
    subnets = aws.rds.SubnetGroup(f"{name}-db", subnet_ids=subnet_ids)
    instance = aws.rds.Instance(
        f"{name}-db",
        engine="postgres",
        engine_version=settings.db_engine_version,
        instance_class=settings.db_instance_class,
        allocated_storage=settings.db_allocated_storage_gb,
        max_allocated_storage=settings.db_max_allocated_storage_gb,
        storage_type="gp3",
        storage_encrypted=True,
        db_name=DB_NAME,
        username=DB_USER,
        password=password.result,
        db_subnet_group_name=subnets.name,
        vpc_security_group_ids=[security_group_id],
        publicly_accessible=False,
        multi_az=False,
        backup_retention_period=7,
        auto_minor_version_upgrade=True,
        copy_tags_to_snapshot=True,
        deletion_protection=settings.protect_data,
        skip_final_snapshot=not settings.protect_data,
        final_snapshot_identifier=f"{name}-db-final" if settings.protect_data else None,
        opts=pulumi.ResourceOptions(protect=settings.protect_data),
    )
    url = pulumi.Output.format(
        "postgresql://{0}:{1}@{2}/{3}",
        DB_USER,
        password.result,
        instance.endpoint,
        DB_NAME,
    )
    return Database(instance=instance, url=pulumi.Output.secret(url))
