"""Floating FAQ chat panel, shown in the bottom-right corner of every page."""
import html
import logging
import re

import streamlit as st

from chatbot.assistant import CITATION_RE, EMAIL_PATTERN, URL_PATTERN, Reply, redact, respond
from chatbot.knowledge import PRODUCTS, SNOW_LINKS, build_index, docs_fingerprint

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

/* Every colour in the panel is set explicitly: the app's theme file is not loaded, so Streamlit follows the
   OS light/dark setting and would otherwise draw dark inputs and buttons inside this white panel. */
[data-testid="stPopoverBody"]:has(.st-key-faq_panel){width:min(380px,calc(100vw - 2rem));max-width:none;padding:0;
            background:#fff;border:1px solid #dfe5e2;border-radius:16px;box-shadow:0 8px 24px rgba(16,35,31,.12);
            overflow:hidden}
.st-key-faq_panel{gap:0;background:#fff}
.st-key-faq_panel .stButton button{background:#fff;color:#10231f;border:1px solid #dfe5e2;border-radius:10px;
            font-size:.8rem;font-weight:600;padding:.3rem .75rem;min-height:0}
.st-key-faq_panel .stButton button:hover{border-color:#22b35e;color:#0b4a43;background:#f6fbf8}
.st-key-faq_panel .stButton button:focus-visible{outline:2px solid #22b35e;outline-offset:1px}

.st-key-faq_header{background:#033f3a;padding:.65rem .5rem .65rem 1rem;gap:.15rem}
.st-key-faq_header > [data-testid="stElementContainer"]:first-child{flex:1 1 auto}
.faq-title{color:#fff;font-weight:700;font-size:.95rem;line-height:1.25}
.faq-sub{color:#a9cbc2;font-size:.72rem}
.st-key-faq_header .stButton button{width:32px;height:32px;min-height:32px;padding:0;border:none;border-radius:8px;
            background:transparent;color:#d7ebe5}
.st-key-faq_header .stButton button [data-testid="stMarkdownContainer"]{position:absolute;width:1px;height:1px;
            overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.st-key-faq_header .stButton button [data-testid="stIconMaterial"]{font-size:1.2rem;margin:0}
.st-key-faq_header .stButton button:hover{background:#0c5a4d;color:#c6f432}
.st-key-faq_header .stButton button:focus-visible{outline:2px solid #c6f432;outline-offset:1px}
.st-key-faq_header .stButton button:disabled{background:transparent;color:#4f7d72;cursor:not-allowed}

.st-key-faq_confirm{background:#fff7e6;border-bottom:1px solid #f3e3bf;padding:.5rem 1rem;gap:.5rem}
.st-key-faq_confirm p{color:#10231f;font-size:.82rem;margin:0}
.st-key-faq_confirm_yes button{background:#033f3a !important;border-color:#033f3a !important}
.st-key-faq_confirm_yes button p{color:#fff}

/* Streamlit sizes the wrapper with flex-basis:360px and caps the popover at 70vh; shrink the messages to fit
   under that cap (header, input, notice and the clear-confirm row take about 14rem) so the input stays visible. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-faq_messages_"]),
[class*="st-key-faq_messages_"]{flex:0 0 max(64px,min(360px,calc(70vh - 14rem))) !important;
            height:max(64px,min(360px,calc(70vh - 14rem))) !important}
[class*="st-key-faq_messages_"]{padding:.9rem 1rem;gap:.65rem;
            border:none !important;border-radius:0;background:#fff}
/* While an answer loads, Streamlit keeps the previous run's trailing elements (suggestions, product buttons)
   on screen as faded "stale" elements; hide them so they can't be clicked mid-request. */
[class*="st-key-faq_messages_"] [data-stale="true"]{display:none}
[class*="st-key-faq_messages_"] [data-testid="stSpinner"],[class*="st-key-faq_messages_"] [data-testid="stSpinner"] p{color:#4b635b;font-size:.8rem}
.st-key-faq_input{padding:.65rem .8rem .8rem;border-top:1px solid #eef1ef;background:#fff}
.st-key-faq_input [data-testid="stChatInput"] > div{background:#fff;border:1px solid #d5ddd9;border-radius:12px}
.st-key-faq_input [data-testid="stChatInput"] > div div{background:transparent}
.st-key-faq_input [data-testid="stChatInput"] > div:focus-within{border-color:#22b35e;box-shadow:0 0 0 3px rgba(34,179,94,.15)}
.st-key-faq_input textarea{color:#10231f;caret-color:#10231f;font-size:.86rem}
.st-key-faq_input textarea::placeholder{color:#8a9a94}
.st-key-faq_input [data-testid="stChatInputSubmitButton"]{background:#033f3a;color:#c6f432;border-radius:8px}
.st-key-faq_input [data-testid="stChatInputSubmitButton"]:hover:not(:disabled){background:#0c5a4d}
.st-key-faq_input [data-testid="stChatInputSubmitButton"]:disabled{background:#edf0ee;color:#a3b0ab;cursor:not-allowed}
.faq-note{color:#5b6f68;font-size:.7rem;line-height:1.3;margin-top:.35rem}
.st-key-faq_input [data-testid="stMarkdownContainer"]{margin-bottom:0}

.faq-empty{color:#4b635b;font-size:.85rem;line-height:1.45;margin-bottom:.5rem}
.st-key-faq_suggestions{gap:.4rem}
.st-key-faq_suggestions .stButton button{font-weight:500;padding:.45rem .75rem}
.st-key-faq_suggestions .stButton button > div{justify-content:flex-start;text-align:left}

.faq-msg{font-size:.86rem;line-height:1.5;color:#10231f;padding:.55rem .8rem;border-radius:12px;max-width:88%;
            overflow-wrap:anywhere}
.faq-user{background:#e6f7ed;margin-left:auto}
[class*="st-key-faq_bot_"]{background:#f4f6f4;border:1px solid #eef1ef;border-radius:12px;padding:.6rem .8rem;
            gap:.4rem;max-width:92%}
[class*="st-key-faq_bot_"] p,[class*="st-key-faq_bot_"] li{font-size:.86rem;line-height:1.5;color:#10231f;margin-bottom:.25rem}
/* Streamlit pulls markdown up by 1rem to cancel the default paragraph margin; with the smaller margins
   above that clips the last line of a bot bubble and slides the next bubble under a user bubble. */
[class*="st-key-faq_messages_"] [data-testid="stMarkdownContainer"]{margin-bottom:0}
[class*="st-key-faq_bot_"] a{color:#0b7a6c}
/* Unverified URLs and email addresses are rendered as inline code so they don't become links; show them as text. */
[class*="st-key-faq_bot_"] code{background:none;color:inherit;font:inherit;padding:0;border:0;white-space:normal}
[class*="st-key-faq_bot_"] .stMarkdownBadge,.faq-sources .faq-cite{display:inline-block;margin-left:.15rem;
            padding:0 .32rem;border-radius:6px;background:#e1eae6 !important;color:#2f4a43 !important;
            font-size:.66rem !important;font-weight:600;line-height:1.4;vertical-align:.12em}
.faq-sources .faq-cite{margin:0 .25rem 0 0}
[class*="st-key-faq_bot_error"]{background:#fde8e8;border-color:#f6caca}
.faq-sources{border-top:1px solid #dfe5e2;padding-top:.4rem;font-size:.74rem;color:#5b6f68;line-height:1.45}
.faq-sources-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:.1rem}
.faq-sources b{color:#4b635b;font-weight:600}
.faq-sources span{color:#10231f;font-weight:600}
.faq-copy{background:transparent;border:none;border-radius:6px;padding:.05rem .4rem;color:#0b7a6c;
            font:inherit;font-weight:600;cursor:pointer}
.faq-copy:hover{background:#e1eae6}
.faq-copy:focus-visible{outline:2px solid #22b35e;outline-offset:1px}
</style>
"""

# Copies the plain-text answer kept in each Copy button's data-copy attribute. navigator.clipboard only exists
# on HTTPS and localhost and can be refused by browser policy, so those cases fall back to a hidden textarea.
COPY_JS = """<script>
if (!window.faqCopyReady) {
  window.faqCopyReady = true;
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest(".faq-copy");
    if (!button) return;
    var text = button.getAttribute("data-copy");
    var show = function (label) {
      button.textContent = label;
      setTimeout(function () { button.textContent = "Copy"; }, 1500);
    };
    var fallback = function () {
      var area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      button.parentNode.appendChild(area);
      area.select();
      show(document.execCommand("copy") ? "Copied" : "Copy failed");
      area.remove();
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { show("Copied"); }, fallback);
    } else {
      fallback();
    }
  });
}
</script>"""
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
# Only the ServiceNow catalog links were checked (both items are active). The other FAQ URLs and email addresses
# are demo placeholders, so answers show them as text rather than as links.
REFERENCE_TOKEN_RE = re.compile(rf"{LINK_RE.pattern}|{URL_PATTERN}|{EMAIL_PATTERN}")
# A citation on a line of its own becomes a separate paragraph under the answer, so it joins the line above.
CITATION_LINE_RE = re.compile(rf"\s*\n(?=[ \t]*(?:{CITATION_RE.pattern}[ \t]*)+$)", re.M)
# The same citation after each of several lines in a row is shown once, after the last of them.
REPEATED_CITATION_RE = re.compile(r"[ \t]*\[(\d+(?:\s*,\s*\d+)*)\](?=(?:[^\[]|\[(?!\d))*\[\1\])")


@st.cache_resource(show_spinner=False, max_entries=1)
def _index(fingerprint):
    """`fingerprint` is only the cache key: a changed FAQ document rebuilds the index on the next question."""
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
        index = _index(docs_fingerprint())
    except Exception:
        # The first load downloads the embedding model; a network failure here must not crash the panel.
        # cache_resource does not cache the failure, so "Try again" retries the load.
        logging.getLogger(__name__).exception("FAQ index failed to load")
        return Reply("error", "The FAQ search couldn't start. Please try again, and tell an administrator "
                              "if it keeps happening.")
    return respond(index, question, convo)


def _as_text(match):
    name, target = match.group(1), match.group(2)
    if name is None:  # a bare URL or email address
        ref = match.group().rstrip(".,;:")
        return f"`{ref}`{match.group()[len(ref):]}"
    if target in SNOW_LINKS:
        return f"[{name}]({SNOW_LINKS[target]})" if SNOW_LINKS[target] else name
    target = target.removeprefix("mailto:")
    return f"`{target}`" if name == target else f"{REFERENCE_TOKEN_RE.sub(_as_text, name)} (`{target}`)"


def _answer_markdown(text):
    text = REPEATED_CITATION_RE.sub("", CITATION_LINE_RE.sub(" ", text))
    return CITATION_RE.sub(r":gray-badge[\1]", REFERENCE_TOKEN_RE.sub(_as_text, text))


def _link_text(match):
    url = SNOW_LINKS.get(match[2], match[2])
    return f"{match[1]} ({url})" if url else match[1]


def _copy_text(message):
    text = LINK_RE.sub(_link_text, message["text"])
    sources = "\n".join(f"[{n}] {chunk.label}: {chunk.question}" for n, chunk in message["sources"])
    return f"{text}\n\nSources:\n{sources}"


def _sources_html(message):
    rows = "".join(
        f'<div><span class="faq-cite">{n}</span><span>{html.escape(chunk.label)}</span>: '
        f'{html.escape(chunk.question)}</div>'
        for n, chunk in message["sources"]
    )
    # A blank line would end the markdown HTML block mid-attribute, so newlines are kept as entities.
    copy_text = html.escape(_copy_text(message)).replace("\n", "&#10;")
    copy = f'<button type="button" class="faq-copy" aria-label="Copy answer" data-copy="{copy_text}">Copy</button>'
    return f'<div class="faq-sources"><div class="faq-sources-head"><b>Sources</b>{copy}</div>{rows}</div>'


def _show_user(text):
    st.markdown(f'<div class="faq-msg faq-user">{html.escape(text)}</div>', unsafe_allow_html=True)


def _show_reply(message, i, is_last):
    with st.container(key=f"faq_bot_{message['kind']}_{i}"):
        st.markdown(_answer_markdown(message["text"]))
        if message["sources"]:
            st.markdown(_sources_html(message), unsafe_allow_html=True)
        if is_last and message["kind"] == "clarify":
            with st.container(horizontal=True, gap="small"):
                for product in PRODUCTS:
                    st.button(product, key=f"faq_pick_{product}", on_click=_queue, args=(product,))
        if is_last and message["kind"] == "error":
            st.button("Try again", key="faq_retry", on_click=_retry)


def _show_empty_state():
    st.markdown('<div class="faq-empty">Ask about login, access or support for Claude, NotebookLM and '
                'Perplexity. Answers come from the platform FAQs.</div>', unsafe_allow_html=True)
    with st.container(key="faq_suggestions", gap="small"):
        for n, text in enumerate(SUGGESTIONS):
            st.button(text, key=f"faq_suggest_{n}", on_click=_queue, args=(text,), width="stretch")


def _panel(convo):
    messages = convo["messages"]
    with st.container(key="faq_panel"):
        with st.container(key="faq_header", horizontal=True, vertical_alignment="center"):
            st.markdown('<div class="faq-title">FAQ Assistant</div>'
                        '<div class="faq-sub">Claude · NotebookLM · Perplexity</div>', unsafe_allow_html=True)
            st.button("Clear chat", key="faq_clear", icon=":material/delete_sweep:", help="Clear chat",
                      on_click=_ask_to_clear, disabled=not messages)
            st.button("Minimize", key="faq_minimize", icon=":material/remove:", help="Minimize",
                      on_click=_minimize)

        if st.session_state.get(CONFIRM_KEY) and messages:
            with st.container(key="faq_confirm", horizontal=True, vertical_alignment="center"):
                st.markdown("Clear this conversation?")
                st.button("Clear", key="faq_confirm_yes", on_click=clear_chat)
                st.button("Cancel", key="faq_confirm_no", on_click=_cancel_clear)

        # autoscroll only follows new content while the user is already at the bottom. A new key per message
        # remounts the area, so a reply is always in view even if the user had scrolled up to reread.
        box = st.container(key=f"faq_messages_{len(messages)}", height=360, autoscroll=True)
        with st.container(key="faq_input"):
            typed = st.chat_input("Ask about access or login", key="faq_chat_input", max_chars=500)
            st.markdown('<div class="faq-note">Don\'t enter personal or confidential information.</div>',
                        unsafe_allow_html=True)
        st.html(COPY_JS, unsafe_allow_javascript=True)
        question = (typed or st.session_state.pop(QUEUED_KEY, None) or "").strip()

        with box:
            if not messages and not question:
                _show_empty_state()
            for i, message in enumerate(messages):
                if message["role"] == "user":
                    _show_user(message["text"])
                else:
                    _show_reply(message, i, is_last=i == len(messages) - 1 and not question)
            if question:
                _show_user(redact(question))
                with st.spinner("Searching the FAQs..."):
                    reply = _respond(question, convo)
                # Only the redacted text is kept, so personal data isn't shown again or sent with later questions.
                messages.append({"role": "user", "kind": "question", "text": redact(question), "sources": []})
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
