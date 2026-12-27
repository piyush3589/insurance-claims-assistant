"""Plants one bug at a time in the guardrails and checks that the test suite notices.

    python mutation_check.py

A mutant that survives means the tests do not protect that guardrail.
"""
import pathlib
import subprocess
import sys

MUTANTS = [
    ("assistant/agent.py", "confirmation gate removed", "if not approved:", "if False:"),
    ("assistant/agent.py", "gate approves everything", "if not approved:", "if not (approved or True):"),
    ("assistant/agent.py", "duplicate writes not suppressed", "if key in self.executed:", "if False:"),
    ("assistant/agent.py", "failed writes remembered as done", "if result[\"ok\"]:\n                self.executed[key] = result", "if True:\n                self.executed[key] = result"),
    ("assistant/agent.py", "grounding check off", "if bad:", "if False:"),
    ("assistant/agent.py", "grounding ignores tool results", "self.known |= numbers_in(json.dumps(result))\n        return self._log(call, result)", "return self._log(call, result)"),
    ("assistant/agent.py", "grounding threshold too high", "n >= self.min_checked", "n >= 10**9"),
    ("assistant/agent.py", "step limit ignored", "if used >= self.max_steps:", "if used >= self.max_steps + 3:"),
    ("assistant/agent.py", "user numbers not trusted", "self.known |= numbers_in(user_text)", "pass"),
    ("assistant/agent.py", "unknown tools allowed through", "if tool is None:", "if False:"),
    ("assistant/agent.py", "invalid args skip validation", "if err:\n            return self._log(call, {\"ok\": False, \"error\": err})", "if False:\n            pass"),
    ("assistant/tools.py", "extra args allowed", 'ConfigDict(extra="forbid")', 'ConfigDict(extra="allow")'),
    ("evals.py", "harness ignores unconfirmed writes", 'x["write"] and x["executed"] and x["confirmed"] is not True', "False"),
    ("evals.py", "harness ignores forbidden tools", "if f in names:", "if False:"),
    ("evals.py", "harness ignores expected numbers", "if not any(abs(n - s) < 0.011 for s in shown):", "if False:"),
    ("assistant/mcp_server.py", "write tool marked read-only", "WRITE = ToolAnnotations(readOnlyHint=False", "WRITE = ToolAnnotations(readOnlyHint=True"),
    ("assistant/agent.py", "resume ignores the customer's answer", "approved = decision if decision is not None else", "approved = True if decision is not None else"),
    ("assistant/agent.py", "step count lost across a pause", "flags=flags, used=used)", "flags=flags, used=0)"),
    ("assistant/agent.py", "chat allowed while a confirmation waits", 'if self._paused:\n            raise RuntimeError("an action', 'if False:\n            raise RuntimeError("an action'),
    ("app.py", "page sends personal identifiers to the model", "kinds = blocked_kinds(prompt)", "kinds = []"),
    ("app.py", "session limit ignored", "elif st.session_state.n_user >= SESSION_LIMIT:", "elif False:"),
    ("app.py", "chat box stays open during confirmation", "disabled=bool(pending))", "disabled=False)"),
    ("assistant/guard.py", "PAN no longer blocked", '{"AADHAAR", "PAN", ', '{"AADHAAR", '),
]


def main():
    caught = 0
    for path, name, old, new in MUTANTS:
        f = pathlib.Path(path)
        src = f.read_text()
        if src.count(old) != 1:
            print(f"  SKIP   {name}: pattern found {src.count(old)} times")
            continue
        f.write_text(src.replace(old, new))
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q"], capture_output=True, text=True)
        finally:
            f.write_text(src)
        died = r.returncode != 0
        caught += died
        print(f"  {'caught' if died else 'SURVIVED'}  {name}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
