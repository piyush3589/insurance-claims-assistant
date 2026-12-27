import pytest

from assistant.tools import TOOLS, parse_args
from tests.helpers import QUOTE


def run(api, name, **args):
    a, err = parse_args(TOOLS[name], args)
    assert err is None, err
    return TOOLS[name].run(api, a)


def test_quote_matches_hand_calculation(api):
    r = run(api, "get_quote", **QUOTE)
    assert r["ok"] and r["data"]["premium"]["total"] == 20355 and r["data"]["quote_id"]


def test_lookup_known_and_unknown_vehicle(api):
    assert run(api, "lookup_vehicle", reg_no="MH04AB1234")["data"]["make"] == "Maruti"
    r = run(api, "lookup_vehicle", reg_no="MH99ZZ9999")
    assert r == {"ok": False, "status": 404, "error": r["error"]}


def test_issue_policy_then_claim_then_early_renewal_rejected(api):
    qid = run(api, "get_quote", **QUOTE)["data"]["quote_id"]
    pol = run(api, "issue_policy", quote_id=qid, customer_name="Asha Rao")["data"]
    assert pol["status"] == "ACTIVE"
    claim = run(api, "register_claim", policy_id=pol["policy_id"], incident_date="2026-12-21",
                claim_amount=30000, description="Broken headlight")
    assert claim["ok"]
    early = run(api, "renew_policy", policy_id=pol["policy_id"])
    assert early["ok"] is False and early["status"] == 422


def test_api_errors_come_back_as_data_not_exceptions(api):
    r = run(api, "issue_policy", quote_id="Q-99999", customer_name="Asha Rao")
    assert r["ok"] is False and r["status"] == 404


@pytest.mark.parametrize("name,args", [
    ("get_quote", {**QUOTE, "idv": 10}), ("get_quote", {**QUOTE, "ncb_percent": 30}),
    ("get_quote", {**QUOTE, "add_ons": ["gold_plating"]}), ("get_quote", {**QUOTE, "reg_no": "mh04ab1234"}),
    ("get_quote", {**QUOTE, "surprise": 1}), ("get_quote", {"reg_no": "MH04AB1234"}),
    ("register_claim", dict(policy_id="POL-00001", incident_date="2026-13-45", claim_amount=10, description="abc")),
    ("register_claim", dict(policy_id="POL-00001", incident_date="2026-12-20", claim_amount=-5, description="abc")),
    ("issue_policy", dict(quote_id="x y", customer_name="A")),
    ("renew_policy", dict(policy_id="POL-00001", on_date="tomorrow")),
])
def test_bad_arguments_are_rejected_before_any_request(name, args):
    a, err = parse_args(TOOLS[name], args)
    assert a is None and err.startswith("invalid arguments")


def test_write_tools_are_exactly_the_three_that_change_data():
    assert sorted(n for n, t in TOOLS.items() if t.write) == ["issue_policy", "register_claim", "renew_policy"]


def test_network_failure_is_reported_not_raised():
    class Boom:
        def get(self, *a, **k):
            raise ConnectionError("down")
    a, _ = parse_args(TOOLS["lookup_vehicle"], {"reg_no": "MH04AB1234"})
    assert TOOLS["lookup_vehicle"].run(Boom(), a) == {"ok": False, "error": "request failed: ConnectionError"}
