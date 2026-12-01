from datetime import date

from otobacklink.drafts import (
    DraftPlan,
    build_body,
    duplicate_article_warnings,
    fill_placeholders,
    plan_drafts,
    write_draft,
)
from otobacklink.models import Article, ContactInfo, Keyword
from otobacklink.parsers import parse_articles, parse_keywords, parse_sites

KEYWORD_ONE = Keyword(
    "kursus bahasa inggris online", "https://situskamu.test/kursus"
)
KEYWORD_TWO = Keyword("belajar gratis", "https://situskamu.test/gratis")
BRAND = "SitusKamu"


def test_fill_placeholders_replaces_all_known_names():
    text = (
        "{{keyword}} | {{anchor}} | {{url_tujuan}} | {{brand}} | "
        "{{ keyword }} | {{ anchor }}"
    )
    filled = fill_placeholders(
        text,
        keyword=KEYWORD_ONE.text,
        anchor="sumber",
        url_tujuan=KEYWORD_ONE.url,
        brand=BRAND,
    )
    assert filled == (
        "kursus bahasa inggris online | sumber | https://situskamu.test/kursus | "
        "SitusKamu | kursus bahasa inggris online | sumber"
    )
    assert "{{" not in filled


def test_plan_drafts_rotates_keyword_article_and_only_drafts_get_anchor():
    targets = parse_sites(
        "web-a.test | artikel\n"
        "forum-b.test | profil\n"
        "blog-c.test | artikel\n"
        "situs-d.test | artikel | https://situs-d.test/bukti\n"
    )
    keywords = [KEYWORD_ONE, KEYWORD_TWO]
    articles = [
        Article("Artikel pertama", start_line=1),
        Article("Artikel kedua", start_line=5),
    ]

    plans = plan_drafts(targets, keywords, articles, BRAND)

    assert sorted(plans) == [0, 2]
    assert plans[0].keyword is KEYWORD_ONE
    assert plans[0].article is articles[0]
    assert plans[0].article_index == 0
    assert plans[0].anchor == BRAND

    assert plans[2].keyword is KEYWORD_ONE  # 2 % 2
    assert plans[2].article is articles[0]  # 2 % 2
    assert plans[2].anchor == "baca di sini"


def test_duplicate_article_warning_lists_reuse():
    targets = parse_sites(
        "web-a.test | artikel\nblog-c.test | artikel\nsitus-d.test | artikel\n"
    )
    plans = plan_drafts(targets, [KEYWORD_ONE], [Article("Satu", start_line=2)], BRAND)
    warnings = duplicate_article_warnings(plans, targets)
    assert len(warnings) == 1
    assert "baris 2" in warnings[0]
    assert "3 situs" in warnings[0]
    assert "konten duplikat" in warnings[0]


def test_write_draft_creates_file_with_header_and_filled_body(tmp_path):
    target = parse_sites("blog-c.test | artikel\n")[0]
    plan = DraftPlan(
        keyword=KEYWORD_ONE,
        article=Article(
            "Judul: Tips\n\nCoba {{keyword}} lalu kunjungi {{url_tujuan}} "
            "atau {{anchor}} dari {{brand}}.",
            start_line=1,
        ),
        anchor="sumber",
        article_index=0,
    )
    contact = ContactInfo(
        email="redaksi@blog-c.test",
        source_url="https://blog-c.test/kontak",
    )

    outcome = write_draft(
        target=target,
        plan=plan,
        brand=BRAND,
        contact=contact,
        drafts_dir=tmp_path / "drafts",
        created=date(2026, 11, 30),
    )

    assert outcome.path == tmp_path / "drafts" / "blog-c.test.txt"
    assert outcome.warnings == ()
    content = outcome.path.read_text(encoding="utf-8")
    assert content.startswith(
        "DRAFT ARTIKEL: perlu ditinjau manusia, belum dikirim\n"
        "Situs       : blog-c.test\n"
        "Kontak      : redaksi@blog-c.test (ditemukan di https://blog-c.test/kontak)\n"
        "Keyword     : kursus bahasa inggris online\n"
        "Anchor      : sumber\n"
        "Link tujuan : https://situskamu.test/kursus\n"
        "Dibuat      : 2026-11-30\n"
        "\n"
        "--- ISI ---\n"
    )
    assert "{{" not in content
    assert "kursus bahasa inggris online" in content
    assert "https://situskamu.test/kursus" in content
    assert "SitusKamu" in content
    assert "sumber" in content


def test_write_draft_without_contact_uses_dash(tmp_path):
    target = parse_sites("blog-c.test | artikel\n")[0]
    plan = DraftPlan(
        keyword=KEYWORD_ONE,
        article=Article("Isi {{keyword}}", start_line=1),
        anchor=BRAND,
        article_index=0,
    )
    outcome = write_draft(
        target=target,
        plan=plan,
        brand=BRAND,
        contact=None,
        drafts_dir=tmp_path,
        created=date(2026, 11, 30),
    )
    assert "Kontak      : -" in outcome.path.read_text(encoding="utf-8")


def test_build_body_warns_when_keyword_appears_more_than_three_times():
    plan = DraftPlan(
        keyword=KEYWORD_ONE,
        article=Article(
            "{{keyword}} {{keyword}} {{keyword}} {{keyword}}", start_line=1
        ),
        anchor="sumber",
        article_index=0,
    )
    body, warnings = build_body(plan, BRAND, situs="blog-c.test")
    assert body.count(KEYWORD_ONE.text) == 4
    assert len(warnings) == 1
    assert "keyword muncul 4 kali" in warnings[0]


def test_build_body_warns_when_anchor_appears_more_than_three_times():
    plan = DraftPlan(
        keyword=KEYWORD_ONE,
        article=Article(
            "{{anchor}} {{anchor}} {{anchor}} {{anchor}}", start_line=1
        ),
        anchor="sumber",
        article_index=0,
    )
    _, warnings = build_body(plan, BRAND, situs="blog-c.test")
    assert len(warnings) == 1
    assert "anchor muncul 4 kali" in warnings[0]


def test_drafts_module_has_no_network_or_email_client():
    # Modul drafts hanya menulis file; tidak ada klien email atau jaringan.
    import otobacklink.drafts as drafts_module

    source = open(drafts_module.__file__, encoding="utf-8").read()
    assert "smtplib" not in source
    assert "httpx" not in source


def test_write_draft_sanitizes_site_name_stays_inside_drafts_dir(tmp_path):
    # Nama situs yang berisi pemisah path tidak boleh keluar dari drafts_dir.
    from otobacklink.models import Target

    target = Target(
        situs=r"..\..\escape.test",
        base_url="https://escape.test",
        jenis="artikel",
        url_bukti=None,
        catatan="",
        line_no=1,
    )
    plan = DraftPlan(
        keyword=KEYWORD_ONE,
        article=Article("Isi {{keyword}}", start_line=1),
        anchor=BRAND,
        article_index=0,
    )
    drafts_dir = tmp_path / "drafts"
    outcome = write_draft(
        target=target,
        plan=plan,
        brand=BRAND,
        contact=None,
        drafts_dir=drafts_dir,
        created=date(2026, 11, 30),
    )
    assert outcome.path.parent == drafts_dir
    assert outcome.path.resolve().is_relative_to(drafts_dir.resolve())
    assert "escape.test" in outcome.path.name
    assert "/" not in outcome.path.name and "\\" not in outcome.path.name
