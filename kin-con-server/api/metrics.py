import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Query

from core.db import get_db

router = APIRouter()

_RANGE_MAP = {
    "5m": timedelta(minutes=5),
    "10m": timedelta(minutes=10),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "24h": timedelta(hours=24),
    "1w": timedelta(weeks=1),
}


@router.get("/metrics")
def get_metrics(range: str = Query(default="1h")):
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    delta = _RANGE_MAP.get(range, timedelta(hours=1))
    since = (now - delta).isoformat(timespec="seconds")

    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM request_logs").fetchone()[0]
        today_count = conn.execute(
            "SELECT COUNT(*) FROM request_logs WHERE created_at LIKE ?", (f"{today}%",)
        ).fetchone()[0]
        range_count = conn.execute(
            "SELECT COUNT(*) FROM request_logs WHERE created_at >= ?", (since,)
        ).fetchone()[0]

        range_rows = conn.execute(
            "SELECT created_at FROM request_logs WHERE created_at >= ? ORDER BY created_at ASC",
            (since,),
        ).fetchall()

        tool_rows = conn.execute(
            "SELECT tools_used FROM request_logs WHERE tools_used IS NOT NULL AND created_at >= ?",
            (since,),
        ).fetchall()

    tool_counts: dict[str, int] = {}
    for row in tool_rows:
        try:
            tools = json.loads(row["tools_used"] or "[]")
            for t in tools:
                tool_counts[t] = tool_counts.get(t, 0) + 1
        except Exception:
            pass

    top_tools = sorted(tool_counts.items(), key=lambda x: x[1], reverse=True)[:5]

    time_series = _build_time_series(range_rows, now, delta)

    return {
        "total_requests": total,
        "today_requests": today_count,
        "range_requests": range_count,
        "last_hour_requests": range_count if range == "1h" else None,
        "top_tools": [{"name": n, "count": c} for n, c in top_tools],
        "time_series": time_series,
        "range": range,
    }


def _build_time_series(rows: list, now: datetime, delta: timedelta) -> list[dict]:
    if delta <= timedelta(hours=1):
        bucket_minutes = 5
    elif delta <= timedelta(hours=6):
        bucket_minutes = 30
    elif delta <= timedelta(hours=24):
        bucket_minutes = 60
    else:
        bucket_minutes = 60 * 6

    buckets: dict[str, int] = {}
    bucket_delta = timedelta(minutes=bucket_minutes)
    start = now - delta
    t = start
    while t <= now:
        label = t.strftime("%H:%M") if delta < timedelta(days=1) else t.strftime("%m/%d %H:%M")
        buckets[label] = 0
        t += bucket_delta

    for row in rows:
        try:
            ts = datetime.fromisoformat(row["created_at"])
            offset = int((ts - start).total_seconds() / (bucket_minutes * 60))
            t_bucket = start + timedelta(minutes=bucket_minutes * offset)
            label = t_bucket.strftime("%H:%M") if delta < timedelta(days=1) else t_bucket.strftime("%m/%d %H:%M")
            if label in buckets:
                buckets[label] += 1
        except Exception:
            pass

    return [{"label": k, "count": v} for k, v in buckets.items()]
