from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

TASHKENT = dt.timezone(dt.timedelta(hours=5))
EMPTY = {"", "-", "n/a", "na", "null", "none"}


def _group_ok(parts: list[str]) -> bool:
    """Thousands grouping: first group 1-3 digits, every later group exactly 3."""
    if not parts[0].isdigit() or not 1 <= len(parts[0]) <= 3:
        return False
    return all(p.isdigit() and len(p) == 3 for p in parts[1:])


def parse_amount(value) -> Decimal | None:
    """T1. A money string (or int/Decimal) -> Decimal with exactly 2 decimals, None if empty, ValueError if invalid."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"bad amount: {value!r}")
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

    if not re.fullmatch(r"[0-9.,]+", s) or not any(c.isdigit() for c in s):
        raise ValueError(f"bad amount: {value!r}")

    dots, commas = s.count("."), s.count(",")
    if dots and commas:
        dec_sep = "." if s.rfind(".") > s.rfind(",") else ","
        th_sep = "," if dec_sep == "." else "."
        if s.count(dec_sep) != 1:
            raise ValueError(f"bad amount: {value!r}")
        int_part, frac = s.split(dec_sep)
        groups = int_part.split(th_sep)
        if not _group_ok(groups) or not 1 <= len(frac) <= 2 or not frac.isdigit():
            raise ValueError(f"bad amount: {value!r}")
        integer = "".join(groups)
    elif dots or commas:
        sep = "." if dots else ","
        parts = s.split(sep)
        if len(parts) == 2 and 1 <= len(parts[1]) <= 2:
            # decimal separator
            if not parts[0].isdigit() or not parts[1].isdigit():
                raise ValueError(f"bad amount: {value!r}")
            integer, frac = parts[0], parts[1]
        else:
           
            if not _group_ok(parts):
                raise ValueError(f"bad amount: {value!r}")
            integer, frac = "".join(parts), "0"
    else:
        integer, frac = s, "0"

    result = Decimal(f"{integer}.{frac}").quantize(Decimal("0.01"))
    return -result if negative else result


_TZ = r"(?:\s?(Z|[+-]\d{2}:\d{2}))?"
_RE_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?" + _TZ)
_RE_DOT = re.compile(r"(\d{2})\.(\d{2})\.(\d{4}) (\d{2}):(\d{2})(?::(\d{2}))?" + _TZ)
_RE_US = re.compile(r"(\d{2})/(\d{2})/(\d{4}) (\d{2}):(\d{2})(?::(\d{2}))?" + _TZ)


def _offset(tz: str | None) -> dt.timezone:
    if tz is None:
        return TASHKENT
    if tz == "Z":
        return dt.timezone.utc
    sign = 1 if tz[0] == "+" else -1
    return dt.timezone(sign * dt.timedelta(hours=int(tz[1:3]), minutes=int(tz[4:6])))


def parse_datetime(value) -> dt.datetime | None:
    """T2. Any supported timestamp -> NAIVE datetime in Tashkent local time (UTC+5). None if empty."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"bad datetime: {value!r}")
    s = str(value).strip()
    if s == "":
        return None

    if re.fullmatch(r"\d{9,11}", s):
        return dt.datetime.fromtimestamp(int(s), tz=dt.timezone.utc).astimezone(TASHKENT).replace(tzinfo=None)

    for rx, order in ((_RE_ISO, "ymd"), (_RE_DOT, "dmy"), (_RE_US, "mdy")):
        m = rx.fullmatch(s)
        if not m:
            continue
        a, b, c, hh, mm, ss, tz = m.groups()
        if order == "ymd":
            y, mo, d = int(a), int(b), int(c)
        elif order == "dmy":
            d, mo, y = int(a), int(b), int(c)
        else:
            mo, d, y = int(a), int(b), int(c)
        aware = dt.datetime(y, mo, d, int(hh), int(mm), int(ss or 0), tzinfo=_offset(tz))  # ValueError if impossible
        return aware.astimezone(TASHKENT).replace(tzinfo=None)
    raise ValueError(f"bad datetime: {value!r}")


def parse_date(value) -> dt.date | None:
    """T2. YYYY-MM-DD, DD.MM.YYYY or MM/DD/YYYY -> date. None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
        y, mo, d = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})", s):
        d, mo, y = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s):
        mo, d, y = map(int, m.groups())
    else:
        raise ValueError(f"bad date: {value!r}")
    return dt.date(y, mo, d)


def parse_weight(value) -> float | None:
    """T3. '1.5', '1,5', '2.25 kg', '1500g' -> kilograms rounded to 3 decimals. None if empty."""
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(kg|g)?", s, flags=re.I)
    if not m:
        raise ValueError(f"bad weight: {value!r}")
    number = float(m.group(1).replace(",", "."))
    if (m.group(2) or "").lower() == "g":
        number /= 1000
    return round(number, 3)


def normalize_phone(value) -> str | None:
    """T3. Any Uzbek phone spelling -> '+998XXXXXXXXX', or None if it isn't a valid Uzbek number."""
    if value is None:
        return None
    digits = re.sub(r"\D", "", str(value))
    if len(digits) == 12 and digits.startswith("998"):
        return "+" + digits
    if len(digits) == 9:
        return "+998" + digits
    if len(digits) == 10 and digits.startswith("8"):
        return "+998" + digits[-9:]
    return None