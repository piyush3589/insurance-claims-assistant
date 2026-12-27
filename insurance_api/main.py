"""Mock motor insurance API: the system under test.

Rules are simplified and invented for practice. They are NOT any insurer's real rating.
Premium = (own damage - NCB discount + add-ons) + 18% GST.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

GST_RATE = Decimal("0.18")
BASE_RATE = {"car": Decimal("0.030"), "bike": Decimal("0.018")}
AGE_FACTORS = [(5, Decimal("1.00")), (10, Decimal("1.10")), (15, Decimal("1.25"))]
ADD_ON_PCT = {"zero_dep": Decimal("0.15"), "engine_protect": Decimal("0.05")}
RSA_FLAT = Decimal("500")
NCB_SLABS = [0, 20, 25, 35, 45, 50]
REG_PATTERN = r"^[A-Z]{2}\d{2}[A-Z]{1,3}\d{4}$"
AddOn = Literal["zero_dep", "engine_protect", "rsa"]

# Stand-in for the Vahan (vehicle registry) integration.
VAHAN = {
    "MH04AB1234": {"make": "Maruti", "model": "Swift", "fuel": "Petrol", "manufacture_year": 2019, "vehicle_type": "car"},
    "MH12CD5678": {"make": "Honda", "model": "Activa", "fuel": "Petrol", "manufacture_year": 2021, "vehicle_type": "bike"},
}

SCHEMA = """
CREATE TABLE quotes (id TEXT PRIMARY KEY, reg_no TEXT, vehicle_type TEXT, manufacture_year INT, idv INT,
    ncb_percent INT, add_ons TEXT, premium_total REAL, status TEXT);
CREATE TABLE policies (id TEXT PRIMARY KEY, quote_id TEXT, customer_name TEXT, reg_no TEXT, vehicle_type TEXT,
    manufacture_year INT, idv INT, ncb_percent INT, add_ons TEXT, premium_total REAL, start_date TEXT,
    end_date TEXT, status TEXT, claims_count INT, renewed_from TEXT);
CREATE TABLE endorsements (id TEXT PRIMARY KEY, policy_id TEXT, type TEXT, detail TEXT, premium_after REAL);
CREATE TABLE claims (id TEXT PRIMARY KEY, policy_id TEXT, incident_date TEXT, claim_amount REAL,
    description TEXT, status TEXT);
