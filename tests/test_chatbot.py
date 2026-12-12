import re

import pytest
import requests

from chatbot import assistant
from chatbot.assistant import MIN_SCORE, TOP_K, check_answer, respond
from chatbot.knowledge import ACCESS_REQUEST_URL, INCIDENT_URL, build_index, load_chunks
from tests.faq_cases import AMBIGUOUS, OFF_TOPIC, PARAPHRASES, UNVERIFIED_TOPICS

CHUNKS = load_chunks()
EXCERPT_RE = re.compile(r"^\[(\d+)\] (\w+), (FAQ-\d+):", re.M)


@pytest.fixture(scope="module")
def index():
    return build_index()


@pytest.fixture
def groq(monkeypatch):
    """Stand-in for the Groq call: records each prompt and answers from excerpt [1]."""
    calls = []

    def fake(messages):
        calls.append(messages)
        return "Follow the steps in the FAQ [1]."

    monkeypatch.setattr(assistant, "ask_groq", fake)
    return calls


def excerpts(messages):
    """(product, faq_id) of each FAQ excerpt sent to Groq, in order."""
    return [(p, faq) for _, p, faq in EXCERPT_RE.findall(messages[-1]["content"])]


def new_convo():
    return {"messages": [], "products": [], "last_question": ""}


def chat(index, convo, text):
    reply = respond(index, text, convo)
    convo["messages"] += [{"role": "user", "kind": "question", "text": text, "sources": []},
                          {"role": "assistant", "kind": reply.kind, "text": reply.text, "sources": reply.sources}]
    return reply


# ---------- knowledge base ----------

def test_one_chunk_per_confirmed_faq():
    by_product = {p: sorted(c.faq_id for c in CHUNKS if c.product == p) for p in ("Claude", "NotebookLM", "Perplexity")}
    assert len(CHUNKS) == 42
    assert len(by_product["Claude"]) == 17
    assert len(by_product["NotebookLM"]) == 12
    assert len(by_product["Perplexity"]) == 13
    assert {"FAQ-006", "FAQ-010", "FAQ-016"}.isdisjoint(by_product["Claude"])


def test_answers_have_body_text_and_no_maintainer_markers():
    for c in CHUNKS:
        assert c.answer and c.question
        assert "[VERIFY]" not in c.answer + c.question
        assert not c.answer.startswith("Answer:")


def test_demo_service_desk_links_are_replaced_with_servicenow_links():
    by_key = {(c.product, c.faq_id): c.answer for c in CHUNKS}
    assert "servicedesk.demo.net" not in "\n".join(by_key.values())
    for product, ticket_faq, access_faq in [("Claude", "FAQ-017", "FAQ-015"), ("NotebookLM", "FAQ-010", "FAQ-009"),
                                            ("Perplexity", "FAQ-011", "FAQ-010")]:
        assert INCIDENT_URL in by_key[(product, ticket_faq)]
        assert ACCESS_REQUEST_URL in by_key[(product, access_faq)]


# ---------- retrieval ----------

@pytest.mark.parametrize("chunk", CHUNKS, ids=lambda c: f"{c.product}-{c.faq_id}")
def test_each_faq_question_retrieves_its_own_faq(index, chunk):
    hits = index.search(chunk.question, [chunk.product], k=TOP_K)
    assert chunk in [c for c, _ in hits]
    assert hits[0][1] >= MIN_SCORE


@pytest.mark.parametrize("product,faq_id,question", PARAPHRASES, ids=[f"{p}-{f}" for p, f, _ in PARAPHRASES])
def test_paraphrased_questions_reach_the_right_faq(index, product, faq_id, question):
    hits = index.search(question, [product], k=TOP_K)
    assert faq_id in [c.faq_id for c, _ in hits]
    assert index.search(question, k=1)[0][1] >= MIN_SCORE


