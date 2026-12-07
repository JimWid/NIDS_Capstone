import csv
import random
from pathlib import Path

import joblib
from scapy.all import Ether, IP, UDP, PcapReader, wrpcap
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.tree import DecisionTreeClassifier

from features import FEATURE_NAMES, extract_features


DATA_DIR = Path("/work/data/sensor_demo")
MODEL_DIR = Path("/work/models")
LABELS = ["benign", "anomalous"]


def make_capture(path, label, rng):
    # Both scenarios use the same device, protocol, and destination.
    # The overlapping ranges represent some ordinary and unusual batches
    # that look alike when measured only by packet and byte counts.
    packet_count = rng.randint(2, 12) if label == "benign" else rng.randint(9, 25)
    packets = []

    for _ in range(packet_count):
        payload = b"s" * rng.randint(20, 60)
        packet = (
            Ether(src="02:00:00:00:00:10", dst="02:00:00:00:00:01")
            / IP(src="192.0.2.10", dst="192.0.2.1")
            / UDP(sport=51000, dport=9999)
            / payload
        )
        packets.append(packet)

    wrpcap(str(path), packets)


def read_features(path):
    packet_count = 0
    total_bytes = 0

    with PcapReader(str(path)) as reader:
        for packet in reader:
            if IP in packet and UDP in packet:
                packet_count += 1
                total_bytes += len(packet)

    return extract_features(packet_count, total_bytes)


def make_split(name, captures_per_label, seed):
    folder = DATA_DIR / name
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    rows = []

    for label in LABELS:
        for number in range(captures_per_label):
            path = folder / f"{label}-{number:02d}.pcap"
            make_capture(path, label, rng)
            rows.append({
                "capture": path.name,
                "label": label,
                **read_features(path),
            })

    with (folder / "manifest.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["capture", "label", *FEATURE_NAMES])
        writer.writeheader()
        writer.writerows(rows)

    inputs = [[row[name] for name in FEATURE_NAMES] for row in rows]
    labels = [row["label"] for row in rows]
    return inputs, labels


def main():
    train_x, train_y = make_split("train", captures_per_label=20, seed=21)
    test_x, test_y = make_split("evaluation", captures_per_label=10, seed=84)

    model = DecisionTreeClassifier(max_depth=2, random_state=21)
    model.fit(train_x, train_y)
    predictions = model.predict(test_x)

    matrix = confusion_matrix(test_y, predictions, labels=LABELS)
    report = classification_report(
        test_y, predictions, labels=LABELS, digits=3, zero_division=0
    )
    summary = (
        "Sensor batch-size experiment\n"
        f"Training captures: {len(train_y)}\n"
        f"Held-out evaluation captures: {len(test_y)}\n"
        "Confusion matrix: rows = actual, columns = predicted\n"
        f"Label order: {LABELS}\n{matrix}\n\n{report}"
    )
    print(summary)
    (DATA_DIR / "evaluation.txt").write_text(summary, encoding="utf-8")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": model, "feature_names": list(FEATURE_NAMES)},
        MODEL_DIR / "sensor_batch_v1.joblib",
    )


if __name__ == "__main__":
    main()