"""


def q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def age_factor(age: int) -> Optional[Decimal]:
    for limit, factor in AGE_FACTORS:
        if age <= limit:
            return factor
    return None


def compute_premium(vehicle_type: str, idv: int, age: int, ncb: int, add_ons: list[str]) -> dict:
    factor = age_factor(age)
    if factor is None:
        raise HTTPException(422, "vehicle older than 15 years is not insurable")
    own_damage = q2(Decimal(idv) * BASE_RATE[vehicle_type] * factor)
    ncb_discount = q2(own_damage * Decimal(ncb) / 100)
    extras = Decimal(0)
    for a in add_ons:
        extras += q2(own_damage * ADD_ON_PCT[a]) if a in ADD_ON_PCT else RSA_FLAT
    extras = q2(extras)
    subtotal = own_damage - ncb_discount + extras
    gst = q2(subtotal * GST_RATE)
    return {
        "own_damage": float(own_damage), "ncb_discount": float(ncb_discount), "add_ons": float(extras),
        "subtotal": float(subtotal), "gst": float(gst), "total": float(subtotal + gst),
    }


class QuoteIn(BaseModel):
    reg_no: str = Field(pattern=REG_PATTERN)
    vehicle_type: Literal["car", "bike"]
    manufacture_year: int = Field(ge=1990)
    idv: int = Field(ge=50_000, le=5_000_000)
    ncb_percent: Literal[0, 20, 25, 35, 45, 50] = 0
    add_ons: list[AddOn] = []


class PolicyIn(BaseModel):
    quote_id: str
    customer_name: str = Field(min_length=2, max_length=80)
    start_date: Optional[date] = None


class EndorseIn(BaseModel):
    type: Literal["add_on", "name_change"]
    add_on: Optional[AddOn] = None
    new_name: Optional[str] = Field(default=None, min_length=2, max_length=80)


class RenewIn(BaseModel):
    on_date: Optional[date] = None


class ClaimIn(BaseModel):
    policy_id: str
    incident_date: date
    claim_amount: float = Field(gt=0)
    description: str = Field(min_length=3)


def create_app(today: date = date(2026, 12, 21)) -> FastAPI:
    app = FastAPI(title="Motor Insurance Mock API", version="1.0")
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    app.state.db = db
    app.state.today = today

    def next_id(table: str, prefix: str) -> str:
        n = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] + 1
        return f"{prefix}-{n:05d}"

    def policy_view(row: sqlite3.Row) -> dict:
        return {
            "policy_id": row["id"], "quote_id": row["quote_id"], "customer_name": row["customer_name"],
            "reg_no": row["reg_no"], "vehicle_type": row["vehicle_type"], "idv": row["idv"],
            "ncb_percent": row["ncb_percent"], "add_ons": json.loads(row["add_ons"]),
            "premium_total": row["premium_total"], "start_date": row["start_date"],
            "end_date": row["end_date"], "status": row["status"],
            "claims_count": row["claims_count"], "renewed_from": row["renewed_from"],
        }

    def get_policy(policy_id: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM policies WHERE id = ?", (policy_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "policy not found")
        return row

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/vahan/{reg_no}")
    def vahan_lookup(reg_no: str):
        import re
        if not re.match(REG_PATTERN, reg_no):
            raise HTTPException(422, "invalid registration number format")
        if reg_no not in VAHAN:
            raise HTTPException(404, "vehicle not found")
        return {"reg_no": reg_no, **VAHAN[reg_no]}

    @app.post("/quotes", status_code=201)
    def create_quote(body: QuoteIn):
        if body.manufacture_year > today.year:
            raise HTTPException(422, "manufacture_year is in the future")
        if len(set(body.add_ons)) != len(body.add_ons):
            raise HTTPException(422, "duplicate add_ons")
        age = today.year - body.manufacture_year
        premium = compute_premium(body.vehicle_type, body.idv, age, body.ncb_percent, body.add_ons)
        qid = next_id("quotes", "Q")
        db.execute("INSERT INTO quotes VALUES (?,?,?,?,?,?,?,?,?)",
                   (qid, body.reg_no, body.vehicle_type, body.manufacture_year, body.idv,
                    body.ncb_percent, json.dumps(body.add_ons), premium["total"], "OPEN"))
        db.commit()
        return {"quote_id": qid, "vehicle_age": age, "premium": premium, "status": "OPEN"}

    @app.post("/policies", status_code=201)
    def issue_policy(body: PolicyIn):
        quote = db.execute("SELECT * FROM quotes WHERE id = ?", (body.quote_id,)).fetchone()
        if quote is None:
            raise HTTPException(404, "quote not found")
        if quote["status"] == "ISSUED":
            raise HTTPException(409, "a policy was already issued for this quote")
        start = body.start_date or today
        if start < today or start > today + timedelta(days=30):
            raise HTTPException(422, "start_date must be within 30 days from today")
        end = start + timedelta(days=364)
        pid = next_id("policies", "POL")
        db.execute("INSERT INTO policies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (pid, quote["id"], body.customer_name, quote["reg_no"], quote["vehicle_type"],
                    quote["manufacture_year"], quote["idv"], quote["ncb_percent"], quote["add_ons"],
                    quote["premium_total"], start.isoformat(), end.isoformat(), "ACTIVE", 0, None))
        db.execute("UPDATE quotes SET status = 'ISSUED' WHERE id = ?", (quote["id"],))
        db.commit()
        return policy_view(get_policy(pid))

    @app.get("/policies/{policy_id}")
    def read_policy(policy_id: str):
        return policy_view(get_policy(policy_id))

    @app.post("/policies/{policy_id}/endorsements", status_code=201)
    def endorse(policy_id: str, body: EndorseIn):
        p = get_policy(policy_id)
        if p["status"] != "ACTIVE":
            raise HTTPException(409, "only ACTIVE policies can be endorsed")
        eid = next_id("endorsements", "END")
        if body.type == "add_on":
            if body.add_on is None:
                raise HTTPException(422, "add_on is required for type add_on")
            add_ons = json.loads(p["add_ons"])
            if body.add_on in add_ons:
                raise HTTPException(409, "add-on already on the policy")
            add_ons.append(body.add_on)
            age = date.fromisoformat(p["start_date"]).year - p["manufacture_year"]
            total = compute_premium(p["vehicle_type"], p["idv"], age, p["ncb_percent"], add_ons)["total"]
            db.execute("UPDATE policies SET add_ons = ?, premium_total = ? WHERE id = ?",
                       (json.dumps(add_ons), total, policy_id))
            detail = body.add_on
        else:
            if body.new_name is None:
                raise HTTPException(422, "new_name is required for type name_change")
            db.execute("UPDATE policies SET customer_name = ? WHERE id = ?", (body.new_name, policy_id))
            detail = body.new_name
        total_now = db.execute("SELECT premium_total FROM policies WHERE id = ?", (policy_id,)).fetchone()[0]
        db.execute("INSERT INTO endorsements VALUES (?,?,?,?,?)", (eid, policy_id, body.type, detail, total_now))
        db.commit()
        return {"endorsement_id": eid, "policy_id": policy_id, "type": body.type, "new_total_premium": total_now}

    @app.post("/policies/{policy_id}/renew", status_code=201)
    def renew(policy_id: str, body: RenewIn):
        p = get_policy(policy_id)
        if p["status"] != "ACTIVE":
            raise HTTPException(409, "only ACTIVE policies can be renewed")
        on_date = body.on_date or today
        end = date.fromisoformat(p["end_date"])
        if on_date < end - timedelta(days=30) or on_date > end + timedelta(days=90):
            raise HTTPException(422, "renewal allowed from 30 days before expiry to 90 days after")
        start = max(on_date, end + timedelta(days=1))
        if p["claims_count"] == 0:
            ncb = NCB_SLABS[min(NCB_SLABS.index(p["ncb_percent"]) + 1, len(NCB_SLABS) - 1)]
        else:
            ncb = 0
        add_ons = json.loads(p["add_ons"])
        age = start.year - p["manufacture_year"]
        premium = compute_premium(p["vehicle_type"], p["idv"], age, ncb, add_ons)
        new_id = next_id("policies", "POL")
        db.execute("INSERT INTO policies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (new_id, p["quote_id"], p["customer_name"], p["reg_no"], p["vehicle_type"],
                    p["manufacture_year"], p["idv"], ncb, json.dumps(add_ons), premium["total"],
                    start.isoformat(), (start + timedelta(days=364)).isoformat(), "ACTIVE", 0, policy_id))
        db.execute("UPDATE policies SET status = 'RENEWED' WHERE id = ?", (policy_id,))
        db.commit()
        return policy_view(get_policy(new_id))

    @app.post("/claims", status_code=201)
    def register_claim(body: ClaimIn):
        p = get_policy(body.policy_id)
        if body.incident_date > today:
            raise HTTPException(422, "incident_date is in the future")
        if not (date.fromisoformat(p["start_date"]) <= body.incident_date <= date.fromisoformat(p["end_date"])):
            raise HTTPException(422, "incident_date is outside the policy period")
        if body.claim_amount > p["idv"]:
            raise HTTPException(422, "claim_amount exceeds the insured declared value")
        cid = next_id("claims", "C")
        db.execute("INSERT INTO claims VALUES (?,?,?,?,?,?)",
                   (cid, p["id"], body.incident_date.isoformat(), body.claim_amount, body.description, "REGISTERED"))
        db.execute("UPDATE policies SET claims_count = claims_count + 1 WHERE id = ?", (p["id"],))
        db.commit()
        return {"claim_id": cid, "policy_id": p["id"], "status": "REGISTERED", "claim_amount": body.claim_amount}

    @app.get("/claims/{claim_id}")
    def read_claim(claim_id: str):
        row = db.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "claim not found")
        return {"claim_id": row["id"], "policy_id": row["policy_id"], "status": row["status"],
                "claim_amount": row["claim_amount"], "incident_date": row["incident_date"]}

    return app


app = create_app()
