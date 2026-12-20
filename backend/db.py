"""SQLite storage for Kintore. One file, created on first run."""
import os
import sqlite3

from flask import g

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("KINTORE_DB") or os.path.join(HERE, "kintore.db")
PHOTO_DIR = os.getenv("KINTORE_PHOTOS") or os.path.join(HERE, "photos")

SCHEMA = """
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    muscle TEXT NOT NULL DEFAULT 'Other',
    equipment TEXT NOT NULL DEFAULT 'Other',
    kind TEXT NOT NULL DEFAULT 'weight',      -- weight | bodyweight | assisted | duration | distance
    rest_sec INTEGER NOT NULL DEFAULT 90,
    custom INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS routines (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS routine_exercises (
    id INTEGER PRIMARY KEY,
    routine_id INTEGER NOT NULL REFERENCES routines(id) ON DELETE CASCADE,
    exercise_id INTEGER NOT NULL REFERENCES exercises(id),
    position INTEGER NOT NULL,
    sets INTEGER NOT NULL DEFAULT 3,
    reps TEXT,                 -- target, e.g. "8-12"
    rest_sec INTEGER,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS workouts (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    routine_id INTEGER REFERENCES routines(id) ON DELETE SET NULL,
    started_at TEXT NOT NULL,  -- local time, YYYY-MM-DDTHH:MM
    ended_at TEXT NOT NULL,
    notes TEXT,
    source TEXT NOT NULL DEFAULT 'kintore'
);
CREATE INDEX IF NOT EXISTS workouts_started ON workouts(started_at);

CREATE TABLE IF NOT EXISTS workout_sets (
    id INTEGER PRIMARY KEY,
    workout_id INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    exercise_id INTEGER NOT NULL REFERENCES exercises(id),
    ex_position INTEGER NOT NULL,
    set_index INTEGER NOT NULL,
    set_type TEXT NOT NULL DEFAULT 'normal',   -- normal | warmup | drop | failure
    weight_kg REAL,
    reps INTEGER,
    rpe REAL,
    distance_km REAL,
    duration_sec INTEGER,
    exercise_notes TEXT
);
CREATE INDEX IF NOT EXISTS sets_exercise ON workout_sets(exercise_id);
CREATE INDEX IF NOT EXISTS sets_workout ON workout_sets(workout_id);

CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    weight_kg REAL,
    body_fat REAL,
    waist_cm REAL,
    chest_cm REAL,
    arm_cm REAL,
    thigh_cm REAL,
    neck_cm REAL,
    hips_cm REAL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    filename TEXT NOT NULL,
    pose TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect(path=None):
    conn = sqlite3.connect(path or DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    os.makedirs(PHOTO_DIR, exist_ok=True)
    conn = connect()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def rows(cursor):
    return [dict(r) for r in cursor.fetchall()]