@pytest.mark.parametrize("question", OFF_TOPIC)
def test_off_topic_questions_are_unavailable_without_calling_groq(index, groq, question):
    reply = respond(index, question, new_convo())
    assert reply.kind == "unavailable"
    assert INCIDENT_URL in reply.text
    assert groq == []


# ---------- conversation ----------

@pytest.mark.parametrize("question", AMBIGUOUS)
def test_question_without_a_product_asks_which_platform(index, groq, question):
    reply = respond(index, question, new_convo())
    assert reply.kind == "clarify"
    assert groq == []


def test_answering_the_clarification_answers_the_original_question(index, groq):
    convo = new_convo()
    assert chat(index, convo, "how do I log in?").kind == "clarify"
    reply = chat(index, convo, "Perplexity")
    assert reply.kind == "answer"
    sent = excerpts(groq[-1])
    assert {p for p, _ in sent} == {"Perplexity"}
    assert ("Perplexity", "FAQ-001") in sent


def test_follow_up_keeps_the_product_from_earlier_in_the_conversation(index, groq):
    convo = new_convo()
    chat(index, convo, "How do I log in to Claude?")
    reply = chat(index, convo, "how do I request access?")
    assert reply.kind == "answer"
    sent = excerpts(groq[-1])
    assert {p for p, _ in sent} == {"Claude"}
    assert ("Claude", "FAQ-015") in sent


def test_bare_follow_up_switches_product_for_the_same_question(index, groq):
    convo = new_convo()
    chat(index, convo, "How do I log in to Claude?")
    reply = chat(index, convo, "what about Perplexity?")
    assert reply.kind == "answer"
    sent = excerpts(groq[-1])
    assert {p for p, _ in sent} == {"Perplexity"}
    assert sent[0] == ("Perplexity", "FAQ-001")


def test_history_sent_to_groq_has_no_stale_citation_numbers(index, groq):
    convo = new_convo()
    chat(index, convo, "How do I log in to Claude?")
    chat(index, convo, "what about Perplexity?")
    history = groq[-1][1:-1]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert "[1]" not in history[1]["content"]


def test_question_naming_two_products_retrieves_both(index, groq):
    reply = respond(index, "how do I log in to claude and perplexity?", new_convo())
    assert reply.kind == "answer"
    sent = excerpts(groq[-1])
    assert ("Claude", "FAQ-001") in sent
    assert ("Perplexity", "FAQ-001") in sent


@pytest.mark.parametrize("question,product", [
    ("cowork is greyed out in the desktop app", "Claude"),
    ("why can't I use pro search", "Perplexity"),
])
def test_product_only_terms_identify_the_product(index, groq, question, product):
    reply = respond(index, question, new_convo())
    assert reply.kind == "answer"
    assert {p for p, _ in excerpts(groq[-1])} == {product}


@pytest.mark.parametrize("question", UNVERIFIED_TOPICS)
def test_unverified_faqs_are_never_sent_to_groq(index, groq, question):
    respond(index, question, new_convo())
    for messages in groq:
        assert not {("Claude", "FAQ-006"), ("Claude", "FAQ-010"), ("Claude", "FAQ-016")} & set(excerpts(messages))
        assert "[VERIFY]" not in messages[-1]["content"]


# ---------- answer checks ----------

@pytest.fixture
def hits():
    by_key = {(c.product, c.faq_id): c for c in CHUNKS}
    return [(by_key[("Claude", "FAQ-001")], 0.8), (by_key[("Claude", "FAQ-002")], 0.75)]


def test_citations_outside_the_retrieved_faqs_are_dropped(hits):
    reply = check_answer("Go to go/claude [1]. Then wait 48 hours [7].", hits)
    assert reply.text == "Go to go/claude [1]. Then wait 48 hours ."
    assert [(n, c.faq_id) for n, c in reply.sources] == [(1, "FAQ-001")]


