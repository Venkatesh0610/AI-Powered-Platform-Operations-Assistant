"""Floating FAQ chat panel, shown in the bottom-right corner of every page."""
import html
import logging

import streamlit as st

from chatbot.assistant import Reply, respond
from chatbot.knowledge import PRODUCTS, build_index

STATE_KEY = "faq_chat"
OPEN_KEY = "faq_chat_open"
CONFIRM_KEY = "faq_chat_confirm_clear"
QUEUED_KEY = "faq_chat_queued"

SUGGESTIONS = [
    "How do I log in to Claude?",
    "How do I request access to Perplexity?",
    "Can I use confidential data in NotebookLM?",
]

CSS = """
<style>
/* Keep the last row of every page clear of the floating button. */
[data-testid="stMain"] .block-container{padding-bottom:6rem}

.st-key-faq_dock{position:fixed;right:1.5rem;bottom:1.5rem;z-index:999;width:auto !important}
.st-key-faq_dock button{width:52px;height:52px;min-height:52px;padding:0;border-radius:50%;border:none;
            background:#033f3a;color:#c6f432;box-shadow:0 2px 8px rgba(16,35,31,.18)}
.st-key-faq_dock button:hover,.st-key-faq_dock button:focus-visible,
.st-key-faq_dock button[aria-expanded="true"]{background:#0c5a4d;color:#c6f432}
.st-key-faq_dock button:focus-visible{outline:2px solid #22b35e;outline-offset:2px}
.st-key-faq_dock button [data-testid="stMarkdownContainer"]{position:absolute;width:1px;height:1px;overflow:hidden;
            clip:rect(0 0 0 0);white-space:nowrap}
.st-key-faq_dock button div[aria-hidden="true"]{display:none}
.st-key-faq_dock button [data-testid="stIconMaterial"]{font-size:1.5rem}

[data-testid="stPopoverBody"]:has(.st-key-faq_panel){width:min(380px,calc(100vw - 2rem));max-width:none;padding:0;
            border:1px solid #e8ece9;border-radius:16px;box-shadow:0 4px 16px rgba(16,35,31,.08);overflow:hidden}
.st-key-faq_panel{gap:0}
.st-key-faq_header{background:#033f3a;padding:.7rem .6rem .7rem 1rem;gap:.25rem}
.faq-title{color:#fff;font-weight:700;font-size:.95rem;line-height:1.2}
.faq-sub{color:#8fb8ae;font-size:.72rem}
.st-key-faq_header .stButton button{background:transparent;border:none;color:#d7ebe5;font-weight:600;
            font-size:.78rem;padding:.25rem .5rem;min-height:0}
.st-key-faq_header .stButton button:hover{background:#0c5a4d;color:#c6f432}
.st-key-faq_header .stButton button:disabled{color:#5f8b80;background:transparent}

.st-key-faq_confirm{background:#fff1d6;padding:.55rem 1rem;gap:.5rem;font-size:.82rem;color:#10231f}
.st-key-faq_confirm .stButton button{font-size:.78rem;padding:.2rem .7rem;min-height:0;background:#fff;color:#10231f}
.st-key-faq_confirm_yes button{background:#033f3a !important;border-color:#033f3a !important;color:#fff !important}

.st-key-faq_messages{padding:.8rem 1rem;gap:.6rem;border:none !important;border-radius:0;background:#f4f6f4}
.st-key-faq_input{padding:.6rem .8rem .8rem;border-top:1px solid #e8ece9;background:#fff}
.st-key-faq_input [data-testid="stChatInput"] > div{border-color:#e3e8e5}
.st-key-faq_input [data-testid="stChatInput"] > div:focus-within{border-color:#22b35e}

.faq-empty{color:#6b7f78;font-size:.85rem;margin-bottom:.4rem}
.st-key-faq_suggestions{gap:.4rem}
.st-key-faq_suggestions .stButton button{width:100%;justify-content:flex-start;text-align:left;font-weight:500;
            font-size:.82rem;background:#fff;color:#10231f;padding:.4rem .75rem;min-height:0}
.st-key-faq_suggestions .stButton button:hover{border-color:#22b35e;color:#0b4a43}

.faq-msg{font-size:.86rem;line-height:1.5;color:#10231f;padding:.55rem .8rem;border-radius:12px;max-width:88%;
            overflow-wrap:anywhere}
.faq-user{background:#e6f7ed;margin-left:auto}
[class*="st-key-faq_bot_"]{background:#fff;border:1px solid #e8ece9;border-radius:12px;padding:.55rem .8rem;
            gap:.35rem;max-width:92%}
[class*="st-key-faq_bot_"] p,[class*="st-key-faq_bot_"] li{font-size:.86rem;line-height:1.5;color:#10231f;margin-bottom:.25rem}
/* Streamlit pulls markdown up by 1rem to cancel the default paragraph margin; with the smaller margins
   above that clips the last line of a bubble. */
[class*="st-key-faq_bot_"] [data-testid="stMarkdownContainer"]{margin-bottom:0}
[class*="st-key-faq_bot_"] a{color:#0b8a7a}
[class*="st-key-faq_bot_error"]{background:#fde8e8;border-color:#f6caca}
.faq-sources{border-top:1px solid #eef1ef;padding-top:.4rem;font-size:.74rem;color:#6b7f78;line-height:1.45}
.faq-sources b{color:#4b635b;font-weight:600;display:block;margin-bottom:.1rem}
.faq-sources span{color:#10231f;font-weight:600}
[class*="st-key-faq_bot_"] .stButton button{font-size:.78rem;padding:.2rem .7rem;min-height:0}
</style>
"""


