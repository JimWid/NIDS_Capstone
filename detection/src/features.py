FEATURE_NAMES = ("packet_count", "total_bytes", "mean_packet_bytes")


def extract_features(packet_count, total_bytes):
    if packet_count <= 0:
        raise ValueError("A captured flow must contain at least one packet.")
    if total_bytes < 0:
        raise ValueError("Total bytes cannot be negative.")

    return {
        "packet_count": packet_count,
        "total_bytes": total_bytes,
        "mean_packet_bytes": total_bytes / packet_count,
    }