import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

import joblib
import psycopg
from scapy.all import Ether, IP, UDP, PcapReader

from features import FEATURE_NAMES, extract_features


def record_unknown_device(connection, capture_id, source, destination, seen):
    alert_id = f"UNKNOWN-{capture_id[:16]}-{source}"

    connection.execute(
        """
        INSERT INTO alerts (
            id, title, severity, source_ip, destination_ip,
            detector, status, ts, description, recommendation
        )
        VALUES (
            %s, 'Unrecognized source device', 'low', %s, %s,
            'rule', 'open', %s, %s, %s
        )
        ON CONFLICT (id) DO NOTHING
        """,
        (
            alert_id,
            source,
            destination,
            seen,
            f"Source {source} appeared in the capture and is absent "
            "from the lab allowlist.",
            "Check the device inventory and confirm whether this address is expected.",
        ),
    )


def replay(path):
    # Load the same model and feature order used during training.
    model_path = Path(os.environ.get("MODEL_PATH", "/models/sensor_batch_v1.joblib"))
    bundle = joblib.load(model_path)
    if bundle["feature_names"] != list(FEATURE_NAMES):
        raise ValueError("The model and replay reader use different features.")
    model = bundle["model"]

    allowlist_path = Path(__file__).with_name("approved_devices.txt")
    approved_sources = set(allowlist_path.read_text().split())

    # A saved capture gets the same ID every time it is replayed.
    capture_id = hashlib.sha256(path.read_bytes()).hexdigest()
    devices = {}
    flows = {}

    # Read IPv4 UDP packets and group them by addresses and ports.
    with PcapReader(str(path)) as reader:
        for packet in reader:
            if IP not in packet or packet[IP].proto != 17 or UDP not in packet:
                continue

            ip = packet[IP]
            udp = packet[UDP]
            seen = datetime.fromtimestamp(float(packet.time), timezone.utc)

            if Ether in packet:
                mac = packet[Ether].src.lower()
                if mac not in devices or seen >= devices[mac]["last_seen"]:
                    devices[mac] = {"ip": ip.src, "last_seen": seen}

            key = (ip.src, udp.sport, ip.dst, udp.dport)
            if key not in flows:
                flows[key] = {"packets": 0, "bytes": 0, "last_seen": seen}

            flow = flows[key]
            flow["packets"] += 1
            flow["bytes"] += len(packet)
            flow["last_seen"] = max(flow["last_seen"], seen)

    # All database writes take place inside this block.
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        for mac, device in devices.items():
            ip_address = device["ip"]
            authorization = "authorized" if ip_address in approved_sources else "unknown"

            connection.execute(
                """
                INSERT INTO devices (
                    id, name, ip, mac, os, "authorization", last_seen
                )
                VALUES (%s, %s, %s, %s, 'Unknown', %s, %s)
                ON CONFLICT (mac) DO UPDATE SET
                    ip = EXCLUDED.ip,
                    "authorization" = EXCLUDED."authorization",
                    last_seen = EXCLUDED.last_seen
                WHERE EXCLUDED.last_seen >= devices.last_seen
                """,
                (
                    f"DEV-{mac.replace(':', '')}",
                    f"Observed device {mac}",
                    ip_address,
                    mac,
                    authorization,
                    device["last_seen"],
                ),
            )

        for key, flow in flows.items():
            source, source_port, destination, destination_port = key
            flow_id = (
                f"pcap-{capture_id}-{source}-{source_port}-"
                f"{destination}-{destination_port}-udp"
            )

            features = extract_features(flow["packets"], flow["bytes"])
            values = [features[name] for name in FEATURE_NAMES]
            prediction = model.predict([values])[0]
            classification = "suspicious" if prediction == "anomalous" else "benign"

            print(f"ML prediction: {prediction} for {source}:{source_port}")
            print(
                f"Flow {source}:{source_port} -> "
                f"{destination}:{destination_port}: {features}"
            )

            if source not in approved_sources:
                record_unknown_device(
                    connection, capture_id, source, destination, flow["last_seen"]
                )

            connection.execute(
                """
                INSERT INTO flows (
                    id, source_ip, source_port, destination_ip, destination_port,
                    protocol, packets, bytes, classification, last_seen
                )
                VALUES (%s, %s, %s, %s, %s, 'UDP', %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    classification = EXCLUDED.classification
                """,
                (
                    flow_id,
                    source,
                    source_port,
                    destination,
                    destination_port,
                    flow["packets"],
                    flow["bytes"],
                    classification,
                    flow["last_seen"],
                ),
            )

            if prediction == "anomalous":
                connection.execute(
                    """
                    INSERT INTO alerts (
                        id, title, severity, source_ip, destination_ip,
                        detector, status, ts, description, recommendation
                    )
                    VALUES (%s, %s, 'low', %s, %s, 'ml', 'open', %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        f"ML-BATCH-V1-{flow_id}",
                        "Unusual sensor batch size",
                        source,
                        destination,
                        flow["last_seen"],
                        f"The sensor batch model flagged a flow containing "
                        f"{flow['packets']} packets and {flow['bytes']} bytes.",
                        "Check whether the sensor was expected to send a batch of readings.",
                    ),
                )

        # Run once per capture, while the database connection is still open.
        connection.execute(
            """
            INSERT INTO replay_status (id, completed_at)
            VALUES (1, clock_timestamp())
            ON CONFLICT (id) DO UPDATE
            SET completed_at = EXCLUDED.completed_at
            """
        )

    total_packets = sum(flow["packets"] for flow in flows.values())
    print(f"Replay complete: read {total_packets} UDP packets across {len(flows)} flow(s).")


if __name__ == "__main__":
    replay(Path(os.environ["PCAP_PATH"]))