def test_grouped_citations_are_accepted_and_filtered(hits):
    reply = check_answer("Use go/claude [1, 2] and wait [2, 9].", hits)
    assert reply.text == "Use go/claude [1, 2] and wait [2]."
    assert [n for n, _ in reply.sources] == [1, 2]


def test_naming_a_product_without_a_question_asks_what_they_need(index, groq):
    reply = respond(index, "Claude", new_convo())
    assert reply.kind == "prompt"
    assert "Claude" in reply.text
    assert groq == []


def test_answer_without_valid_citations_is_rejected(hits):
    assert check_answer("Go to go/claude.", hits) is None
    assert check_answer("Go to go/claude [3].", hits) is None


def test_not_in_faq_answer_is_rejected(hits):
    assert check_answer("NOT_IN_FAQ", hits) is None


def test_answer_with_a_link_not_in_the_faqs_is_rejected(hits):
    assert check_answer("Raise a ticket at https://example.com/ticket [1].", hits) is None
    assert check_answer(f"Raise a ticket at {INCIDENT_URL} [1].", hits).kind == "answer"


def test_answer_with_a_go_link_or_email_not_in_the_faqs_is_rejected(hits):
    assert check_answer("Open go/perplexity [1].", hits) is None
    assert check_answer("Email help@demo.net [1].", hits) is None
    assert check_answer("Open go/claude with your 521@demo.net email [1].", hits).kind == "answer"


@pytest.mark.parametrize("message", ["how?", "and?", "what's next"])
def test_filler_only_messages_do_not_repeat_the_last_answer(index, groq, message):
    convo = new_convo()
    chat(index, convo, "How do I log in to Claude?")
    calls = len(groq)
    reply = respond(index, message, convo)
    assert reply.kind == "unavailable"
    assert len(groq) == calls


def test_follow_up_with_apostrophe_is_recognised(index, groq):
    convo = new_convo()
    chat(index, convo, "How do I log in to Claude?")
    reply = chat(index, convo, "what's it for Perplexity?")
    assert reply.kind == "answer"
    assert excerpts(groq[-1])[0] == ("Perplexity", "FAQ-001")


def test_the_word_notebook_alone_does_not_switch_product():
    assert assistant.detect_products("my notebook laptop cannot open the login page") == []


# ---------- Groq failures ----------

class FakeResponse:
    def __init__(self, status):
        self.status_code = status
        self.ok = status < 400


@pytest.mark.parametrize("outcome,expected", [
    (requests.Timeout(), "took too long"),
    (requests.ConnectionError(), "Couldn't reach"),
    (FakeResponse(429), "too many requests"),
    (FakeResponse(401), "API key was rejected"),
    (FakeResponse(500), "HTTP 500"),
    (FakeResponse(400), "check the Groq settings"),
])
def test_groq_failures_become_readable_errors_without_secrets(index, monkeypatch, outcome, expected):
    monkeypatch.setattr(assistant, "GROQ_API_KEY", "gsk_secret_test_key")

    def post(*args, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(assistant.requests, "post", post)
    reply = respond(index, "How do I log in to Claude?", new_convo())
    assert reply.kind == "error"
    assert expected in reply.text
    assert "gsk_" not in reply.text


def test_unreadable_groq_response_becomes_an_error(index, monkeypatch):
    monkeypatch.setattr(assistant, "GROQ_API_KEY", "gsk_secret_test_key")

    class HtmlPage(FakeResponse):
        def json(self):
            raise requests.JSONDecodeError("Expecting value", "<html>", 0)

    monkeypatch.setattr(assistant.requests, "post", lambda *a, **k: HtmlPage(200))
    reply = respond(index, "How do I log in to Claude?", new_convo())
    assert reply.kind == "error"
    assert "couldn't read" in reply.text


def test_missing_api_key_is_reported(index, monkeypatch):
    monkeypatch.setattr(assistant, "GROQ_API_KEY", None)
    reply = respond(index, "How do I log in to Claude?", new_convo())
    assert reply.kind == "error"
    assert "isn't configured" in reply.text
