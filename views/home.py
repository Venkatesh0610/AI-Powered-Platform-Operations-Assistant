import pandas as pd
import plotly.express as px
import streamlit as st

from ui.components import header, kpi, card_title, icon_tile, style_fig, PALETTE
from services.data_service import refresh_live
from services.incident_service import incident_summary

FREQ = {"Daily": "D", "Weekly": "W", "Monthly": "M", "Yearly": "Y"}
TYPE_COLORS = {"Add Access": "#22b35e", "Remove Access": "#ef4444"}


def _go(page):
    st.session_state["page"] = page


def _refresh():
    try:
        refresh_live()
        st.session_state.pop("snow_error", None)
    except Exception as e:
        st.session_state["snow_error"] = str(e)


def _delta(df, mask):
    """% change: latest month vs the month before, for the rows in mask."""
    m = df[mask].dropna(subset=["report_date"])["report_date"].dt.to_period("M")
    if m.empty:
        return None
    cur = m.max()
    c, p = int((m == cur).sum()), int((m == cur - 1).sum())
    return None if p == 0 else (c - p) / p * 100


def render(df, all_df, status):
    header("Dashboard", "Welcome back. Here's your AI platform access overview.", status)

    # ---------- Quick actions ----------
    with st.container(border=True):
        card_title("Quick Actions")
        actions = [
            ("➕", "Single Entry", "lime", _go, ("📥 Excel Upload + AI",)),
            ("📤", "Excel Upload", "green", _go, ("📥 Excel Upload + AI",)),
            ("🔄", "Refresh Data", "blue", _refresh, ()),
            ("📊", "Monthly Report", "teal", _go, ("📊 Reports",)),
            ("🔎", "Search Records", "amber", _go, ("🔎 Records",)),
            ("📥", "Export Data", "red", _go, ("📊 Reports",)),
        ]
        for col, (icon, label, tint, fn, args) in zip(st.columns(6), actions):
            with col:
                icon_tile(icon, tint)
                st.button(label, key=f"qa_{label}", on_click=fn, args=args, use_container_width=True)
    st.write("")

    if df.empty:
        st.info("No access records for the current filters. Incident metrics are still shown below.")
        df = pd.DataFrame(columns=["is_added", "source", "report_date", "platform", "business_function",
                                   "access_status_current", "ritm_number", "employee_name", "employee_email",
                                   "request_type", "enablement_date", "removal_date"])

    # ---------- KPI cards: checkbox state is the source of truth ----------
    total = len(df)
    added_mask = df["is_added"].astype(bool) if "is_added" in df.columns else pd.Series(False, index=df.index)
    done = int(added_mask.sum())
    removed = total - done
    pending = removed
    try:
        inc = incident_summary()
    except Exception:
        inc = {"total": 0, "completed": 0, "open": 0}
    snow_record_count = int((df.get("source", pd.Series(index=df.index, dtype=str)) == "ServiceNow").sum())
    manual_record_count = int((df.get("source", pd.Series(index=df.index, dtype=str)) == "Manual").sum())
    cards = [
        dict(label="Total Access Records", value=f"{total:,}", icon="🗂️", tint="green", sub="ServiceNow + Manual"),
        dict(label="Completed / Users Added", value=f"{done:,}", icon="✅", tint="teal", sub="Checkbox selected"),
        dict(label="Removed / Not Added", value=f"{removed:,}", icon="➖", tint="red", sub="Checkbox not selected"),
        dict(label="Incident Raised", value=f"{inc['total']:,}", icon="🎫", tint="blue", sub="Inquiry / Help"),
        dict(label="Incidents Completed", value=f"{inc['completed']:,}", icon="✔️", tint="teal", sub="Marked completed"),
        dict(label="Open Incidents", value=f"{inc['open']:,}", icon="⏳", tint="amber", sub="Awaiting completion", good_up=False),
        dict(label="ServiceNow Records", value=f"{snow_record_count:,}", icon="🎟️", tint="slate", sub="Access requests"),
        dict(label="Manual Records", value=f"{manual_record_count:,}", icon="✍️", tint="violet", sub="Manager provided"),
    ]
    for row in (cards[:4], cards[4:]):
        for col, c in zip(st.columns(4), row):
            with col:
                kpi(**c)

    if df.empty:
        return

    # ---------- Overview + platform donut ----------
    left, right = st.columns([2, 1])
    with left, st.container(border=True):
        h1, h2 = st.columns([3, 2])
        with h1:
            card_title("Access Status Overview", "Completed / added vs removed based on checkbox state")
        with h2:
            gran = st.radio("Period", list(FREQ), index=2, horizontal=True, label_visibility="collapsed", key="gran")
        d = df.dropna(subset=["report_date"]).copy()
        if d.empty:
            st.info("No dated records.")
        else:
            d["period"] = d["report_date"].dt.to_period(FREQ[gran]).dt.start_time
            d["access_status_current"] = d["is_added"].map({True: "Completed / Added", False: "Removed"})
            t = d.groupby(["period", "access_status_current"]).size().reset_index(name="records").sort_values("period")
            f = px.area(t, x="period", y="records", color="access_status_current", line_shape="spline",
                        color_discrete_sequence=PALETTE)
            st.plotly_chart(style_fig(f), use_container_width=True)
    with right, st.container(border=True):
        card_title("Access by Platform", "Distribution across AI platforms")
        p = df.groupby("platform").size().reset_index(name="records")
        f = px.pie(p, names="platform", values="records", hole=0.62, color_discrete_sequence=PALETTE)
        st.plotly_chart(style_fig(f), use_container_width=True)

    # ---------- Function + status ----------
    a, b = st.columns(2)
    with a, st.container(border=True):
        card_title("By Business Function", "Records per department")
        g = df.groupby("business_function").size().reset_index(name="records").sort_values("records")
        f = px.bar(g, x="records", y="business_function", orientation="h", text="records", color_discrete_sequence=["#22b35e"])
        st.plotly_chart(style_fig(f, 300), use_container_width=True)
    with b, st.container(border=True):
        card_title("By Access Status", "Current checkbox state of every record")
        s = df.groupby("access_status_current").size().reset_index(name="records").sort_values("records")
        f = px.bar(s, x="records", y="access_status_current", orientation="h", text="records", color_discrete_sequence=["#0b4a43"])
        st.plotly_chart(style_fig(f, 300), use_container_width=True)

    # ---------- Tables ----------
    cols = ["source", "ritm_number", "employee_name", "employee_email", "platform",
            "business_function", "request_type", "access_status_current", "enablement_date",
            "removal_date", "report_date"]
    with st.container(border=True):
        card_title("Access Records", "Latest activity and open items")
        t1, t2 = st.tabs(["🕒 Recent activity", f"➖ Removed / Not Added ({pending})"])
        with t1:
            st.dataframe(df.sort_values("report_date", ascending=False)[cols].head(15),
                         use_container_width=True, hide_index=True)
        with t2:
            st.dataframe(df[~df["is_added"]].sort_values("report_date")[cols].head(50),
                         use_container_width=True, hide_index=True)
