"""Detect and redact Indian PII in text.

Order matters: GSTIN is checked before PAN because a GSTIN contains a PAN, and
Aadhaar before phone so a 12-digit number is not half-masked as a phone number.
Overlapping matches are dropped, first (most specific) detector wins.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .checks import aadhaar_valid, gstin_valid, pan_valid


@dataclass(frozen=True)
class Finding:
    kind: str
    start: int
    end: int
    value: str


_GSTIN = re.compile(r"(?<![A-Z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9](?![A-Z0-9])")
_PAN = re.compile(r"(?<![A-Z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Z0-9])")
_AADHAAR = re.compile(r"(?<!\d)(?:\d{4}[ -]?\d{4}[ -]?\d{4})(?!\d)")
_PHONE = re.compile(r"(?<![\d])(?:\+91[ -]?|91[ -]?|0)?[6-9]\d{9}(?!\d)")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IFSC = re.compile(r"(?<![A-Z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Z0-9])")

# (kind, pattern, validator on the matched text or None)
DETECTORS = [
    ("GSTIN", _GSTIN, gstin_valid),
    ("PAN", _PAN, pan_valid),
    ("AADHAAR", _AADHAAR, lambda s: aadhaar_valid(re.sub(r"\D", "", s))),
    ("EMAIL", _EMAIL, None),
    ("IFSC", _IFSC, None),
    ("PHONE", _PHONE, None),
]


def find_pii(text: str, kinds=None) -> list[Finding]:
    taken: list[tuple[int, int]] = []
    found: list[Finding] = []
    for kind, pattern, check in DETECTORS:
        if kinds and kind not in kinds:
            continue
        for m in pattern.finditer(text):
            s, e = m.span()
            if check and not check(m.group()):
                continue
            if any(s < te and ts < e for ts, te in taken):
                continue
            taken.append((s, e))
            found.append(Finding(kind, s, e, m.group()))
    return sorted(found, key=lambda f: f.start)


def _mask(value: str, keep: int = 4) -> str:
    keep = min(keep, max(len(value) - 2, 0))
    tail = value[-keep:] if keep else ""
    return "".join("X" if c.isalnum() else c for c in value[: len(value) - keep]) + tail


def redact(text: str, mode: str = "label", kinds=None) -> tuple[str, list[Finding]]:
    """mode='label' -> [PAN]; mode='mask' -> XXXXXX234F (last 4 kept).

    Returns (redacted_text, findings). Findings keep the original values, so do
    not log them.
    """
    if mode not in ("label", "mask"):
        raise ValueError("mode must be 'label' or 'mask'")
    findings = find_pii(text, kinds)
    out, pos = [], 0
    for f in findings:
        out.append(text[pos:f.start])
        out.append(f"[{f.kind}]" if mode == "label" else _mask(f.value))
        pos = f.end
    out.append(text[pos:])
    return "".join(out), findings
