"""Tes keselamatan: hanya GET, tanpa klien email, menghormati robots.txt."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
import respx

import otobacklink
from otobacklink.http import HttpClient
from otobacklink.parsers import parse_articles, parse_keywords, parse_sites
from otobacklink.runner import RunOptions, process_all

SRC = Path(otobacklink.__file__).resolve().parent

ROBOTS_ALLOW = "User-agent: *\nAllow: /\n"


def _package_files() -> list[Path]:
    return sorted(SRC.glob("*.py"))


def test_no_module_imports_email_or_browser_clients():
    forbidden = ("smtplib", "imaplib", "playwright", "selenium")
    for path in _package_files():
        source = path.read_text(encoding="utf-8")
        for name in forbidden:
            assert name not in source, f"{path.name} memuat {name}"


def test_http_module_never_uses_mutating_methods():
    source = (SRC / "http.py").read_text(encoding="utf-8")
    for method in (".post(", ".put(", ".patch(", ".delete("):
        assert method not in source


@respx.mock
def test_full_run_only_sends_get_requests(tmp_path):
    respx.route().mock(side_effect=_router)

    targets = parse_sites(
        "web-a.test | artikel | https://web-a.test/artikel-kursus | live\n"
        "forum-b.test | profil | | belum dibuat\n"
        "blog-c.test | artikel | | kontak ada\n"
        "situs-d.test | artikel | | tanpa kontak\n"
        "web-a.test | artikel | | duplikat\n"
    )
    keywords = parse_keywords(
        "kursus bahasa inggris online | https://situskamu.test/kursus\n"
    )
    articles = parse_articles("Judul\n\nLihat {{anchor}} di {{brand}}.\n")

    options = RunOptions(
        brand="SitusKamu",
        drafts_dir=tmp_path / "drafts",
        concurrency=3,
        timeout=1,
        rate_limit=1000,
    )

    async def scenario():
        return await process_all(
            targets, keywords, articles, options, log=lambda _message: None
        )

    results = asyncio.run(scenario())
    methods = {call.request.method for call in respx.calls}
    assert methods <= {"GET", "HEAD"}, methods
    statuses = [result.status for result in results]  # type: ignore[union-attr]
    assert statuses == [
        "LIVE",
        "MANUAL",
        "DRAFT_READY",
        "NO_CONTACT",
        "SKIPPED",
    ]
    assert (tmp_path / "drafts" / "blog-c.test.txt").is_file()


def _router(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url.endswith("/robots.txt"):
        return httpx.Response(200, text=ROBOTS_ALLOW)
    html = {"content-type": "text/html; charset=utf-8"}
    if url == "https://web-a.test/artikel-kursus":
        return httpx.Response(
            200,
            headers=html,
            text='<a href="https://situskamu.test/kursus">kursus</a>',
        )
    if url.startswith("https://blog-c.test") and url.rstrip("/") == "https://blog-c.test":
        return httpx.Response(
            200,
            headers=html,
            text='<a href="mailto:redaksi@blog-c.test">kontak</a>',
        )
    if url.rstrip("/") == "https://situs-d.test":
        return httpx.Response(200, headers=html, text="<html>tanpa kontak</html>")
    return httpx.Response(404)


@respx.mock
def test_blocked_robots_makes_no_page_request(tmp_path):
    robots_deny = httpx.Response(
        200, text="User-agent: *\nDisallow: /\n"
    )
    page = respx.get("https://web-a.test/artikel-kursus").mock(
        return_value=httpx.Response(200, text="<html></html>")
    )
    respx.get("https://web-a.test/robots.txt").mock(return_value=robots_deny)

    targets = parse_sites("web-a.test | artikel | https://web-a.test/artikel-kursus\n")
    keywords = parse_keywords("kw | https://situskamu.test/kursus\n")
    options = RunOptions(brand="SitusKamu", drafts_dir=tmp_path, timeout=1, rate_limit=1000)

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await process_all(
                targets, keywords, None, options, log=lambda _m: None, client=client
            )

    results = asyncio.run(scenario())
    assert results[0] is not None
    assert results[0].status == "BLOCKED_ROBOTS"
    assert page.call_count == 0


def test_robots_parser_uses_our_user_agent():
    from otobacklink.http import ROBOTS_AGENT, build_user_agent

    assert ROBOTS_AGENT == "otobacklink"
    assert build_user_agent("") == f"otobacklink/{otobacklink.__version__}"
    agent = build_user_agent("contoh@contoh.test")
    assert agent.endswith("(+contoh@contoh.test)")
    assert "Mozilla" not in agent
