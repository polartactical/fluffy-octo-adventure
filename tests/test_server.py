"""Receiver unit tests; run with python3 -m unittest discover -s tests."""
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch

# Parse-only tests do not need an installed database driver.
sys.modules.setdefault("MySQLdb", types.ModuleType("MySQLdb"))
from server import parse_reading, read_line, store_reading  # noqa: E402


class ParseReadingTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(
            parse_reading(b"secret,kitchen,21.50\n", "secret"),
            ("kitchen", Decimal("21.50")),
        )

    def test_rejects_invalid_readings(self):
        cases = [
            b"secret,kitchen,-127\n",
            b"secret,kitchen,nan\n",
            b"secret,kitchen,999\n",
            b"wrong,kitchen,21\n",
            b"secret,,21\n",
            b"secret,kitchen,21",
            b"secret,kitchen,21,extra\n",
            b"secret," + b"x" * 51 + b",21\n",
            b"secret,kitchen,21\ntrailing",
            b"secret,kitchen,invalid\n",
        ]
        for payload in cases:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_reading(payload, "secret")

    def test_reads_fragmented_tcp_message(self):
        conn = MagicMock()
        conn.recv.side_effect = [b"secret,kit", b"chen,21.5\n"]
        self.assertEqual(read_line(conn), b"secret,kitchen,21.5\n")

    def test_rejects_oversize(self):
        conn = MagicMock()
        conn.recv.side_effect = [b"x" * 64] * 5
        with self.assertRaises(ValueError):
            read_line(conn)

    def test_uses_parameterized_insert(self):
        cursor = MagicMock()
        db = MagicMock()
        db.cursor.return_value.__enter__.return_value = cursor
        store_reading(db, "test'; DROP TABLE temp_fl;--", Decimal("22.1"))
        query, params = cursor.execute.call_args.args
        self.assertIn("VALUES (%s, %s)", query)
        self.assertEqual(params[0], "test'; DROP TABLE temp_fl;--")
        db.commit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
