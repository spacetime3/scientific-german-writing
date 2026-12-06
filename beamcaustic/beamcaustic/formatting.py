"""Number parsing/formatting that accepts German decimal commas."""

from __future__ import annotations

import math


def parse_number(text: str) -> float:
    t = text.strip().replace(" ", "")
    if t.lower() in {"inf", "∞", "+inf"}:
        return math.inf
    if t.lower() == "-inf":
        return -math.inf
    try:
        return float(t.replace(",", "."))
    except ValueError:
        raise ValueError(f"'{text.strip()}' ist keine Zahl") from None


def parse_params(text: str) -> list[float]:
    """Parse ``"1 / 1,45 / 0"`` into ``[1.0, 1.45, 0.0]``."""
    parts = [p for p in text.split("/") if p.strip()]
    return [parse_number(p) for p in parts]


def fmt_number(value: float, digits: int = 6, comma: bool = True) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if math.isinf(value):
        return "∞" if value > 0 else "-∞"
    s = f"{value:.{digits}g}"
    if "e" not in s and "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",") if comma else s


def fmt_fixed(value: float, decimals: int, comma: bool = True) -> str:
    if math.isinf(value):
        return "∞" if value > 0 else "-∞"
    s = f"{value:.{decimals}f}"
    if s.startswith("-") and float(s) == 0:
        s = s[1:]  # no "-0,000"
    return s.replace(".", ",") if comma else s
