#!/usr/bin/env python3
"""Receive DS18B20 telemetry and store validated readings in MariaDB/MySQL.

Wire protocol: <shared-key>,<sensor-name>,<temperature-celsius>\n
The listener is deliberately plain TCP for compatibility with ESP8266WiFiClient.
Use a trusted/private network or a TLS-terminating proxy; the key and readings
are otherwise visible on the network.
"""
import hmac
import logging
import math
import os
import socket
from decimal import Decimal, InvalidOperation

import MySQLdb

LOG = logging.getLogger("temperature-server")
HOST = os.getenv("TEMP_HOST", "0.0.0.0")
PORT = int(os.getenv("TEMP_PORT", "8888"))
MAX_MESSAGE_BYTES = 256
SOCKET_TIMEOUT = 5.0


def parse_reading(message, secret):
    """Validate one UTF-8, newline-terminated CSV reading."""
    if not message.endswith(b"\n") or len(message) > MAX_MESSAGE_BYTES:
        raise ValueError("missing newline or oversized message")
    try:
        key, name, raw_temp = message[:-1].decode("utf-8").strip("\r").split(",")
    except (UnicodeError, ValueError) as exc:
        raise ValueError("expected key,name,temperature") from exc
    if not hmac.compare_digest(key, secret):
        raise ValueError("invalid credentials")
    if not name or len(name) > 50 or any(ord(c) < 32 for c in name):
        raise ValueError("invalid sensor name")
    try:
        temperature = Decimal(raw_temp)
    except InvalidOperation as exc:
        raise ValueError("invalid temperature") from exc
    if not temperature.is_finite() or not (-55 <= temperature <= 125):
        raise ValueError("temperature outside DS18B20 range")
    # DallasTemperature returns -127 for disconnected sensors and 85 on
    # some premature conversions; both are filtered at the ESP8266 end.
    return name, temperature


def read_line(conn):
    data = bytearray()
    while len(data) <= MAX_MESSAGE_BYTES:
        chunk = conn.recv(min(64, MAX_MESSAGE_BYTES + 1 - len(data)))
        if not chunk:
            break
        data.extend(chunk)
        if b"\n" in chunk:
            break
    if len(data) > MAX_MESSAGE_BYTES or b"\n" not in data:
        raise ValueError("incomplete or oversized message")
    if data.index(b"\n") != len(data) - 1:
        raise ValueError("trailing data")
    return bytes(data)


def store_reading(db, name, temperature):
    """Reconnect on each reading to avoid stale long-lived DB connections."""
    with db.cursor() as cursor:
        cursor.execute(
            "INSERT INTO temp_fl (user_name, temp) VALUES (%s, %s)",
            (name, str(temperature)),
        )
    db.commit()


def serve():
    secret = os.environ.get("TEMP_SECRET", "")
    if not secret:
        raise RuntimeError("TEMP_SECRET must be configured")
    db_config = {
        "host": os.getenv("TEMP_DB_HOST", "localhost"),
        "user": os.getenv("TEMP_DB_USER", "sqluser"),
        "passwd": os.environ.get("TEMP_DB_PASSWORD", ""),
        "db": os.getenv("TEMP_DB_NAME", "temperature"),
        "charset": "utf8mb4",
        "connect_timeout": 5,
    }
    if not db_config["passwd"]:
        raise RuntimeError("TEMP_DB_PASSWORD must be configured")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, PORT))
        listener.listen(5)
        LOG.info("Listening on %s:%d", HOST, PORT)
        while True:
            conn, address = listener.accept()
            with conn:
                conn.settimeout(SOCKET_TIMEOUT)
                try:
                    name, temperature = parse_reading(read_line(conn), secret)
                    # A fresh connection also recovers gracefully after a DB restart.
                    db = MySQLdb.connect(**db_config)
                    try:
                        store_reading(db, name, temperature)
                    finally:
                        db.close()
                    conn.sendall(b"OK\n")
                    LOG.info("Stored reading from %s", name)
                except (ValueError, socket.timeout, UnicodeError) as exc:
                    LOG.warning("Rejected reading from %s: %s", address[0], exc)
                    try:
                        conn.sendall(b"ERR\n")
                    except OSError:
                        pass
                except (MySQLdb.Error, OSError):
                    LOG.exception("Failed to store reading")
                    try:
                        conn.sendall(b"ERR\n")
                    except OSError:
                        pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    serve()
