import subprocess
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from uuid import uuid4

from scapy.all import AsyncSniffer, conf, wrpcap


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
BATCH_SECONDS = 5


def analyze(packets):
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"live-{timestamp}-{uuid4().hex[:8]}.pcap"
    wrpcap(str(DATA / filename), packets)

    print(f"\nAnalyzing {len(packets)} packet(s) from {filename}...", flush=True)
    result = subprocess.run(
        [
            "docker", "compose", "-p", "nids-live", "run",
            "--rm", "--no-deps",
            "-e", f"PCAP_PATH=/data/{filename}",
            "detection",
        ],
        cwd=ROOT,
    )
    if result.returncode:
        print(f"Analysis failed. The capture is saved at {DATA / filename}.", flush=True)


def main():
    DATA.mkdir(exist_ok=True)
    incoming = Queue()
    ready = Event()
    stopping = Event()

    sensor = AsyncSniffer(
        iface=conf.loopback_name,
        filter="ip and udp dst port 9999",
        store=False,
        prn=lambda packet: incoming.put(packet),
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