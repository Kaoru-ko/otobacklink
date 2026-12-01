"""Pemeriksaan alamat yang dipakai parser dan klien HTTP.

Aturannya sama di kedua tempat: hanya nama host publik yang boleh diakses,
sehingga daftar situs atau redirect tidak bisa menunjuk ke jaringan internal.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

MAX_HOST_LENGTH = 253
HOST_LABEL_RE = re.compile(r"^[a-z0-9_-]+(\.[a-z0-9_-]+)*$")
LOCAL_HOSTNAMES = ("localhost", "localhost.localdomain", "ip6-localhost")


def is_private_address(host: str) -> bool:
    """True untuk IP literal yang privat, loopback, link-local, atau reserved."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return not address.is_global


def is_safe_host(host: str) -> bool:
    """Host harus nama domain publik; tanpa port, pemisah path, atau IP privat."""
    if not host or len(host) > MAX_HOST_LENGTH:
        return False
    if ":" in host or "/" in host or "\\" in host:
        return False
    if any(ord(char) < 32 or ord(char) == 127 for char in host):
        return False
    if not HOST_LABEL_RE.fullmatch(host):
        return False
    if host in LOCAL_HOSTNAMES or host.endswith(".localhost"):
        return False
    return not is_private_address(host)


def is_safe_url(url: str) -> bool:
    """True jika URL berskema http/https, tanpa kredensial, dan host-nya aman."""
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    if parsed.username or parsed.password:
        return False
    return is_safe_host((parsed.hostname or "").lower().rstrip("."))
