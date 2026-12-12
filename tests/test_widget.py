import pytest
import requests
from streamlit.testing.v1 import AppTest

from chatbot import widget
from chatbot.assistant import Reply
from chatbot.knowledge import INCIDENT_URL, load_chunks

CHUNK = load_chunks()[0]
ANSWER = Reply("answer", "Raise a ticket using [Create Incident](snow:incident) [1].", [(1, CHUNK)])


def app():
    from chatbot import render_chat
    render_chat()


@pytest.fixture
def replies(monkeypatch):
    """The widget's answers, in order. The FAQ search, the model and every HTTP request are replaced, so these
    tests can't reach Groq or ServiceNow."""
    asked, queue = [], []

    def respond(index, question, convo):
        asked.append(question)
        return queue.pop(0)

    def no_network(*args, **kwargs):
        raise AssertionError("widget tests must not make HTTP requests")

    monkeypatch.setattr(widget, "respond", respond)
    monkeypatch.setattr(widget, "build_index", lambda: None)
    monkeypatch.setattr(requests.Session, "request", no_network)
    widget._index.clear()
    yield queue, asked
    widget._index.clear()


def run(*messages):
    at = AppTest.from_function(app, default_timeout=30).run()
    for message in messages:
        at.chat_input(key="faq_chat_input").set_value(message).run()
    return at


def user_bubbles(at):
    return [m.value for m in at.markdown if m.value.startswith('<div class="faq-msg faq-user">')]


def test_blank_message_adds_nothing_and_the_privacy_notice_is_shown(replies):
    at = run("   ")
    assert user_bubbles(at) == []
    assert replies[1] == []
    assert any("Don't enter personal or confidential information." in m.value for m in at.markdown)


def test_user_message_is_searched_as_typed_but_shown_and_kept_redacted(replies):
    queue, asked = replies
    queue.append(ANSWER)
    at = run("  my 521 ID is armmeh1. How do I raise a ticket?  ")
    assert asked == ["my 521 ID is armmeh1. How do I raise a ticket?"]
    assert user_bubbles(at) == ['<div class="faq-msg faq-user">my [employee ID]. How do I raise a ticket?</div>']
    assert at.session_state[widget.STATE_KEY]["messages"][0]["text"] == "my [employee ID]. How do I raise a ticket?"


def test_answer_shows_the_real_servicenow_link_and_no_placeholder(replies):
    replies[0].append(ANSWER)
    at = run("How do I raise a ticket?")
    page = "\n".join(m.value for m in at.markdown)
    assert f"[Create Incident]({INCIDENT_URL})" in page
    assert "snow:" not in page


def test_try_again_resends_the_question_after_an_error(replies):
    queue, asked = replies
    queue += [Reply("error", "The assistant took too long to respond. Please try again."), ANSWER]
    at = run("How do I raise a ticket?")
    at.button(key="faq_retry").click().run()
    assert asked == ["How do I raise a ticket?"] * 2
    assert len(user_bubbles(at)) == 1
    assert [m["kind"] for m in at.session_state[widget.STATE_KEY]["messages"]] == ["question", "answer"]


def test_clear_chat_empties_the_conversation(replies):
    replies[0].append(ANSWER)
    at = run("How do I raise a ticket?")
    at.button(key="faq_clear").click().run()
    at.button(key="faq_confirm_yes").click().run()
    assert user_bubbles(at) == []
    assert any('class="faq-empty"' in m.value for m in at.markdown)
