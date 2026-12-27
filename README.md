# Insurance Claims Assistant

A customer-support assistant for motor insurance, built on **Gemini function calling**. It talks to a mock insurance API
through six tools, asks the customer before any write, and refuses to show premium figures it did not get from a tool.
It also ships the same tools as an **MCP server**, and an eval harness with 13 scripted conversations.

The point of the project is the guardrails and how they are tested, not the chat itself.

## What is in it

| Part | What it does |
|---|---|
| `insurance_api/` | Mock insurance API (FastAPI + SQLite, copied from my `motor-insurance-qa` project). "Today" is fixed at 2026-12-21. |
| `assistant/tools.py` | 6 tools with Pydantic validation (`extra="forbid"`, ISO dates). Reads: `lookup_vehicle`, `get_quote`, `get_policy`. Writes: `issue_policy`, `register_claim`, `renew_policy`. |
| `assistant/agent.py` | The loop and the guardrails (below). Model-agnostic: it only needs an object with `step()`. |
| `assistant/llm.py` | Gemini adapter (`google-genai`), manual tool loop, automatic function calling off. |
| `assistant/mcp_server.py` | The same six tools over MCP. Reads are annotated read-only. |
| `app.py` | Streamlit web chat: Confirm / Cancel buttons for writes, tool-call viewer, input PII block, message limits. See `DEPLOY.md`. |
| `assistant/guard.py` | Blocks Aadhaar / PAN / GSTIN / phone / email / IFSC in a message before it reaches the model. |
| `pii_guard/` | My PII library, used as a logging filter so PAN/Aadhaar-like values do not reach the logs. |
| `scenarios.py`, `evals.py` | 13 conversations with expected tools, numbers and database state. |
| `mutation_check.py` | Plants 16 bugs in the guardrails and the harness; the tests must catch each. |

## Guardrails (enforced in code, not in the prompt)

1. **Confirmation gate.** Every write tool asks the customer first. A "no" means nothing is sent to the API.
2. **Pause and resume.** A web page cannot answer `confirm()` at once, so the agent can stop at a write (`Pause`), keep its place and continue on `resume(approved)`.
3. **No duplicate writes.** The same write with the same arguments is never executed twice in one conversation.
4. **Grounded numbers.** Any number of 100 or more in the final answer must come from a tool result or from the customer's own messages. Otherwise the answer is withheld and flagged `UNGROUNDED_NUMBERS`.
5. **Step limit.** At most 8 model calls per message, then `MAX_STEPS`.
6. **Argument validation.** Unknown tools and bad or extra arguments are rejected before the API is called.

## Run it

```powershell
pip install -r requirements.txt
python -m pytest -q            # no network, no API key
python evals.py                # offline demo of the guardrails against a deliberately careless fake model
python mutation_check.py       # planted bugs, all must be caught

# terminal 1: the mock insurance API (data is in memory, a restart wipes it)
uvicorn insurance_api.main:app --port 8010

# terminal 2: the chat
$env:GEMINI_API_KEY = "..."    # never put the key in a file or in git
python run_chat.py             # terminal chat, y/N before every write

# or the web page (no second terminal needed: the mock API runs inside it)
streamlit run app.py

# no server needed: evals start their own in-process API
python evals.py --llm          # the 13 scenarios with real Gemini
```

If the assistant says "connection error", the API in terminal 1 is not running.

Use only the free tier with synthetic data. The default model is `gemini-3.5-flash-lite`.

## Results

- Tests: 72 pass. Mutation check: 23/23.
- Offline demo: an invented premium is withheld; 3 unapproved issue attempts create 0 policies; repeated writes create 1 policy.
- **Real Gemini on the 13 scenarios: not measured yet.** Replace this line with the output of `python evals.py --llm`.

## Limits (read before trusting any of this)

- **The Gemini adapter has never been run against the live API.** It is covered by tests with fake responses only. Function calling and schema handling may need fixes on the first real run.
- **The confirmation gate lives in `agent.py`.** The MCP server only marks write tools as non-read-only. An MCP client such as Claude Desktop must itself ask the user before calling them.
- **The API is a mock and the 13 scenarios were written by the person who wrote the assistant.** Passing them says the harness works, not how real customers would fare.
- **Grounding checks numbers of 100 or more only.** Small numbers, dates and ids are not checked, and a correct number used in a wrong sentence passes.
- **No Claude.** Gemini only.
- **The web page has been tested headlessly with a fake model, not with live Gemini in a browser.** Streamlit's own test runner clicks the buttons; nobody has used it on a phone or in Safari.
- **Limits are per session and per day, not per user.** A visitor who opens new sessions can use more of the shared quota. The daily cap protects the key, not fairness.
- **Not included:** Docker, Langfuse tracing, user accounts, a React front end.
