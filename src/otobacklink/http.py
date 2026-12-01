"""Klien HTTP: hanya GET, patuh robots.txt, rate limit per host, batas ukuran.

Tidak ada method pengubah (POST/PUT/PATCH/DELETE) di modul ini. Setiap request
melewati pemeriksaan robots.txt dan pembatas kecepatan per host.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

from . import __version__
from .errors import RobotsBlocked, SiteError
from .security import is_safe_url

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_ROBOTS_BYTES = 512 * 1024
MAX_REDIRECTS = 3
ROBOTS_AGENT = "otobacklink"


def build_user_agent(contact: str | None = None) -> str:
    """User-Agent jujur; tidak menyamar sebagai browser."""
    agent = f"otobacklink/{__version__}"
    value = os.environ.get("OTOBACKLINK_CONTACT", "") if contact is None else contact
    value = value.strip()
    if value:
        agent = f"{agent} (+{value})"
    return agent


def host_key(url: str) -> str:
    """Kunci per host untuk cache robots.txt dan rate limit."""
    parts = urlsplit(url)
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{(parts.hostname or '').lower()}{port}"


@dataclass(frozen=True)
class Page:
    """Halaman HTML yang berhasil diambil."""

    url: str
    status_code: int
    text: str
    truncated: bool = False


class HostRateLimiter:
    """Batas request per detik per host, aman dipakai dari banyak task."""

    def __init__(self, rate_per_second: float) -> None:
        self._interval = 0.0 if rate_per_second <= 0 else 1.0 / rate_per_second
        self._next_at: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def wait(self, host: str) -> None:
        if self._interval <= 0:
            return
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            delay = self._next_at.get(host, 0.0) - now
            if delay > 0:
                await asyncio.sleep(delay)
                now = loop.time()
            self._next_at[host] = now + self._interval


@dataclass(frozen=True)
class _RobotsRule:
    """Hasil pemuatan robots.txt satu host."""

    parser: RobotFileParser | None
    blocked_reason: str | None


def _is_html(content_type: str) -> bool:
    media_type = content_type.split(";", 1)[0].strip().lower()
    return media_type in ("text/html", "application/xhtml+xml")


class HttpClient:
    """Klien async minimal dengan kebijakan kesopanan yang tidak bisa dilewati."""

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        rate_limit: float = 1.0,
        contact: str | None = None,
    ) -> None:
        self._timeout = timeout
        self._limiter = HostRateLimiter(rate_limit)
        self._robots: dict[str, _RobotsRule] = {}
        self._robots_locks: dict[str, asyncio.Lock] = {}
        self._client = httpx.AsyncClient(
            headers={
                "User-Agent": build_user_agent(contact),
                "Accept": "text/html,application/xhtml+xml;q=0.9",
            },
            timeout=timeout,
            # Redirect ditangani manual supaya robots.txt dan rate limit
            # diperiksa lagi untuk setiap origin baru.
            follow_redirects=False,
        )

    async def __aenter__(self) -> HttpClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def robots_blocked_reason(self, url: str) -> str | None:
        """Alasan akses ditolak oleh aturan robots.txt, atau None jika boleh.

        Kegagalan mengambil robots.txt sendiri (5xx, timeout, jaringan) tidak
        dilaporkan di sini: hasilnya tercatat dalam ``robots_errors`` dan
        halaman tetap ditandai UNREACHABLE oleh pemanggil.
        """
        key = host_key(url)
        rule = await self._load_robots(key)
        if rule.parser is None:
            return None
        if rule.parser.can_fetch(ROBOTS_AGENT, url):
            return None
        return "robots.txt melarang akses ke halaman ini"

    @property
    def robots_errors(self) -> dict[str, str]:
        """Host yang robots.txt-nya gagal dibaca pada run ini, beserta alasannya."""
        return {
            key: rule.blocked_reason
            for key, rule in self._robots.items()
            if rule.blocked_reason is not None
        }



    async def _load_robots(self, key: str) -> _RobotsRule:
        lock = self._robots_locks.setdefault(key, asyncio.Lock())
        async with lock:
            cached = self._robots.get(key)
            if cached is None:
                cached = await self._fetch_robots(key)
                self._robots[key] = cached
            return cached

    async def _fetch_robots(self, key: str) -> _RobotsRule:
        robots_url = f"{key}/robots.txt"
        try:
            await self._limiter.wait(key)
            async with self._client.stream("GET", robots_url) as response:
                status = response.status_code
                if 400 <= status < 500:
                    # 404 dan sejenisnya: tidak ada larangan yang berlaku.
                    # 429 berarti kita diminta berhenti; anggap dilarang.
                    if status == 429:
                        return _RobotsRule(
                            None,
                            "robots.txt menolak akses (HTTP 429); akses dianggap "
                            "tidak boleh untuk run ini",
                        )
                    return _RobotsRule(None, None)
                if status >= 500:
                    return _RobotsRule(
                        None,
                        f"robots.txt tidak dapat dibaca (HTTP {status}); akses "
                        "dianggap tidak boleh untuk run ini",
                    )
                data = (await _read_body(response)).content[:MAX_ROBOTS_BYTES]
        except httpx.TimeoutException:
            return _RobotsRule(
                None,
                "robots.txt timeout; akses dianggap tidak boleh untuk run ini",
            )
        except httpx.HTTPError as exc:
            return _RobotsRule(
                None,
                f"robots.txt tidak dapat dibaca ({_describe(exc)}); akses "
                "dianggap tidak boleh untuk run ini",
            )

        parser = RobotFileParser()
        parser.parse(data.decode("utf-8", errors="replace").splitlines())
        return _RobotsRule(parser, None)

    async def fetch_html(self, url: str) -> Page:
        """GET satu halaman HTML. Melempar RobotsBlocked atau SiteError.

        Redirect diikuti satu per satu: setiap hop memeriksa robots.txt dan
        rate limit origin-nya sendiri, dan alamat privat ditolak.
        """
        current = url
        for _hop in range(MAX_REDIRECTS + 1):
            host = host_key(current)
            reason = await self.robots_blocked_reason(current)
            if reason is not None:
                raise RobotsBlocked(reason)
            rule = self._robots[host]
            if rule.blocked_reason is not None:
                raise SiteError(rule.blocked_reason)

            response = await self._request_once(current)
            location = response.headers.get("location")
            if response.status_code not in (301, 302, 303, 307, 308) or not location:
                return self._to_page(response, current)

            current = _absolute_location(current, location)
            if not is_safe_url(current):
                raise SiteError(
                    f"redirect ke alamat tidak aman ditolak: {_redacted(current)}"
                )
        raise SiteError(f"terlalu banyak redirect (maks {MAX_REDIRECTS})")

    async def _request_once(self, url: str) -> httpx.Response:
        """Satu request tanpa follow redirect; body dibaca dengan batas ukuran."""
        try:
            await self._limiter.wait(host_key(url))
            request = self._client.build_request("GET", url)
            response = await self._client.send(request, stream=True)
            try:
                return await _read_body(response)
            finally:
                await response.aclose()
        except httpx.TimeoutException as exc:
            raise SiteError(f"timeout setelah {self._timeout:g} detik") from exc
        except httpx.HTTPError as exc:
            raise SiteError(f"gagal mengambil halaman: {_describe(exc)}") from exc

    def _to_page(self, response: httpx.Response, url: str) -> Page:
        if response.status_code >= 400:
            raise SiteError(f"HTTP {response.status_code} saat mengambil halaman")
        content_type = response.headers.get("content-type", "")
        if not _is_html(content_type):
            label = content_type.split(";", 1)[0].strip() or "tanpa content-type"
            raise SiteError(f"bukan HTML ({label})")
        encoding = response.encoding or "utf-8"
        return Page(
            url=url,
            status_code=response.status_code,
            text=response.content.decode(encoding, errors="replace"),
            truncated=bool(getattr(response, "truncated", False)),
        )


def _describe(exc: httpx.HTTPError) -> str:
    """Ringkasan error jaringan tanpa repr yang penuh detail internal."""
    if isinstance(exc, httpx.ConnectError):
        return "koneksi gagal"
    return str(exc) or exc.__class__.__name__


def _redacted(url: str) -> str:
    """Sembunyikan kredensial sebelum URL dipakai di pesan error."""
    parts = urlsplit(url)
    if not (parts.username or parts.password):
        return url
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    return urlunsplit((parts.scheme, f"{host}{port}", parts.path, "", ""))


def _absolute_location(current: str, location: str) -> str:
    """Ubah header Location relatif menjadi URL absolut."""
    return urljoin(current, location.strip())


async def _read_body(response: httpx.Response) -> httpx.Response:
    """Baca body dengan batas ukuran; tandai apakah respons terpotong."""
    buffer = bytearray()
    truncated = False
    async for chunk in response.aiter_bytes():
        buffer.extend(chunk)
        if len(buffer) > MAX_RESPONSE_BYTES:
            truncated = True
            break
    response._content = bytes(buffer[:MAX_RESPONSE_BYTES])  # noqa: SLF001
    setattr(response, "truncated", truncated)
    return response
