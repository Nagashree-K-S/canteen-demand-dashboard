-- Star schema for the canteen warehouse (SQLite).
-- Two facts at different grains (one booking; one dish per sitting) share the same dimensions.
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_session_day;
DROP VIEW IF EXISTS v_item_day;
DROP TABLE IF EXISTS fact_forecast;
DROP TABLE IF EXISTS fact_item_plan;
DROP TABLE IF EXISTS fact_booking;
DROP TABLE IF EXISTS fact_production;
DROP TABLE IF EXISTS rejected_booking;
DROP TABLE IF EXISTS dim_item;
DROP TABLE IF EXISTS dim_session;
DROP TABLE IF EXISTS dim_date;

CREATE TABLE dim_date (
    date             TEXT PRIMARY KEY CHECK (date GLOB '????-??-??'),
    weekday_no       INTEGER NOT NULL CHECK (weekday_no BETWEEN 0 AND 6), -- 0 = Monday
    weekday_name     TEXT    NOT NULL,
    week_start       TEXT    NOT NULL,
    year             INTEGER NOT NULL,
    month_no         INTEGER NOT NULL,
    month_start      TEXT    NOT NULL,
    holiday_name     TEXT,
    event_name       TEXT,
    is_open          INTEGER NOT NULL CHECK (is_open IN (0, 1)),
    is_bridge_day    INTEGER NOT NULL CHECK (is_bridge_day IN (0, 1)),
    has_booking_data INTEGER NOT NULL CHECK (has_booking_data IN (0, 1))
);

CREATE TABLE dim_session (
    session_id   INTEGER PRIMARY KEY,
    session_name TEXT NOT NULL UNIQUE,
    opens_at     TEXT NOT NULL,
    closes_at    TEXT NOT NULL
);

CREATE TABLE dim_item (
    item_id       TEXT PRIMARY KEY,
    item_name     TEXT NOT NULL UNIQUE,
    session_id    INTEGER REFERENCES dim_session (session_id),
    diet          TEXT NOT NULL,
    serve_day     INTEGER,
    unit_cost_inr REAL NOT NULL CHECK (unit_cost_inr >= 0),
    portion_kg    REAL NOT NULL CHECK (portion_kg >= 0)
);

CREATE TABLE fact_booking (
    booking_id   TEXT PRIMARY KEY,
    service_date TEXT    NOT NULL REFERENCES dim_date (date),
    session_id   INTEGER NOT NULL REFERENCES dim_session (session_id),
    item_id      TEXT    NOT NULL REFERENCES dim_item (item_id),
    customer_id  TEXT    NOT NULL,
    channel      TEXT    NOT NULL CHECK (channel IN ('App', 'Counter')),
    booked_at    TEXT    NOT NULL,
    status       TEXT    NOT NULL
        CHECK (status IN ('Collected', 'No-show', 'Cancelled', 'Sold out')),
    collected_at TEXT
);

CREATE TABLE fact_production (
    service_date      TEXT    NOT NULL REFERENCES dim_date (date),
    session_id        INTEGER NOT NULL REFERENCES dim_session (session_id),
    item_id           TEXT    NOT NULL REFERENCES dim_item (item_id),
    portions_prepared INTEGER NOT NULL CHECK (portions_prepared >= 0),
    portions_served   INTEGER NOT NULL CHECK (portions_served BETWEEN 0 AND portions_prepared),
    PRIMARY KEY (service_date, session_id, item_id)
);

CREATE TABLE rejected_booking (
    booking_id   TEXT,
    service_date TEXT,
    session      TEXT,
    item_id      TEXT,
    customer_id  TEXT,
    channel      TEXT,
    booked_at    TEXT,
    status       TEXT,
    collected_at TEXT,
    reason       TEXT NOT NULL
);

-- One row per sitting, method and period. "Next week" rows have no actual yet.
CREATE TABLE fact_forecast (
    date       TEXT    NOT NULL REFERENCES dim_date (date),
    session_id INTEGER NOT NULL REFERENCES dim_session (session_id),
    period     TEXT    NOT NULL CHECK (period IN ('Validation', 'Test', 'Next week')),
    method     TEXT    NOT NULL,
    is_chosen  INTEGER NOT NULL CHECK (is_chosen IN (0, 1)),
    forecast   REAL    NOT NULL,
    actual     REAL,
    low        REAL,
    high       REAL,
    PRIMARY KEY (date, session_id, method)
);

CREATE TABLE fact_item_plan (
    plan_key    INTEGER PRIMARY KEY, -- yyyymmdd * 100 + line number, used by the Excel sheet
    date        TEXT    NOT NULL REFERENCES dim_date (date),
    session_id  INTEGER NOT NULL REFERENCES dim_session (session_id),
    item_id     TEXT    NOT NULL REFERENCES dim_item (item_id),
    forecast    REAL    NOT NULL,
    last_week   INTEGER NOT NULL,
    buffer      REAL    NOT NULL,
    recommended INTEGER NOT NULL
);

CREATE INDEX ix_booking_date_session ON fact_booking (service_date, session_id, status);
CREATE INDEX ix_booking_item ON fact_booking (item_id, service_date);
