"""One chat turn: work out the product, retrieve FAQs, ask Groq, and check the answer's citations."""
import os
import re
from dataclasses import dataclass, field

import requests
from dotenv import load_dotenv

from chatbot.knowledge import PRODUCTS, INCIDENT_URL

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Calibrated on tests/faq_cases.py: paraphrased FAQ questions score >= 0.725, off-topic questions <= 0.663.
MIN_SCORE = 0.69
TOP_K = 4
HISTORY_MESSAGES = 4

# Terms that only appear in one product's FAQs, so they identify the product on their own.
PRODUCT_TERMS = {
    "Claude": r"claude|cowork|go/sccm|sccm",
    "NotebookLM": r"notebook\s?lm",
    "Perplexity": r"perplexity|pro search",
}
PRODUCT_RE = {p: re.compile(rf"\b(?:{terms})\b", re.I) for p, terms in PRODUCT_TERMS.items()}
PRODUCT_NAME_RE = re.compile(r"\b(?:claude|notebook\s?lm|perplexity)\b", re.I)
FILLER = {"what", "about", "and", "for", "how", "the", "same", "also", "then", "with", "in", "on", "of",
          "to", "is", "it", "a", "an", "or", "too", "instead", "one"}
CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# Links, go/ links and email addresses in an answer must all come from the retrieved FAQs.
REFERENCE_RE = re.compile(r"https?://[^\s)\]>]+|\bgo/[\w-]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

SYSTEM_PROMPT = """You answer employee questions about access and login for Claude, NotebookLM and Perplexity.
Use only the numbered FAQ excerpts in the user's message. Do not use outside knowledge and do not guess.
Cite the excerpt behind every statement with its number in square brackets, for example [1].
Copy links, email addresses and go/ links exactly as they appear in the excerpts.
If the excerpts do not answer the question, reply with exactly: NOT_IN_FAQ
Keep answers short: one or two sentences, or a short numbered list for steps."""

UNAVAILABLE_TEXT = "I couldn't find an answer to that in the Claude, NotebookLM or Perplexity FAQs."
if INCIDENT_URL:
    UNAVAILABLE_TEXT += f" If you need help, [raise an incident in ServiceNow]({INCIDENT_URL})."
CLARIFY_TEXT = "Which platform is this about? The steps differ between Claude, NotebookLM and Perplexity."


class AssistantError(Exception):
    """A failure that is safe to show to the user as-is."""


@dataclass
class Reply:
    kind: str  # answer | clarify | prompt | unavailable | error
    text: str
    sources: list = field(default_factory=list)  # (citation number, Chunk)


def detect_products(text):
    return [p for p in PRODUCTS if PRODUCT_RE[p].search(text)]


def _strip_product_names(text):
    return " ".join(PRODUCT_NAME_RE.sub(" ", text).split())


def _is_bare_follow_up(text):
    """True for messages like "and for Perplexity?" that only switch product and carry no question."""
    words = re.findall(r"[a-z0-9/@.-]+", re.sub(r"'s\b", "", _strip_product_names(text).lower()))
    return not [w for w in words if w not in FILLER]


def _retrieve(index, query, products):
    per_product = max(2, TOP_K // len(products))
    hits = [hit for p in products for hit in index.search(query, [p], k=per_product)]
    return sorted(hits, key=lambda h: -h[1])[:TOP_K]


def ask_groq(messages):
    if not GROQ_API_KEY:
        raise AssistantError("The FAQ assistant isn't configured yet. Ask an administrator to add a Groq API key.")
    try:
        response = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": GROQ_MODEL, "messages": messages, "temperature": 0.1},
            timeout=30,
        )
    except requests.Timeout:
        raise AssistantError("The assistant took too long to respond. Please try again.") from None
    except requests.RequestException:
        raise AssistantError("Couldn't reach the assistant service. Check your connection and try again.") from None
    if response.status_code == 429:
        raise AssistantError("The assistant is getting too many requests right now. Wait a minute and try again.")
    if response.status_code in (401, 403):
        raise AssistantError("The assistant's API key was rejected. Ask an administrator to check it.")
    if response.status_code >= 500:
        raise AssistantError(f"The assistant service is having problems (HTTP {response.status_code}). Please try again.")
    if not response.ok:
        raise AssistantError(f"The assistant rejected the request (HTTP {response.status_code}). "
                             "Ask an administrator to check the Groq settings.")
    try:
        return response.json()["choices"][0]["message"].get("content") or ""
    except (ValueError, KeyError, IndexError, TypeError):
        raise AssistantError("The assistant sent back a response it couldn't read. Please try again.") from None


def _build_messages(question, hits, products, history):
    excerpts = "\n\n".join(
        f"[{n}] {chunk.product}, {chunk.faq_id}: {chunk.question}\n{chunk.answer}"
        for n, (chunk, _) in enumerate(hits, 1)
    )
    # Earlier answers carry citation numbers from earlier excerpt lists, which would confuse this turn.
    past = [{"role": m["role"], "content": CITATION_RE.sub("", m["text"])}
            for m in history[-HISTORY_MESSAGES:] if m.get("kind") in ("question", "answer")]
    prompt = f"The user is asking about: {', '.join(products)}.\n\nFAQ excerpts:\n{excerpts}\n\nQuestion: {question}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, *past, {"role": "user", "content": prompt}]


def _numbers(citation):
    return [int(n) for n in re.findall(r"\d+", citation)]


def check_answer(text, hits):
    """Keep only citations that point at a retrieved FAQ, and reject answers that cite nothing,
    say NOT_IN_FAQ, or contain a link that isn't in the retrieved FAQs."""
    if "NOT_IN_FAQ" in text:
        return None
    cited = sorted({n for group in CITATION_RE.findall(text) for n in _numbers(group) if 1 <= n <= len(hits)})
    if not cited:
        return None
    context = " ".join(f"{chunk.question} {chunk.answer}" for chunk, _ in hits)
    if any(ref.rstrip(".,;:") not in context for ref in REFERENCE_RE.findall(text)):
        return None

    def keep_valid(match):
        valid = [n for n in _numbers(match.group(1)) if n in cited]
        return f"[{', '.join(map(str, valid))}]" if valid else ""

    return Reply("answer", CITATION_RE.sub(keep_valid, text).strip(), [(n, hits[n - 1][0]) for n in cited])


def respond(index, message, convo):
    """Answer one user message. `convo` holds the session's product context, last question and the
    messages so far (not including this one)."""
    named = detect_products(message)
    if named:
        convo["products"] = named
    products = convo.get("products") or []
    if named and _is_bare_follow_up(message):
        if not convo.get("last_question"):
            return Reply("prompt", f"What would you like to know about {' and '.join(named)}?")
        question = f"{_strip_product_names(convo['last_question'])} {' '.join(products)}".strip()
    else:
        question = message
        convo["last_question"] = message

    hits = _retrieve(index, question, products or list(PRODUCTS))
    if not hits or hits[0][1] < MIN_SCORE:
        return Reply("unavailable", UNAVAILABLE_TEXT)
    if not products:
        return Reply("clarify", CLARIFY_TEXT)

    try:
        text = ask_groq(_build_messages(question, hits, products, convo.get("messages", [])))
    except AssistantError as e:
        return Reply("error", str(e))
    return check_answer(text, hits) or Reply("unavailable", UNAVAILABLE_TEXT)
