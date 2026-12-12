"""Incident retrieval, RAG suggestions and completion tracking.

This module is deliberately independent from the access-provisioning flow.
"""
from datetime import datetime
import re

import pandas as pd
import streamlit as st

from snow_connector import fetch_inquiry_help_incidents
from local_store import (
    get_incident_suggestion,
    save_incident_suggestion,
    get_incident_tracking,
    set_incident_completed,
)


@st.cache_data(ttl=300, show_spinner=False)
def _fetch_incidents_cached():
    rows = fetch_inquiry_help_incidents()
    normalized = []

    allowed_categories = {
        "inquiry",
        "inquiry / help",
        "inquiry/help"
    }

    allowed_platforms = {
        "claude",
        "perplexity",
        "notebooklm"
    }

    for row in rows:
        incident = _normalize_incident(row)

        category = _display(row.get("category", "")).strip().lower()
        platform = str(incident.get("platform", "")).strip().lower()

        # Filter category
        if category not in allowed_categories:
            continue

        # Filter supported platforms
        if platform not in allowed_platforms:
            continue

        normalized.append(incident)

    return normalized


def _display(value):
    if isinstance(value, dict):
        return value.get("display_value") or value.get("value") or ""
    return "" if value is None else str(value)


def _normalize_incident(row):
    short = _display(row.get("short_description", ""))
    description = _display(row.get("description", ""))
    platform_source = " ".join([
        short, description, _display(row.get("subcategory", "")),
        _display(row.get("business_service", "")), _display(row.get("cmdb_ci", ""))
    ])
    platform = "Unknown"
    for name in ("Claude", "Perplexity", "NotebookLM"):
        if re.search(rf"\b{re.escape(name)}\b", platform_source, re.I):
            platform = name
            break
    return {
        "sys_id": _display(row.get("sys_id", "")),
        "incident": _display(row.get("number", "")),
        "raised_by": _display(row.get("caller_id", "")),
        "priority": _display(row.get("priority", "")),
        "date": _display(row.get("sys_created_on", "")),
        "platform": platform,
        "short_description": short,
        "description": description,
        "category": _display(row.get("category", "")),
        "subcategory": _display(row.get("subcategory", "")),
        "state": _display(row.get("state", "")),
    }


def fetch_incidents(force_refresh=False):
    if force_refresh:
        _fetch_incidents_cached.clear()
    rows = _fetch_incidents_cached()
    frame = pd.DataFrame(rows)
    if frame.empty:
        return pd.DataFrame(columns=[
            "sys_id", "incident", "raised_by", "priority", "date", "platform",
            "short_description", "description", "category", "subcategory", "state"
        ])
    return frame


def _make_suggestion(incident):
    """Run the existing FAQ RAG assistant against one incident and return its grounded result."""
    from chatbot.assistant import respond
    from chatbot.knowledge import PRODUCTS, docs_fingerprint
    from chatbot.widget import _index

    platform = str(incident.get("platform", "Unknown"))
    question = (
        f"{platform if platform != 'Unknown' else ''} incident troubleshooting.\n"
        f"Incident: {incident.get('incident', '')}\n"
        f"Short description: {incident.get('short_description', '')}\n"
        f"Description: {incident.get('description', '')}"
    ).strip()
    # When the incident does not name a product, search all supported product FAQs.
    products = [platform] if platform in PRODUCTS else list(PRODUCTS)
    index = _index(docs_fingerprint())
    conversation = {"messages": [], "products": products, "last_question": ""}
    reply = respond(index, question, conversation)

    if reply.kind == "answer":
        suggestion = reply.text
        sources = [chunk.label for _, chunk in reply.sources]
    elif reply.kind == "error":
        raise RuntimeError(reply.text)
    else:
        suggestion = (
            "No directly applicable troubleshooting guidance was found in the current RAG knowledge documents. "
            "Review the incident description, verify the affected platform and user access, and continue the "
            "standard support investigation. Add the resolution to the knowledge documents if this is a new issue."
        )
        sources = []
    return suggestion, sources


def generate_missing_suggestions(incidents, progress_callback=None):
    """Generate suggestions only for incidents with no saved suggestion keyed by sys_id."""
    if incidents is None or incidents.empty:
        return 0, 0
    missing = []
    for _, row in incidents.iterrows():
        sys_id = str(row.get("sys_id", "")).strip()
        if sys_id and get_incident_suggestion(sys_id) is None:
            missing.append(row.to_dict())

    generated, failed = 0, 0
    total = len(missing)
    for position, incident in enumerate(missing, start=1):
        try:
            suggestion, sources = _make_suggestion(incident)
            save_incident_suggestion(
                incident["sys_id"], incident.get("incident", ""), suggestion, sources
            )
            generated += 1
        except Exception as exc:
            failed += 1
            # Errors are not saved as completed suggestions, so the user can retry later.
            st.warning(f"AI suggestion could not be generated for {incident.get('incident', 'incident')}: {exc}")
        if progress_callback:
            progress_callback(position, total)
    return generated, failed


def attach_incident_state(incidents):
    if incidents is None or incidents.empty:
        return incidents
    suggestions = []
    for _, row in incidents.iterrows():
        cached = get_incident_suggestion(row["sys_id"])
        suggestions.append(cached or {})
    incidents = incidents.copy()
    incidents["ai_suggestion"] = [x.get("suggestion", "Generating suggestion...") for x in suggestions]
    incidents["ai_sources"] = [", ".join(x.get("sources", [])) for x in suggestions]
    incidents["suggestion_generated_at"] = [x.get("generated_at", "") for x in suggestions]

    tracking = get_incident_tracking()
    if tracking.empty:
        incidents["completed"] = False
        incidents["completed_at"] = ""
    else:
        incidents = incidents.merge(tracking, on="sys_id", how="left")
        incidents["completed"] = incidents["is_completed"].fillna(0).astype(bool)
        incidents["completed_at"] = incidents["completed_at"].fillna("")
    if "completed" not in incidents:
        incidents["completed"] = False
    return incidents


def set_completed(sys_id, completed):
    set_incident_completed(sys_id, completed)


def incident_summary():
    """Dashboard summary; does not invoke RAG or generate suggestions."""
    incidents = fetch_incidents()
    if incidents.empty:
        return {"total": 0, "completed": 0, "open": 0}
    tracking = get_incident_tracking()
    completed_ids = set(
        tracking.loc[tracking["is_completed"].astype(bool), "sys_id"].astype(str)
    ) if not tracking.empty else set()
    completed = int(incidents["sys_id"].astype(str).isin(completed_ids).sum())
    return {"total": len(incidents), "completed": completed, "open": len(incidents) - completed}
