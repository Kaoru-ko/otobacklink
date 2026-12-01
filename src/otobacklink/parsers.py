"""Membaca sites.txt, keywords.txt, dan artikel.txt menjadi objek Python."""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

from .errors import InputError
from .models import Article, Keyword, Target
from .security import is_safe_host

JENIS_VALID = ("profil", "artikel")
ALLOWED_PLACEHOLDERS = ("keyword", "anchor", "url_tujuan", "brand")


def _is_ignored(raw_line: str) -> bool:
    stripped = raw_line.strip()
    return not stripped or stripped.startswith("#")


def _normalize_site(value: str) -> tuple[str, str]:
    """Kembalikan (host, base_url) dari domain atau URL yang diberikan."""
    candidate = value.strip()
    if "://" not in candidate:
        candidate = "https://" + candidate
    parsed = urlsplit(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"situs tidak valid: {value!r}")
    if parsed.username or parsed.password:
        raise ValueError(f"situs tidak boleh memuat kredensial: {value!r}")
    host = parsed.hostname.lower().rstrip(".")
    if not is_safe_host(host):
        raise ValueError(f"situs tidak valid: {value!r}")
    path = parsed.path.rstrip("/")
    base_url = urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))
    return host, base_url


def _is_http_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


def _raise_invalid(source: str, errors: list[str]) -> None:
    detail = "\n".join(f"  {error}" for error in errors)
    raise InputError(f"{source}: input tidak valid:\n{detail}")


def parse_sites(text: str, source: str = "sites.txt") -> list[Target]:
    """Baca isi sites.txt. Kumpulkan semua baris bermasalah, lalu gagal sekaligus."""
    targets: list[Target] = []
    errors: list[str] = []

    for line_no, raw in enumerate(text.splitlines(), start=1):
        if _is_ignored(raw):
            continue
        parts = [part.strip() for part in raw.split("|", 3)]
        if len(parts) < 2 or not parts[0]:
            errors.append(
                f"{source}:baris {line_no}: kolom tidak lengkap "
                "(format: situs | jenis | url_bukti | catatan)"
            )
            continue

        situs_raw, jenis_raw = parts[0], parts[1]
        url_bukti_raw = parts[2] if len(parts) > 2 else ""
        catatan = parts[3] if len(parts) > 3 else ""

        if len(parts) == 3 and " " in url_bukti_raw:
            # Penulis kemungkinan lupa menulis kolom url_bukti, sehingga catatan
            # masuk ke sana. Tolak supaya tidak diam-diam dianggap URL.
            errors.append(
                f"{source}:baris {line_no}: kolom ke-3 berisi spasi dan bukan "
                "URL; kemungkinan kolom url_bukti kosong lalu catatan bergeser "
                "(format: situs | jenis | url_bukti | catatan)"
            )
            continue

        jenis = jenis_raw.lower()
        if jenis not in JENIS_VALID:
            errors.append(
                f"{source}:baris {line_no}: jenis {jenis_raw!r} tidak dikenal "
                "(harus 'profil' atau 'artikel')"
            )
            continue

        try:
            situs, base_url = _normalize_site(situs_raw)
        except ValueError:
            errors.append(f"{source}:baris {line_no}: situs tidak valid: {situs_raw!r}")
            continue

        url_bukti: str | None = url_bukti_raw or None
        if url_bukti is not None and not _is_http_url(url_bukti):
            errors.append(
                f"{source}:baris {line_no}: url_bukti tidak valid: {url_bukti_raw!r}"
            )
            continue
        if url_bukti is not None and raw.count("|") > 3:
            # Tanpa kolom kutip, tanda | di url_bukti memotong URL diam-diam
            # dan menggeser catatan. Lebih baik gagal terang-terangan.
            errors.append(
                f"{source}:baris {line_no}: baris memuat lebih dari 3 tanda '|' "
                "saat url_bukti terisi; tanda '|' di url_bukti atau catatan "
                "tidak didukung (pakai ';' atau pisahkan dengan satu '|')"
            )
            continue

        targets.append(
            Target(
                situs=situs,
                base_url=base_url,
                jenis=jenis,
                url_bukti=url_bukti,
                catatan=catatan,
                line_no=line_no,
            )
        )

    if errors:
        _raise_invalid(source, errors)
    if not targets:
        raise InputError(f"{source}: tidak berisi situs yang bisa diproses")
    return targets


def parse_keywords(text: str, source: str = "keywords.txt") -> list[Keyword]:
    """Baca isi keywords.txt menjadi daftar Keyword."""
    keywords: list[Keyword] = []
    errors: list[str] = []

    for line_no, raw in enumerate(text.splitlines(), start=1):
        if _is_ignored(raw):
            continue
        parts = [part.strip() for part in raw.split("|", 1)]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            errors.append(
                f"{source}:baris {line_no}: kolom tidak lengkap "
                "(format: keyword | url_tujuan)"
            )
            continue
        keyword_text, url = parts[0], parts[1]
        if not _is_http_url(url):
            errors.append(f"{source}:baris {line_no}: url_tujuan tidak valid: {url!r}")
            continue
        keywords.append(Keyword(text=keyword_text, url=url))

    if errors:
        _raise_invalid(source, errors)
    if not keywords:
        raise InputError(f"{source}: tidak berisi keyword")
    return keywords


def parse_articles(text: str, source: str = "artikel.txt") -> list[Article]:
    """Baca artikel.txt; pisahkan artikel pada baris yang hanya berisi '---'."""
    articles: list[Article] = []
    current: list[tuple[int, str]] = []

    def flush() -> None:
        while current and not current[0][1].strip():
            current.pop(0)
        while current and not current[-1][1].strip():
            current.pop()
        if current:
            articles.append(
                Article(
                    text="\n".join(line for _, line in current),
                    start_line=current[0][0],
                )
            )
        current.clear()

    for line_no, raw in enumerate(text.splitlines(), start=1):
        if raw.strip() == "---":
            flush()
            continue
        current.append((line_no, raw))
    flush()

    if not articles:
        raise InputError(f"{source}: tidak berisi artikel")
    return articles
