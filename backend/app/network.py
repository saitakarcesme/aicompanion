from __future__ import annotations

import ipaddress
import socket


def detect_lan_ipv4() -> str:
    candidates = []

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            candidates.append(probe.getsockname()[0])
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        candidates.extend(
            address[4][0]
            for address in socket.getaddrinfo(hostname, None, socket.AF_INET)
            if address and address[4]
        )
    except OSError:
        pass

    for candidate in candidates:
        if is_phone_reachable_ipv4(candidate):
            return candidate
    return ""


def is_phone_reachable_ipv4(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return bool(address.version == 4 and address.is_private and not address.is_loopback and not address.is_link_local)


def is_local_host(value: str) -> bool:
    normalized = value.lower().strip("[]")
    return normalized in {"localhost", "127.0.0.1", "::1"}


def join_url(base: str, path: str = "") -> str:
    if not base:
        return ""
    return f"{base.rstrip('/')}/{path.lstrip('/')}" if path else base.rstrip("/")
