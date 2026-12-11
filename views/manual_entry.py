from datetime import date
from io import BytesIO
import pandas as pd
import streamlit as st

from ui.components import header
from local_store import add_manual_access, get_manual_access
from services.access_formatter import process_manager_message

FIELDS = ["employee_name", "employee_email", "employee_521id", "business_function", "country",
          "platform", "request_type", "access_status", "effective_date", "manager_name", "justification"]
REQUIRED = ["employee_name", "employee_email", "platform", "request_type"]
HEADER_MAP = {"name": "employee_name", "employee": "employee_name", "email": "employee_email",
              "function": "business_function", "department": "business_function",
              "ai_platform": "platform", "access_type": "request_type", "status": "access_status",
              "date": "effective_date", "manager": "manager_name", "business_justification": "justification",
              "521id": "employee_521id", "user_id": "employee_521id", "employee_id": "employee_521id"}
FUNCTIONS = ["Technology", "Finance", "HR", "Operations", "Other"]
PLATFORMS = ["Perplexity", "NotebookLM", "Claude"]
STATUSES = ["Completed", "Pending", "Rejected"]
IMPORT_STATUSES = STATUSES + ["Added", "Not Added"]


def _template():
    sample = pd.DataFrame([{
        "employee_name": "Jane Doe", "employee_email": "jane.doe@company.com",
        "employee_521id": "janedoe1", "business_function": "Technology", "country": "India",
        "platform": "Claude", "request_type": "Add Access",
        "access_status": "Added", "effective_date": date.today().isoformat(),
        "manager_name": "John Smith", "justification": "Project work"}])
    buf = BytesIO()
    sample.to_excel(buf, index=False)
    return buf.getvalue()


def _parse(file):
    raw = pd.read_excel(file, dtype=str).fillna("")
    raw.columns = [str(c).strip().lower().replace(" ", "_") for c in raw.columns]
    raw = raw.rename(columns=HEADER_MAP)
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        return None, None, missing
    for c in FIELDS:
        if c not in raw.columns:
            raw[c] = ""
        raw[c] = raw[c].astype(str).str.strip()
    raw["employee_email"] = raw["employee_email"].str.lower()
    raw["request_type"] = raw["request_type"].map(lambda v: "Remove Access" if "remove" in v.lower() else "Add Access")
    raw["access_status"] = raw["access_status"].str.title().where(lambda s: s.isin(IMPORT_STATUSES), "Added")
    raw["business_function"] = raw["business_function"].replace("", "Other")
    d = pd.to_datetime(raw["effective_date"], errors="coerce").dt.date
    raw["effective_date"] = d.fillna(date.today()).astype(str)
    raw["issue"] = ""
    raw.loc[raw["employee_name"] == "", "issue"] = "Missing name"
    raw.loc[~raw["employee_email"].str.contains(r"^[^@\s]+@[^@\s]+\.[^@\s]+$"), "issue"] = "Invalid email"
    raw.loc[raw["platform"] == "", "issue"] = "Missing platform"
    return raw[raw["issue"] == ""][FIELDS], raw[raw["issue"] != ""][FIELDS + ["issue"]], []


def _existing_keys():
    """Return both email- and 521-ID-based keys for duplicate detection."""
    m = get_manual_access()
    keys = set()
    if m.empty:
        return keys
    for _, row in m.iterrows():
        platform = str(row.get("platform", "")).strip().lower()
        request_type = str(row.get("request_type", "Add Access")).strip().lower()
        eff_date = str(row.get("effective_date", ""))[:10]
        email = str(row.get("employee_email", "")).strip().lower()
        employee_id = str(row.get("employee_521id", "")).strip().lower()
        if email:
            keys.add(("email", email, platform, request_type, eff_date))
        if employee_id:
            keys.add(("521id", employee_id, platform, request_type, eff_date))
    return keys


