from scapy.all import Ether, IP, UDP, wrpcap

packet = (
    Ether(src="02:00:00:00:00:47", dst="02:00:00:00:00:01")
    / IP(src="192.0.2.47", dst="192.0.2.1")
    / UDP(sport=52000, dport=9999)
    / b"test sensor reading"
)

wrpcap("/output/unknown-sensor.pcap", [packet])
print("Saved one packet from 192.0.2.47 to unknown-sensor.pcap")