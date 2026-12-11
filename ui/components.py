import pandas as pd
import streamlit as st

PALETTE = ["#22b35e", "#b6e53b", "#0b4a43", "#3b82f6", "#f59e0b", "#ef4444"]
TINTS = {  # (background, icon colour)
    "green": ("#e6f7ed", "#22b35e"), "lime": ("#f0fbd0", "#6aa10c"), "blue": ("#e8f0ff", "#3b82f6"),
    "amber": ("#fff1d6", "#f59e0b"), "red": ("#fde8e8", "#ef4444"), "slate": ("#eceff1", "#475569"),
    "teal": ("#dcf2ee", "#0b8a7a"), "violet": ("#f0e9ff", "#8b5cf6"),
}


def brand():
    st.markdown('<div class="brand"><div class="brand-logo">🤖</div><div><b>AI Platform</b>'
                '<span>Access Management</span></div></div>', unsafe_allow_html=True)


def header(title, subtitle="", status=""):
    st.markdown(
        f'<div class="topbar"><div class="crumb">Home &nbsp;›&nbsp; <b>{title}</b></div>'
        f'<div class="pill">● {status}</div></div>'
        f'<div class="page-title">{title}</div><div class="page-sub">{subtitle}</div>',
        unsafe_allow_html=True)


def card_title(title, sub=""):
    st.markdown(f'<div class="card-t">{title}</div><div class="card-s">{sub}</div>', unsafe_allow_html=True)


def icon_tile(icon, tint):
    bg, fg = TINTS[tint]
    st.markdown(f'<div class="qa-i" style="background:{bg};color:{fg}">{icon}</div>', unsafe_allow_html=True)


def kpi(label, value, icon="📊", tint="green", delta=None, sub="", good_up=True):
    bg, fg = TINTS[tint]
    d = ""
    if delta is not None:
        up = delta >= 0
        color = "#16a34a" if up == good_up else "#dc2626"
        d = f'<span style="color:{color};font-weight:700">{"▲" if up else "▼"} {abs(delta):.1f}%</span> '
    st.markdown(
        f'<div class="kpi"><div><div class="kpi-l">{label}</div><div class="kpi-v">{value}</div>'
        f'<div class="kpi-s">{d}{sub}&nbsp;</div></div>'
        f'<div class="kpi-i" style="background:{bg};color:{fg}">{icon}</div></div>',
        unsafe_allow_html=True)


def style_fig(fig, height=330):
    fig.update_layout(
        height=height, margin=dict(l=5, r=5, t=10, b=5), legend_title_text="",
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, Segoe UI, sans-serif", color="#4b635b"),
        legend=dict(orientation="h", y=-0.2),
    )
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(gridcolor="#eef1ef", griddash="dash", title=None)
    return fig


def sidebar_filters(df):
    """Filters shared by every page (collapsed by default to keep the sidebar clean)."""
    out = df
    with st.sidebar.expander("🔍 Filters", expanded=False):
        dates = df["report_date"].dropna()
        if not dates.empty:
            lo, hi = dates.min().date(), dates.max().date()
            sel = st.date_input("Reporting period", (lo, hi), min_value=lo, max_value=hi)
            if isinstance(sel, (tuple, list)) and len(sel) == 2:
                s, e = sel
                out = out[(out["report_date"] >= pd.Timestamp(s))
                          & (out["report_date"] < pd.Timestamp(e) + pd.Timedelta(days=1))]
        for col, label in [("platform", "AI Platform"), ("business_function", "Business Function"),
                           ("request_type", "Request Type"), ("source", "Data Source")]:
            opts = sorted(df[col].dropna().astype(str).unique())
            if opts:
                chosen = st.multiselect(label, opts, default=opts)
                out = out[out[col].isin(chosen)]
    return out
