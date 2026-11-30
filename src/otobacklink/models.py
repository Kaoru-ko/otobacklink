"""Dataclass dan enum yang dipakai di seluruh paket."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum


class Status(StrEnum):
    """Status akhir untuk satu situs."""

    LIVE = "LIVE"
    LINK_DOMAIN_ONLY = "LINK_DOMAIN_ONLY"
    NOT_FOUND = "NOT_FOUND"
    UNREACHABLE = "UNREACHABLE"
    BLOCKED_ROBOTS = "BLOCKED_ROBOTS"
    MANUAL = "MANUAL"
    DRAFT_READY = "DRAFT_READY"
    NO_CONTACT = "NO_CONTACT"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class Target:
    """Satu baris dari sites.txt."""

    situs: str
    base_url: str
    jenis: str
    url_bukti: str | None
    catatan: str
    line_no: int

    @property
    def dedup_key(self) -> str:
        """Kunci pembanding duplikat: host tanpa awalan www."""
        host = self.situs.lower().rstrip(".")
        return host[4:] if host.startswith("www.") else host


@dataclass(frozen=True)
class Keyword:
    """Satu baris dari keywords.txt."""

    text: str
    url: str

    @property
    def domain(self) -> str:
        """Host tanpa awalan www, dipakai untuk anchor URL telanjang."""
        from urllib.parse import urlsplit

        host = (urlsplit(self.url).hostname or "").lower().rstrip(".")
        return host[4:] if host.startswith("www.") else host


@dataclass(frozen=True)
class Article:
    """Satu artikel dari artikel.txt."""

    text: str
    start_line: int


@dataclass(frozen=True)
class ContactInfo:
    """Kontak publik yang benar-benar ditemukan tertulis di halaman."""

    email: str
    source_url: str
    alternatives: tuple[str, ...] = ()


@dataclass
class Result:
    """Hasil pemrosesan satu situs."""

    status: Status
    situs: str
    jenis: str
    url: str | None = None
    anchor: str | None = None
    rel: str | None = None
    matched_url: str | None = None
    keterangan: str = ""
    checked_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    internal_error: bool = False

    def as_json_dict(self) -> dict[str, object]:
        """Bentuk objek untuk output JSON Lines (field sesuai spesifikasi)."""
        return {
            "status": str(self.status),
            "situs": self.situs,
            "jenis": self.jenis,
            "url": self.url,
            "anchor": self.anchor,
            "rel": self.rel,
            "matched_url": self.matched_url,
            "keterangan": self.keterangan,
            "checked_at": self.checked_at.isoformat(),
        }
