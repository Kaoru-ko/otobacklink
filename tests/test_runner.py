"""Tes orkestrasi: duplikat, catatan, urutan hasil, dan error per situs."""

import asyncio
from pathlib import Path

import httpx
import respx

from otobacklink.parsers import parse_articles, parse_keywords, parse_sites
from otobacklink.runner import RunOptions, assign_skipped, default_brand, process_all

ROBOTS_ALLOW = "User-agent: *\nAllow: /\n"


def test_assign_skipped_marks_only_later_duplicates():
    targets = parse_sites(
        "www.web-a.test | artikel\nweb-a.test | artikel\nblog-c.test | artikel\n"
    )
    skipped = assign_skipped(targets)
    assert list(skipped) == [1]
    assert skipped[1].status == "SKIPPED"
    assert "baris 1" in skipped[1].keterangan


def test_default_brand_uses_first_target_domain():
    targets = parse_sites("forum-b.test | profil\n")
    keywords = parse_keywords("kw | https://SitusKamu.test/kursus\n")
    assert default_brand(keywords, targets) == "situskamu.test"
    assert default_brand(None, targets) == "forum-b.test"


@respx.mock
def test_manual_site_never_makes_a_request(tmp_path):
    targets = parse_sites("forum-b.test | profil | | belum dibuat\n")
    options = RunOptions(brand="SitusKamu", drafts_dir=tmp_path, timeout=1, rate_limit=1000)

    async def scenario():
        return await process_all(targets, None, None, options, log=lambda _m: None)

    results = asyncio.run(scenario())
    assert results[0] is not None
    assert results[0].status == "MANUAL"
    assert "belum dibuat" in results[0].keterangan
    assert respx.calls.call_count == 0


@respx.mock
def test_unreachable_site_does_not_stop_others(tmp_path):
    def router(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text=ROBOTS_ALLOW)
        if url.startswith("https://web-a.test"):
            return httpx.Response(500)
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html>tanpa kontak</html>",
        )

    respx.route().mock(side_effect=router)
    targets = parse_sites(
        "web-a.test | artikel | https://web-a.test/bukti\n"
        "blog-c.test | artikel\n"
    )
    keywords = parse_keywords("kw | https://situskamu.test/kursus\n")
    options = RunOptions(brand="SitusKamu", drafts_dir=tmp_path, timeout=1, rate_limit=1000)

    async def scenario():
        return await process_all(targets, keywords, None, options, log=lambda _m: None)

    results = asyncio.run(scenario())
    assert [r.status for r in results] == ["UNREACHABLE", "NO_CONTACT"]  # type: ignore[union-attr]


@respx.mock
def test_draft_written_with_contact_and_anchor(tmp_path):
    def router(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/robots.txt"):
            return httpx.Response(200, text=ROBOTS_ALLOW)
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text='<a href="mailto:redaksi@blog-c.test">kontak</a>',
        )

    respx.route().mock(side_effect=router)
    targets = parse_sites("blog-c.test | artikel\n")
    keywords = parse_keywords("kursus | https://situskamu.test/kursus\n")
    articles = parse_articles("Isi {{keyword}} lewat {{anchor}}.\n")
    options = RunOptions(
        brand="SitusKamu", drafts_dir=tmp_path / "drafts", timeout=1, rate_limit=1000
    )

    async def scenario():
        return await process_all(targets, keywords, articles, options, log=lambda _m: None)

    results = asyncio.run(scenario())
    result = results[0]
    assert result is not None
    assert result.status == "DRAFT_READY"
    assert result.anchor == "SitusKamu"
    draft = Path(tmp_path / "drafts" / "blog-c.test.txt")
    assert draft.is_file()
    text = draft.read_text(encoding="utf-8")
    assert "redaksi@blog-c.test" in text
    assert "{{" not in text
