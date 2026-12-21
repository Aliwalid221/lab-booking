import os
import sys
from datetime import date, datetime, timedelta

import pytest

# Point the app at a throw-away test database BEFORE importing it.
os.environ.setdefault("DB_HOST", os.environ.get("TEST_DB_HOST", "localhost"))
os.environ.setdefault("DB_PORT", os.environ.get("TEST_DB_PORT", "5432"))
os.environ.setdefault("DB_NAME", os.environ.get("TEST_DB_NAME", "testdb"))
os.environ.setdefault("DB_USER", os.environ.get("TEST_DB_USER", "admin"))
os.environ.setdefault("DB_PASSWORD", os.environ.get("TEST_DB_PASSWORD", "secret"))
os.environ["APP_TZ"] = "Africa/Cairo"

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import app as lab  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    lab._schema_ready = False
    lab.ensure_schema()
    with lab.db() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE bookings, students RESTART IDENTITY CASCADE")
    yield


@pytest.fixture
def client():
    lab.app.config["TESTING"] = True
    return lab.app.test_client()


def open_day(offset_start=1):
    """First date from tomorrow on that is not Friday or Saturday."""
    d = lab.now_local().date() + timedelta(days=offset_start)
    while d.weekday() in lab.CLOSED_WEEKDAYS:
        d += timedelta(days=1)
    return d


def next_weekday(weekday):
    d = lab.now_local().date() + timedelta(days=1)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d


def payload(**over):
    data = dict(university_id="230102791", full_name="Zeinab Sherif",
                email="zeinab@example.com", lab_id="1", slot_id="1",
                booking_date=open_day().isoformat(), purpose="Docker practice")
    data.update(over)
    return data


def count(sql, params=()):
    with lab.db() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()[0]
