"""LAN network discovery helpers for ESP32-C3, ESP8266, and mobile dashboard."""

from __future__ import annotations

import socket


def get_lan_ips() -> list[str]:
    """Return likely LAN IPv4 addresses for this PC (excluding loopback/link-local)."""
    ips: list[str] = []
    try:
        # Probe outbound route without sending traffic
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            primary = s.getsockname()[0]
            if primary and not primary.startswith("127."):
                ips.append(primary)
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = str(info[4][0])
            if ip not in ips and not ip.startswith("127.") and not ip.startswith("169.254."):
                ips.append(ip)
    except OSError:
        pass

    return ips or ["127.0.0.1"]


def get_primary_lan_ip() -> str:
    return get_lan_ips()[0]
