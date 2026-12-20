"""T1–T3: parsing helpers. Rules: TASKS.md and DATASET.md."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
import re

EMPTY = {"", "-", "n/a", "na", "null", "none"}


def parse_amount(value) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, (int, Decimal)):
        return Decimal(value).quantize(Decimal("0.01"))

    s = str(value).strip()
    if s.lower() in EMPTY:
        return None

    s = re.sub(r"[\s\u00a0\u202f\u2009]", "", s)
    s = re.sub(r"so'm|som|uzs|usd|kzt", "", s, flags=re.I)
    s = s.replace("$", "")

    negative = s.startswith("-")
    if negative:
        s = s[1:]

def parse_datetime(value) -> dt.datetime | None:
    """T2. Any supported timestamp -> NAIVE datetime in Tashkent local time (UTC+5). None if empty."""
    raise NotImplementedError


def parse_date(value) -> dt.date | None:
    """T2. YYYY-MM-DD, DD.MM.YYYY or MM/DD/YYYY -> date. None if empty."""
    raise NotImplementedError


def parse_weight(value) -> float | None:
    """T3. '1.5', '1,5', '2.25 kg', '1500g' -> kilograms rounded to 3 decimals. None if empty."""
    raise NotImplementedError


def normalize_phone(value) -> str | None:
    """T3. Any Uzbek phone spelling -> '+998XXXXXXXXX', or None if it isn't a valid Uzbek number."""
    raise NotImplementedError
