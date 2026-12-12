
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


        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_tracking (
                record_key TEXT PRIMARY KEY,
                is_added INTEGER NOT NULL DEFAULT 0,
                enablement_date TEXT,
                removal_date TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS incident_suggestions (
                sys_id TEXT PRIMARY KEY,
                incident_number TEXT,
                suggestion TEXT NOT NULL,
                sources TEXT,
                generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                generation_status TEXT DEFAULT 'generated'
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS incident_tracking (
                sys_id TEXT PRIMARY KEY,
                is_completed INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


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


def ensure_access_tracking(records):
    """Create initial checkbox state once; later user changes remain authoritative."""
    if records is None or records.empty:
        return
    with get_connection() as conn:
        for _, row in records.iterrows():
            key = str(row.get("record_key", "")).strip()
            if not key:
                continue
            source = str(row.get("source", "")).lower()
            request_type = str(row.get("request_type", "")).lower()
            if source == "manual":
                status = str(row.get("access_status", "")).strip().lower()
                if "remove" in request_type:
                    initial = status in {"added", "enabled", "active"}
                else:
                    initial = status in {"added", "completed", "enabled", "active"}
            else:
                request_done = bool(row.get("request_completed", False))
                initial = request_done and ("add" in request_type) and ("remove" not in request_type)
            conn.execute(
                """INSERT OR IGNORE INTO access_tracking
                   (record_key, is_added, enablement_date, removal_date)
                   VALUES (?, ?, ?, ?)""",
                (
                    key,
                    1 if initial else 0,
                    str(row.get("effective_date") or row.get("created_on") or "")[:10] if initial else None,
                    str(row.get("effective_date") or row.get("created_on") or "")[:10]
                    if (not initial and request_done_for_initial(row)) else None,
                ),
            )


def request_done_for_initial(row):
    """Whether an existing row represents an already removed user."""
    source = str(row.get("source", "")).lower()
    status = str(row.get("access_status", "")).strip().lower()
    request_type = str(row.get("request_type", "")).lower()
    if source == "manual" and status in {"removed", "not added", "disabled"}:
        return True
    return bool(row.get("request_completed", False)) and "remove" in request_type


def get_access_tracking():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT record_key, is_added, enablement_date, removal_date, updated_at FROM access_tracking"
        ).fetchall()
    return pd.DataFrame(rows, columns=[
        "record_key", "is_added", "enablement_date", "removal_date", "tracking_updated_at"
    ])


def set_access_status(record_key, is_added, changed_on=None):
    """Persist the latest state and refresh the date for the transition just performed."""
    from datetime import date
    changed_on = changed_on or date.today().isoformat()
    with get_connection() as conn:
        current = conn.execute(
            "SELECT is_added FROM access_tracking WHERE record_key = ?", (str(record_key),)
        ).fetchone()
        if current is None:
            conn.execute(
                "INSERT INTO access_tracking (record_key, is_added) VALUES (?, ?)",
                (str(record_key), 0),
            )
        if bool(is_added):
            conn.execute("""
                UPDATE access_tracking
                SET is_added = 1, enablement_date = ?, updated_at = CURRENT_TIMESTAMP
                WHERE record_key = ?
            """, (changed_on, str(record_key)))
        else:
            conn.execute("""
                UPDATE access_tracking
                SET is_added = 0, removal_date = ?, updated_at = CURRENT_TIMESTAMP
                WHERE record_key = ?
            """, (changed_on, str(record_key)))


def get_incident_suggestion(sys_id):
    with get_connection() as conn:
        row = conn.execute("""
            SELECT sys_id, incident_number, suggestion, sources, generated_at, generation_status
            FROM incident_suggestions WHERE sys_id = ?
        """, (str(sys_id),)).fetchone()
    if not row:
        return None
    return {
        "sys_id": row[0], "incident_number": row[1], "suggestion": row[2],
        "sources": json.loads(row[3] or "[]"), "generated_at": row[4],
        "generation_status": row[5]
    }


def save_incident_suggestion(sys_id, incident_number, suggestion, sources=None, status="generated"):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO incident_suggestions
                (sys_id, incident_number, suggestion, sources, generation_status)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(sys_id) DO UPDATE SET
                incident_number=excluded.incident_number,
                suggestion=excluded.suggestion,
                sources=excluded.sources,
                generation_status=excluded.generation_status,
                generated_at=CURRENT_TIMESTAMP
        """, (str(sys_id), str(incident_number or ""), str(suggestion),
              json.dumps(sources or []), str(status)))


def get_incident_tracking():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT sys_id, is_completed, completed_at, updated_at FROM incident_tracking
        """).fetchall()
    return pd.DataFrame(rows, columns=["sys_id", "is_completed", "completed_at", "updated_at"])


def set_incident_completed(sys_id, is_completed, changed_on=None):
    from datetime import date
    changed_on = changed_on or date.today().isoformat()
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO incident_tracking (sys_id, is_completed, completed_at)
            VALUES (?, ?, ?)
            ON CONFLICT(sys_id) DO UPDATE SET
                is_completed=excluded.is_completed,
                completed_at=CASE WHEN excluded.is_completed=1
                                  THEN excluded.completed_at
                                  ELSE NULL END,
                updated_at=CURRENT_TIMESTAMP
        """, (str(sys_id), 1 if is_completed else 0, changed_on if is_completed else None))
