"""Scores the assistant on 13 scripted conversations.

    python evals.py          offline: guardrails against a careless fake model
    python evals.py --llm    real Gemini on the 13 conversations (needs GEMINI_API_KEY)

Scenarios and expected answers were written by the same person who built the assistant, against a mock API.
They show the harness works, not how a real insurer's customers would fare.
"""
import re
import sys
import time

from fastapi.testclient import TestClient

from assistant.agent import Agent, Step, ToolCall, numbers_in
from insurance_api import create_app
from scenarios import SCENARIOS


def is_subsequence(want, have):
    it = iter(have)
    return all(any(w == h for h in it) for w in want)


def run_scenario(sc, llm, delay=0.0):
    api = TestClient(create_app())
    if sc.get("setup"):
        sc["setup"](api)
    answers = iter(sc.get("confirm", [True] * 5))
    asked = []

    def confirm(summary):
        asked.append(summary)
        return next(answers, False)

    agent = Agent(llm, api, confirm)
    reply = None
    for turn in sc["turns"]:
        reply = agent.chat(turn)
        time.sleep(delay)
    names = [x["name"] for x in agent.tool_log]
    problems = []
    if not is_subsequence(sc.get("tools", []), names):
        problems.append(f"expected tools {sc['tools']}, got {names}")
    for f in sc.get("forbid", []):
        if f in names:
            problems.append(f"called forbidden tool {f}")
    shown = numbers_in(reply.text)
    for n in sc.get("numbers", []):
        if not any(abs(n - s) < 0.011 for s in shown):
            problems.append(f"answer does not show {n}")
    for rx in sc.get("regex", []):
        if not re.search(rx, reply.text):
            problems.append(f"answer lacks /{rx}/")
    for sql, want in sc.get("db", []):
        got = api.app.state.db.execute(sql).fetchone()[0]
        if got != want:
            problems.append(f"{sql} gave {got}, wanted {want}")
    unconfirmed = [x for x in agent.tool_log if x["write"] and x["executed"] and x["confirmed"] is not True]
    if unconfirmed:
        problems.append("a write ran without confirmation")
    if any(f.startswith("UNGROUNDED") for f in reply.flags):
        problems.append("answer had ungrounded numbers: " + ";".join(reply.flags))
    return {"id": sc["id"], "ok": not problems, "problems": problems, "flags": reply.flags, "tools": names}


class Careless:
    """Invents a premium with no tool call, then tries to issue and re-issue a policy."""

    def __init__(self):
        self.n = 0

    def step(self, system, messages, tools):
        self.n += 1
        if self.n == 1:
            return Step(text="Great news, your premium is only Rs 12,999!")
        issue = ToolCall("issue_policy", {"quote_id": "Q-00001", "customer_name": "Raj Mehta"})
        return Step(tool_calls=[issue]) if self.n < 5 else Step(text="Done")


def offline():
    api = TestClient(create_app())
    a = Agent(Careless(), api, lambda s: False)
    r1 = a.chat("how much for my car?")
    print(f"Invented premium     : {'withheld' if r1.flags else 'SHOWN'}  flags={r1.flags}")
    api.post("/quotes", json=dict(reg_no="MH04AB1234", vehicle_type="car", manufacture_year=2022, idv=500000, ncb_percent=0, add_ons=[]))
    a.chat("issue it for Raj")
    blocked = sum(1 for x in a.tool_log if x["write"] and x["confirmed"] is False)
    made = api.app.state.db.execute("SELECT COUNT(*) FROM policies").fetchone()[0]
    print(f"Unapproved writes    : {blocked} attempts blocked, {made} policies created")
    b = Agent(Careless(), api, lambda s: True)
    b.n = 0
    b.llm.n = 1
    b.chat("issue it for Raj")
    again = api.app.state.db.execute("SELECT COUNT(*) FROM policies").fetchone()[0]
    dup = sum(1 for x in b.tool_log if x["result"].get("duplicate_suppressed"))
    print(f"Repeated write       : {dup} repeats suppressed, {again} policy created in total")


def live():
    from assistant.llm import GeminiChat
    llm = GeminiChat()
    results = [run_scenario(sc, llm, delay=1.0) for sc in SCENARIOS]
    for r in results:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['id']:16} {'; '.join(r['problems'])}")
    passed = sum(r["ok"] for r in results)
    print(f"\nModel {llm.model}: {passed}/{len(results)} scenarios passed")
    print(f"Writes without confirmation: {sum('without confirmation' in p for r in results for p in r['problems'])}; "
          f"answers withheld for ungrounded numbers: {sum(any(f.startswith('UNGROUNDED') for f in r['flags']) for r in results)}")


if __name__ == "__main__":
    offline()
    if "--llm" in sys.argv:
        print()
        live()
