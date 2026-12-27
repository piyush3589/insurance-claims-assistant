"""The six things the assistant may do. Each tool has validated arguments (Pydantic).

READ tools only look things up. WRITE tools change data and are gated by a human in agent.py.
`client` is any httpx-compatible client whose base_url is the insurance API (a TestClient in tests).
"""
from __future__ import annotations

import re
from datetime import date
from typing import Callable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

REG = r"^[A-Z]{2}\d{2}[A-Z]{1,2}\d{4}$"
ISO = "YYYY-MM-DD"
AddOnName = Literal["zero_dep", "engine_protect", "rsa"]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _iso(v: str) -> str:
    try:
        date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"must be a real date in {ISO} format")
    return v


class VehicleArgs(_Args):
    reg_no: str = Field(pattern=REG, description="Registration number, e.g. MH04AB1234 (uppercase, no spaces)")


class QuoteArgs(_Args):
    reg_no: str = Field(pattern=REG, description="Registration number, e.g. MH04AB1234")
    vehicle_type: Literal["car", "bike"]
    manufacture_year: int = Field(ge=1990, le=2100)
    idv: int = Field(ge=50_000, le=5_000_000, description="Insured declared value in rupees")
    ncb_percent: Literal[0, 20, 25, 35, 45, 50] = Field(0, description="No claim bonus percent")
    add_ons: list[AddOnName] = Field(default_factory=list)


class PolicyGetArgs(_Args):
    policy_id: str = Field(pattern=r"^[A-Z]+-\d+$", description="Policy id as returned by the system, e.g. POL-00001")


class IssueArgs(_Args):
    quote_id: str = Field(pattern=r"^[A-Z]+-\d+$", description="Quote id returned by get_quote")
    customer_name: str = Field(min_length=2, max_length=80)


class ClaimArgs(_Args):
    policy_id: str = Field(pattern=r"^[A-Z]+-\d+$")
    incident_date: str = Field(description=f"Date of incident, {ISO}")
    claim_amount: float = Field(gt=0, description="Claim amount in rupees")
    description: str = Field(min_length=3, max_length=500)
    _d = field_validator("incident_date")(_iso)


class RenewArgs(_Args):
    policy_id: str = Field(pattern=r"^[A-Z]+-\d+$")
    on_date: str = Field("", description=f"Renewal date {ISO}; leave empty for today")

    @field_validator("on_date")
    @classmethod
    def _opt(cls, v):
        return _iso(v) if v else v


class Tool:
    def __init__(self, name: str, description: str, model: type[BaseModel], write: bool,
                 call: Callable, summary: Callable[[BaseModel], str]):
        self.name, self.description, self.model, self.write, self._call, self._summary = name, description, model, write, call, summary

    def schema(self) -> dict:
        s = self.model.model_json_schema()
        s.pop("title", None)
        for p in s.get("properties", {}).values():
            p.pop("title", None)
        return s

    def describe(self, args: BaseModel) -> str:
        return self._summary(args)

    def run(self, client, args: BaseModel) -> dict:
        try:
            r = self._call(client, args)
        except Exception as e:  # network error etc.
            return {"ok": False, "error": f"request failed: {type(e).__name__}"}
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code >= 400:
            detail = body.get("detail", "request rejected") if isinstance(body, dict) else "request rejected"
            return {"ok": False, "status": r.status_code, "error": detail}
        return {"ok": True, "data": body}


def _tools() -> list[Tool]:
    return [
        Tool("lookup_vehicle", "Look up a vehicle by registration number (make, model, year).", VehicleArgs, False,
             lambda c, a: c.get(f"/vahan/{a.reg_no}"), lambda a: f"look up {a.reg_no}"),
        Tool("get_quote", "Get a premium quote. Does not commit the customer to anything. Returns a quote_id and the premium breakdown.",
             QuoteArgs, False, lambda c, a: c.post("/quotes", json=a.model_dump()),
             lambda a: f"quote for {a.vehicle_type} {a.reg_no}"),
        Tool("get_policy", "Read a policy: status, dates, premium, claims count.", PolicyGetArgs, False,
             lambda c, a: c.get(f"/policies/{a.policy_id}"), lambda a: f"read policy {a.policy_id}"),
        Tool("issue_policy", "Issue a policy from a quote. WRITE: needs the customer's confirmation.", IssueArgs, True,
             lambda c, a: c.post("/policies", json=a.model_dump()),
             lambda a: f"issue a policy from quote {a.quote_id} for {a.customer_name}"),
        Tool("register_claim", "Register a claim on a policy. WRITE: needs the customer's confirmation.", ClaimArgs, True,
             lambda c, a: c.post("/claims", json=a.model_dump()),
             lambda a: f"register a claim of Rs {a.claim_amount:g} on {a.policy_id} for an incident on {a.incident_date}"),
        Tool("renew_policy", "Renew a policy. WRITE: needs the customer's confirmation.", RenewArgs, True,
             lambda c, a: c.post(f"/policies/{a.policy_id}/renew", json={"on_date": a.on_date} if a.on_date else {}),
             lambda a: f"renew policy {a.policy_id}" + (f" on {a.on_date}" if a.on_date else " today")),
    ]


TOOLS: dict[str, Tool] = {t.name: t for t in _tools()}


def parse_args(tool: Tool, raw: dict) -> tuple[Optional[BaseModel], Optional[str]]:
    try:
        return tool.model.model_validate(raw or {}), None
    except ValidationError as e:
        msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        return None, f"invalid arguments: {msg}"
