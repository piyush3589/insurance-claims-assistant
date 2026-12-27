import asyncio
import json

from google.genai import types

from assistant.agent import ToolCall
from assistant.llm import GeminiChat, clean_schema
from assistant.mcp_server import build_server
from assistant.tools import TOOLS
from tests.helpers import QUOTE


def chat():
    return GeminiChat(api_key="not-a-real-key")  # builds the client object, makes no network call


def test_clean_schema_drops_what_gemini_may_reject():
    s = clean_schema(TOOLS["register_claim"].schema())
    text = json.dumps(s)
    assert "additionalProperties" not in text and "exclusiveMinimum" not in text
    assert set(s["required"]) == {"policy_id", "incident_date", "claim_amount", "description"}


def test_tool_config_has_all_tools_and_manual_calling():
    cfg = chat().tool_config("sys", [{"name": t.name, "description": t.description, "schema": t.schema()} for t in TOOLS.values()])
    names = [d.name for d in cfg.tools[0].function_declarations]
    assert names == list(TOOLS) and cfg.automatic_function_calling.disable is True and cfg.temperature == 0


def test_history_is_converted_and_raw_model_message_is_replayed():
    raw = types.Content(role="model", parts=[types.Part.from_function_call(name="lookup_vehicle", args={"reg_no": "MH04AB1234"})])
    msgs = [{"role": "user", "text": "hi"},
            {"role": "assistant", "text": "", "calls": [ToolCall("lookup_vehicle", {"reg_no": "MH04AB1234"})], "raw": raw},
            {"role": "tool", "results": [{"name": "lookup_vehicle", "result": {"ok": True}}]},
            {"role": "assistant", "text": "Maruti", "calls": [], "raw": None}]
    out = chat().to_contents(msgs)
    assert out[1] is raw
    assert out[2].parts[0].function_response.name == "lookup_vehicle"
    assert out[3].role == "model" and out[3].parts[0].text == "Maruti"


def test_parse_function_call_and_text_and_skips_thoughts():
    content = types.Content(role="model", parts=[
        types.Part(text="thinking...", thought=True),
        types.Part.from_function_call(name="get_policy", args={"policy_id": "POL-00001"}),
        types.Part.from_text(text="One moment.")])
    resp = types.GenerateContentResponse(candidates=[types.Candidate(content=content)])
    step = GeminiChat.parse(resp)
    assert step.text == "One moment." and step.tool_calls == [ToolCall("get_policy", {"policy_id": "POL-00001"})]
    assert step.raw is content


def test_parse_empty_response_is_safe():
    assert GeminiChat.parse(types.GenerateContentResponse(candidates=[])).text == ""


def test_mcp_server_lists_six_tools_with_read_write_hints_and_runs_them(api):
    mcp = build_server(api)
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert set(tools) == set(TOOLS)
    for name, t in TOOLS.items():
        assert tools[name].annotations.readOnlyHint is (not t.write)
    out = asyncio.run(mcp.call_tool("get_quote", QUOTE))
    blocks = out[0] if isinstance(out, tuple) else out
    payload = json.loads(blocks[0].text)
    assert payload["ok"] and payload["data"]["premium"]["total"] == 20355


def test_mcp_tool_rejects_bad_input_the_same_way(api):
    out = asyncio.run(build_server(api).call_tool("get_quote", {**QUOTE, "idv": 5}))
    blocks = out[0] if isinstance(out, tuple) else out
    assert "invalid arguments" in json.loads(blocks[0].text)["error"]
