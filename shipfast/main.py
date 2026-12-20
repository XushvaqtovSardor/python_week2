from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys

import pandas as pd

from .api import ApiClient
from .cleaning import clean_shipments, load_reference, read_shipments
from .events import delivery_metrics, read_events
from .report import carrier_report


def _blank(v) -> bool:
    return v is None or (not isinstance(v, (str, bool)) and pd.isna(v))


def _fmt(v, formatter):
    return "" if _blank(v) else formatter(v)


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def _dt(v):
    return pd.Timestamp(v).strftime("%Y-%m-%d %H:%M:%S")


def _d(v):
    return pd.Timestamp(v).strftime("%Y-%m-%d")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--api-url", required=True)
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--dsn", help="optional: also load the clean shipments into PostgreSQL")
    a = ap.parse_args(argv)

    data, out = pathlib.Path(a.data), pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    carriers, cities = load_reference(data)
    raw = read_shipments(data / "shipments.csv")
    clean, rejects = clean_shipments(raw, carriers, cities)

    events, event_stats = read_events(data / "events")
    metrics = delivery_metrics(clean, events)

    client = ApiClient(a.api_url, a.api_key)
    report = carrier_report(clean, metrics, carriers, client.get_rate)
    customers = client.get_all_customers()

    if a.dsn:
        from .load import load_shipments
        load_shipments(clean, a.dsn)

    _write_csv(out / "clean_shipments.csv", list(clean.columns), (
        [r.shipment_id, _fmt(r.customer_phone, str), r.carrier_code, r.origin_city, r.dest_city,
         _fmt(r.created_at, _dt), _fmt(r.promised_date, _d), _fmt(r.weight_kg, lambda v: f"{v:.3f}"),
         _fmt(r.cost, lambda v: f"{v:.2f}"), r.currency, r.status, _fmt(r.updated_at, _dt)]
        for r in clean.itertuples(index=False)))

    _write_csv(out / "rejects.csv", ["row", "shipment_id", "reason"],
               ([r.row, r.shipment_id, r.reason] for r in rejects.itertuples(index=False)))

    _write_csv(out / "delivery_metrics.csv", list(metrics.columns), (
        [r.shipment_id, _fmt(r.delivered_at, _dt), _fmt(r.transit_hours, lambda v: f"{v:.2f}"),
         _fmt(r.on_time, lambda v: "true" if v else "false")]
        for r in metrics.itertuples(index=False)))

    _write_csv(out / "carrier_report.csv", list(report.columns), (
        [r.carrier_code, r.carrier_name, r.shipments, r.delivered, _fmt(r.on_time_rate, lambda v: f"{v:.4f}"),
         _fmt(r.avg_transit_hours, lambda v: f"{v:.2f}"), _fmt(r.revenue_usd, lambda v: f"{v:.2f}")]
        for r in report.itertuples(index=False)))

    summary = {
        "rows_read": len(raw),
        "clean": len(clean),
        "rejected": len(rejects),
        "rejects_by_reason": {k: int(v) for k, v in rejects["reason"].value_counts().sort_index().items()},
        "events": event_stats,
        "customers": len(customers),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())