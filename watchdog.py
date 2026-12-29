#!/usr/bin/env python3
"""Optional freshness monitor: alert on stale readings, never kill the server.

A missing measurement can mean a sensor, WiFi, Internet, database, or server
problem. Restarting the listener based solely on missing records is unsafe.
Use systemd Restart=on-failure to supervise the listener process instead.
"""
import logging
import os
import time
from datetime import datetime, timezone

import MySQLdb

LOG = logging.getLogger("temperature-watchdog")
CHECK_SECONDS = int(os.getenv("TEMP_CHECK_SECONDS", "600"))
STALE_SECONDS = int(os.getenv("TEMP_STALE_SECONDS", "900"))


def latest_reading_age_seconds():
    db = MySQLdb.connect(
        host=os.getenv("TEMP_DB_HOST", "localhost"),
        user=os.getenv("TEMP_DB_USER", "sqluser"),
        passwd=os.environ["TEMP_DB_PASSWORD"],
        db=os.getenv("TEMP_DB_NAME", "temperature"),
        connect_timeout=5,
    )
    try:
        # Avoid differing Python/MariaDB local timezone conversions.
        with db.cursor() as cursor:
            cursor.execute(
                "SELECT TIMESTAMPDIFF(SECOND, MAX(input_time), UTC_TIMESTAMP()) "
                "FROM temp_fl"
            )
            (age,) = cursor.fetchone()
            return age
    finally:
        db.close()


def main():
    if CHECK_SECONDS <= 0 or STALE_SECONDS <= 0:
        raise ValueError("check and stale intervals must be positive")
    while True:
        try:
            age = latest_reading_age_seconds()
            if age is None:
                LOG.warning("No readings have been stored")
            elif age > STALE_SECONDS:
                LOG.warning("Latest reading is %d seconds old", age)
            else:
                LOG.info("Latest reading is %d seconds old", age)
        except (MySQLdb.Error, KeyError):
            LOG.exception("Unable to inspect latest reading")
        time.sleep(CHECK_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
