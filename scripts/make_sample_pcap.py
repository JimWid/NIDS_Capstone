"""Writes data/sample.pcap: ~2 minutes of benign traffic plus a port scan and a SYN flood.

    python scripts/make_sample_pcap.py

SYNTHETIC. It exists so the pipeline can be run end to end without a real capture. How the
model scores it says little about real-world accuracy. For a real test, replay a pcap from the
CIC-IDS2017 PCAPs download (same dataset the model trained on) by setting PCAP_PATH.
"""
import random
from pathlib import Path

from scapy.all import Ether, IP, ICMP, TCP, UDP, Raw, wrpcap

random.seed(7)
T0 = 1_700_000_000.0
pkts = []


def add(p, t):
    p.time = t
    pkts.append(p)


def eth(src_mac, dst_mac):
    return Ether(src=src_mac, dst=dst_mac)


CLIENTS = {f"192.168.10.{i}": f"02:00:00:00:10:{i:02x}" for i in range(10, 16)}
SERVERS = {"192.168.10.5": "02:00:00:00:05:05", "192.168.10.3": "02:00:00:00:03:03"}
ATTACKER, ATT_MAC = "192.168.10.99", "02:00:00:00:99:99"


def tcp_session(t, c_ip, s_ip, dport, n_data):
    cm, sm = CLIENTS.get(c_ip, ATT_MAC), SERVERS[s_ip]
    sport = random.randint(40000, 60000)
    seq = random.randint(1000, 90000)
    add(eth(cm, sm) / IP(src=c_ip, dst=s_ip) / TCP(sport=sport, dport=dport, flags="S", seq=seq), t)
    add(eth(sm, cm) / IP(src=s_ip, dst=c_ip) / TCP(sport=dport, dport=sport, flags="SA", seq=5000, ack=seq + 1), t + .01)
    add(eth(cm, sm) / IP(src=c_ip, dst=s_ip) / TCP(sport=sport, dport=dport, flags="A", seq=seq + 1, ack=5001), t + .02)
    tt = t + .03
    for _ in range(n_data):
        add(eth(cm, sm) / IP(src=c_ip, dst=s_ip) / TCP(sport=sport, dport=dport, flags="PA") / Raw(b"x" * random.randint(100, 600)), tt)
        tt += .02
        add(eth(sm, cm) / IP(src=s_ip, dst=c_ip) / TCP(sport=dport, dport=sport, flags="PA") / Raw(b"y" * random.randint(400, 1400)), tt)
        tt += .03
    add(eth(cm, sm) / IP(src=c_ip, dst=s_ip) / TCP(sport=sport, dport=dport, flags="FA"), tt)
    add(eth(sm, cm) / IP(src=s_ip, dst=c_ip) / TCP(sport=dport, dport=sport, flags="FA"), tt + .01)
    add(eth(cm, sm) / IP(src=c_ip, dst=s_ip) / TCP(sport=sport, dport=dport, flags="A"), tt + .02)


# benign: web/ssh sessions, DNS lookups, pings
for i in range(150):
    t = T0 + i * 0.8 + random.random()
    c = random.choice(list(CLIENTS))
    s = random.choice(list(SERVERS))
    tcp_session(t, c, s, random.choice([80, 443, 443, 22, 8080]), random.randint(2, 12))
    if i % 3 == 0:
        sp = random.randint(30000, 60000)
        add(eth(CLIENTS[c], SERVERS["192.168.10.3"]) / IP(src=c, dst="192.168.10.3") / UDP(sport=sp, dport=53) / Raw(b"q" * 40), t + .5)
        add(eth(SERVERS["192.168.10.3"], CLIENTS[c]) / IP(src="192.168.10.3", dst=c) / UDP(sport=53, dport=sp) / Raw(b"a" * 90), t + .52)
    if i % 10 == 0:
        add(eth(CLIENTS[c], SERVERS[s]) / IP(src=c, dst=s) / ICMP() / Raw(b"p" * 32), t + .7)
        add(eth(SERVERS[s], CLIENTS[c]) / IP(src=s, dst=c) / ICMP(type=0) / Raw(b"p" * 32), t + .71)

# port scan: attacker SYNs 300 ports on .5, target resets almost everything
for i, port in enumerate(random.sample(range(1, 4000), 300)):
    t = T0 + 40 + i * 0.01
    sport = random.randint(40000, 60000)
    add(eth(ATT_MAC, SERVERS["192.168.10.5"]) / IP(src=ATTACKER, dst="192.168.10.5") / TCP(sport=sport, dport=port, flags="S"), t)
    if port not in (22, 80, 443):
        add(eth(SERVERS["192.168.10.5"], ATT_MAC) / IP(src="192.168.10.5", dst=ATTACKER) / TCP(sport=port, dport=sport, flags="RA"), t + .001)

# SYN flood on port 80 from the same attacker: many short, unanswered, heavy flows
for i in range(400):
    t = T0 + 70 + i * 0.005
    for k in range(6):
        add(eth(ATT_MAC, SERVERS["192.168.10.5"]) / IP(src=ATTACKER, dst="192.168.10.5") / TCP(sport=10000 + i, dport=80, flags="S"), t + k * 0.0004)

pkts.sort(key=lambda p: p.time)
Path("data").mkdir(exist_ok=True)
wrpcap("data/sample.pcap", pkts)
print(f"wrote data/sample.pcap with {len(pkts)} packets")
