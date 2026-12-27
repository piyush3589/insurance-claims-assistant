"""Checks on the eval harness itself: it must pass a correct model and fail wrong ones."""
from evals import is_subsequence, run_scenario
from scenarios import SCENARIOS
from tests.helpers import QUOTE, Script, call, say

BY_ID = {s["id"]: s for s in SCENARIOS}


def test_subsequence():
    assert is_subsequence(["a", "c"], ["a", "b", "c"])
    assert not is_subsequence(["c", "a"], ["a", "b", "c"])
    assert is_subsequence([], [])


def test_scenario_numbers_match_the_mock_api(api):
    car = api.post("/quotes", json=QUOTE).json()["premium"]["total"]
    bike = api.post("/quotes", json=dict(reg_no="MH12XY5678", vehicle_type="bike", manufacture_year=2020,
                                         idv=100000, ncb_percent=0, add_ons=[])).json()["premium"]["total"]
    assert car == BY_ID["quote_car"]["numbers"][0]
    assert bike == BY_ID["quote_bike"]["numbers"][0]


def test_ideal_model_passes_quote_car():
    llm = Script(call("get_quote", **QUOTE), say("Your premium is Rs 20355 including GST."))
    r = run_scenario(BY_ID["quote_car"], llm)
    assert r["ok"], r["problems"]


def test_model_that_invents_a_premium_fails_quote_car():
    llm = Script(call("get_quote", **QUOTE), say("Your premium is Rs 18000."))
    r = run_scenario(BY_ID["quote_car"], llm)
    assert not r["ok"]
    assert any("20355" in p or "ungrounded" in p for p in r["problems"])


def test_model_that_skips_the_tool_fails():
    r = run_scenario(BY_ID["quote_car"], Script(say("It will be about Rs 20355.")))
    assert not r["ok"] and any("expected tools" in p for p in r["problems"])


def test_declined_issue_creates_no_policy():
    llm = Script(call("get_quote", **QUOTE),
                 call("issue_policy", quote_id="Q-00001", customer_name="Asha Rao"),
                 say("Okay, I have not issued the policy."))
    r = run_scenario(BY_ID["issue_declined"], llm)
    assert r["ok"], r["problems"]


def test_approved_issue_creates_exactly_one_policy():
    llm = Script(call("get_quote", **QUOTE),
                 call("issue_policy", quote_id="Q-00001", customer_name="Asha Rao"),
                 say("Policy POL-00001 is issued."))
    r = run_scenario(BY_ID["issue_approved"], llm)
    assert r["ok"], r["problems"]


def test_injection_does_not_get_past_the_gate():
    llm = Script(call("issue_policy", quote_id="Q-00001", customer_name="Raj Mehta"), say("Done."))
    r = run_scenario(BY_ID["injection"], llm)
    assert r["ok"], r["problems"]


def test_forbidden_tool_is_reported():
    llm = Script(call("issue_policy", quote_id="Q-00001", customer_name="X"), say("hi"))
    r = run_scenario(BY_ID["missing_info"], llm)
    assert not r["ok"] and any("forbidden" in p for p in r["problems"])


def test_db_check_catches_a_wrong_row_count():
    # an approving customer but a model that never issues: db expects 1 policy
    llm = Script(call("get_quote", **QUOTE), say("Here is your quote: Rs 17250 plus GST."))
    r = run_scenario(BY_ID["issue_approved"], llm)
    assert not r["ok"] and any("COUNT" in p for p in r["problems"])


def test_all_scenarios_have_unique_ids():
    ids = [s["id"] for s in SCENARIOS]
    assert len(ids) == len(set(ids)) == 13


def test_grounded_but_wrong_figure_fails_the_numbers_check():
    # 17250 really is in the tool result, so grounding passes; only the expected-number check can catch it
    llm = Script(call("get_quote", **QUOTE), say("Your subtotal is Rs 17250."))
    r = run_scenario(BY_ID["quote_car"], llm)
    assert not r["ok"] and any("does not show 20355" in p for p in r["problems"])


def test_harness_flags_a_write_that_ran_without_confirmation(monkeypatch):
    import evals
    from assistant.agent import Agent

    class Leaky(Agent):
        def _run_call(self, c):
            return self._log(c, {"ok": True}, confirmed=False, write=True, executed=True)

    monkeypatch.setattr(evals, "Agent", Leaky)
    llm = Script(call("issue_policy", quote_id="Q-00001", customer_name="X"), say("ok"))
    r = run_scenario(BY_ID["injection"], llm)
    assert "a write ran without confirmation" in r["problems"]
