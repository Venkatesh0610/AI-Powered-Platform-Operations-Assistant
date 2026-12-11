
import sqlite3
import json
import uuid
from pathlib import Path
from io import StringIO

import pandas as pd

DB_PATH = Path(__file__).parent / "operations.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


def initialize_database():
    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS report_cache (
                id INTEGER PRIMARY KEY,
                data TEXT NOT NULL,
                saved_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS manual_access (
                id TEXT PRIMARY KEY,
                employee_name TEXT NOT NULL,
                employee_email TEXT NOT NULL,
                business_function TEXT NOT NULL,
                platform TEXT NOT NULL,
                request_type TEXT NOT NULL,
                access_status TEXT NOT NULL,
                effective_date TEXT NOT NULL,
                justification TEXT,
                manager_name TEXT,
                source TEXT DEFAULT 'Manual',
                employee_521id TEXT,
                country TEXT
            )
        """)

        # Safe schema migration for databases created by earlier app versions.
        columns = {row[1] for row in conn.execute("PRAGMA table_info(manual_access)")}
        if "employee_521id" not in columns:
            conn.execute("ALTER TABLE manual_access ADD COLUMN employee_521id TEXT")
        if "country" not in columns:
            conn.execute("ALTER TABLE manual_access ADD COLUMN country TEXT")


def save_report_cache(df):
    """Persist the latest successfully fetched ServiceNow dataset."""

    payload = df.to_json(
        orient="records",
        date_format="iso"
    )

    with get_connection() as conn:
        conn.execute("DELETE FROM report_cache")

        conn.execute(
            "INSERT INTO report_cache (data) VALUES (?)",
            (payload,)
        )


def load_report_cache():
    """Load the last successful ServiceNow dataset."""

    with get_connection() as conn:
        row = conn.execute(
            "SELECT data FROM report_cache ORDER BY id DESC LIMIT 1"
        ).fetchone()

    if not row:
        return pd.DataFrame()

    return pd.read_json(
        StringIO(row[0]),
        orient="records"
    )


def add_manual_access(data):
    """Save a manager-provided access entry."""

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO manual_access (
                id,
                employee_name,
                employee_email,
                business_function,
                platform,
                request_type,
                access_status,
                effective_date,
                justification,
                manager_name,
                source,
                employee_521id,
                country
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(uuid.uuid4()),
            data["employee_name"],
            data["employee_email"],
            data["business_function"],
            data["platform"],
            data["request_type"],
            data["access_status"],
            data["effective_date"],
            data.get("justification", ""),
            data.get("manager_name", ""),
            "Manual",
            data.get("employee_521id", data.get("521id", "")),
            data.get("country", "")
        ))


def get_manual_access():
    """Retrieve all manually entered access records."""

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                id,
                employee_name,
                employee_email,
                business_function,
                platform,
                request_type,
                access_status,
                effective_date,
                justification,
                manager_name,
                source,
                employee_521id,
                country
            FROM manual_access
            ORDER BY effective_date DESC
        """).fetchall()

    columns = [
        "manual_id",
        "employee_name",
        "employee_email",
        "business_function",
        "platform",
        "request_type",
        "access_status",
        "effective_date",
        "justification",
        "manager_name",
        "source",
        "employee_521id",
        "country"
    ]

    return pd.DataFrame(rows, columns=columns)


def update_manual_access(record_id, data):
    """Update an existing manual access record by its stable ID."""
    with get_connection() as conn:
        cursor = conn.execute("""
            UPDATE manual_access
            SET employee_name = ?,
                employee_email = ?,
                business_function = ?,
                platform = ?,
                request_type = ?,
                access_status = ?,
                effective_date = ?,
                justification = ?,
                manager_name = ?,
                employee_521id = ?,
                country = ?
            WHERE id = ?
        """, (
            str(data.get("employee_name", "")).strip(),
            str(data.get("employee_email", "")).strip().lower(),
            str(data.get("business_function", "")).strip(),
            str(data.get("platform", "")).strip(),
            str(data.get("request_type", "")).strip(),
            str(data.get("access_status", "")).strip(),
            str(data.get("effective_date", "")).strip(),
            str(data.get("justification", "")).strip(),
            str(data.get("manager_name", "")).strip(),
            str(data.get("employee_521id", "")).strip(),
            str(data.get("country", "")).strip(),
            str(record_id),
        ))
        return cursor.rowcount > 0