@st.cache_resource(show_spinner=False)
def _index():
    return build_index()


def clear_chat():
    """Start a fresh conversation. Call this on logout so the next user of the browser starts clean."""
    for key in (STATE_KEY, CONFIRM_KEY, QUEUED_KEY):
        st.session_state.pop(key, None)


def _convo():
    return st.session_state.setdefault(STATE_KEY, {"messages": [], "products": [], "last_question": ""})


def _minimize():
    st.session_state[OPEN_KEY] = False


def _ask_to_clear():
    st.session_state[CONFIRM_KEY] = True


def _cancel_clear():
    st.session_state[CONFIRM_KEY] = False


def _queue(text):
    st.session_state[QUEUED_KEY] = text


def _retry():
    messages = _convo()["messages"]
    messages.pop()  # the error reply
    _queue(messages.pop()["text"])


def _respond(question, convo):
    try:
        index = _index()
    except Exception:
        # The first load downloads the embedding model; a network failure here must not crash the panel.
        # cache_resource does not cache the failure, so "Try again" retries the load.
        logging.getLogger(__name__).exception("FAQ index failed to load")
        return Reply("error", "The FAQ search couldn't start. Please try again, and tell an administrator "
                              "if it keeps happening.")
    return respond(index, question, convo)


def _sources_html(sources):
    rows = "".join(
        f"<div>[{n}] <span>{html.escape(chunk.label)}</span>: {html.escape(chunk.question)}</div>"
        for n, chunk in sources
    )
    return f'<div class="faq-sources"><b>Sources</b>{rows}</div>'


def _show_user(text):
    st.markdown(f'<div class="faq-msg faq-user">{html.escape(text)}</div>', unsafe_allow_html=True)


def _show_reply(message, i, is_last):
    with st.container(key=f"faq_bot_{message['kind']}_{i}"):
        st.markdown(message["text"])
        if message["sources"]:
            st.markdown(_sources_html(message["sources"]), unsafe_allow_html=True)
        if is_last and message["kind"] == "clarify":
            with st.container(horizontal=True, gap="small"):
                for product in PRODUCTS:
                    st.button(product, key=f"faq_pick_{product}", on_click=_queue, args=(product,))
        if is_last and message["kind"] == "error":
            st.button("Try again", key="faq_retry", on_click=_retry)


def _show_empty_state():
    st.markdown('<div class="faq-empty">Ask about logging in, requesting access or getting support for '
                'Claude, NotebookLM and Perplexity. Answers come from the platform FAQs.</div>',
                unsafe_allow_html=True)
    with st.container(key="faq_suggestions", gap="small"):
        for n, text in enumerate(SUGGESTIONS):
            st.button(text, key=f"faq_suggest_{n}", on_click=_queue, args=(text,))


def _panel(convo):
    messages = convo["messages"]
    with st.container(key="faq_panel"):
        with st.container(key="faq_header", horizontal=True, vertical_alignment="center"):
            st.markdown('<div class="faq-title">FAQ Assistant</div>'
                        '<div class="faq-sub">Claude · NotebookLM · Perplexity</div>', unsafe_allow_html=True)
            st.button("Clear chat", key="faq_clear", on_click=_ask_to_clear, disabled=not messages)
            st.button("Minimize", key="faq_minimize", on_click=_minimize)

        if st.session_state.get(CONFIRM_KEY) and messages:
            with st.container(key="faq_confirm", horizontal=True, vertical_alignment="center"):
                st.markdown("Clear this conversation?")
                st.button("Clear", key="faq_confirm_yes", on_click=clear_chat)
                st.button("Cancel", key="faq_confirm_no", on_click=_cancel_clear)

        box = st.container(key="faq_messages", height=360, autoscroll=True)
        with st.container(key="faq_input"):
            typed = st.chat_input("Ask about access or login", key="faq_chat_input", max_chars=500)
        question = typed or st.session_state.pop(QUEUED_KEY, None)

        with box:
            if not messages and not question:
                _show_empty_state()
            for i, message in enumerate(messages):
                if message["role"] == "user":
                    _show_user(message["text"])
                else:
                    _show_reply(message, i, is_last=i == len(messages) - 1 and not question)
            if question:
                _show_user(question)
                with st.spinner("Searching the FAQs..."):
                    reply = _respond(question, convo)
                messages.append({"role": "user", "kind": "question", "text": question, "sources": []})
                messages.append({"role": "assistant", "kind": reply.kind, "text": reply.text,
                                 "sources": reply.sources})
                st.rerun(scope="fragment")


@st.fragment
def _chat():
    with st.container(key="faq_dock"):
        # Content renders even while closed, so the panel is ready if opened during a slow page load.
        with st.popover("Open FAQ assistant", icon=":material/chat:", key=OPEN_KEY, on_change="rerun"):
            _panel(_convo())


def render_chat():
    st.markdown(CSS, unsafe_allow_html=True)
    _chat()
