from datetime import date
from io import BytesIO
import pandas as pd
import streamlit as st

from ui.components import header
from local_store import add_manual_access, get_manual_access
from services.access_formatter import process_manager_message


def _existing_keys():
    records = get_manual_access()
    if records.empty:
        return set()
    return set(zip(records["employee_email"], records["platform"],
                   records["request_type"], records["effective_date"].astype(str)))


def render(df, all_df, status):
    header("✨ AccessPrep AI",
           "Extract employee details, validate them against ServiceNow Employee Master, and prepare the provisioning file.")
    st.caption(
        "Paste a manager's message including the requested AI platform(s). "
        "AI extracts employees and platforms, then looks up employee details in ServiceNow. "
        "Review the enablement date and Added / Not Added status before saving dashboard records."
    )
    manager_message = st.text_area(
        "Paste user details / manager message",
        height=180,
        placeholder=(
            "Please add Claude access for Rahul Sharma (rahul.sharma@demo.com) "
            "and Priya Reddy (priya.reddy@demo.com). Enablement date: 10-Dec-2026."
        ),
        key="ai_access_manager_message"
    )
    if st.button("🤖 Extract and look up employees", type="primary",
                 key="ai_access_process", use_container_width=True):
        if not manager_message.strip():
            st.warning("Paste the manager's message first.")
        else:
            with st.spinner("Groq is extracting employees and platforms; ServiceNow is looking up the master data..."):
                try:
                    st.session_state["ai_access_results"] = process_manager_message(manager_message)
                    st.session_state["ai_access_error"] = ""
                    st.session_state.pop("ai_access_review", None)
                    st.session_state.pop("ai_access_saved", None)
                except Exception as exc:
                    st.session_state["ai_access_results"] = []
                    st.session_state["ai_access_error"] = str(exc)

    if st.session_state.get("ai_access_error"):
        st.error(st.session_state["ai_access_error"])

    results = st.session_state.get("ai_access_results", [])
    if results:
        result_df = pd.DataFrame(results)
        resolved = result_df[result_df["status"] == "Resolved"].copy()
        unresolved = result_df[result_df["status"] != "Resolved"].copy()

        st.markdown("**Employee lookup results**")
        display_cols = [
            c for c in ["status", "username", "email", "521id", "business_function",
                        "country", "platform", "request_type", "provided_email",
                        "provided_521id", "name", "reason"] if c in result_df.columns
        ]
        st.dataframe(result_df[display_cols], use_container_width=True, hide_index=True)

        c1, c2 = st.columns(2)
        c1.metric("Employees resolved", len(resolved))
        c2.metric("Needs review / not found", len(unresolved))

        if len(unresolved):
            st.warning(
                "Excel generation and dashboard saving are disabled until every employee "
                "is resolved and a supported platform is supplied."
            )
        elif not resolved.empty:
            allowed_platforms = {"Claude", "Perplexity", "NotebookLM"}
            invalid_platforms = resolved[~resolved["platform"].isin(allowed_platforms)]
            if not invalid_platforms.empty:
                st.error(
                    "A supported platform was not detected for every employee. "
                    "Mention Claude, Perplexity, or NotebookLM in the manager message."
                )
            else:
                review = resolved[["username", "email", "521id", "business_function",
                                   "country", "platform", "request_type"]].copy()
                review = review.rename(columns={"username": "employee_name",
                                                "email": "employee_email",
                                                "521id": "employee_521id"})
                review["enablement_date"] = date.today()
                review["access_status"] = "Not Added"
                st.markdown("**Review and update before saving**")
                st.caption(
                    "Set the actual enablement date and choose Added if access has been enabled. "
                    "Not Added is the safe default. Each employee-platform combination becomes "
                    "a separate manual dashboard record."
                )
                edited = st.data_editor(
                    review,
                    key="ai_access_review_editor",
                    use_container_width=True,
                    hide_index=True,
                    num_rows="fixed",
                    disabled=["employee_name", "employee_email", "employee_521id",
                              "business_function", "country", "request_type"],
                    column_config={
                        "platform": st.column_config.SelectboxColumn(
                            "Platform", options=["Claude", "Perplexity", "NotebookLM"], required=True
                        ),
                        "enablement_date": st.column_config.DateColumn(
                            "Enablement date", format="DD-MMM-YYYY", required=True
                        ),
                        "access_status": st.column_config.SelectboxColumn(
                            "Added status", options=["Added", "Not Added"], required=True
                        )
                    }
                )
                st.session_state["ai_access_review"] = edited

                if st.button("💾 Save manual records to dashboard", type="primary",
                             key="ai_access_save_manual", use_container_width=True):
                    existing = _existing_keys()
                    saved_count = 0
                    skipped_count = 0
                    for rec in edited.to_dict("records"):
                        platform = str(rec.get("platform", "")).strip()
                        eff_date = pd.to_datetime(rec.get("enablement_date"), errors="coerce")
                        if not platform or pd.isna(eff_date):
                            st.error("Every row must have a platform and a valid enablement date.")
                            break
                        date_text = eff_date.date().isoformat()
                        request_type = str(rec.get("request_type") or "Add Access")
                        key = (str(rec["employee_email"]).lower(), platform,
                               request_type, date_text)
                        if key in existing:
                            skipped_count += 1
                            continue
                        add_manual_access({
                            "employee_name": rec["employee_name"],
                            "employee_email": rec["employee_email"],
                            "employee_521id": rec["employee_521id"],
                            "business_function": rec["business_function"] or "Other",
                            "country": rec["country"],
                            "platform": platform,
                            "request_type": request_type,
                            "access_status": rec["access_status"],
                            "effective_date": date_text,
                            "manager_name": "",
                            "justification": "AI-extracted manager request"
                        })
                        existing.add(key)
                        saved_count += 1
                    st.session_state["ai_access_saved"] = (saved_count, skipped_count)
                    st.rerun()

                saved_result = st.session_state.get("ai_access_saved")
                if saved_result:
                    st.success(f"Saved {saved_result[0]} manual record(s) to the dashboard; skipped {saved_result[1]} duplicate(s).")

                # Keep the provisioning workbook format unchanged: one userids column.
                output = pd.DataFrame({
                    "userids": resolved["521id"].astype(str).drop_duplicates()
                })
                excel_buffer = BytesIO()
                with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
                    output.to_excel(writer, sheet_name="User IDs", index=False)
                excel_buffer.seek(0)
                st.success(
                    f"{len(output)} unique employee ID(s) validated against Employee Master. "
                    "The provisioning Excel remains a single-column userids file."
                )
                st.download_button(
                    "⬇️ Download provisioning Excel",
                    data=excel_buffer.getvalue(),
                    file_name="userids.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    use_container_width=True
                )
