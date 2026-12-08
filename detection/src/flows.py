"""Packets -> bidirectional flows -> the model's features.

Mirrors CICFlowMeter (the tool that produced CIC-IDS2017) as closely as is practical:
  * a flow = all packets of one 5-tuple, both directions
  * "forward" = direction of the flow's FIRST packet
  * payload byte counts exclude headers (fwd_bytes / bwd_bytes)
  * a flow ends 120 s after it started, or shortly after FIN (both sides) / RST
  * duration is in microseconds, rates are per second
"""
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone

from scapy.layers.inet import ICMP, IP, TCP, UDP
from scapy.layers.inet6 import IPv6
from scapy.layers.l2 import Ether

FLOW_TIMEOUT = float(os.getenv("FLOW_TIMEOUT_S", "120"))  # CIC-IDS2017 used 120 s
CLOSE_GRACE = 1.0  # after FIN/RST, keep absorbing trailing ACKs for this long (packet time)

SYN, RST, FIN, ACK = 0x02, 0x04, 0x01, 0x10


@dataclass
class Parsed:
    src: str
    dst: str
    sport: int
    dport: int
    proto: str
    flags: int
    payload: int
    wire: int
    src_mac: str


def parse(pkt) -> Parsed | None:
    """Scapy packet -> Parsed, or None for anything that is not TCP/UDP/ICMP over IP."""
    if IP in pkt:
        ip = pkt[IP]
        l3_payload = max(0, ip.len - ip.ihl * 4) if ip.len else None
    elif IPv6 in pkt:
        ip = pkt[IPv6]
        l3_payload = ip.plen
    else:
        return None

    flags = 0
    if TCP in pkt:
        l4, proto = pkt[TCP], "TCP"
        sport, dport, flags = l4.sport, l4.dport, int(l4.flags)
        payload = max(0, l3_payload - l4.dataofs * 4) if l3_payload is not None else len(l4.payload)
    elif UDP in pkt:
        l4, proto = pkt[UDP], "UDP"
        sport, dport = l4.sport, l4.dport
        payload = max(0, l4.len - 8) if l4.len else len(l4.payload)
    elif IP in pkt and ICMP in pkt:
        proto, sport, dport = "ICMP", 0, 0
        payload = len(pkt[ICMP].payload)
    else:
        return None

    mac = pkt[Ether].src if Ether in pkt else "00:00:00:00:00:00"
    return Parsed(ip.src, ip.dst, sport, dport, proto, flags, payload, len(pkt), mac)


@dataclass
class Flow:
    src_ip: str            # initiator
    src_port: int
    dst_ip: str            # responder
    dst_port: int
    protocol: str
    start: float           # packet time of first packet
    last: float            # packet time of last packet
    last_wall: float       # wall-clock time of last packet (what we store in the DB)
    fwd_pkts: int = 0
    bwd_pkts: int = 0
    fwd_payload: int = 0
    bwd_payload: int = 0
    wire_bytes: int = 0
    syn: int = 0
    rst: int = 0
    fin_fwd: bool = False
    fin_bwd: bool = False
    closed_at: float | None = None
    macs: dict = field(default_factory=dict)  # ip -> mac, for the devices table


def to_record(f: Flow) -> dict:
    """Finished flow -> dict holding the 11 model features plus display metadata."""
    duration_us = (f.last - f.start) * 1e6
    secs = max(duration_us, 1.0) / 1e6          # avoid divide-by-zero on 1-packet flows
    pkts = f.fwd_pkts + f.bwd_pkts
    payload = f.fwd_payload + f.bwd_payload
    return {
        # --- model features (names must match features.FEATURES) ---
        "dst_port": f.dst_port,
        "duration_us": duration_us,
        "fwd_packets": f.fwd_pkts,
        "bwd_packets": f.bwd_pkts,
        "fwd_bytes": f.fwd_payload,
        "bwd_bytes": f.bwd_payload,
        "bytes_per_sec": payload / secs,
        "packets_per_sec": pkts / secs,
        "mean_pkt_len": payload / pkts if pkts else 0.0,
        "syn_flags": f.syn,
        "rst_flags": f.rst,
        # --- display / storage ---
        "source_ip": f.src_ip,
        "source_port": f.src_port,
        "destination_ip": f.dst_ip,
        "destination_port": f.dst_port,
        "protocol": f.protocol,
        "packets": pkts,
        "bytes": f.wire_bytes,
        "last_seen": datetime.fromtimestamp(f.last_wall, tz=timezone.utc),
        "macs": f.macs,
    }


class FlowTracker:
    def __init__(self, timeout: float = FLOW_TIMEOUT):
        self.timeout = timeout
        self.flows: dict = {}
        self._last_sweep: float | None = None

    def add(self, pkt, ts: float, wall: float) -> list[Flow]:
        """Feed one packet; returns flows that finished as a result."""
        done = self.sweep(ts)
        p = parse(pkt)
        if p is None:
            return done

        key = (p.proto,) + tuple(sorted([(p.src, p.sport), (p.dst, p.dport)]))
        f = self.flows.get(key)
        if f is not None:
            expired = ts - f.start >= self.timeout
            closed = f.closed_at is not None and (
                ts - f.closed_at >= CLOSE_GRACE or (p.flags & SYN and not p.flags & ACK)
            )
            if expired or closed:           # old flow is over; this packet starts a new one
                done.append(self.flows.pop(key))
                f = None
        if f is None:
            f = Flow(p.src, p.sport, p.dst, p.dport, p.proto, ts, ts, wall)
            self.flows[key] = f

        forward = (p.src, p.sport) == (f.src_ip, f.src_port)
        if forward:
            f.fwd_pkts += 1
            f.fwd_payload += p.payload
        else:
            f.bwd_pkts += 1
            f.bwd_payload += p.payload
        f.wire_bytes += p.wire
        f.last, f.last_wall = ts, wall
        f.macs[p.src] = p.src_mac
        if p.flags & SYN:
            f.syn += 1
        if p.flags & RST:
            f.rst += 1
            f.closed_at = f.closed_at or ts
        if p.flags & FIN:
            if forward:
                f.fin_fwd = True
            else:
                f.fin_bwd = True
            if f.fin_fwd and f.fin_bwd:
                f.closed_at = f.closed_at or ts
        return done

    def sweep(self, now: float) -> list[Flow]:
        """Finish flows that timed out or were closed. Runs at most once per second of capture time."""
        if self._last_sweep is not None and now - self._last_sweep < 1.0:
            return []
        self._last_sweep = now
        done = []
        for key, f in list(self.flows.items()):
            if now - f.start >= self.timeout or (
                f.closed_at is not None and now - f.closed_at >= CLOSE_GRACE
            ):
                done.append(self.flows.pop(key))
        return done

    def flush_all(self) -> list[Flow]:
        done = list(self.flows.values())
        self.flows.clear()
        return done
