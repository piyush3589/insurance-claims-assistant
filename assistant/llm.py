"""Gemini adapter (function calling). The agent talks to any object with step(system, messages, tools) -> Step.

NOT run live by the author when this was written: see README. Offline tests build the same google-genai
objects, so the message conversion is checked, but the network call is not.
"""
from __future__ import annotations

import os

from .agent import Step, ToolCall

DEFAULT_MODEL = "gemini-3.5-flash-lite"
_DROP = {"additionalProperties", "exclusiveMinimum", "exclusiveMaximum", "title", "$defs", "default"}


def clean_schema(s):
    """Gemini accepts a subset of JSON Schema. Our own Pydantic validation is the real check."""
    if isinstance(s, dict):
        return {k: clean_schema(v) for k, v in s.items() if k not in _DROP}
    if isinstance(s, list):
        return [clean_schema(x) for x in s]
    return s


class GeminiChat:
    def __init__(self, api_key=None, model=None):
        from google import genai
        from google.genai import types
        self.types = types
        self.client = genai.Client(
            api_key=api_key or os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=60_000, retry_options=types.HttpRetryOptions(attempts=4)))
        self.model = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)

    def to_contents(self, messages):
        t, out = self.types, []
        for m in messages:
            if m["role"] == "user":
                out.append(t.Content(role="user", parts=[t.Part.from_text(text=m["text"])]))
            elif m["role"] == "assistant":
                if m.get("raw") is not None:
                    out.append(m["raw"])  # replay the model's own message (keeps any thought signatures)
                else:
                    parts = [t.Part.from_text(text=m["text"])] if m.get("text") else []
                    parts += [t.Part.from_function_call(name=c.name, args=c.args) for c in m.get("calls", [])]
                    out.append(t.Content(role="model", parts=parts))
            else:
                out.append(t.Content(role="user", parts=[
                    t.Part.from_function_response(name=r["name"], response=r["result"]) for r in m["results"]]))
        return out

    def tool_config(self, system, tools):
        t = self.types
        decls = [t.FunctionDeclaration(name=x["name"], description=x["description"],
                                       parameters_json_schema=clean_schema(x["schema"])) for x in tools]
        return t.GenerateContentConfig(
            system_instruction=system, tools=[t.Tool(function_declarations=decls)], temperature=0,
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True))

    def step(self, system, messages, tools) -> Step:
        resp = self.client.models.generate_content(
            model=self.model, contents=self.to_contents(messages), config=self.tool_config(system, tools))
        return self.parse(resp)

    @staticmethod
    def parse(resp) -> Step:
        content = resp.candidates[0].content if resp.candidates else None
        text, calls = "", []
        for p in (content.parts or []) if content else []:
            if getattr(p, "function_call", None):
                calls.append(ToolCall(p.function_call.name, dict(p.function_call.args or {})))
            elif getattr(p, "text", None) and not getattr(p, "thought", False):
                text += p.text
        return Step(text=text.strip(), tool_calls=calls, raw=content)
