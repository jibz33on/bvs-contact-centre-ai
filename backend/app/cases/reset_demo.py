"""Preview or reset chat activity in the synthetic BVS demo database."""

import argparse
import os

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.cases.seed import DEMO_SEED_LOCK, DemoReferenceConflict, seed_demo
from app.config import Settings
from app.integrations.db import DatabaseConfigError, create_db_engine

# Delete children first. The table names below are fixed, never CLI input.
ACTIVITY_TABLES = ("documents", "ticket_events", "tickets", "chat_requests")
_EXTERNAL_DEPENDENCIES = text("""
    WITH activity (oid) AS (
        VALUES ('documents'::regclass), ('ticket_events'::regclass),
               ('tickets'::regclass), ('chat_requests'::regclass)
    )
    SELECT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE contype = 'f'
          AND confrelid IN (SELECT oid FROM activity)
          AND conrelid NOT IN (SELECT oid FROM activity)
        UNION ALL
        SELECT 1
        FROM pg_depend AS dependency
        JOIN pg_rewrite AS rule ON rule.oid = dependency.objid
        WHERE dependency.classid = 'pg_rewrite'::regclass
          AND dependency.refclassid = 'pg_class'::regclass
          AND dependency.refobjid IN (SELECT oid FROM activity)
          AND rule.ev_class NOT IN (SELECT oid FROM activity)
    )
""")


class ActivityDependencyError(RuntimeError):
    """A relation outside the chat activity tables depends on them."""


def reset_demo(engine: Engine, *, yes: bool = False, inbox: str = "") -> None:
    """List activity, then optionally delete it and restore the demo seed atomically."""
    with engine.begin() as connection:
        if yes:
            connection.execute(DEMO_SEED_LOCK)
            connection.exec_driver_sql(
                "LOCK TABLE tickets, documents, ticket_events, chat_requests "
                "IN SHARE ROW EXCLUSIVE MODE"
            )
        else:
            connection.exec_driver_sql(
                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
            )

        if connection.execute(_EXTERNAL_DEPENDENCIES).scalar_one():
            raise ActivityDependencyError

        for table in ACTIVITY_TABLES:
            count = connection.exec_driver_sql(
                f"SELECT count(*) FROM {table}"
            ).scalar_one()
            print(f"{table}: {count}")
        for number in connection.execute(
            text("SELECT number FROM tickets ORDER BY number")
        ).scalars():
            print(f"Ticket number: {number}")
        for document_id in connection.execute(
            text("SELECT id FROM documents ORDER BY id")
        ).scalars():
            print(f"Document ID: {document_id}")

        if yes:
            removed = {
                table: connection.exec_driver_sql(f"DELETE FROM {table}").rowcount
                for table in ACTIVITY_TABLES
            }
            seed_demo(connection, inbox)

    if yes:
        for table, count in removed.items():
            print(f"Removed {table}: {count}")
        print("Demo seed restored.")
    else:
        print("Nothing deleted. Run again with --yes.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--yes", action="store_true", help="Reset the synthetic demo database."
    )
    args = parser.parse_args()
    try:
        settings = Settings(_env_file=None)
        if settings.db_name != "bvs_demo":
            raise SystemExit("This command requires the bvs_demo database.")
        engine = create_db_engine(
            settings, boto3.client("secretsmanager", region_name=settings.aws_region)
        )
        try:
            reset_demo(engine, yes=args.yes, inbox=os.environ.get("DEMO_INBOX", ""))
        finally:
            engine.dispose()
    except ActivityDependencyError:
        raise SystemExit(
            "Another database relation depends on chat activity. Nothing deleted."
        ) from None
    except DemoReferenceConflict:
        raise SystemExit(
            "A demo reference has a different owner. Nothing deleted."
        ) from None
    except ValueError:
        raise SystemExit(
            "Check the demo environment and DEMO_INBOX. Nothing deleted."
        ) from None
    except (SQLAlchemyError, BotoCoreError, ClientError, DatabaseConfigError):
        raise SystemExit(
            "Could not reset demo activity. Check the database connection and permissions."
        ) from None


if __name__ == "__main__":
    main()
