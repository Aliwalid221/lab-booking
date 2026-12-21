"""Lab Booking System - CET322 course project (Education theme).

Flask + PostgreSQL. All settings come from environment variables so the same
image runs unchanged with docker run, Kubernetes, or the hybrid setup.
"""
import os
import re
import socket
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg2
import psycopg2.extras
from psycopg2 import errors as pgerr
from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   url_for)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")

MAX_DAYS_AHEAD = 30
CLOSED_WEEKDAYS = (4, 5)          # Friday, Saturday
UNI_ID_RE = re.compile(r"^[0-9]{6,12}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
    SCHEMA_SQL = f.read()


# ---------------------------------------------------------------- database --
def db_settings():
    return dict(
        host=os.environ.get("DB_HOST", "db"),
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ.get("DB_NAME", "mydb"),
        user=os.environ.get("DB_USER", "admin"),
        password=os.environ.get("DB_PASSWORD", "secret"),
        connect_timeout=5,
    )


@contextmanager
def db():
    """One connection per request-sized unit of work. Commits on success."""
    conn = psycopg2.connect(**db_settings())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cursor(conn):
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


_schema_ready = False


def ensure_schema(retries=1, delay=2):
    """Create tables if needed. An advisory lock makes this safe when several
    replicas start at the same moment."""
    global _schema_ready
    if _schema_ready:
        return
    last = None
    for attempt in range(retries):
        try:
            with db() as conn, conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(727272)")
                cur.execute(SCHEMA_SQL)
            _schema_ready = True
            return
        except psycopg2.OperationalError as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(delay)
    raise last


def now_local():
    return datetime.now(ZoneInfo(os.environ.get("APP_TZ", "Africa/Cairo")))


# -------------------------------------------------------------- app hooks --
@app.before_request
def prepare():
    if request.path in ("/health",) or request.path.startswith("/static"):
        return None
    ensure_schema()
    return None


@app.errorhandler(psycopg2.OperationalError)
def db_down(exc):
    app.logger.error("database unavailable: %s", exc)
    return render_template("error.html", code=503,
                           message="The database is not reachable yet. "
                                   "Please try again in a moment."), 503


@app.context_processor
def inject_globals():
    return {"pod": socket.gethostname(), "today": now_local().date()}


# ----------------------------------------------------------------- helpers --
def parse_date(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


class BookingError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def validate_form(form):
    """Format checks that need no database. Returns a list of messages."""
    errors = []
    if not UNI_ID_RE.match(form["university_id"]):
        errors.append("University ID must be 6 to 12 digits.")
    if len(form["full_name"]) < 3:
        errors.append("Full name must be at least 3 characters.")
    if len(form["full_name"]) > 100:
        errors.append("Full name is too long (100 characters maximum).")
    if not EMAIL_RE.match(form["email"]) or len(form["email"]) > 120:
        errors.append("Please enter a valid email address.")
    if len(form["purpose"]) > 200:
        errors.append("Purpose is too long (200 characters maximum).")
    if not form["lab_id"].isdigit():
        errors.append("Please choose a lab.")
    if not form["slot_id"].isdigit():
        errors.append("Please choose a time slot.")

    d = parse_date(form["booking_date"])
    today = now_local().date()
    if d is None:
        errors.append("Please choose a valid date.")
    elif d < today:
        errors.append("You cannot book a date in the past.")
    elif d > today + timedelta(days=MAX_DAYS_AHEAD):
        errors.append(f"Bookings open only {MAX_DAYS_AHEAD} days ahead.")
    elif d.weekday() in CLOSED_WEEKDAYS:
        errors.append("Labs are closed on Friday and Saturday.")
    return errors


def create_booking(form):
    """Insert the student (if new) and the booking in ONE transaction."""
    d = parse_date(form["booking_date"])
    try:
        with db() as conn, cursor(conn) as cur:
            cur.execute("SELECT is_active FROM labs WHERE id = %s",
                        (int(form["lab_id"]),))
            lab = cur.fetchone()
            if not lab or not lab["is_active"]:
                raise BookingError("That lab does not exist or is not available.")

            cur.execute("SELECT end_time FROM time_slots WHERE id = %s",
                        (int(form["slot_id"]),))
            slot = cur.fetchone()
            if not slot:
                raise BookingError("That time slot does not exist.")

            now = now_local()
            if d == now.date() and slot["end_time"] <= now.time():
                raise BookingError("That time slot has already finished today.")

            cur.execute("SELECT id, email FROM students WHERE university_id = %s",
                        (form["university_id"],))
            student = cur.fetchone()
            if student:
                if student["email"].lower() != form["email"].lower():
                    raise BookingError(
                        "This university ID is registered with a different email.")
                student_id = student["id"]
            else:
                cur.execute(
                    "INSERT INTO students (university_id, full_name, email) "
                    "VALUES (%s, %s, %s) RETURNING id",
                    (form["university_id"], form["full_name"], form["email"]))
                student_id = cur.fetchone()["id"]

            cur.execute(
                "INSERT INTO bookings (student_id, lab_id, slot_id, booking_date, purpose) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (student_id, int(form["lab_id"]), int(form["slot_id"]), d,
                 form["purpose"] or None))
            return cur.fetchone()["id"]
    except pgerr.UniqueViolation as exc:
        name = exc.diag.constraint_name
        if name == "uq_lab_slot_active":
            raise BookingError("This lab is already booked for that slot.", 409)
        if name == "uq_student_slot_active":
            raise BookingError("You already have another booking in that slot.", 409)
        if name == "students_email_key":
            raise BookingError("This email belongs to a different university ID.", 409)
        raise BookingError("This record already exists.", 409)


def form_data():
    keys = ("university_id", "full_name", "email", "lab_id",
            "slot_id", "booking_date", "purpose")
    return {k: (request.form.get(k) or "").strip() for k in keys}


def load_labs_and_slots(cur):
    cur.execute("SELECT id, name, building, capacity FROM labs "
                "WHERE is_active ORDER BY name")
    labs = cur.fetchall()
    cur.execute("SELECT id, start_time, end_time FROM time_slots ORDER BY start_time")
    return labs, cur.fetchall()


# ------------------------------------------------------------------ routes --
@app.get("/")
def dashboard():
    day = parse_date(request.args.get("date")) or now_local().date()
    with db() as conn, cursor(conn) as cur:
        labs, slots = load_labs_and_slots(cur)
        cur.execute(
            "SELECT (SELECT count(*) FROM labs WHERE is_active)              AS labs,"
            "       (SELECT count(*) FROM students)                          AS students,"
            "       (SELECT count(*) FROM bookings WHERE status='confirmed'"
            "          AND booking_date = %s)                                AS on_day,"
            "       (SELECT count(*) FROM bookings WHERE status='confirmed'"
            "          AND booking_date >= %s)                               AS upcoming",
            (day, now_local().date()))
        stats = cur.fetchone()
        cur.execute("SELECT lab_id, slot_id FROM bookings "
                    "WHERE status='confirmed' AND booking_date = %s", (day,))
        taken = {(r["lab_id"], r["slot_id"]) for r in cur.fetchall()}
        cur.execute(
            "SELECT b.id, b.booking_date, s.full_name, l.name AS lab, "
            "       t.start_time, t.end_time "
            "FROM bookings b JOIN students s ON s.id = b.student_id "
            "JOIN labs l ON l.id = b.lab_id JOIN time_slots t ON t.id = b.slot_id "
            "WHERE b.status = 'confirmed' AND b.booking_date >= %s "
            "ORDER BY b.booking_date, t.start_time, l.name LIMIT 6",
            (now_local().date(),))
        upcoming = cur.fetchall()
    return render_template("index.html", day=day, labs=labs, slots=slots,
                           taken=taken, stats=stats, upcoming=upcoming)


@app.route("/book", methods=["GET", "POST"])
def book():
    with db() as conn, cursor(conn) as cur:
        labs, slots = load_labs_and_slots(cur)

    if request.method == "POST":
        form = form_data()
        errors = validate_form(form)
        status = 400
        if not errors:
            try:
                create_booking(form)
                flash("Booking confirmed. See you in the lab!", "success")
                return redirect(url_for("bookings",
                                        student=form["university_id"]))
            except BookingError as exc:
                errors, status = [exc.message], exc.status
        for message in errors:
            flash(message, "error")
        return render_template("book.html", labs=labs, slots=slots, form=form,
                               max_date=now_local().date() + timedelta(days=MAX_DAYS_AHEAD)), status

    form = {k: request.args.get(k, "") for k in ("lab_id", "slot_id", "booking_date")}
    return render_template("book.html", labs=labs, slots=slots, form=form,
                           max_date=now_local().date() + timedelta(days=MAX_DAYS_AHEAD))


@app.get("/bookings")
def bookings():
    day = parse_date(request.args.get("date"))
    student = (request.args.get("student") or "").strip()
    where, params = [], []
    if day:
        where.append("b.booking_date = %s")
        params.append(day)
    if student:
        where.append("s.university_id = %s")
        params.append(student)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    with db() as conn, cursor(conn) as cur:
        cur.execute(
            "SELECT b.id, b.booking_date, b.status, b.purpose, s.full_name, "
            "       s.university_id, l.name AS lab, t.start_time, t.end_time "
            "FROM bookings b JOIN students s ON s.id = b.student_id "
            "JOIN labs l ON l.id = b.lab_id JOIN time_slots t ON t.id = b.slot_id "
            f"{clause} ORDER BY b.booking_date DESC, t.start_time, l.name LIMIT 200",
            params)
        rows = cur.fetchall()
    return render_template("bookings.html", rows=rows, day=day, student=student)


@app.post("/bookings/<int:booking_id>/cancel")
def cancel(booking_id):
    with db() as conn, cursor(conn) as cur:
        cur.execute("UPDATE bookings SET status='cancelled', cancelled_at=now() "
                    "WHERE id = %s AND status = 'confirmed' RETURNING id",
                    (booking_id,))
        done = cur.fetchone()
    if done:
        flash("Booking cancelled. The slot is free again.", "success")
    else:
        flash("That booking was not found or is already cancelled.", "error")
    return redirect(request.referrer or url_for("bookings"))


@app.get("/labs")
def labs_page():
    with db() as conn, cursor(conn) as cur:
        cur.execute(
            "SELECT l.id, l.name, l.building, l.capacity, "
            "  (SELECT count(*) FROM bookings b WHERE b.lab_id = l.id "
            "     AND b.status='confirmed' AND b.booking_date >= %s) AS upcoming "
            "FROM labs l WHERE l.is_active ORDER BY l.name",
            (now_local().date(),))
        rows = cur.fetchall()
    return render_template("labs.html", labs=rows)


# --------------------------------------------------------------- JSON / ops --
@app.get("/api/availability")
def api_availability():
    day = parse_date(request.args.get("date"))
    lab = request.args.get("lab_id", "")
    if day is None or not lab.isdigit():
        return jsonify(error="date (YYYY-MM-DD) and numeric lab_id are required"), 400
    with db() as conn, cursor(conn) as cur:
        cur.execute("SELECT slot_id FROM bookings WHERE status='confirmed' "
                    "AND booking_date = %s AND lab_id = %s", (day, int(lab)))
        booked = sorted(r["slot_id"] for r in cur.fetchall())
    return jsonify(date=day.isoformat(), lab_id=int(lab), booked_slots=booked)


@app.get("/health")
def health():
    """Liveness: the process is up. Does not touch the database."""
    return jsonify(status="ok", pod=socket.gethostname())


@app.get("/ready")
def ready():
    """Readiness: the database answers and the schema exists."""
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
        return jsonify(status="ready", pod=socket.gethostname())
    except psycopg2.OperationalError:
        return jsonify(status="database unavailable"), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
