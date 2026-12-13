"""Data loading + normalization. No UI code here."""
from datetime import datetime
import pandas as pd
import streamlit as st

from snow_connector import fetch_all_ai_requests
from local_store import (save_report_cache, load_report_cache, get_manual_access,
                          ensure_access_tracking, get_access_tracking)

COMPLETED = {"closed complete", "closed_complete", "completed", "complete"}
ALIASES = {
    "employee_name": ["requested_for", "name"],
    "employee_email": ["email", "user_email"],
    "platform": ["ai_platform"],
    "business_function": ["function", "department"],
    "request_type": ["access_type"],
    "created_on": ["sys_created_on", "opened_at"],
}
COLS = ["ritm_sys_id", "ritm_number", "request_number", "short_description", "state", "approval", "stage",
        "employee_name", "employee_email", "platform", "business_function", "request_type", "created_on"]
FILL_UNKNOWN = ["platform", "business_function", "request_type"]


def _text(v):
    if isinstance(v, dict):
        return v.get("display_value") or v.get("value") or ""
    return "" if v is None else str(v)


@st.cache_data(ttl=600, show_spinner=False)
def _snapshot():
    return load_report_cache()


def refresh_live():
    """Hit ServiceNow, save snapshot, clear cache."""
    df = pd.DataFrame(fetch_all_ai_requests())
    if not df.empty:
        save_report_cache(df)
    _snapshot.clear()
    st.session_state["last_refresh"] = datetime.now().strftime("%d %b %H:%M")
    return df


def load_snow():
    """Fast path: saved snapshot. Only calls ServiceNow if nothing is saved yet."""
    snap = _snapshot()
    if not snap.empty:
        last = st.session_state.get("last_refresh", "earlier session")
        return snap, f"Saved snapshot (live refresh: {last})"
    try:
        return refresh_live(), "Live ServiceNow"
    except Exception as e:
        st.session_state["snow_error"] = str(e)
        return pd.DataFrame(), "No ServiceNow data"


@st.cache_data(show_spinner=False)
def normalize(df):
    if df.empty:
        return pd.DataFrame(
            columns=COLS + [
                "source", "report_date", "is_completed", "opened_at"
            ]
        )

    df = df.copy()

    # Normalize standard fields
    for target, names in ALIASES.items():
        if target not in df.columns:
            src = next((n for n in names if n in df.columns), None)
            df[target] = df[src] if src else ""

    for c in COLS:
        if c not in df.columns:
            df[c] = ""

        df[c] = df[c].map(_text)

    # Make sure opened_at is available
    if "opened_at" not in df.columns:
        df["opened_at"] = ""

    df["opened_at"] = df["opened_at"].map(_text)

    df["source"] = "ServiceNow"

    df["request_completed"] = (
        df["state"].str.strip().str.lower().isin(COMPLETED)
    )

    # IMPORTANT:
    # Use opened_at for monthly reporting.
    # Fall back to sys_created_on when opened_at is unavailable.
    opened_date = df["opened_at"].replace("", pd.NA)

    reporting_date = opened_date.fillna(df["created_on"])

    df["report_date"] = pd.to_datetime(
        reporting_date,
        errors="coerce"
    )

    df["is_completed"] = df["request_completed"]

    return df

def prepare_manual():
    m = get_manual_access()
    if m.empty:
        return m
    m = m.copy()
    m["source"] = "Manual"
    m["ritm_number"] = m["request_number"] = ""
    m["short_description"] = "Manager-provided access"
    m["state"] = "Manual - " + m["access_status"].astype(str)
    m["approval"], m["stage"] = "Manager Provided", "Manual Entry"
    m["created_on"] = m["effective_date"]
    m["report_date"] = pd.to_datetime(m["effective_date"], errors="coerce")
    m["request_completed"] = m["access_status"].astype(str).str.strip().str.lower().isin({"completed", "added"})
    m["is_completed"] = m["request_completed"]
    return m


def load_all():
    snow, status = load_snow()
    frames = [f for f in (normalize(snow), prepare_manual()) if not f.empty]
    df = pd.concat(frames, ignore_index=True, sort=False) if frames else normalize(pd.DataFrame())
    df["report_date"] = pd.to_datetime(df["report_date"], errors="coerce")
    for c in FILL_UNKNOWN:
        df[c] = df[c].replace("", "Unknown").fillna("Unknown")

    # Stable key per request/manual row. Checkbox state is persisted independently of request state.
    def _record_key(row):
        if str(row.get("source", "")).lower() == "manual":
            return f"manual:{row.get('manual_id', '')}"
        sys_id = str(row.get("ritm_sys_id", "")).strip()
        if sys_id:
            return f"snow:{sys_id}"
        return "snow:{}|{}|{}|{}".format(
            row.get("ritm_number", ""), row.get("employee_email", ""),
            row.get("platform", ""), row.get("request_type", "")
        )

    df["record_key"] = df.apply(_record_key, axis=1)
    ensure_access_tracking(df)
    tracking = get_access_tracking()
    if not tracking.empty:
        df = df.merge(tracking, on="record_key", how="left")
    else:
        df["is_added"] = False
        df["enablement_date"] = ""
        df["removal_date"] = ""
    df["is_added"] = df["is_added"].fillna(0).astype(bool)
    df["is_completed"] = df["is_added"]
    df["access_status_current"] = df["is_added"].map({True: "Completed / Added", False: "Removed"})
    df["enablement_date"] = df.get("enablement_date", pd.Series(index=df.index, dtype=object)).fillna("")
    df["removal_date"] = df.get("removal_date", pd.Series(index=df.index, dtype=object)).fillna("")
    return df, status


def monthly(df):
    d = df.dropna(subset=["report_date"]).copy()
    d["month"] = d["report_date"].dt.to_period("M").astype(str)
    return d
