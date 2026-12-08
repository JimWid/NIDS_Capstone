"""Builds the context the assistant sees. The browser only sends a message and an optional
alert id; everything else is looked up here, from the database, by the backend."""
import json

from app.db import one, query
from app.routes.devices import fetch_devices


def build_context(alert_id: str | None) -> dict | None:
    """Returns None if alert_id was given but does not exist."""
    ctx: dict = {}
    if alert_id:
        alert = one("""SELECT id, title, severity, source_ip, destination_ip, detector, status,
                       ts AS timestamp, description, recommendation, flow_count, max_score, evidence
                       FROM alerts WHERE id = %s""", (alert_id,))
        if alert is None:
            return None
        ctx["selected_alert"] = alert
        ctx["highest_scoring_flows_for_alert"] = query("""
            SELECT source_ip, source_port, destination_ip, destination_port, protocol,
                   packets, bytes, ml_score, last_seen
            FROM flows WHERE classification = 'suspicious' AND source_ip = %s AND destination_ip = %s
            ORDER BY ml_score DESC LIMIT 8""", (alert["source_ip"], alert["destination_ip"]))

    ctx["alert_counts_by_severity"] = {r["severity"]: r["n"] for r in query(
        "SELECT severity, COUNT(*)::int AS n FROM alerts WHERE status = 'open' GROUP BY severity")}
    ctx["recent_alerts"] = query("""
        SELECT id, title, severity, source_ip, destination_ip, detector, status, ts AS timestamp,
               flow_count, max_score
        FROM alerts ORDER BY ts DESC LIMIT 10""")
    ctx["flows_last_24h"] = one("""
        SELECT COUNT(*)::int AS total,
               COUNT(*) FILTER (WHERE classification = 'suspicious')::int AS suspicious
        FROM flows WHERE last_seen >= now() - interval '24 hours'""")
    ctx["unknown_devices"] = [d["ip"] for d in fetch_devices() if d["authorization"] == "unknown"][:20]
    return ctx


def to_json(ctx: dict) -> str:
    return json.dumps(ctx, default=str, indent=1)


def plain_summary(ctx: dict) -> str:
    """Used when no LLM key is configured: a plain, truthful readout of the same data."""
    lines = ["(No LLM API key is configured, so this is a plain summary of the data instead of an AI explanation.)"]
    a = ctx.get("selected_alert")
    if a:
        lines.append(f"Alert {a['id']} - {a['title']} (severity {a['severity']}, detector {a['detector']}). "
                     f"{a['description']} Suggested next step: {a['recommendation']}")
    f = ctx["flows_last_24h"]
    lines.append(f"Last 24 hours: {f['total']} flows, {f['suspicious']} flagged suspicious. "
                 f"Open alerts by severity: {ctx['alert_counts_by_severity'] or 'none'}.")
    if ctx["unknown_devices"]:
        lines.append(f"Devices not on the allowlist: {', '.join(ctx['unknown_devices'])}.")
    return "\n".join(lines)
