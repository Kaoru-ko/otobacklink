import asyncio

import httpx
import pytest
import respx

from otobacklink.errors import RobotsBlocked, SiteError
from otobacklink.http import MAX_RESPONSE_BYTES, HttpClient
from otobacklink.models import Status
from otobacklink.verify import match_links, normalize_url, verify_link

PAGE = "https://web-a.test/artikel"
TARGET = "https://situskamu.test/kursus"

ROBOTS_ALLOW = "User-agent: *\nAllow: /\n"
ROBOTS_DENY = "User-agent: *\nDisallow: /\n"


def test_normalize_url_drops_fragment_and_trailing_slash():
    assert normalize_url("HTTPS://SitusKamu.test/kursus/#top") == (
        "https://situskamu.test/kursus"
    )
    assert normalize_url("https://situskamu.test/") == "https://situskamu.test"


def test_match_links_live_with_dofollow():
    html = '<p><a href="https://situskamu.test/kursus/">Kursus</a></p>'
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.LIVE
    assert check.rel == "dofollow"
    assert check.href == TARGET


def test_match_links_live_detects_nofollow():
    html = (
        '<a rel="nofollow sponsored" href="https://situskamu.test/kursus">x</a>'
    )
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.LIVE
    assert check.rel == "nofollow sponsored"
    assert "tidak diikuti" in check.keterangan


def test_match_links_sponsored_without_nofollow_is_not_dofollow():
    html = '<a rel="sponsored" href="https://situskamu.test/kursus">x</a>'
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.LIVE
    assert check.rel == "sponsored"
    assert "tidak diikuti" in check.keterangan


def test_match_links_ugc_uppercase_is_not_dofollow():
    html = '<a rel="UGC" href="https://situskamu.test/kursus">x</a>'
    check = match_links(PAGE, html, TARGET)
    assert check.rel == "ugc"
    assert "tidak diikuti" in check.keterangan


def test_match_links_plain_link_is_dofollow():
    html = '<a href="https://situskamu.test/kursus">x</a>'
    check = match_links(PAGE, html, TARGET)
    assert check.rel == "dofollow"
    assert "tidak diikuti" not in check.keterangan


def test_match_links_relative_href_stays_on_page_host():
    # Href relatif menunjuk ke host halaman bukti, bukan domain tujuan.
    html = '<a href="/kursus">Kursus</a>'
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.NOT_FOUND


def test_match_links_domain_only_when_path_differs():
    html = '<a href="https://situskamu.test/">Home</a>'
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.LINK_DOMAIN_ONLY
    assert "domain" in check.keterangan


def test_match_links_domain_only_ignores_www():
    html = '<a href="https://www.situskamu.test/">Home</a>'
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.LINK_DOMAIN_ONLY


def test_match_links_not_found_ignores_unrelated_links():
    html = (
        '<a href="https://lain.test/artikel">lain</a>'
        '<a href="#atas">atas</a>'
        '<a href="mailto:redaksi@web-a.test">email</a>'
    )
    check = match_links(PAGE, html, TARGET)
    assert check.status is Status.NOT_FOUND
    assert check.href is None


def test_match_links_empty_page_is_not_found():
    assert match_links(PAGE, "<html></html>", TARGET).status is Status.NOT_FOUND


@respx.mock
def test_verify_link_live_over_http():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    respx.get(PAGE).mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text='<a href="https://situskamu.test/kursus/">draf</a>',
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await verify_link(client, PAGE, TARGET)

    assert asyncio.run(scenario()).status is Status.LIVE


@respx.mock
def test_verify_blocked_by_robots_does_not_request_page():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_DENY)
    )
    page_route = respx.get(PAGE).mock(
        return_value=httpx.Response(200, text="<html></html>")
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(RobotsBlocked):
                await verify_link(client, PAGE, TARGET)

    asyncio.run(scenario())
    assert page_route.call_count == 0


@respx.mock
def test_robots_4xx_means_allowed():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(404)
    )
    respx.get(PAGE).mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<a href='/x'>x</a>"
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await client.fetch_html(PAGE)

    assert asyncio.run(scenario()).status_code == 200


@respx.mock
def test_robots_5xx_blocks_access_as_unreachable():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(503)
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(SiteError) as excinfo:
                await client.fetch_html(PAGE)
            return str(excinfo.value)

    message = asyncio.run(scenario())
    assert "robots.txt" in message and "503" in message


@respx.mock
def test_robots_cached_per_host():
    robots = respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    ok = dict(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<html></html>"
        )
    )
    respx.get(PAGE).mock(**ok)
    respx.get("https://web-a.test/lain").mock(**ok)

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            await client.fetch_html(PAGE)
            await client.fetch_html("https://web-a.test/lain")

    asyncio.run(scenario())
    assert robots.call_count == 1


@respx.mock
def test_non_html_response_is_unreachable():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    respx.get(PAGE).mock(
        return_value=httpx.Response(
            200, headers={"content-type": "application/pdf"}, text="%PDF"
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(SiteError) as excinfo:
                await client.fetch_html(PAGE)
            return str(excinfo.value)

    assert "HTML" in asyncio.run(scenario())


@respx.mock
def test_http_404_is_unreachable():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    respx.get(PAGE).mock(return_value=httpx.Response(404))

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(SiteError) as excinfo:
                await client.fetch_html(PAGE)
            return str(excinfo.value)

    assert "404" in asyncio.run(scenario())


@respx.mock
def test_body_is_truncated_at_two_megabytes():
    respx.get("https://web-a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    big = "a" * (MAX_RESPONSE_BYTES + 1024)
    respx.get(PAGE).mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text=big
        )
    )

    async def scenario():
        async with HttpClient(timeout=5, rate_limit=1000) as client:
            return await client.fetch_html(PAGE)

    page = asyncio.run(scenario())
    assert len(page.text.encode("utf-8")) <= MAX_RESPONSE_BYTES


@respx.mock
def test_truncated_page_is_not_reported_as_not_found():
    respx.get("https://big.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    padding = "<p>" + ("x" * 1000) + "</p>"
    html = padding * 2600 + '<a href="https://situskamu.test/kursus">k</a>'
    respx.get("https://big.test/a").mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text=html
        )
    )

    async def scenario():
        async with HttpClient(timeout=10, rate_limit=1000) as client:
            return await verify_link(client, "https://big.test/a", TARGET)

    check = asyncio.run(scenario())
    assert check.status is Status.UNREACHABLE
    assert "tidak lengkap" in check.keterangan