def _save_records(records):
    """Save validated manual rows, skipping existing employee/platform/date combinations."""
    existing = _existing_keys()
    saved_count = 0
    skipped_count = 0
    for rec in records:
        platform = str(rec.get("platform", "")).strip()
        eff_date = pd.to_datetime(rec.get("effective_date"), errors="coerce")
        if not platform or pd.isna(eff_date):
            raise ValueError("Every row must have a platform and valid enablement date.")
        date_text = eff_date.date().isoformat()
        email = str(rec.get("employee_email", "")).strip().lower()
        request_type = str(rec.get("request_type") or "Add Access")
        employee_id = str(rec.get("employee_521id", "")).strip()
        keys = []
        if email:
            keys.append(("email", email, platform.lower(), request_type.lower(), date_text))
        if employee_id:
            keys.append(("521id", employee_id.lower(), platform.lower(), request_type.lower(), date_text))
        if any(key in existing for key in keys):
            skipped_count += 1
            continue
        add_manual_access({
            "employee_name": str(rec.get("employee_name", "")).strip(),
            "employee_email": email,
            "employee_521id": str(rec.get("employee_521id", "")).strip(),
            "business_function": str(rec.get("business_function", "Other") or "Other"),
            "country": str(rec.get("country", "")),
            "platform": platform,
            "request_type": request_type,
            "access_status": str(rec.get("access_status", "Added")),
            "effective_date": date_text,
            "manager_name": str(rec.get("manager_name", "")),
            "justification": str(rec.get("justification", "Manual access entry")),
        })
        existing.update(keys)
        saved_count += 1
    return saved_count, skipped_count


def _render_ai_assisted_entry():
    st.markdown("#### AI-assisted employee details")
    st.caption(
        "Use this when a manager provides only partial employee information. "
        "AccessPrep AI extracts the details and retrieves missing fields from the ServiceNow Employee Master table."
    )
    manager_message = st.text_area(
        "Paste manager message or partial user details",
        height=150,
        placeholder=(
            "Please add Claude access for the following users:\n"
            "Arjun Mehta - arjun.mehta@demo.com\n"
            "Michael Brown - micbro1\n"
            "Enablement date: 11-Dec-2026"
        ),
        key="manual_ai_manager_message",
    )
    if st.button("✨ Extract details with AccessPrep AI", type="primary", use_container_width=True,
                 key="manual_ai_extract"):
        if not manager_message.strip():
            st.warning("Paste the manager's message or employee details first.")
        else:
            with st.spinner("AI is extracting employee references and looking up ServiceNow Employee Master..."):
                try:
                    st.session_state["manual_ai_results"] = process_manager_message(manager_message)
                    st.session_state["manual_ai_error"] = ""
                    st.session_state.pop("manual_ai_saved", None)
                except Exception as exc:
                    st.session_state["manual_ai_results"] = []
                    st.session_state["manual_ai_error"] = str(exc)

    if st.session_state.get("manual_ai_error"):
        st.error(st.session_state["manual_ai_error"])

    results = st.session_state.get("manual_ai_results", [])
    if not results:
        return

    result_df = pd.DataFrame(results)
    resolved = result_df[result_df["status"] == "Resolved"].copy()
    unresolved = result_df[result_df["status"] != "Resolved"].copy()

    st.markdown("**Employee master lookup results**")
    display_cols = [c for c in ["status", "username", "email", "521id", "business_function",
                                "country", "platform", "request_type", "provided_email",
                                "provided_521id", "name", "reason"] if c in result_df.columns]
    st.dataframe(result_df[display_cols], use_container_width=True, hide_index=True)
    c1, c2 = st.columns(2)
    c1.metric("Employees resolved", len(resolved))
    c2.metric("Needs review / not found", len(unresolved))

    if not unresolved.empty:
        st.warning(
            "Resolve all missing, duplicate, or conflicting employee records before saving. "
            "Check the email address or 521 ID against Employee Master and submit the corrected details."
        )
        return

    allowed_platforms = {"Claude", "Perplexity", "NotebookLM"}
    if resolved.empty:
        return
    invalid_platforms = resolved[~resolved["platform"].isin(allowed_platforms)]
    if not invalid_platforms.empty:
        st.warning("Mention a supported platform: Claude, Perplexity, or NotebookLM.")
        return

    review = resolved[["username", "email", "521id", "business_function", "country",
                       "platform", "request_type"]].copy()
    review = review.rename(columns={"username": "employee_name", "email": "employee_email",
                                    "521id": "employee_521id"})
    review["effective_date"] = date.today()
    review["access_status"] = "Not Added"
    review["manager_name"] = ""
    review["justification"] = "AI-assisted partial employee details"

    st.markdown("**Review enriched employee details before saving**")
    st.caption("Employee details come from Employee Master. Confirm the platform, enablement date, and whether access has actually been added.")
    edited = st.data_editor(
        review,
        key="manual_ai_review_editor",
        use_container_width=True,
        hide_index=True,
        num_rows="fixed",
        disabled=["employee_name", "employee_email", "employee_521id", "business_function",
                  "country", "request_type", "manager_name", "justification"],
        column_config={
            "platform": st.column_config.SelectboxColumn("Platform", options=PLATFORMS, required=True),
            "effective_date": st.column_config.DateColumn("Enablement date", format="DD-MMM-YYYY", required=True),
            "access_status": st.column_config.SelectboxColumn("Added status", options=["Added", "Not Added"], required=True),
        },
    )

    if st.button("💾 Save AI-prepared records to dashboard", type="primary", use_container_width=True,
                 key="manual_ai_save"):
        try:
            records = edited.rename(columns={"effective_date": "effective_date"}).to_dict("records")
            saved, skipped = _save_records(records)
            st.session_state["manual_ai_saved"] = (saved, skipped)
            st.rerun()
        except Exception as exc:
            st.error(f"Could not save records: {exc}")

    saved_result = st.session_state.get("manual_ai_saved")
    if saved_result:
        st.success(f"Saved {saved_result[0]} manual record(s); skipped {saved_result[1]} duplicate(s). Dashboard and reports are updated.")


