import os

import psycopg
from fastapi import FastAPI
from psycopg.rows import dict_row
from fastapi import HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="NIDS Backend")


@app.get("/alerts")
def get_alerts():
    query = """
        SELECT id, title, severity,
               host(source_ip) AS source_ip,
               host(destination_ip) AS destination_ip,
               detector, status, timestamp, description, recommendation
        FROM alerts
        ORDER BY timestamp DESC, id
    """
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        return connection.execute(query).fetchall()

@app.get("/connections")
def get_connections():
    query = """
        SELECT id, host(source_ip) AS source_ip, source_port,
               host(destination_ip) AS destination_ip, destination_port,
               protocol, packets, bytes, classification, last_seen
        FROM flows
        ORDER BY last_seen DESC, id
    """
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        return connection.execute(query).fetchall()

@app.get("/stats")
def get_stats():
    query = """
        SELECT date_trunc('hour', last_seen, 'UTC') AS hour,
               protocol,
               SUM(packets) AS packets,
               SUM(bytes) AS bytes
        FROM flows
        GROUP BY hour, protocol
        ORDER BY hour, protocol
    """

    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        rows = connection.execute(query).fetchall()

    packets_by_hour = {}
    packets_by_protocol = {}
    total_bytes = 0

    for row in rows:
        hour = row["hour"]
        protocol = row["protocol"]
        packets = int(row["packets"])

        packets_by_hour[hour] = packets_by_hour.get(hour, 0) + packets
        packets_by_protocol[protocol] = packets_by_protocol.get(protocol, 0) + packets
        total_bytes += int(row["bytes"])

    return {
        "window_label": "All recorded flows",
        "packets": sum(packets_by_hour.values()),
        "bytes": total_bytes,
        "traffic": [
            {"timestamp": hour, "packets": count}
            for hour, count in packets_by_hour.items()
        ],
        "protocols": [
            {"protocol": protocol, "packets": count}
            for protocol, count in sorted(packets_by_protocol.items())
        ],
    }

@app.get("/devices")
def get_devices():
    query = """
        SELECT id, name, host(ip) AS ip, mac::text AS mac, os,
               "authorization", status, last_seen
        FROM devices
        ORDER BY last_seen DESC, id
    """
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        return connection.execute(query).fetchall()

@app.get("/health")
def get_health():
    query = """
        SELECT
            CASE WHEN completed_at IS NULL
                 THEN 'awaiting replay' ELSE 'ok' END AS status,
            CASE WHEN completed_at IS NULL
                 THEN 'idle' ELSE 'replay' END AS capture_mode,
            COALESCE(completed_at, CURRENT_TIMESTAMP) AS updated_at
        FROM (SELECT MAX(completed_at) AS completed_at FROM replay_status) AS latest
    """
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        return connection.execute(query).fetchone()

class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    alert_id: str | None = None


@app.post("/assistant")
def explain_alert(request: AssistantRequest):
    if not request.message.strip():
        raise HTTPException(status_code=422, detail="Enter a question.")

    if not request.alert_id:
        return {
            "reply": "Select an alert to see what triggered it and what to check next."
        }

    query = """
        SELECT title, detector, severity, host(source_ip) AS source_ip,
               description, recommendation
        FROM alerts
        WHERE id = %s
    """
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        alert = connection.execute(query, (request.alert_id,)).fetchone()

    if alert is None:
        raise HTTPException(status_code=404, detail="This alert could not be found.")

    detector_name = "machine-learning model" if alert["detector"] == "ml" else "rule"
    reply = (
        f"{alert['title']}. The {detector_name} flagged activity from "
        f"{alert['source_ip']} with {alert['severity']} severity. "
        f"{alert['description']} Suggested next step: {alert['recommendation']}"
    )
    return {"reply": reply}