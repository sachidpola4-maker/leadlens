"""SQLite storage for leads and their embedding vectors."""

import sqlite3

import numpy as np

from .cleaning import FIELDS, person_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL UNIQUE,     -- the database also refuses duplicates
    company     TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    industry    TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    embedding   BLOB NOT NULL             -- float32 vector stored as raw bytes
);

-- Small key/value table. Remembers which embedder produced the vectors.
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init(path: str) -> None:
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def insert_leads(conn, leads: list[dict], vectors: np.ndarray) -> None:
    conn.executemany(
        "INSERT INTO leads (name, email, company, title, industry, description, embedding)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(*[lead[f] for f in FIELDS], vector.tobytes()) for lead, vector in zip(leads, vectors)],
    )


def all_leads(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM leads ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def existing_emails(conn) -> set[str]:
    return {row["email"] for row in conn.execute("SELECT email FROM leads")}


def existing_people(conn) -> set[tuple[str, str]]:
    """(name, company) keys of saved leads that have a company."""
    rows = conn.execute("SELECT name, company FROM leads WHERE company != ''")
    return {person_key(row["name"], row["company"]) for row in rows}


def to_public(lead: dict) -> dict:
    """Drop the raw vector bytes before sending a lead to the browser."""
    return {key: value for key, value in lead.items() if key != "embedding"}


def vectors_of(leads: list[dict]) -> np.ndarray:
    if not leads:
        return np.zeros((0, 0), dtype=np.float32)
    return np.vstack([np.frombuffer(lead["embedding"], dtype=np.float32) for lead in leads])


def get_meta(conn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