def _normalise_upload_columns(raw):
    aliases = {
        "email": "employee_email", "email_id": "employee_email", "email_address": "employee_email",
        "user_email": "employee_email", "username": "employee_name", "name": "employee_name",
        "employee": "employee_name", "521id": "employee_521id", "521_id": "employee_521id",
        "521_ids": "employee_521id", "521_id_s": "employee_521id", "user_id": "employee_521id",
        "employee_id": "employee_521id", "employee_521_id": "employee_521id",
        "ai_platform": "platform", "access_type": "request_type",
        "status": "access_status", "function": "business_function", "department": "business_function"
    }
    raw = raw.copy()
    raw.columns = [str(c).strip().lower().replace(" ", "_").replace("-", "_") for c in raw.columns]
    return raw.rename(columns=aliases)


def _email_platform_pairs(raw, common_platform=""):
    """Read email and/or 521 ID from each row; retain duplicates for reporting."""
    import re
    email_re = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    id_re = re.compile(r"^[A-Za-z0-9_-]{1,50}$")
    data = _normalise_upload_columns(raw)
    pairs = []
    seen = set()
    duplicates = []
    email_cols = [c for c in data.columns if c in {"employee_email", "email", "email_id"}]
    id_cols = [c for c in data.columns if c in {"employee_521id", "521id", "user_id", "employee_id"}]
    platform_cols = [c for c in data.columns if c == "platform"]

    # Prefer row-wise matching so an email and its 521 ID stay associated.
    for _, row in data.iterrows():
        email = ""
        employee_id = ""
        for col in email_cols:
            candidate = str(row.get(col, "")).strip().lower()
            if email_re.fullmatch(candidate):
                email = candidate
                break
        for col in id_cols:
            candidate = str(row.get(col, "")).strip()
            if candidate and id_re.fullmatch(candidate):
                employee_id = candidate
                break
        # If email is embedded in another cell on the same row, still capture it.
        if not email:
            for value in row.astype(str).tolist():
                match = re.search(r"[^\s,;<>\"']+@[^\s,;<>\"']+\.[^\s,;<>\"']+", value)
                if match:
                    email = match.group(0).strip().lower()
                    break
        if not email and not employee_id:
            continue
        platform = str(row.get("platform", common_platform) or common_platform).strip()
        key = (email, employee_id.lower(), platform.lower())
        if key in seen:
            duplicates.append({"email": email, "521id": employee_id, "platform": platform,
                               "duplicate_reason": "Repeated in uploaded Excel"})
            continue
        seen.add(key)
        pairs.append((email, employee_id, platform))
    return pairs, duplicates


