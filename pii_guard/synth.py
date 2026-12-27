"""Synthetic PII generators. Everything here is fake but checksum-valid."""
import random

from .checks import gstin_check_char, verhoeff_check_digit

_L = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def make_aadhaar(rng: random.Random) -> str:
    payload = str(rng.randint(2, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(10))
    return payload + verhoeff_check_digit(payload)


def make_pan(rng: random.Random) -> str:
    return (
        "".join(rng.choice(_L) for _ in range(3))
        + rng.choice("PCHFATBLJG")
        + rng.choice(_L)
        + "".join(str(rng.randint(0, 9)) for _ in range(4))
        + rng.choice(_L)
    )


def make_gstin(rng: random.Random) -> str:
    base = f"{rng.randint(1, 37):02d}{make_pan(rng)}{rng.randint(1, 9)}Z"
    return base + gstin_check_char(base)


def make_phone(rng: random.Random) -> str:
    return str(rng.randint(6, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(9))


def make_email(rng: random.Random) -> str:
    return f"user{rng.randint(100, 999)}@example{rng.randint(1, 9)}.com"


def make_ifsc(rng: random.Random) -> str:
    return "".join(rng.choice(_L) for _ in range(4)) + "0" + "".join(
        rng.choice("0123456789ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(6)
    )
