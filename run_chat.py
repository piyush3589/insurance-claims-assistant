"""Terminal chat.  Start the API first:  uvicorn insurance_api.main:app --port 8010
    set GEMINI_API_KEY=...   (PowerShell: $env:GEMINI_API_KEY = "...")
    python run_chat.py
Changing actions (issue / claim / renew) ask you y/n in the terminal."""
import logging
import os

import httpx

from assistant.agent import Agent
from assistant.llm import GeminiChat
from pii_guard import RedactingFilter


def ask(summary: str) -> bool:
    return input(f"\n  CONFIRM: {summary}? [y/N] ").strip().lower() == "y"


def main():
    handler = logging.StreamHandler()
    handler.addFilter(RedactingFilter())  # Aadhaar, PAN, phone... never reach the logs
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    client = httpx.Client(base_url=os.environ.get("INSURANCE_API_URL", "http://127.0.0.1:8010"), timeout=15)
    try:
        client.get("/openapi.json").raise_for_status()
    except Exception as e:
        raise SystemExit(f"Cannot reach the insurance API at {client.base_url} ({type(e).__name__}).\n"
                         "Start it in another terminal first:  uvicorn insurance_api.main:app --port 8010")
    agent = Agent(GeminiChat(), client, ask)
    print("Motor insurance assistant. Ctrl+C to quit.")
    while True:
        reply = agent.chat(input("\nyou> "))
        print("\nassistant>", reply.text)
        if reply.flags:
            print("  [flags]", ", ".join(reply.flags))


if __name__ == "__main__":
    main()