def _render_bulk_ai_results(results):
    result_df = pd.DataFrame(results)
    # Mark repeated employee/platform/request combinations in this upload and existing dashboard data.
    existing = _existing_keys()
    duplicate_flags = []
    seen_upload = set()
    for _, row in result_df.iterrows():
        email = str(row.get("email", "") or row.get("provided_email", "")).strip().lower()
        employee_id = str(row.get("521id", "") or row.get("provided_521id", "")).strip().lower()
        platform = str(row.get("platform", "")).strip().lower()
        request_type = str(row.get("request_type", "Add Access")).strip().lower()
        identity = (email or employee_id, platform, request_type)
        date_text = date.today().isoformat()
        keys = []
        if email: keys.append(("email", email, platform, request_type, date_text))
        if employee_id: keys.append(("521id", employee_id, platform, request_type, date_text))
        duplicate = identity in seen_upload or any(k in existing for k in keys)
        duplicate_flags.append(duplicate)
        if identity[0]: seen_upload.add(identity)
    result_df["duplicate"] = duplicate_flags
    result_df["duplicate_reason"] = ["Already present in this upload or dashboard" if flag else "" for flag in duplicate_flags]
    resolved = result_df[(result_df["status"] == "Resolved") & (~result_df["duplicate"])].copy()
    unresolved = result_df[(result_df["status"] != "Resolved") | (result_df["duplicate"])].copy()
    st.markdown("**AccessPrep AI — Employee Master lookup report**")
    display_cols = [c for c in ["status", "username", "email", "521id", "business_function", "country",
                                "platform", "request_type", "provided_email", "reason"] if c in result_df.columns]
    st.dataframe(result_df[display_cols], use_container_width=True, hide_index=True)
    c1, c2, c3 = st.columns(3)
    c1.metric("Ready to save", len(resolved)); c2.metric("Needs review / not found", int((result_df["status"] != "Resolved").sum()))
    c3.metric("Duplicates", int(result_df["duplicate"].sum()))
    if not unresolved.empty:
        st.warning("Unresolved employees and duplicate records are excluded from provisioning output and saving.")
        with st.expander("Rows requiring attention — including duplicates"):
            st.dataframe(unresolved, use_container_width=True, hide_index=True)
    if resolved.empty:
        return
    invalid = resolved[~resolved["platform"].isin(PLATFORMS)]
    if not invalid.empty:
        st.warning("Some rows have no supported platform. Upload a platform column or select a common platform.")
        return
    review = resolved[["username", "email", "521id", "business_function", "country", "platform", "request_type"]].copy()
    review = review.rename(columns={"username":"employee_name", "email":"employee_email", "521id":"employee_521id"})
    review["effective_date"] = date.today()
    review["access_status"] = "Not Added"
    st.markdown("**Review enriched records**")
    edited = st.data_editor(review, key="bulk_accessprep_review", use_container_width=True, hide_index=True,
        num_rows="fixed", disabled=["employee_name", "employee_email", "employee_521id", "business_function", "country", "request_type"],
        column_config={
            "platform": st.column_config.SelectboxColumn("Platform", options=PLATFORMS, required=True),
            "effective_date": st.column_config.DateColumn("Enablement date", format="DD-MMM-YYYY", required=True),
            "access_status": st.column_config.SelectboxColumn("Access status", options=["Added", "Not Added"], required=True),
        })
    # Provisioning file contract: exactly one column named userids.
    output = pd.DataFrame({"userids": edited["employee_521id"].astype(str).str.strip()})
    buf = BytesIO(); output.to_excel(buf, index=False)
    st.download_button("⬇️ Download provisioning Excel (userids)", buf.getvalue(),
                       "access_provisioning_userids.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)
    if st.button("💾 Save reviewed records to dashboard", type="primary", key="bulk_accessprep_save", use_container_width=True):
        try:
            saved, skipped = _save_records(edited.to_dict("records"))
            st.session_state["bulk_accessprep_saved"] = (saved, skipped)
            st.rerun()
        except Exception as exc:
            st.error(f"Could not save records: {exc}")
    if st.session_state.get("bulk_accessprep_saved"):
        saved, skipped = st.session_state["bulk_accessprep_saved"]
        st.success(f"Saved {saved} dashboard record(s); skipped {skipped} duplicate(s).")


def render(df, all_df, status):
    header("📥 Excel Upload + AI", "Upload employee access data in any supported layout. AccessPrep AI enriches incomplete files from ServiceNow Employee Master.")
    tab1, tab2, tab3 = st.tabs(["Excel upload + AccessPrep AI", "Single entry", "Manual records"])

    with tab1:
        st.download_button("⬇️ Download Excel template", _template(), "manual_access_template.xlsx")
        st.caption("Upload a complete access file, a file with partial employee details, or a spreadsheet containing only email addresses. Incomplete or inconsistent files are processed through AccessPrep AI.")
        up = st.file_uploader("Upload employee Excel file", type=["xlsx", "xls"], key="manual_excel_upload")
        if up:
            try:
                raw = pd.read_excel(up, dtype=str).fillna("")
                normalized = _normalise_upload_columns(raw)
                # Only fully populated employee-master rows use the quick import path.
                # Missing master attributes or inconsistent layouts route through AccessPrep AI.
                master_columns = ["employee_name", "employee_email", "employee_521id", "business_function", "country"]
                complete_master_data = all(c in normalized.columns for c in master_columns) and not any(
                    normalized[c].astype(str).str.strip().eq("").any() for c in master_columns
                )
                if all(c in normalized.columns for c in REQUIRED) and complete_master_data:
                    excel_buffer = BytesIO()
                    raw.to_excel(excel_buffer, index=False)
                    excel_buffer.seek(0)
                    good, bad, missing = _parse(excel_buffer)
                    if not missing and len(bad) == 0:
                        keys = _existing_keys()
                        is_dup = good.apply(lambda r: (r.employee_email, r.platform, r.request_type, r.effective_date) in keys, axis=1)
                        new = good[~is_dup]
                        a,b,c = st.columns(3); a.metric("Valid rows", len(new)); b.metric("Duplicates", int(is_dup.sum())); c.metric("Invalid rows", len(bad))
                        st.dataframe(new, use_container_width=True, hide_index=True)
                        if len(new) and st.button(f"Import {len(new)} complete records", type="primary", key="manual_excel_import"):
                            saved, skipped = _save_records(new.to_dict("records"))
                            st.success(f"Imported {saved}; skipped {skipped} duplicate record(s).")
                            st.rerun()
                    else:
                        st.info("The uploaded file has missing or invalid employee details. AccessPrep AI will enrich it using ServiceNow Employee Master.")
                        _process_bulk_upload(raw, normalized)
                else:
                    st.info("This file is incomplete or uses a different layout. AccessPrep AI will identify email addresses and retrieve employee master data from ServiceNow.")
                    _process_bulk_upload(raw, normalized)
            except Exception as exc:
                st.error(f"Could not read the uploaded Excel file: {exc}")

    with tab2:
        with st.form("manual_form", clear_on_submit=True):
            a, b = st.columns(2)
            name = a.text_input("Employee name")
            email = a.text_input("Employee email")
            func = a.selectbox("Business function", FUNCTIONS)
            plat = a.selectbox("AI platform", PLATFORMS)
            rtype = b.selectbox("Request type", ["Add Access", "Remove Access"])
            stat = b.selectbox("Operation status", STATUSES)
            eff = b.date_input("Effective date", value=date.today())
            mgr = b.text_input("Manager name")
            just = st.text_area("Business justification")
            if st.form_submit_button("Save record", use_container_width=True, type="primary"):
                if not name.strip() or "@" not in email:
                    st.error("Enter a name and a valid email.")
                else:
                    add_manual_access({"employee_name":name.strip(), "employee_email":email.strip().lower(),
                        "business_function":func, "platform":plat, "request_type":rtype, "access_status":stat,
                        "effective_date":eff.isoformat(), "manager_name":mgr.strip(), "justification":just.strip()})
                    st.success("Saved. The dashboard is updated."); st.rerun()

    with tab3:
        m = get_manual_access()
        st.dataframe(m, use_container_width=True, hide_index=True) if not m.empty else st.info("No manual records yet.")


def _process_bulk_upload(raw, normalized):
    import re
    # Use the platform column when available; otherwise ask for one platform for the whole batch.
    platform_values = []
    if "platform" in normalized.columns:
        platform_values = [str(v).strip() for v in normalized["platform"].dropna().unique() if str(v).strip()]
    platform_values = [{"claude":"Claude", "perplexity":"Perplexity", "notebooklm":"NotebookLM"}.get(re.sub(r"[^a-z]", "", v.lower()), v) for v in platform_values]
    if not platform_values:
        common_platform = st.selectbox("Select platform for all uploaded employees", PLATFORMS, key="bulk_upload_common_platform")
    elif len(platform_values) == 1:
        common_platform = platform_values[0]
    else:
        common_platform = ""
    pairs, input_duplicates = _email_platform_pairs(raw, common_platform)
    if not pairs:
        st.error("No employee identifiers were found. Include an email/email_id column and/or a 521id, employee_id, or user_id column.")
        return
    if input_duplicates:
        st.warning(f"Found {len(input_duplicates)} repeated row(s) in the uploaded Excel. These will be reported as duplicates and excluded from saving.")
        st.dataframe(pd.DataFrame(input_duplicates), use_container_width=True, hide_index=True)
    if len(platform_values) > 1:
        st.caption("Multiple platform values detected. Each row will be matched with its platform where available.")
    if st.button(f"🤖 Process {len(pairs)} employee email(s) with AccessPrep AI", type="primary", key="bulk_accessprep_process"):
        missing_platform = [email or employee_id for email, employee_id, platform in pairs if platform not in PLATFORMS]
        if missing_platform:
            st.error("A supported platform is missing for one or more rows. Add a platform column or choose one common platform.")
            return
        request_text = "Prepare Add Access requests for these employees. Use both identifiers when supplied; verify that email and 521 ID belong to the same Employee Master record. Use the specified platform for each employee.\n" + "\n".join(
            f"Add {platform} access for email: {email or 'not provided'}; 521 ID: {employee_id or 'not provided'}"
            for email, employee_id, platform in pairs)
        with st.spinner(f"AccessPrep AI is interpreting {len(pairs)} rows and retrieving Employee Master data from ServiceNow..."):
            try:
                bulk_results = process_manager_message(request_text)
                # Keep repeated rows from the uploaded workbook visible in the report.
                for duplicate in input_duplicates:
                    bulk_results.append({"status": "Duplicate", "provided_email": duplicate["email"],
                        "provided_521id": duplicate["521id"], "platform": duplicate["platform"],
                        "request_type": "Add Access", "reason": duplicate["duplicate_reason"]})
                st.session_state["bulk_accessprep_results"] = bulk_results
                st.session_state["bulk_accessprep_error"] = ""
                st.session_state.pop("bulk_accessprep_saved", None)
            except Exception as exc:
                st.session_state["bulk_accessprep_results"] = []
                st.session_state["bulk_accessprep_error"] = str(exc)
    if st.session_state.get("bulk_accessprep_error"):
        st.error(st.session_state["bulk_accessprep_error"])
    results = st.session_state.get("bulk_accessprep_results", [])
    if results:
        _render_bulk_ai_results(results)
