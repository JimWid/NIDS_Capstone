from pathlib import Path

from scapy.all import Ether, IP, UDP, wrpcap

packets = [
    Ether(src="02:00:00:00:00:10", dst="02:00:00:00:00:01")
    / IP(src="192.0.2.10", dst="192.0.2.1")
    / UDP(sport=51000, dport=9999)
    / f"sensor-reading-{number}".encode()
    for number in range(1, 4)
]

output = Path("/output/sensor-test.pcap")
wrpcap(str(output), packets)
print(f"Saved {len(packets)} packets to {output}")