from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight  # noqa: F401

CLEAN_COLUMNS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
                 "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]

VALID_STATUSES = {"created", "in_transit", "delivered", "cancelled", "lost"}


def load_reference(data_dir) -> tuple[list[dict], dict]:
    """Given: returns (carriers, cities) from carriers.json and cities.json."""
    d = pathlib.Path(data_dir)
    carriers = json.loads((d / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    cities = json.loads((d / "cities.json").read_text(encoding="utf-8"))
    return carriers, cities


def read_shipments(path) -> pd.DataFrame:
    """Given: every column as a string, empty cells as "" (not NaN)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def _normalize_status(value) -> str:
    s = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    return "cancelled" if s == "canceled" else s


def _positive(parser, value):
    """Parse and require a value > 0; return None if empty, unparsable or <= 0."""
    try:
        result = parser(value)
    except (ValueError, ArithmeticError):
        return None
    if result is None or result <= 0:
        return None
    return result


def clean_shipments(raw: pd.DataFrame, carriers: list[dict], cities: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T4. Returns (clean, rejects). See TASKS.md for the exact rules, columns and order."""
    carrier_codes = {str(c["code"]).strip().upper() for c in carriers}
    city_lookup = {}
    for canonical, aliases in cities.items():
        for name in [canonical, *aliases]:
            city_lookup[str(name).strip().casefold()] = canonical

    rejects: list[tuple[int, str, str]] = []
    latest: dict[str, tuple] = {}  # shipment_id -> (updated_at, row_number, record)

    for n, rec in enumerate(raw.to_dict("records"), start=1):
        sid = str(rec.get("shipment_id", "")).strip()
        if sid == "":
            rejects.append((n, "", "MISSING_ID"))
            continue
        updated = parse_datetime(rec["updated_at"])
        if sid not in latest or updated >= latest[sid][0]:
            latest[sid] = (updated, n, rec)

    clean_rows = []
    for sid, (updated, n, rec) in latest.items():
        try:
            created = parse_datetime(rec["created_at"])
            promised = parse_date(rec["promised_date"])
            if created is None:
                raise ValueError("empty created_at")
        except ValueError:
            rejects.append((n, sid, "BAD_DATE"))
            continue

        weight = _positive(parse_weight, rec["weight_kg"])
        if weight is None:
            rejects.append((n, sid, "BAD_WEIGHT"))
            continue

        cost = _positive(parse_amount, rec["cost"])
        if cost is None:
            rejects.append((n, sid, "BAD_COST"))
            continue

        carrier = str(rec["carrier_code"]).strip().upper()
        if carrier not in carrier_codes:
            rejects.append((n, sid, "UNKNOWN_CARRIER"))
            continue

        origin = city_lookup.get(str(rec["origin_city"]).strip().casefold())
        dest = city_lookup.get(str(rec["dest_city"]).strip().casefold())
        if origin is None or dest is None:
            rejects.append((n, sid, "UNKNOWN_CITY"))
            continue

        status = _normalize_status(rec["status"])
        if status not in VALID_STATUSES:
            rejects.append((n, sid, "BAD_STATUS"))
            continue

        clean_rows.append({
            "shipment_id": sid,
            "customer_phone": normalize_phone(rec["customer_phone"]),
            "carrier_code": carrier,
            "origin_city": origin,
            "dest_city": dest,
            "created_at": created,
            "promised_date": promised,
            "weight_kg": weight,
            "cost": cost,
            "currency": str(rec["currency"]).strip().upper(),
            "status": status,
            "updated_at": updated,
        })

    clean = pd.DataFrame(clean_rows, columns=CLEAN_COLUMNS)
    clean = clean.sort_values("shipment_id", kind="stable").reset_index(drop=True)
    clean["created_at"] = pd.to_datetime(clean["created_at"])
    clean["updated_at"] = pd.to_datetime(clean["updated_at"])
    clean["weight_kg"] = clean["weight_kg"].astype(float)
    for col in ("customer_phone", "promised_date", "cost"):
        clean[col] = pd.Series(clean[col].tolist(), dtype=object)

    rejects_df = pd.DataFrame(rejects, columns=["row", "shipment_id", "reason"])
    rejects_df = rejects_df.sort_values("row", kind="stable").reset_index(drop=True)
    rejects_df["row"] = rejects_df["row"].astype(int)
    return clean, rejects_df