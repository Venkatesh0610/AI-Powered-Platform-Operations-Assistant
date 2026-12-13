from io import BytesIO
import pandas as pd
import plotly.express as px
import streamlit as st

from ui.components import header, style_fig, PALETTE, kpi
from services.data_service import monthly
from services.incident_service import fetch_incidents, attach_incident_state
from local_store import set_access_status


def _excel(df, monthly_tbl, function_platform, incident_df):
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, "Access Records", index=False)
        df[df.source == "ServiceNow"].to_excel(w, "ServiceNow", index=False)
        df[df.source == "Manual"].to_excel(w, "Manual", index=False)
        monthly_tbl.to_excel(w, "Monthly Summary", index=False)
        function_platform.to_excel(w, "Function Platform Status", index=False)
        if incident_df is not None and not incident_df.empty:
            incident_df.to_excel(w, "Incidents", index=False)
    return buf.getvalue()


def _incident_report():
    try:
        incidents = attach_incident_state(fetch_incidents())
        return incidents
    except Exception as exc:
        st.warning(f"Incident report could not be loaded: {exc}")
        return pd.DataFrame()


def render(df, all_df, status):
    header("📊 Reports", "Access status, business-function analysis, incident reporting and exports.", status)
    if df.empty:
        st.info("No access records are available for the selected filters. Incident reporting is still available.")

    if not df.empty:
        m = monthly(df)
        if "access_status_current" not in m.columns:
            m["access_status_current"] = m["is_added"].map({True: "Completed / Added", False: "Removed"})
        mt = (m.groupby(["month", "platform", "access_status_current", "source"]).size()
              .reset_index(name="total_records").sort_values("month"))
        function_platform = (df.groupby(["platform", "business_function"])
            .agg(completed=("is_added", "sum"), removed=("is_added", lambda values: int((~values.astype(bool)).sum())),
                 total=("record_key", "count"))
            .reset_index().sort_values(["platform", "business_function"]))
    else:
        m = pd.DataFrame()
        mt = pd.DataFrame(columns=["month", "platform", "access_status_current", "source", "total_records"])
        function_platform = pd.DataFrame(columns=["platform", "business_function", "completed", "removed", "total"])

    incidents = _incident_report()
    t1, t2, t3, t4, t5 = st.tabs([
        "Monthly", "Access analysis", "Business function", "Access tracking", "Incidents"
    ])
    with t1:
        if not m.empty:
            c = (m.groupby(["month", "access_status_current"]).size()
                 .reset_index(name="records").sort_values("month"))
            st.plotly_chart(style_fig(px.bar(c, x="month", y="records", color="access_status_current",
                barmode="group", text="records", color_discrete_sequence=PALETTE)), use_container_width=True)
        if not mt.empty:
            st.dataframe(mt, use_container_width=True, hide_index=True)
        else:
            st.info("No dated access records for this period.")

    with t2:
        if not df.empty:
            a = df.groupby(["platform", "access_status_current"]).size().reset_index(name="records")
            st.plotly_chart(style_fig(px.bar(a, x="platform", y="records", color="access_status_current",
                barmode="group", text="records", color_discrete_sequence=PALETTE)), use_container_width=True)

    
    with t3:
        st.subheader("Completed and removed users by platform and business function")

        if df.empty:
            st.info("No access records available for business-function analysis.")

        else:
            # Prepare the data using the latest checkbox status
            analysis_df = df.copy()
            analysis_df["is_added"] = analysis_df["is_added"].fillna(False).astype(bool)

            analysis_df["business_function"] = (
                analysis_df["business_function"]
                .fillna("Unknown")
                .replace("", "Unknown")
            )

            analysis_df["platform"] = (
                analysis_df["platform"]
                .fillna("Unknown")
                .replace("", "Unknown")
            )

            # ---------------------------------------
            # 1. Platform-level summary
            # ---------------------------------------
            platform_summary = (
                analysis_df.groupby("platform")
                .agg(
                    total=("record_key", "count"),
                    completed=("is_added", "sum"),
                    removed=("is_added", lambda x: (~x).sum())
                )
                .reset_index()
            )

            platform_summary["completion_pct"] = (
                platform_summary["completed"]
                / platform_summary["total"] * 100
            ).round(1)

            st.markdown("#### Platform summary")

            summary_cols = st.columns(len(platform_summary))

            for col, (_, row) in zip(
                summary_cols, platform_summary.iterrows()
            ):
                with col:
                    st.metric(
                        label=row["platform"],
                        value=f'{int(row["completed"])} / {int(row["total"])}',
                        delta=f'{row["completion_pct"]}% completed'
                    )
                    st.caption(
                        f'Removed: {int(row["removed"])}'
                    )

            # ---------------------------------------
            # 2. Business function breakdown
            # ---------------------------------------
            function_platform = (
                analysis_df.groupby(["platform", "business_function"])
                .agg(
                    total=("record_key", "count"),
                    completed=("is_added", "sum"),
                    removed=("is_added", lambda x: (~x).sum())
                )
                .reset_index()
            )

            function_platform["completion_pct"] = (
                function_platform["completed"]
                / function_platform["total"] * 100
            ).round(1)

            # Remove zero-total rows if present
            function_platform = function_platform[
                function_platform["total"] > 0
            ]

            # ---------------------------------------
            # 3. Main chart
            # ---------------------------------------
            chart_data = function_platform.melt(
                id_vars=["platform", "business_function"],
                value_vars=["completed", "removed"],
                var_name="access_status",
                value_name="users"
            )

            chart_data["access_status"] = chart_data[
                "access_status"
            ].map({
                "completed": "Completed / Added",
                "removed": "Removed"
            })

            st.markdown("#### Business function breakdown")

            fig = px.bar(
                chart_data,
                x="business_function",
                y="users",
                color="access_status",
                facet_col="platform",
                barmode="group",
                text="users",
                color_discrete_sequence=PALETTE,
                height=450,
                labels={
                    "business_function": "Business Function",
                    "users": "Number of Users",
                    "access_status": "Access Status"
                }
            )

            fig.update_layout(
                legend_title_text="Access Status",
                xaxis_title="Business Function",
                yaxis_title="Number of Users"
            )

            fig.update_traces(
                textposition="outside",
                cliponaxis=False
            )

            st.plotly_chart(
                style_fig(fig),
                use_container_width=True
            )

            # ---------------------------------------
            # 4. Detailed data in expandable section
            # ---------------------------------------
            with st.expander("Show detailed data", expanded=False):

                display_df = function_platform.rename(columns={
                    "platform": "Platform",
                    "business_function": "Business Function",
                    "total": "Total Users",
                    "completed": "Completed / Added",
                    "removed": "Removed",
                    "completion_pct": "Completion %"
                })

                st.dataframe(
                    display_df,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Completion %": st.column_config.NumberColumn(
                            format="%.1f%%"
                        )
                    }
                )

    with t4:
        st.subheader("Access status checklist")
        st.caption("Tick a user when access is enabled. Untick when access is removed. Each change immediately updates the saved status and the corresponding date.")
        if df.empty:
            st.info("No access records to track.")
        else:
            view_cols = ["record_key", "employee_name", "employee_email", "platform", "business_function",
                         "source", "is_added", "enablement_date", "removal_date"]
            tracking_view = df[view_cols].copy().set_index("record_key", drop=True)
            tracking_view = tracking_view.rename(columns={
                "employee_name": "Employee", "employee_email": "Email", "platform": "Platform",
                "business_function": "Business function", "source": "Source", "is_added": "Completed / Added",
                "enablement_date": "Enablement date", "removal_date": "Removal date"
            })
            edited = st.data_editor(
                tracking_view,
                key="access_status_editor",
                use_container_width=True,
                hide_index=True,
                num_rows="fixed",
                disabled=["Employee", "Email", "Platform", "Business function", "Source", "Enablement date", "Removal date"],
                column_config={
                    "Employee": st.column_config.TextColumn(width="medium"),
                    "Email": st.column_config.TextColumn(width="large"),
                    "Platform": st.column_config.TextColumn(width="small"),
                    "Business function": st.column_config.TextColumn(width="medium"),
                    "Source": st.column_config.TextColumn(width="small"),
                    "Completed / Added": st.column_config.CheckboxColumn("Completed / Added"),
                    "Enablement date": st.column_config.TextColumn(width="small"),
                    "Removal date": st.column_config.TextColumn(width="small"),
                },
            )
            original = tracking_view["Completed / Added"].astype(bool)
            changed = []
            for key, row in edited.iterrows():
                if key in original.index and bool(row["Completed / Added"]) != bool(original.loc[key]):
                    changed.append((key, bool(row["Completed / Added"])))
            if changed:
                for key, is_added in changed:
                    set_access_status(key, is_added)
                st.rerun()
            st.caption(f"Current checkbox totals — Completed / Added: {int(df['is_added'].sum())} | Removed: {int((~df['is_added'].astype(bool)).sum())}")

    with t5:
        st.subheader("Incident summary — Inquiry / Help")
        if incidents.empty:
            st.info("No Inquiry / Help incidents found, or ServiceNow is unavailable.")
        else:
            total = len(incidents)
            completed = int(incidents["completed"].sum())
            c1, c2, c3 = st.columns(3)
            with c1:
                kpi("Incidents Raised", f"{total:,}", "🎫", "blue")
            with c2:
                kpi("Completed", f"{completed:,}", "✅", "teal")
            with c3:
                kpi("Open", f"{total - completed:,}", "⏳", "amber")
            p1, p2 = st.columns(2)
            with p1:
                priority = incidents.groupby("priority").size().reset_index(name="incidents")
                st.plotly_chart(style_fig(px.bar(priority, x="priority", y="incidents", text="incidents",
                    color_discrete_sequence=PALETTE)), use_container_width=True)
            with p2:
                platform = incidents.groupby("platform").size().reset_index(name="incidents")
                st.plotly_chart(style_fig(px.bar(platform, x="platform", y="incidents", text="incidents",
                    color_discrete_sequence=PALETTE)), use_container_width=True)
            status_tbl = incidents.groupby(["platform", "completed"]).size().reset_index(name="incidents")
            status_tbl["status"] = status_tbl["completed"].map({True: "Completed", False: "Open"})
            st.dataframe(status_tbl[["platform", "status", "incidents"]], use_container_width=True, hide_index=True)
            st.dataframe(incidents[["incident", "raised_by", "priority", "date", "platform",
                                    "short_description", "completed", "ai_suggestion"]],
                         use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Download")
    d1, d2 = st.columns(2)
    if d1.button("Prepare Excel report", use_container_width=True):
        st.session_state["xlsx"] = _excel(df, mt, function_platform, incidents)
    if "xlsx" in st.session_state:
        d1.download_button("📥 Download Excel", st.session_state["xlsx"], "AI_Platform_Operations_Report.xlsx",
                           use_container_width=True)
    if not df.empty:
        d2.download_button("📥 Download CSV", df.to_csv(index=False).encode("utf-8"),
                           "AI_Platform_Operations_Report.csv", "text/csv", use_container_width=True)
