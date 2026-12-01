import asyncio

import httpx
import pytest
import respx

from otobacklink.errors import RobotsBlocked, SiteError
from otobacklink.http import HttpClient, MAX_REDIRECTS

ALLOW = "User-agent: *\nAllow: /\n"
DENY = "User-agent: *\nDisallow: /\n"


@respx.mock
def test_redirect_to_host_that_disallows_is_blocked():
    respx.get("https://old.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ALLOW)
    )
    respx.get("https://old.test/a").mock(
        return_value=httpx.Response(302, headers={"location": "https://new.test/b"})
    )
    respx.get("https://new.test/robots.txt").mock(
        return_value=httpx.Response(200, text=DENY)
    )
    target = respx.get("https://new.test/b").mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<html>x</html>"
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(RobotsBlocked) as excinfo:
                await client.fetch_html("https://old.test/a")
            return str(excinfo.value)

    message = asyncio.run(scenario())
    assert "robots.txt" in message
    assert target.call_count == 0


@respx.mock
def test_redirect_to_host_that_allows_is_followed():
    respx.get("https://old.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ALLOW)
    )
    respx.get("https://old.test/a").mock(
        return_value=httpx.Response(301, headers={"location": "https://new.test/b"})
    )
    respx.get("https://new.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ALLOW)
    )
    respx.get("https://new.test/b").mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<html>ok</html>"
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await client.fetch_html("https://old.test/a")

    page = asyncio.run(scenario())
    assert page.url == "https://new.test/b"
    assert "ok" in page.text


@respx.mock
def test_redirect_chain_longer_than_limit_is_rejected():
    respx.get("https://a.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ALLOW)
    )
    for index in range(1, MAX_REDIRECTS + 3):
        respx.get(f"https://a.test/r{index}").mock(
            return_value=httpx.Response(
                302, headers={"location": f"https://a.test/r{index + 1}"}
            )
        )
    respx.get(f"https://a.test/r{MAX_REDIRECTS + 3}").mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<html>end</html>"
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(SiteError) as excinfo:
                await client.fetch_html("https://a.test/r1")
            return str(excinfo.value)

    assert "redirect" in asyncio.run(scenario())


@respx.mock
def test_redirect_to_private_address_is_rejected():
    respx.get("https://old.test/robots.txt").mock(
        return_value=httpx.Response(200, text=ALLOW)
    )
    respx.get("https://old.test/a").mock(
        return_value=httpx.Response(
            302, headers={"location": "http://127.0.0.1/admin"}
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            with pytest.raises(SiteError) as excinfo:
                await client.fetch_html("https://old.test/a")
            return str(excinfo.value)

    message = asyncio.run(scenario())
    assert "127.0.0.1" in message
    assert "tidak aman" in message
