"""Alur CONTACT: cari alamat email yang tertulis terbuka di halaman situs.

Tidak ada penebakan alamat: email hanya diambil dari atribut mailto: atau teks
halaman yang benar-benar memuat alamat tersebut.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup

from .errors import RobotsBlocked, SiteError
from .http import HttpClient
from .models import ContactInfo

CONTACT_PATHS: tuple[str, ...] = (
    "/kontak",
    "/contact",
    "/tentang-kami",
    "/about",
    "/redaksi",
)

# Urutan prioritas lokal-part email yang dicari lebih dulu.
PRIORITY_PREFIXES: tuple[str, ...] = ("redaksi", "editor", "kontak", "info", "halo")

EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
)
# Alamat contoh dan alamat dari layanan pelaporan error bukan kontak situs.
EXCLUDED_DOMAINS = ("example.com", "example.org", "example.net", "sentry.io")
EXCLUDED_TLDS = (".example",)


@dataclass(frozen=True)
class ContactSearch:
    """Hasil pencarian kontak pada satu situs."""

    found: ContactInfo | None
    pages_checked: tuple[str, ...]


def find_emails(page_url: str, html: str) -> list[str]:
    """Kumpulkan email dari mailto: dan teks halaman, urut kemunculan."""
    soup = BeautifulSoup(html, "lxml")

    candidates: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if href.lower().startswith("mailto:"):
            address = href[7:].split("?", 1)[0].strip()
            candidates.extend(EMAIL_RE.findall(address))

    candidates.extend(EMAIL_RE.findall(soup.get_text(" ")))

    unique: list[str] = []
    seen: set[str] = set()
    for address in candidates:
        cleaned = address.strip(".,;:()<>[]'\"").lower()
        if not cleaned or cleaned in seen:
            continue
        if any(cleaned.endswith("@" + domain) or cleaned.endswith("." + domain) for domain in EXCLUDED_DOMAINS):
            continue
        if any(cleaned.endswith(tld) for tld in EXCLUDED_TLDS):
            continue
        seen.add(cleaned)
        unique.append(cleaned)
    return unique


def priority_rank(address: str) -> int:
    """0..N untuk prefix prioritas; lebih besar berarti lebih rendah prioritas."""
    local = address.split("@", 1)[0].lower()
    for rank, prefix in enumerate(PRIORITY_PREFIXES):
        if local == prefix or local.startswith(prefix + "."):
            return rank
    return len(PRIORITY_PREFIXES)


def choose_contact(
    pages: list[tuple[str, str]],
) -> ContactInfo | None:
    """Pilih email utama: prefix prioritas lebih dulu, lalu urutan kemunculan."""
    if not pages:
        return None

    candidates: list[tuple[int, int, str, str]] = []
    order = 0
    for page_url, html in pages:
        for address in find_emails(page_url, html):
            candidates.append((priority_rank(address), order, address, page_url))
            order += 1

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    _, _, best_email, best_url = candidates[0]
    alternatives = tuple(
        dict.fromkeys(address for _, _, address, _ in candidates if address != best_email)
    )
    return ContactInfo(
        email=best_email,
        source_url=best_url,
        alternatives=alternatives,
    )


async def find_contact(client: HttpClient, base_url: str) -> ContactSearch:
    """Buka homepage lalu halaman kontak umum; berhenti di halaman pertama yang berisi email.

    RobotsBlocked dan SiteError dari homepage dilempar ke pemanggil; halaman
    lanjutan yang gagal cukup dilewati.
    """
    pages: list[tuple[str, str]] = []
    checked: list[str] = []

    home = await client.fetch_html(base_url)
    checked.append(home.url)
    pages.append((home.url, home.text))
    home_contact = choose_contact(pages)
    if home_contact is not None:
        return ContactSearch(found=home_contact, pages_checked=tuple(checked))

    for path in CONTACT_PATHS:
        candidate = base_url.rstrip("/") + path
        try:
            page = await client.fetch_html(candidate)
        except (SiteError, RobotsBlocked):
            continue
        checked.append(page.url)
        pages.append((page.url, page.text))
        contact = choose_contact(pages)
        if contact is not None:
            return ContactSearch(found=contact, pages_checked=tuple(checked))

    return ContactSearch(found=None, pages_checked=tuple(checked))
