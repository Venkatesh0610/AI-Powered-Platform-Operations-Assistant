from io import BytesIO
import pandas as pd
import plotly.express as px
import streamlit as st

from ui.components import header, style_fig, PALETTE
from services.data_service import monthly


def _excel(df, monthly_tbl, pivot):
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, "Combined Records", index=False)
        df[df.source == "ServiceNow"].to_excel(w, "ServiceNow", index=False)
        df[df.source == "Manual"].to_excel(w, "Manual", index=False)
        monthly_tbl.to_excel(w, "Monthly Summary", index=False)
        df.groupby("platform").size().reset_index(name="total").to_excel(w, "Platform Summary", index=False)
        pivot.to_excel(w, "Business vs Platform")
    return buf.getvalue()


def render(df, all_df, status):
    header("📊 Reports", "Monthly operations, access analysis and exports.", status)
    if df.empty:
        st.info("No data for the current filters.")
        return

    m = monthly(df)
    mt = (m.groupby(["month", "platform", "request_type", "source"]).size()
          .reset_index(name="total_records").sort_values("month"))
    pivot = pd.pivot_table(df, index="business_function", columns="platform",
                           values="employee_email", aggfunc="count", fill_value=0)

    t1, t2, t3 = st.tabs(["Monthly", "Access analysis", "Business function"])
    with t1:
        if not m.empty:
            c = m.groupby(["month", "request_type"]).size().reset_index(name="records").sort_values("month")
            st.plotly_chart(style_fig(px.bar(c, x="month", y="records", color="request_type", barmode="group",
                                             text="records", color_discrete_sequence=PALETTE)), use_container_width=True)
        st.dataframe(mt, use_container_width=True, hide_index=True)
    with t2:
        a = df.groupby(["platform", "request_type"]).size().reset_index(name="records")
        st.plotly_chart(style_fig(px.bar(a, x="platform", y="records", color="request_type", barmode="group",
                                         text="records", color_discrete_sequence=PALETTE)), use_container_width=True)
    with t3:
        st.dataframe(pivot, use_container_width=True)

    st.divider()
    st.subheader("Download")
    d1, d2 = st.columns(2)
    # Excel is built only on demand, so normal page loads stay fast
    if d1.button("Prepare Excel report", use_container_width=True):
        st.session_state["xlsx"] = _excel(df, mt, pivot)
    if "xlsx" in st.session_state:
        d1.download_button("📥 Download Excel", st.session_state["xlsx"], "AI_Platform_Operations_Report.xlsx",
                           use_container_width=True)
    d2.download_button("📥 Download CSV", df.to_csv(index=False).encode("utf-8"),
                       "AI_Platform_Operations_Report.csv", "text/csv", use_container_width=True)
