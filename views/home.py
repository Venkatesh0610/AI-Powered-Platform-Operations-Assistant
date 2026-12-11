import pandas as pd
import plotly.express as px
import streamlit as st

from ui.components import header, kpi, card_title, icon_tile, style_fig, PALETTE
from services.data_service import refresh_live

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
        st.info("No records for the current filters. Add data from **Excel Upload + AI** or refresh ServiceNow.")
        return

    # ---------- KPI cards ----------
    total, done = len(df), int(df["is_completed"].sum())
    pending = total - done
    rt = df["request_type"].str.lower()
    is_add, is_rem = rt.str.contains("add"), rt.str.contains("remove")
    allm = pd.Series(True, index=df.index)
    cards = [
        dict(label="Total Records", value=f"{total:,}", icon="🗂️", tint="green", delta=_delta(df, allm), sub="vs last month"),
        dict(label="Add Access", value=f"{int(is_add.sum()):,}", icon="➕", tint="lime", delta=_delta(df, is_add), sub="vs last month"),
        dict(label="Remove Access", value=f"{int(is_rem.sum()):,}", icon="➖", tint="red", delta=_delta(df, is_rem), sub="vs last month"),
        dict(label="Completed", value=f"{done:,}", icon="✅", tint="teal", delta=_delta(df, df["is_completed"]), sub="vs last month"),
        dict(label="Pending / Rejected", value=f"{pending:,}", icon="⏳", tint="amber", delta=_delta(df, ~df["is_completed"]), sub="needs attention", good_up=False),
        dict(label="Completion Rate", value=f"{done / total * 100:.0f}%", icon="📈", tint="blue", sub="of all records"),
        dict(label="ServiceNow Records", value=f"{int((df.source == 'ServiceNow').sum()):,}", icon="🎫", tint="slate", sub="from ITSM"),
        dict(label="Manual Records", value=f"{int((df.source == 'Manual').sum()):,}", icon="✍️", tint="violet", sub="manager provided"),
    ]
    for row in (cards[:4], cards[4:]):
        for col, c in zip(st.columns(4), row):
            with col:
                kpi(**c)

    # ---------- Overview + platform donut ----------
    left, right = st.columns([2, 1])
    with left, st.container(border=True):
        h1, h2 = st.columns([3, 2])
        with h1:
            card_title("Access Requests Overview", "Add vs remove activity over time")
        with h2:
            gran = st.radio("Period", list(FREQ), index=2, horizontal=True, label_visibility="collapsed", key="gran")
        d = df.dropna(subset=["report_date"]).copy()
        if d.empty:
            st.info("No dated records.")
        else:
            d["period"] = d["report_date"].dt.to_period(FREQ[gran]).dt.start_time
            t = d.groupby(["period", "request_type"]).size().reset_index(name="records").sort_values("period")
            f = px.area(t, x="period", y="records", color="request_type", line_shape="spline",
                        color_discrete_map=TYPE_COLORS, color_discrete_sequence=PALETTE)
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
        card_title("By Status", "Current state of every record")
        s = df.groupby("state").size().reset_index(name="records").sort_values("records")
        f = px.bar(s, x="records", y="state", orientation="h", text="records", color_discrete_sequence=["#0b4a43"])
        st.plotly_chart(style_fig(f, 300), use_container_width=True)

    # ---------- Tables ----------
    cols = ["source", "ritm_number", "employee_name", "employee_email", "platform",
            "business_function", "request_type", "state", "report_date"]
    with st.container(border=True):
        card_title("Access Records", "Latest activity and open items")
        t1, t2 = st.tabs(["🕒 Recent activity", f"⏳ Pending actions ({pending})"])
        with t1:
            st.dataframe(df.sort_values("report_date", ascending=False)[cols].head(15),
                         use_container_width=True, hide_index=True)
        with t2:
            st.dataframe(df[~df["is_completed"]].sort_values("report_date")[cols].head(50),
                         use_container_width=True, hide_index=True)
