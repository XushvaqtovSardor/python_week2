from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    """T8. One row per carrier in carriers.json, sorted by carrier_code. get_rate(date, currency) -> float."""
    df = clean.merge(metrics[["shipment_id", "delivered_at", "transit_hours", "on_time"]], on="shipment_id", how="left")
    df = df[df["status"] != "cancelled"]

    rows = []
    for carrier in sorted(carriers, key=lambda c: c["code"]):
        sub = df[df["carrier_code"] == carrier["code"]]
        delivered = sub[sub["delivered_at"].notna()]
        judged = [x for x in sub["on_time"] if x is not None and not pd.isna(x)]
        hours = [h for h in delivered["transit_hours"] if h is not None and not pd.isna(h)]
        revenue = sum(float(cost) / get_rate(created.date(), currency)
                      for cost, created, currency in zip(sub["cost"], sub["created_at"], sub["currency"]))
        rows.append({
            "carrier_code": carrier["code"],
            "carrier_name": carrier["name"],
            "shipments": len(sub),
            "delivered": len(delivered),
            "on_time_rate": round(sum(bool(x) for x in judged) / len(judged), 4) if judged else None,
            "avg_transit_hours": round(sum(hours) / len(hours), 2) if hours else None,
            "revenue_usd": round(revenue, 2) if len(sub) else 0.0,
        })
    out = pd.DataFrame(rows, columns=REPORT_COLUMNS)
    for col in ("on_time_rate", "avg_transit_hours"):
        out[col] = pd.Series(out[col].tolist(), dtype=object)
    return out