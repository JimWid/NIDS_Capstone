from datetime import datetime, timezone

from fastapi import APIRouter

from app.db import one, query

router = APIRouter()
STALE_AFTER_S = 60


@router.get("/health")
def health():
    row = one("SELECT capture_mode, updated_at FROM sensor_status WHERE id = 1")
    now = datetime.now(timezone.utc)
    if row is None:
        return {"status": "no sensor heartbeat yet", "capture_mode": "unknown",
                "updated_at": now.isoformat()}
    age = (now - row["updated_at"]).total_seconds()
    status = "ok" if age <= STALE_AFTER_S else f"stale: no sensor heartbeat for {int(age)}s"
    return {"status": status, "capture_mode": row["capture_mode"],
            "updated_at": row["updated_at"].isoformat()}


@router.get("/stats")
def stats():
    # One query, so totals, the chart and the protocol split always agree.
    rows = query("""
        SELECT date_trunc('hour', last_seen) AS hour, protocol,
               SUM(packets)::bigint AS packets, SUM(bytes)::bigint AS bytes
        FROM flows WHERE last_seen >= now() - interval '24 hours'
        GROUP BY 1, 2 ORDER BY 1""")
    by_hour: dict = {}
    by_proto: dict = {}
    for r in rows:
        by_hour[r["hour"]] = by_hour.get(r["hour"], 0) + r["packets"]
        by_proto[r["protocol"]] = by_proto.get(r["protocol"], 0) + r["packets"]
    return {
        "window_label": "Last 24 hours",
        "packets": sum(r["packets"] for r in rows),
        "bytes": sum(r["bytes"] for r in rows),
        "traffic": [{"timestamp": h.isoformat(), "packets": p} for h, p in sorted(by_hour.items())],
        "protocols": [{"protocol": k, "packets": v}
                      for k, v in sorted(by_proto.items(), key=lambda kv: -kv[1])],
    }
