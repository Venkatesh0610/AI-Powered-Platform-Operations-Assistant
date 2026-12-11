import pandas as pd
import streamlit as st

from ui.components import header
from local_store import get_manual_access, update_manual_access

SEARCH = [
    "employee_name", "employee_email", "employee_521id", "ritm_number",
    "request_number", "platform", "business_function"
]
SHOW = [
    "source", "ritm_number", "request_number", "employee_name", "employee_email",
    "employee_521id", "business_function", "country", "platform", "request_type",
    "access_status", "effective_date", "state", "approval", "report_date"
]
EDITABLE = [
    "employee_name", "employee_email", "employee_521id", "business_function",
    "country", "platform", "request_type", "access_status", "effective_date",
    "manager_name", "justification"
]


def _filter(frame, query):
    if frame.empty or not query.strip():
        return frame.copy()
    mask = pd.Series(False, index=frame.index)
    for col in SEARCH:
        if col in frame.columns:
            mask |= frame[col].astype(str).str.contains(
                query, case=False, na=False, regex=False
            )
    return frame[mask].copy()


def render(df, all_df, status):
    header("🔎 Records", "Search every access record.", status)
    q = st.text_input("Search by employee, email, RITM, platform or function")

    # Keep the consolidated view, but make only locally stored Manual records editable.
    visible = _filter(df, q)
    manual = visible[visible.get("source", pd.Series(index=visible.index, dtype=str)) == "Manual"].copy()
    snow = visible[visible.get("source", pd.Series(index=visible.index, dtype=str)) == "ServiceNow"].copy()

    st.caption(f"{len(visible)} records")
    if not snow.empty:
        st.subheader("ServiceNow records")
        st.caption("ServiceNow records are read-only here. Changes must be made in ServiceNow.")
        st.dataframe(
            snow[[c for c in SHOW if c in snow.columns]],
            use_container_width=True, hide_index=True
        )

    if not manual.empty:
        st.subheader("Manual records — editable")
        st.caption("Edit the cells below, then click Save changes. Updates are saved to the local SQLite dashboard database.")

        # Retrieve the authoritative manual rows, including editable fields and stable IDs.
        master_manual = get_manual_access()
        ids = set(manual["manual_id"].astype(str)) if "manual_id" in manual.columns else set()
        editable = master_manual[master_manual["manual_id"].astype(str).isin(ids)].copy()
        if not editable.empty:
            editable = editable.set_index("manual_id", drop=False)
            for col in ["employee_name", "employee_email", "employee_521id", "business_function",
                        "country", "platform", "request_type", "access_status", "effective_date",
                        "manager_name", "justification"]:
                if col not in editable.columns:
                    editable[col] = ""
            editable = editable[EDITABLE]
            editable["effective_date"] = pd.to_datetime(
                editable["effective_date"], errors="coerce"
            ).dt.date

            edited = st.data_editor(
                editable,
                key="records_manual_editor",
                use_container_width=True,
                hide_index=True,
                num_rows="fixed",
                column_config={
                    "employee_name": st.column_config.TextColumn("Employee name", required=True),
                    "employee_email": st.column_config.TextColumn("Email", required=True),
                    "employee_521id": st.column_config.TextColumn("521 ID"),
                    "business_function": st.column_config.TextColumn("Business function"),
                    "country": st.column_config.TextColumn("Country"),
                    "platform": st.column_config.SelectboxColumn(
                        "Platform", options=["Claude", "Perplexity", "NotebookLM"], required=True
                    ),
                    "request_type": st.column_config.SelectboxColumn(
                        "Request type", options=["Add Access", "Remove Access"], required=True
                    ),
                    "access_status": st.column_config.SelectboxColumn(
                        "Added status", options=["Added", "Not Added", "Completed", "Pending", "Rejected"], required=True
                    ),
                    "effective_date": st.column_config.DateColumn("Enablement date", format="DD-MMM-YYYY", required=True),
                    "manager_name": st.column_config.TextColumn("Manager"),
                    "justification": st.column_config.TextColumn("Justification", width="large"),
                },
            )

            if st.button("💾 Save changes", type="primary", key="save_edited_manual_records"):
                invalid = edited[
                    edited["employee_name"].astype(str).str.strip().eq("")
                    | ~edited["employee_email"].astype(str).str.contains(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", regex=True, na=False)
                    | edited["platform"].astype(str).str.strip().eq("")
                ]
                if not invalid.empty:
                    st.error("Please provide a valid employee name, email, and platform for every edited row.")
                else:
                    saved = 0
                    for record_id, row in edited.iterrows():
                        data = row.to_dict()
                        effective_date = data.get("effective_date")
                        if pd.isna(effective_date):
                            st.error(f"Missing enablement date for {data.get('employee_name', 'employee')}.")
                            break
                        data["effective_date"] = pd.Timestamp(effective_date).date().isoformat()
                        if update_manual_access(record_id, data):
                            saved += 1
                    st.success(f"Saved updates for {saved} manual record(s).")
                    st.rerun()
        else:
            st.info("No manual records match your search.")

    if visible.empty:
        st.info("No records match your search.")
