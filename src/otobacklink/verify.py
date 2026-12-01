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


# Token rel yang membuat mesin pencari tidak mengikuti link. sponsored dan ugc
# tidak sama dengan nofollow, tapi keduanya bukan link yang diikuti.
NON_FOLLOW_TOKENS = ("nofollow", "sponsored", "ugc")


def rel_tokens(rel: object) -> tuple[str, ...]:
    """Pecah atribut rel menjadi token huruf kecil, berurutan, tanpa duplikat."""
    if isinstance(rel, str):
        raw = rel.split()
    elif isinstance(rel, list):
        raw = [str(item) for item in rel]
    else:
        return ()
    tokens: list[str] = []
    for token in raw:
        cleaned = token.strip().lower()
        if cleaned and cleaned not in tokens:
            tokens.append(cleaned)
    return tuple(tokens)


def is_followed(rel: object) -> bool:
    """False jika rel memuat nofollow, sponsored, atau ugc."""
    return not any(token in NON_FOLLOW_TOKENS for token in rel_tokens(rel))


# Nama lama dipertahankan agar pemanggil lama tetap jalan.
is_dofollow = is_followed


def describe_rel(rel: object) -> str:
    """Label kolom rel: token asli, atau 'dofollow' bila rel kosong."""
    tokens = rel_tokens(rel)
    return " ".join(tokens) if tokens else "dofollow"


def _follow_note(message: str, rel: object) -> str:
    """Tambahkan status diikuti/tidak diikuti ke keterangan."""
    if is_followed(rel):
        return message
    tokens = " ".join(rel_tokens(rel))
    return f"{message} (rel={tokens}, tidak diikuti)"


def extract_links(page_url: str, html: str) -> list[tuple[str, object]]:
    """Ambil semua (href absolut yang dinormalisasi, nilai rel) dari halaman."""
    soup = BeautifulSoup(html, "lxml")
    links: list[tuple[str, str | None]] = []
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        links.append(
        (normalize_url(urljoin(page_url, href)), anchor.get("rel"))
    )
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
                rel=describe_rel(rel),
                keterangan=_follow_note("link ke url tujuan ditemukan di halaman", rel),
            )

    for href, rel in links:
        if normalize_domain(href) == wanted_domain:
            return LinkCheck(
                status=Status.LINK_DOMAIN_ONLY,
                href=href,
                rel=describe_rel(rel),
                keterangan=_follow_note(
                    "link mengarah ke domain, bukan halaman tujuan", rel
                ),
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
