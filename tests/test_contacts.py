import asyncio

import httpx
import respx

from otobacklink.contacts import (
    CONTACT_PATHS,
    choose_contact,
    find_contact,
    find_emails,
)
from otobacklink.http import HttpClient

ROBOTS_ALLOW = "User-agent: *\nAllow: /\n"
SITE = "https://blog-c.test"


def test_find_emails_from_mailto_and_text():
    html = """
    <p>Hubungi <a href="mailto:redaksi@blog-c.test?subject=Halo">redaksi</a></p>
    <p>atau kirim ke editor@blog-c.test.</p>
    """
    assert find_emails(SITE, html) == [
        "redaksi@blog-c.test",
        "editor@blog-c.test",
    ]


def test_find_emails_deduplicates_and_drops_known_placeholders():
    html = (
        'informasi@blog-c.test <a href="mailto:informasi@blog-c.test">x</a> '
        "contoh@contoh.example"
    )
    assert find_emails(SITE, html) == ["informasi@blog-c.test"]


def test_choose_contact_prefers_redaksi_over_other_addresses():
    html = '<a href="mailto:info@blog-c.test">info</a> <a href="mailto:redaksi@blog-c.test">r</a>'
    contact = choose_contact([(SITE, html)])
    assert contact is not None
    assert contact.email == "redaksi@blog-c.test"
    assert contact.alternatives == ("info@blog-c.test",)


def test_choose_contact_priority_order():
    html = (
        "halo@blog-c.test kontak@blog-c.test editor@blog-c.test info@blog-c.test"
    )
    contact = choose_contact([(SITE, html)])
    assert contact is not None
    assert contact.email == "editor@blog-c.test"


def test_choose_contact_returns_none_without_email():
    assert choose_contact([(SITE, "<p>tanpa kontak</p>")]) is None


def test_choose_contact_records_source_page():
    contact = choose_contact(
        [
            (f"{SITE}/kontak", "<p>kosong</p>"),
            (f"{SITE}/redaksi", "redaksi@blog-c.test"),
        ]
    )
    assert contact is not None
    assert contact.source_url == f"{SITE}/redaksi"


@respx.mock
def test_find_contact_stops_at_homepage_when_email_present():
    respx.get(f"{SITE}/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    home = respx.get(url__eq=SITE).mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text='<a href="mailto:redaksi@blog-c.test">kontak</a>',
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await find_contact(client, SITE)

    result = asyncio.run(scenario())
    assert result.found is not None
    assert result.found.email == "redaksi@blog-c.test"
    assert home.call_count == 1
    assert result.pages_checked == (SITE,)
    assert home.call_count == 1


@respx.mock
def test_find_contact_walks_contact_paths_and_stops_at_first_hit():
    respx.get(f"{SITE}/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    respx.get(url__eq=SITE).mock(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<html>home</html>"
        )
    )
    first = respx.get(SITE + CONTACT_PATHS[0]).mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<p>hubungi kontak@blog-c.test</p>",
        )
    )
    second = respx.get(SITE + CONTACT_PATHS[1]).mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<p>editor@blog-c.test</p>",
        )
    )

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await find_contact(client, SITE)

    result = asyncio.run(scenario())
    assert result.found is not None
    assert result.found.email == "kontak@blog-c.test"
    assert result.found.source_url == SITE + CONTACT_PATHS[0]
    assert first.call_count == 1
    assert second.call_count == 0


@respx.mock
def test_find_contact_none_when_no_email_anywhere():
    respx.get(f"{SITE}/robots.txt").mock(
        return_value=httpx.Response(200, text=ROBOTS_ALLOW)
    )
    html = dict(
        return_value=httpx.Response(
            200, headers={"content-type": "text/html"}, text="<html>tanpa email</html>"
        )
    )
    respx.get(url__eq=SITE).mock(**html)
    for path in CONTACT_PATHS:
        respx.get(SITE + path).mock(**html)

    async def scenario():
        async with HttpClient(timeout=1, rate_limit=1000) as client:
            return await find_contact(client, SITE)

    result = asyncio.run(scenario())
    assert result.found is None
    assert len(result.pages_checked) == 1 + len(CONTACT_PATHS)
