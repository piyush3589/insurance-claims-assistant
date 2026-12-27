import pytest

from assistant.guard import blocked_kinds
from pii_guard.synth import make_aadhaar, make_gstin, make_pan
import random


def test_blocks_each_kind():
    rng = random.Random(1)
    assert blocked_kinds(f"aadhaar {make_aadhaar(rng)}") == ["AADHAAR"]
    assert blocked_kinds(f"pan {make_pan(rng)}") == ["PAN"]
    assert blocked_kinds(f"gst {make_gstin(rng)}") == ["GSTIN"]
    assert blocked_kinds("call 9876543210") == ["PHONE"]
    assert blocked_kinds("write to raj@example.com") == ["EMAIL"]


@pytest.mark.parametrize("text", [
    "MH04AB1234 made in 2022, IDV 500000, no NCB",
    "claim amount 30000 on POL-00001, incident 2026-12-21",
    "quote Q-00001 for Asha Rao",
    "a 12 digit number that fails the checksum 123456789012",
])
def test_ordinary_insurance_text_passes(text):
    assert blocked_kinds(text) == []


def test_known_gap_lowercase_pan_is_not_detected():
    """Documented limit: this test pins the gap so a fix has to update the README too."""
    assert blocked_kinds("my pan is abcpe1234f") == []
