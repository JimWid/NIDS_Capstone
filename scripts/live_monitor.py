"""Capture demo UDP traffic on localhost and score each short PCAP batch."""
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from uuid import uuid4

from scapy.all import AsyncSniffer, conf, wrpcap

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
BATCH_SECONDS = 5
CAPTURE_FILTER = "ip and udp dst port 9999"


def analyze(packets):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    filename = f"live-{timestamp}-{uuid4().hex[:8]}.pcap"
    pcap_path = DATA_DIR / filename
    wrpcap(str(pcap_path), packets)

    print(f"\nAnalyzing {len(packets)} packet(s) from {filename}...", flush=True)
    try:
        result = subprocess.run(
            [
                "docker",
                "compose",
                "run",
                "--rm",
                "-e",
                "DETECTION_MODE=replay",
                "-e",
                "DETECTION_ONESHOT=1",
                "-e",
                f"PCAP_PATH=/data/{filename}",
                "detection",
            ],
            cwd=PROJECT_ROOT,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Analysis could not complete: {error}", flush=True)
        print(f"Capture retained at {pcap_path}.", flush=True)
        return

    if result.returncode:
        print(f"Analysis failed. Capture retained at {pcap_path}.", flush=True)
        return

    pcap_path.unlink()
    print("Batch analysis complete.", flush=True)


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not conf.loopback_name:
        raise SystemExit("Scapy could not find a loopback interface. Install Npcap with loopback support.")

    incoming = Queue()
    ready = Event()
    stopping = Event()

    sensor = AsyncSniffer(
        iface=conf.loopback_name,
        filter=CAPTURE_FILTER,
        store=False,
        prn=incoming.put,
        started_callback=ready.set,
    )
    sensor.start()
    if not ready.wait(timeout=10):
        raise SystemExit("Capture did not start. Check Npcap and the loopback interface.")

    def wait_for_stop():
        input("Capture ON. Press Enter here to stop.\n")
        stopping.set()

    Thread(target=wait_for_stop, daemon=True).start()

    def process_pending():
        batch = []
        while True:
            try:
                batch.append(incoming.get_nowait())
            except Empty:
                break
        if batch:
            analyze(batch)

    try:
        while not stopping.wait(BATCH_SECONDS):
            process_pending()
    finally:
        sensor.stop()
        print("Capture OFF. Processing any remaining packets...", flush=True)
        process_pending()


if __name__ == "__main__":
    main()
