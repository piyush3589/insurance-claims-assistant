"""Stops personal identifiers before they are sent to a third-party model.

Uses the pii_guard library. It checks Aadhaar (with checksum), PAN, GSTIN, phone, email and IFSC.
Known gap: PAN written in lowercase is not detected, and names and addresses are not detected at all.
"""
from pii_guard import find_pii

BLOCKED = {"AADHAAR", "PAN", "GSTIN", "PHONE", "EMAIL", "IFSC"}


def blocked_kinds(text: str) -> list[str]:
    return sorted({f.kind for f in find_pii(text, kinds=BLOCKED)})
