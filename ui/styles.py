import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
.stApp{font-family:'Plus Jakarta Sans','Segoe UI',sans-serif;background:#f4f6f4}
[data-testid="stHeader"]{background:transparent}
.block-container{padding:1.2rem 2rem 3rem;max-width:1400px}
#MainMenu,footer{visibility:hidden}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"]{background:#033f3a}
[data-testid="stSidebar"] label p,[data-testid="stSidebar"] summary,
[data-testid="stSidebar"] summary p,[data-testid="stSidebar"] .stMarkdown{color:#d7ebe5}
.brand{display:flex;gap:.7rem;align-items:center;padding:.3rem .2rem 1.1rem}
.brand-logo{background:#c6f432;color:#033f3a;width:40px;height:40px;border-radius:10px;
            display:grid;place-items:center;font-size:1.3rem}
.brand b{color:#fff;font-size:1.15rem;display:block;line-height:1.1}
.brand span{color:#8fb8ae;font-size:.72rem}
[data-testid="stSidebar"] .stButton button{background:#c6f432;color:#033f3a;border:none;
            font-weight:700;border-radius:10px}
[data-testid="stSidebar"] hr{border-color:#0c5a4d}

/* ---------- radios: hide circle ---------- */
[data-testid="stRadio"] label>div:first-child{display:none}
/* sidebar nav */
[data-testid="stSidebar"] [data-testid="stRadio"] [role=radiogroup]{display:flex;flex-direction:column;gap:.3rem}
[data-testid="stSidebar"] [data-testid="stRadio"] label{padding:.65rem .9rem;border-radius:10px;width:100%;margin:0}
[data-testid="stSidebar"] [data-testid="stRadio"] label p{color:#cfe5de;font-weight:600;font-size:.95rem}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked){background:#0c5a4d}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) p{color:#c6f432}
/* period toggle (main area) */
[data-testid="stMain"] [data-testid="stRadio"] [role=radiogroup]{background:#edf0ee;padding:4px;border-radius:10px;display:inline-flex;gap:2px}
[data-testid="stMain"] [data-testid="stRadio"] label{padding:.25rem .85rem;border-radius:8px;margin:0}
[data-testid="stMain"] [data-testid="stRadio"] label:has(input:checked){background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.12)}

/* ---------- page header ---------- */
.topbar{display:flex;justify-content:space-between;align-items:center;margin-bottom:.8rem}
.crumb{color:#6b7f78;font-size:.85rem}.crumb b{color:#10231f}
.pill{background:#fff;border:1px solid #e3e8e5;border-radius:999px;padding:.25rem .8rem;font-size:.75rem;color:#4b635b}
.page-title{font-size:2rem;font-weight:800;color:#10231f;line-height:1.2}
.page-sub{color:#7a8c86;margin-bottom:1rem}

/* ---------- cards ---------- */
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stForm"]{background:#fff;border-radius:16px;
            border:1px solid #e8ece9 !important;box-shadow:0 1px 3px rgba(16,35,31,.04)}
.kpi{background:#fff;border:1px solid #e8ece9;border-radius:16px;padding:1rem 1.2rem;display:flex;
     justify-content:space-between;align-items:flex-start;box-shadow:0 1px 3px rgba(16,35,31,.04);margin-bottom:.9rem}
.kpi-l{color:#6b7f78;font-size:.82rem;font-weight:500}
.kpi-v{font-size:1.8rem;font-weight:800;color:#10231f;line-height:1.35}
.kpi-s{color:#8a9a94;font-size:.75rem}
.kpi-i{width:40px;height:40px;border-radius:10px;display:grid;place-items:center;font-size:1.1rem}
.qa-i{width:48px;height:48px;border-radius:12px;display:grid;place-items:center;font-size:1.35rem;margin:.4rem auto .5rem}
.card-t{font-weight:700;font-size:1.05rem;color:#10231f}
.card-s{color:#8a9a94;font-size:.8rem;margin-bottom:.3rem}
.stButton button{border-radius:10px;border:1px solid #e3e8e5;font-weight:600}
.stTabs [data-baseweb="tab"]{font-weight:600}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)
