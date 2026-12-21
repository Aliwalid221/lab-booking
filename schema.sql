-- Lab Booking System - database schema (PostgreSQL)
-- Safe to run many times: every statement is idempotent.

CREATE TABLE IF NOT EXISTS students (
    id             SERIAL PRIMARY KEY,
    university_id  VARCHAR(12)  NOT NULL UNIQUE
                   CHECK (university_id ~ '^[0-9]{6,12}$'),
    full_name      VARCHAR(100) NOT NULL
                   CHECK (char_length(btrim(full_name)) >= 3),
    email          VARCHAR(120) NOT NULL UNIQUE
                   CHECK (email ~* '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS labs (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(80) NOT NULL UNIQUE,
    building   VARCHAR(60) NOT NULL,
    capacity   INT         NOT NULL CHECK (capacity BETWEEN 1 AND 200),
    is_active  BOOLEAN     NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS time_slots (
    id          SMALLINT PRIMARY KEY,
    start_time  TIME NOT NULL,
    end_time    TIME NOT NULL,
    CHECK (end_time > start_time),
    UNIQUE (start_time, end_time)
);

CREATE TABLE IF NOT EXISTS bookings (
    id            SERIAL PRIMARY KEY,
    student_id    INT         NOT NULL REFERENCES students(id)   ON DELETE CASCADE,
    lab_id        INT         NOT NULL REFERENCES labs(id)       ON DELETE RESTRICT,
    slot_id       SMALLINT    NOT NULL REFERENCES time_slots(id) ON DELETE RESTRICT,
    booking_date  DATE        NOT NULL,
    purpose       VARCHAR(200),
    status        VARCHAR(10) NOT NULL DEFAULT 'confirmed'
                  CHECK (status IN ('confirmed', 'cancelled')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at  TIMESTAMPTZ,
    CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);

-- A lab can have only one ACTIVE booking per day and slot.
CREATE UNIQUE INDEX IF NOT EXISTS uq_lab_slot_active
    ON bookings (lab_id, booking_date, slot_id) WHERE status = 'confirmed';

-- A student cannot be in two places at the same time.
CREATE UNIQUE INDEX IF NOT EXISTS uq_student_slot_active
    ON bookings (student_id, booking_date, slot_id) WHERE status = 'confirmed';

CREATE INDEX IF NOT EXISTS idx_bookings_date    ON bookings (booking_date);
CREATE INDEX IF NOT EXISTS idx_bookings_student ON bookings (student_id);

-- Reference data
INSERT INTO time_slots (id, start_time, end_time) VALUES
    (1, '09:00', '11:00'),
    (2, '11:00', '13:00'),
    (3, '13:00', '15:00'),
    (4, '15:00', '17:00')
ON CONFLICT (id) DO NOTHING;

INSERT INTO labs (name, building, capacity) VALUES
    ('Cloud Computing Lab', 'Engineering A', 30),
    ('Networks Lab',        'Engineering A', 25),
    ('Software Lab',        'Engineering B', 40),
    ('Embedded Systems Lab','Engineering B', 20)
ON CONFLICT (name) DO NOTHING;
