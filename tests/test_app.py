"""Drives the Streamlit page headlessly with a scripted fake model (no network, no key)."""
import pytest
import pathlib

from streamlit.testing.v1 import AppTest

from tests.helpers import QUOTE, Script, call, say

TIMEOUT = 20
APP = str(pathlib.Path(__file__).resolve().parent.parent / "app.py")


def start(*steps):
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["llm"] = Script(*steps)
    at.run()
    assert not at.exception
    return at


def send(at, text):
    at.chat_input[0].set_value(text).run()
    assert not at.exception
    return at


def button(at, label):
    return next(b for b in at.button if b.label == label)


def texts(at):
    parts = [m.value for m in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning]
    return " ".join(parts)


def test_page_loads_with_examples_and_no_messages():
    at = start(say("hi"))
    assert at.title[0].value == "Motor Insurance Assistant"
    assert len(at.chat_message) == 0


def test_quote_conversation_shows_the_answer_and_tool_calls():
    at = send(start(call("get_quote", **QUOTE), say("Your premium is Rs 20355.")), "quote please")
    assert "20355" in texts(at)
    assert any("Tool calls" in e.label for e in at.expander)


def test_issue_policy_waits_for_confirm_and_then_creates_it():
    at = start(call("get_quote", **QUOTE), call("issue_policy", quote_id="Q-00001", customer_name="Asha Rao"),
               say("Policy POL-00001 is issued."))
    send(at, "quote and issue for Asha Rao")
    assert "wants to" in texts(at) and "issue a policy" in texts(at)
    assert at.chat_input[0].disabled
    button(at, "Confirm").click().run()
    assert not at.exception and "POL-00001" in texts(at)
    assert not at.chat_input[0].disabled


def test_cancel_means_no_policy():
    at = start(call("get_quote", **QUOTE), call("issue_policy", quote_id="Q-00001", customer_name="Asha Rao"),
               say("Okay, nothing was issued."))
    send(at, "quote and issue")
    button(at, "Cancel").click().run()
    assert "nothing was issued" in texts(at)
    shown = [e for e in at.expander if "Tool calls" in e.label]
    assert shown and any("declined" in str(j.value) for e_ in shown for j in e_.json)


def test_message_with_personal_identifiers_is_not_sent_to_the_model():
    llm = Script(say("should not be reached"))
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["llm"] = llm
    at.run()
    send(at, "my pan is ABCPE1234F, quote please")
    assert llm.i == 0
    assert "did not send it to the model" in texts(at) and "ABCPE1234F" not in texts(at)


def test_ungrounded_number_is_withheld_on_the_page():
    at = send(start(say("Your premium is only Rs 12,999!")), "how much?")
    assert "12,999" not in texts(at) and "not returned by any tool" in texts(at)


def test_session_limit_stops_the_model_calls(monkeypatch):
    monkeypatch.setenv("SESSION_LIMIT", "2")
    llm = Script(say("one"), say("two"), say("three"))
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["llm"] = llm
    at.run()
    for t in ("a", "b", "c"):
        send(at, t)
    assert llm.i == 2 and "allows 2 messages" in texts(at)


def test_model_failure_is_shown_and_the_chat_keeps_working():
    class Boom:
        i = 0

        def step(self, *a):
            Boom.i += 1
            if Boom.i == 1:
                raise TimeoutError("slow")
            from assistant.agent import Step
            return Step(text="back again")

    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.session_state["llm"] = Boom()
    at.run()
    send(at, "first")
    assert "model call failed (TimeoutError)" in texts(at)
    send(at, "second")
    assert "back again" in texts(at)


def test_no_key_and_no_fake_shows_instructions(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=TIMEOUT)
    at.run()
    assert not at.exception and "No Gemini key" in " ".join(i.value for i in at.info)
