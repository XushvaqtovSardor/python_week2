"""T5–T6: tracking events and delivery metrics."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_datetime

FIELDS = ("event_id", "shipment_id", "type", "ts")


def _is_empty(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def read_events(folder) -> tuple[pd.DataFrame, dict]:
    """T5. Read every *.jsonl file in folder -> (events DataFrame, stats dict)."""
    files = sorted(pathlib.Path(folder).glob("*.jsonl"), key=lambda p: p.name)
    stats = {"files": len(files), "lines": 0, "bad_lines": 0, "duplicates": 0, "events": 0}
    seen: set[str] = set()
    rows = []

    for path in files:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip() == "":
                    continue
                stats["lines"] =stats["lines"]+1
                try:
                    obj = json.loads(line)
                    if not isinstance(obj, dict) or any(_is_empty(obj.get(k)) for k in FIELDS):
                        raise ValueError("bad record")
                    ts = parse_datetime(obj["ts"])
                    if ts is None:
                        raise ValueError("bad ts")
                except (ValueError, TypeError):  # JSONDecodeError is a ValueError
                    stats["bad_lines"] += 1
                    continue
                event_id = obj["event_id"]
                if event_id in seen:
                    stats["duplicates"] += 1
                    continue
                seen.add(event_id)
                rows.append({"event_id": event_id, "shipment_id": obj["shipment_id"],
                             "type": obj["type"], "ts": ts})

    events = pd.DataFrame(rows, columns=list(FIELDS))
    events["ts"] = pd.to_datetime(events["ts"])
    events = events.sort_values(["ts", "event_id"], kind="stable").reset_index(drop=True)
    stats["events"] = len(events)
    return events, stats


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """T6. One row per clean shipment: shipment_id, delivered_at, transit_hours, on_time."""
    delivered = events[events["type"] == "delivered"]
    by_shipment: dict[str, list] = {}
    for sid, ts in zip(delivered["shipment_id"], pd.to_datetime(delivered["ts"])):
        by_shipment.setdefault(sid, []).append(ts)
    for times in by_shipment.values():
        times.sort()

    ids, delivered_at, hours, on_time = [], [], [], []
    for sid, created, promised, status in zip(clean["shipment_id"], pd.to_datetime(clean["created_at"]),
                                              clean["promised_date"], clean["status"]):
        d_at = None
        if status != "cancelled":
            d_at = next((t for t in by_shipment.get(sid, []) if t >= created), None)

        if d_at is None:
            h, ot = None, None
        else:
            h = round((d_at - created).total_seconds() / 3600, 2)
            ot = None if pd.isna(promised) else bool(d_at.date() <= pd.Timestamp(promised).date())

        ids.append(sid)
        delivered_at.append(None if d_at is None else d_at.to_pydatetime())
        hours.append(h)
        on_time.append(ot)

    out = pd.DataFrame({"shipment_id": ids})
    out["delivered_at"] = pd.Series(delivered_at, dtype=object)
    out["transit_hours"] = pd.Series(hours, dtype=object)
    out["on_time"] = pd.Series(on_time, dtype=object)
    return out.sort_values("shipment_id", kind="stable").reset_index(drop=True)