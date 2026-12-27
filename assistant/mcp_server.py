"""MCP server: exposes the same six tools to any MCP client (Claude Desktop, Claude Code, MCP Inspector...).

    INSURANCE_API_URL=http://127.0.0.1:8010 python -m assistant.mcp_server

Read tools are marked read-only. Write tools are marked as not read-only, but MCP itself cannot force a human
to confirm: that is the client's job. The confirmation gate in this repo lives in assistant/agent.py.
"""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .tools import TOOLS, parse_args

READ = ToolAnnotations(readOnlyHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False)


def build_server(client) -> FastMCP:
    mcp = FastMCP("motor-insurance")

    def call(name: str, **raw) -> dict:
        tool = TOOLS[name]
        args, err = parse_args(tool, raw)
        return {"ok": False, "error": err} if err else tool.run(client, args)

    @mcp.tool(description=TOOLS["lookup_vehicle"].description, annotations=READ)
    def lookup_vehicle(reg_no: str) -> dict:
        return call("lookup_vehicle", reg_no=reg_no)

    @mcp.tool(description=TOOLS["get_quote"].description, annotations=READ)
    def get_quote(reg_no: str, vehicle_type: str, manufacture_year: int, idv: int,
                  ncb_percent: int = 0, add_ons: list[str] | None = None) -> dict:
        return call("get_quote", reg_no=reg_no, vehicle_type=vehicle_type, manufacture_year=manufacture_year,
                    idv=idv, ncb_percent=ncb_percent, add_ons=add_ons or [])

    @mcp.tool(description=TOOLS["get_policy"].description, annotations=READ)
    def get_policy(policy_id: str) -> dict:
        return call("get_policy", policy_id=policy_id)

    @mcp.tool(description=TOOLS["issue_policy"].description, annotations=WRITE)
    def issue_policy(quote_id: str, customer_name: str) -> dict:
        return call("issue_policy", quote_id=quote_id, customer_name=customer_name)

    @mcp.tool(description=TOOLS["register_claim"].description, annotations=WRITE)
    def register_claim(policy_id: str, incident_date: str, claim_amount: float, description: str) -> dict:
        return call("register_claim", policy_id=policy_id, incident_date=incident_date,
                    claim_amount=claim_amount, description=description)

    @mcp.tool(description=TOOLS["renew_policy"].description, annotations=WRITE)
    def renew_policy(policy_id: str, on_date: str = "") -> dict:
        return call("renew_policy", policy_id=policy_id, on_date=on_date)

    return mcp


def main():
    import httpx
    build_server(httpx.Client(base_url=os.environ.get("INSURANCE_API_URL", "http://127.0.0.1:8010"))).run()


if __name__ == "__main__":
    main()
