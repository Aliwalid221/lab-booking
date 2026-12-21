"""Test cases for the Lab Booking System. IDs (TC-xx) match the report."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg2
import pytest

import app as lab
from conftest import count, next_weekday, open_day, payload


# ----------------------------------------------------------- pages ----------
def test_tc01_dashboard_loads(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"Lab availability" in r.data


def test_tc02_labs_page_lists_seeded_labs(client):
    r = client.get("/labs")
    assert r.status_code == 200
    for name in (b"Cloud Computing Lab", b"Networks Lab", b"Software Lab"):
        assert name in r.data


def test_tc03_book_form_loads(client):
    r = client.get("/book")
    assert r.status_code == 200
    assert b"Confirm booking" in r.data


# ------------------------------------------------------- happy path ---------
def test_tc04_valid_booking_is_saved(client):
    r = client.post("/book", data=payload())
    assert r.status_code == 302
    assert count("SELECT count(*) FROM bookings WHERE status='confirmed'") == 1
    assert count("SELECT count(*) FROM students") == 1


def test_tc05_same_student_can_book_again_without_duplicate_student(client):
    client.post("/book", data=payload(slot_id="1"))
    client.post("/book", data=payload(slot_id="2"))
    assert count("SELECT count(*) FROM bookings") == 2
    assert count("SELECT count(*) FROM students") == 1


# ------------------------------------------------- business rules -----------
def test_tc06_double_booking_same_lab_slot_rejected(client):
    client.post("/book", data=payload())
    r = client.post("/book", data=payload(university_id="230105027",
                                          full_name="Malak Shaaban",
                                          email="malak@example.com"))
    assert r.status_code == 409
    assert b"already booked" in r.data
    assert count("SELECT count(*) FROM bookings") == 1


def test_tc07_student_cannot_hold_two_labs_in_same_slot(client):
    client.post("/book", data=payload(lab_id="1"))
    r = client.post("/book", data=payload(lab_id="2"))
    assert r.status_code == 409
    assert b"another booking" in r.data
    assert count("SELECT count(*) FROM bookings") == 1


def test_tc08_past_date_rejected(client):
    past = (lab.now_local().date() - timedelta(days=1)).isoformat()
    r = client.post("/book", data=payload(booking_date=past))
    assert r.status_code == 400
    assert b"past" in r.data
    assert count("SELECT count(*) FROM bookings") == 0


def test_tc09_more_than_30_days_ahead_rejected(client):
    far = open_day(40).isoformat()
    r = client.post("/book", data=payload(booking_date=far))
    assert r.status_code == 400
    assert b"30 days" in r.data


@pytest.mark.parametrize("weekday", [4, 5])  # Friday, Saturday
def test_tc10_closed_days_rejected(client, weekday):
    r = client.post("/book", data=payload(booking_date=next_weekday(weekday).isoformat()))
    assert r.status_code == 400
    assert b"closed" in r.data


def test_tc11_slot_already_finished_today_rejected(client, monkeypatch):
    # Pretend it is a Sunday at 16:00; slot 09:00-11:00 is over.
    fake = datetime(2030, 1, 6, 16, 0, tzinfo=ZoneInfo("Africa/Cairo"))
    monkeypatch.setattr(lab, "now_local", lambda: fake)
    r = client.post("/book", data=payload(booking_date="2030-01-06", slot_id="1"))
    assert r.status_code == 400
    assert b"already finished" in r.data


# -------------------------------------------------- input validation --------
@pytest.mark.parametrize("bad_id", ["abc12345", "123", "12345678901234", "", "2301 02791"])
def test_tc12_invalid_university_id_rejected(client, bad_id):
    r = client.post("/book", data=payload(university_id=bad_id))
    assert r.status_code == 400
    assert b"University ID" in r.data
    assert count("SELECT count(*) FROM students") == 0


@pytest.mark.parametrize("bad_email", ["plainaddress", "a@b", "@x.com", ""])
def test_tc13_invalid_email_rejected(client, bad_email):
    r = client.post("/book", data=payload(email=bad_email))
    assert r.status_code == 400
    assert b"valid email" in r.data


def test_tc14_short_name_rejected(client):
    r = client.post("/book", data=payload(full_name="Al"))
    assert r.status_code == 400


def test_tc15_nonexistent_lab_and_slot_rejected(client):
    assert client.post("/book", data=payload(lab_id="999")).status_code == 400
    assert client.post("/book", data=payload(slot_id="9")).status_code == 400
    assert count("SELECT count(*) FROM bookings") == 0


def test_tc16_missing_fields_rejected(client):
    r = client.post("/book", data={})
    assert r.status_code == 400
    assert count("SELECT count(*) FROM bookings") == 0


def test_tc17_same_id_with_different_email_rejected(client):
    client.post("/book", data=payload())
    r = client.post("/book", data=payload(email="other@example.com", slot_id="2"))
    assert r.status_code == 400
    assert b"different email" in r.data


def test_tc18_same_email_with_different_id_rejected(client):
    client.post("/book", data=payload())
    r = client.post("/book", data=payload(university_id="230109999", slot_id="2"))
    assert r.status_code == 409
    assert count("SELECT count(*) FROM students") == 1


def test_tc19_failed_booking_leaves_no_orphan_student(client):
    client.post("/book", data=payload())
    client.post("/book", data=payload(university_id="230105027",
                                      email="malak@example.com"))  # slot taken
    assert count("SELECT count(*) FROM students WHERE university_id='230105027'") == 0


# --------------------------------------------------------- cancelling -------
def test_tc20_cancel_frees_the_slot(client):
    client.post("/book", data=payload())
    bid = count("SELECT id FROM bookings")
    r = client.post(f"/bookings/{bid}/cancel")
    assert r.status_code == 302
    assert count("SELECT status FROM bookings WHERE id=%s", (bid,)) == "cancelled"
    other = client.post("/book", data=payload(university_id="230105027",
                                              full_name="Malak Shaaban",
                                              email="malak@example.com"))
    assert other.status_code == 302


def test_tc21_cancelling_twice_is_harmless(client):
    client.post("/book", data=payload())
    bid = count("SELECT id FROM bookings")
    client.post(f"/bookings/{bid}/cancel")
    r = client.post(f"/bookings/{bid}/cancel", follow_redirects=True)
    assert r.status_code == 200
    assert b"already cancelled" in r.data


def test_tc22_cancel_unknown_booking_is_harmless(client):
    r = client.post("/bookings/99999/cancel", follow_redirects=True)
    assert r.status_code == 200


# ----------------------------------------------------- list / filters -------
def test_tc23_filter_by_student_and_date(client):
    d1, d2 = open_day(1), open_day(3)
    client.post("/book", data=payload(booking_date=d1.isoformat()))
    client.post("/book", data=payload(university_id="230105027", full_name="Malak Shaaban",
                                      email="malak@example.com", booking_date=d2.isoformat()))
    r = client.get("/bookings?student=230105027")
    assert b"Malak Shaaban" in r.data and b"Zeinab Sherif" not in r.data
    r = client.get(f"/bookings?date={d1.isoformat()}")
    assert b"Zeinab Sherif" in r.data and b"Malak Shaaban" not in r.data


def test_tc24_dashboard_shows_booked_slot(client):
    d = open_day()
    client.post("/book", data=payload(booking_date=d.isoformat()))
    r = client.get(f"/?date={d.isoformat()}")
    assert b"Booked" in r.data


# -------------------------------------------------------------- API ---------
def test_tc25_availability_api(client):
    d = open_day().isoformat()
    client.post("/book", data=payload(booking_date=d, slot_id="2"))
    r = client.get(f"/api/availability?lab_id=1&date={d}")
    assert r.status_code == 200
    assert r.get_json()["booked_slots"] == [2]


def test_tc26_availability_api_bad_input(client):
    assert client.get("/api/availability").status_code == 400
    assert client.get("/api/availability?lab_id=x&date=2030-01-01").status_code == 400
    assert client.get("/api/availability?lab_id=1&date=nope").status_code == 400


# ---------------------------------------------------------- security --------
def test_tc27_html_in_purpose_is_escaped(client):
    client.post("/book", data=payload(purpose="<script>alert(1)</script>"))
    r = client.get("/bookings")
    assert b"<script>alert(1)</script>" not in r.data
    assert b"&lt;script&gt;" in r.data


def test_tc28_sql_injection_in_filter_is_harmless(client):
    client.post("/book", data=payload())
    r = client.get("/bookings?student=' OR '1'='1")
    assert r.status_code == 200
    assert b"Zeinab Sherif" not in r.data
    assert count("SELECT count(*) FROM bookings") == 1


# ------------------------------------------------ database constraints ------
def _insert_student(cur, uid="230102791", email="z@example.com"):
    cur.execute("INSERT INTO students (university_id, full_name, email) "
                "VALUES (%s, 'Test Student', %s) RETURNING id", (uid, email))
    return cur.fetchone()[0]


def test_tc29_db_rejects_double_booking_directly():
    with pytest.raises(psycopg2.errors.UniqueViolation):
        with lab.db() as conn, conn.cursor() as cur:
            s1 = _insert_student(cur)
            s2 = _insert_student(cur, "230105027", "m@example.com")
            for s in (s1, s2):
                cur.execute("INSERT INTO bookings (student_id, lab_id, slot_id, booking_date) "
                            "VALUES (%s, 1, 1, '2030-01-06')", (s,))


def test_tc30_db_allows_rebooking_after_cancellation():
    with lab.db() as conn, conn.cursor() as cur:
        s1 = _insert_student(cur)
        s2 = _insert_student(cur, "230105027", "m@example.com")
        cur.execute("INSERT INTO bookings (student_id, lab_id, slot_id, booking_date, status, cancelled_at) "
                    "VALUES (%s, 1, 1, '2030-01-06', 'cancelled', now())", (s1,))
        cur.execute("INSERT INTO bookings (student_id, lab_id, slot_id, booking_date) "
                    "VALUES (%s, 1, 1, '2030-01-06')", (s2,))
    assert count("SELECT count(*) FROM bookings") == 2


def test_tc31_db_rejects_invalid_status():
    with pytest.raises(psycopg2.errors.CheckViolation):
        with lab.db() as conn, conn.cursor() as cur:
            s = _insert_student(cur)
            cur.execute("INSERT INTO bookings (student_id, lab_id, slot_id, booking_date, status) "
                        "VALUES (%s, 1, 1, '2030-01-06', 'maybe')", (s,))


def test_tc32_db_rejects_unknown_foreign_keys():
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        with lab.db() as conn, conn.cursor() as cur:
            s = _insert_student(cur)
            cur.execute("INSERT INTO bookings (student_id, lab_id, slot_id, booking_date) "
                        "VALUES (%s, 999, 1, '2030-01-06')", (s,))


def test_tc33_db_rejects_bad_student_data():
    with pytest.raises(psycopg2.errors.CheckViolation):
        with lab.db() as conn, conn.cursor() as cur:
            _insert_student(cur, uid="abc")
    with pytest.raises(psycopg2.errors.CheckViolation):
        with lab.db() as conn, conn.cursor() as cur:
            _insert_student(cur, email="not-an-email")


def test_tc34_deleting_student_removes_their_bookings(client):
    client.post("/book", data=payload())
    with lab.db() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM students")
    assert count("SELECT count(*) FROM bookings") == 0


def test_tc35_cannot_delete_lab_that_has_bookings(client):
    client.post("/book", data=payload())
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        with lab.db() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM labs WHERE id = 1")


def test_tc36_schema_script_is_repeatable():
    lab._schema_ready = False
    lab.ensure_schema()
    lab._schema_ready = False
    lab.ensure_schema()
    assert count("SELECT count(*) FROM time_slots") == 4
    assert count("SELECT count(*) FROM labs") == 4


# ------------------------------------------------------------ operations ----
def test_tc37_health_and_ready(client):
    h = client.get("/health")
    assert h.status_code == 200 and h.get_json()["status"] == "ok"
    r = client.get("/ready")
    assert r.status_code == 200 and r.get_json()["status"] == "ready"


def test_tc38_app_reports_503_when_database_is_down(client, monkeypatch):
    monkeypatch.setenv("DB_PORT", "1")        # nothing listens here
    lab._schema_ready = False
    r = client.get("/")
    assert r.status_code == 503
    assert b"not reachable" in r.data
    assert client.get("/health").status_code == 200   # liveness stays up
    assert client.get("/ready").status_code == 503
