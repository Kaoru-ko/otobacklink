"""Alur VERIFY: cocokkan link di halaman bukti dengan URL tujuan."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from .http import HttpClient
from .models import Status


@dataclass(frozen=True)
class LinkCheck:
    """Hasil pencocokan satu URL tujuan terhadap semua <a href> di halaman."""

    status: Status
    href: str | None
    rel: str | None
    keterangan: str


def normalize_url(url: str) -> str:
    """Buang fragment dan trailing slash; skema dan host disamakan huruf kecil."""
    cleaned, _ = urldefrag(url.strip())
    parts = urlsplit(cleaned)
    if not parts.scheme or not parts.hostname:
        return cleaned.rstrip("/")
    host = parts.hostname.lower()
    netloc = host + (f":{parts.port}" if parts.port else "")
    if parts.username:
        auth = parts.username
        if parts.password:
            auth = f"{auth}:{parts.password}"
        netloc = f"{auth}@{netloc}"
    return urlunsplit(
        (parts.scheme.lower(), netloc, parts.path.rstrip("/"), parts.query, "")
    )


def normalize_domain(url: str) -> str:
    """Host tanpa awalan www, untuk perbandingan domain."""
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def _rel_value(rel: object) -> str | None:
    if isinstance(rel, str):
        return rel.strip().lower()
    if isinstance(rel, list):
        return " ".join(str(item).lower() for item in rel)
    return None


def is_dofollow(rel: str | None) -> bool:
    """Link tanpa rel nofollow dihitung dofollow."""
    if not rel:
        return True
    return "nofollow" not in rel.split()


def extract_links(page_url: str, html: str) -> list[tuple[str, str | None]]:
    """Ambil semua (href absolut yang dinormalisasi, nilai rel) dari halaman."""
    soup = BeautifulSoup(html, "lxml")
    links: list[tuple[str, str | None]] = []
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        links.append((normalize_url(urljoin(page_url, href)), _rel_value(anchor.get("rel"))))
    return links


def match_links(page_url: str, html: str, target_url: str) -> LinkCheck:
    """Cocokkan URL tujuan dengan link yang ada di halaman."""
    wanted = normalize_url(target_url)
    wanted_domain = normalize_domain(target_url)
    links = extract_links(page_url, html)

    for href, rel in links:
        if href == wanted:
            return LinkCheck(
                status=Status.LIVE,
                href=href,
                rel="dofollow" if is_dofollow(rel) else "nofollow",
                keterangan="link ke url tujuan ditemukan di halaman",
            )

    for href, rel in links:
        if normalize_domain(href) == wanted_domain:
            return LinkCheck(
                status=Status.LINK_DOMAIN_ONLY,
                href=href,
                rel="dofollow" if is_dofollow(rel) else "nofollow",
                keterangan="link mengarah ke domain, bukan halaman tujuan",
            )

    return LinkCheck(
        status=Status.NOT_FOUND,
        href=None,
        rel=None,
        keterangan="link tidak ditemukan di url_bukti",
    )


async def verify_link(
    client: HttpClient, page_url: str, target_url: str
) -> LinkCheck:
    """Ambil halaman bukti, lalu cocokkan. Error jaringan dilempar ke pemanggil."""
    page = await client.fetch_html(page_url)
    check = match_links(page.url, page.text, target_url)
    if page.truncated and check.status is Status.NOT_FOUND:
        # Bagian halaman yang tidak terbaca tidak bisa disimpulkan tanpa link.
        return LinkCheck(
            status=Status.UNREACHABLE,
            href=None,
            rel=None,
            keterangan=(
                "halaman melebihi batas 2 MB sehingga pemindaian tidak lengkap; "
                "link belum ditemukan di bagian yang terbaca"
            ),
        )
    return check
