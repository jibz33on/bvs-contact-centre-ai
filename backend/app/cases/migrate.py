"""Apply the additive schema without resetting customers, applications or tickets."""

from pathlib import Path

from sqlalchemy import text

from app.integrations.db import get_engine


def main() -> None:
    try:
        with get_engine().begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(730586873410451458)"))
            connection.exec_driver_sql(
                Path(__file__).with_name("schema.sql").read_text()
            )
    except Exception:  # noqa: BLE001 - database exceptions can include private parameters
        raise SystemExit(
            "Schema update failed. Check database connectivity and privileges."
        ) from None
    print("Schema applied. Existing records preserved.")


if __name__ == "__main__":
    main()
