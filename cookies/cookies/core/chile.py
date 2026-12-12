"""Validadores chilenos compartidos (RUT módulo 11) y otros identificadores."""
from __future__ import annotations

import re

RUT_RE = re.compile(r"\b(\d{1,2}\.?\d{3}\.?\d{3})-?([\dkK])\b")


def rut_dv(num: int) -> str:
    s, m = 0, 2
    for d in reversed(str(num)):
        s += int(d) * m
        m = 2 if m == 7 else m + 1
    r = 11 - s % 11
    return {11: "0", 10: "K"}.get(r, str(r))


def valid_rut(rut: str) -> bool:
    try:
        num, dv = rut.replace(".", "").upper().split("-")
        return 1_000_000 <= int(num) <= 99_999_999 and rut_dv(int(num)) == dv
    except (ValueError, AttributeError):
        return False


def normalize_rut(rut: str) -> str:
    return rut.replace(".", "").replace(" ", "").upper()


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in re.sub(r"\D", "", number)]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            d -= 9 if d > 9 else 0
        total += d
    return total % 10 == 0
