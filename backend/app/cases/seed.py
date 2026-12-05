"""Install the case schema and reset the synthetic demo records."""

import os
from dataclasses import asdict
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.cases.demo_data import DEMO_APPLICATIONS
from app.chat.edge_cases import EMAIL
from app.integrations.db import DatabaseConfigError, get_engine

_CUSTOMER = text("""
    INSERT INTO customers (id, full_name, email, phone)
    VALUES (:customer_id, :name, :email, :phone)
    ON CONFLICT (id) DO UPDATE SET
        full_name = EXCLUDED.full_name,
        email = EXCLUDED.email,
        phone = EXCLUDED.phone
""")

_APPLICATION = text("""
    INSERT INTO applications (
        ref, customer_id, service, status, step, blocker, appointment,
        travel_date, opened_on, previous_contacts
    ) VALUES (
        :ref, :customer_id, :service, :status, :step, :blocker, :appointment,
        :travel_date, CURRENT_DATE - CAST(:days_open AS integer), :previous_contacts
    )
    ON CONFLICT (ref) DO UPDATE SET
        service = EXCLUDED.service,
        status = EXCLUDED.status,
        step = EXCLUDED.step,
        blocker = EXCLUDED.blocker,
        appointment = EXCLUDED.appointment,
        travel_date = EXCLUDED.travel_date,
        opened_on = EXCLUDED.opened_on,
        previous_contacts = EXCLUDED.previous_contacts
    WHERE applications.customer_id = EXCLUDED.customer_id
    RETURNING ref
""")


class DemoReferenceConflict(RuntimeError):
    """An application reference belongs to a customer outside the seed."""


def seed_demo(engine: Engine, inbox: str) -> None:
    inbox = inbox.strip().lower()
    if not EMAIL.fullmatch(inbox):
        raise ValueError("Set DEMO_INBOX to a valid email address.")
    local, domain = inbox.split("@")
    local = local.split("+", 1)[0]
    if not local:
        raise ValueError("Set DEMO_INBOX to a valid email address.")

    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with engine.begin() as connection:
        # Serialize seed runs, including the initial CREATE TABLE IF NOT EXISTS.
        connection.execute(text("SELECT pg_advisory_xact_lock(730586873410451458)"))
        connection.exec_driver_sql(schema)
        for application in DEMO_APPLICATIONS:
            first = application.name.split(maxsplit=1)[0].lower()
            params = {
                **asdict(application),
                "customer_id": uuid5(
                    NAMESPACE_URL, f"bvs-contact-centre-ai/demo/{application.ref}"
                ),
                "email": f"{local}+{first}@{domain}",
                "days_open": application.days_open or 0,
            }
            connection.execute(_CUSTOMER, params)
            if connection.execute(_APPLICATION, params).scalar_one_or_none() is None:
                raise DemoReferenceConflict


def main() -> None:
    inbox = os.environ.get("DEMO_INBOX", "")
    if not inbox:
        raise SystemExit("Set DEMO_INBOX before running the demo seed.")
    try:
        seed_demo(get_engine(), inbox)
    except ValueError:
        raise SystemExit("Set DEMO_INBOX to a valid email address.") from None
    except DemoReferenceConflict:
        raise SystemExit(
            "A demo reference is already owned by another customer. No rows changed."
        ) from None
    except (SQLAlchemyError, BotoCoreError, ClientError, DatabaseConfigError):
        raise SystemExit(
            "Could not install the case schema and reset the demo. Check the database configuration and privileges."
        ) from None
    print(f"Reset {len(DEMO_APPLICATIONS)} demo customers and applications.")


if __name__ == "__main__":
    main()
