import pytest

from otobacklink.errors import InputError
from otobacklink.parsers import parse_articles, parse_keywords, parse_sites
from otobacklink.validate import (
    require_articles,
    require_keywords,
    validate_article_placeholders,
)


def test_sites_ignore_comments_and_blank_lines():
    text = """
# format: situs | jenis | url_bukti | catatan

web-a.test | artikel | https://web-a.test/artikel-kursus | artikel sudah terbit
"""
    targets = parse_sites(text)
    assert len(targets) == 1
    target = targets[0]
    assert target.situs == "web-a.test"
    assert target.base_url == "https://web-a.test"
    assert target.jenis == "artikel"
    assert target.url_bukti == "https://web-a.test/artikel-kursus"
    assert target.catatan == "artikel sudah terbit"
    assert target.line_no == 4


def test_sites_minimal_columns_and_pipe_in_note():
    targets = parse_sites("forum-b.test | profil\nblog-c.test | artikel | | catatan | tambahan\n")
    assert targets[0].url_bukti is None
    assert targets[0].catatan == ""
    assert targets[1].catatan == "catatan | tambahan"


def test_sites_accepts_url_and_keeps_path():
    targets = parse_sites("https://Web-A.test/ruang/ | profil\n")
    assert targets[0].situs == "web-a.test"
    assert targets[0].base_url == "https://Web-A.test/ruang"


def test_sites_missing_column_reports_line_number():
    with pytest.raises(InputError) as excinfo:
        parse_sites("# komentar\nweb-a.test\n", source="sites.txt")
    message = str(excinfo.value)
    assert "sites.txt" in message
    assert "baris 2" in message


def test_sites_invalid_jenis_reports_line_number():
    with pytest.raises(InputError) as excinfo:
        parse_sites(
            "web-a.test | artikel | | ok\n"
            "forum-b.test | forum | | salah\n",
            source="sites.txt",
        )
    message = str(excinfo.value)
    assert "baris 2" in message
    assert "forum" in message


def test_sites_invalid_url_bukti_reports_line_number():
    with pytest.raises(InputError) as excinfo:
        parse_sites("web-a.test | artikel | bukan-url | catatan\n")
    assert "baris 1" in str(excinfo.value)
    assert "url_bukti" in str(excinfo.value)


def test_sites_collects_multiple_errors():
    with pytest.raises(InputError) as excinfo:
        parse_sites("web-a.test\n\nforum-b.test | forum\n")
    message = str(excinfo.value)
    assert "baris 1" in message
    assert "baris 3" in message


def test_sites_empty_file_is_error():
    with pytest.raises(InputError):
        parse_sites("# hanya komentar\n\n")


def test_keywords_parse_and_errors():
    keywords = parse_keywords(
        "# format: keyword | url_tujuan\n"
        "kursus bahasa inggris online | https://situskamu.test/kursus\n"
        "belajar gratis | http://situskamu.test/gratis\n"
    )
    assert [k.text for k in keywords] == [
        "kursus bahasa inggris online",
        "belajar gratis",
    ]
    assert keywords[0].domain == "situskamu.test"

    with pytest.raises(InputError) as excinfo:
        parse_keywords("tanpa-url\n")
    assert "baris 1" in str(excinfo.value)

    with pytest.raises(InputError) as excinfo:
        parse_keywords("keyword | ftp://situskamu.test/file\n")
    assert "baris 1" in str(excinfo.value)
    assert "url_tujuan" in str(excinfo.value)


def test_articles_split_and_keep_line_numbers():
    text = (
        "Judul: A\n"
        "\n"
        "Isi A {{keyword}}\n"
        "---\n"
        "\n"
        "Judul: B\n"
        "Isi B\n"
    )
    articles = parse_articles(text)
    assert len(articles) == 2
    assert articles[0].text == "Judul: A\n\nIsi A {{keyword}}"
    assert articles[0].start_line == 1
    assert articles[1].text == "Judul: B\nIsi B"
    assert articles[1].start_line == 6


def test_articles_empty_is_error():
    with pytest.raises(InputError):
        parse_articles("---\n\n---\n")


def test_article_unknown_placeholder_reports_line():
    articles = parse_articles("Judul\n\nIsi {{keyword}} dan {{foo}}\n")
    with pytest.raises(InputError) as excinfo:
        validate_article_placeholders(articles, source="artikel.txt")
    message = str(excinfo.value)
    assert "artikel.txt" in message
    assert "baris 3" in message
    assert "{{foo}}" in message


def test_article_allowed_placeholders_pass():
    articles = parse_articles(
        "{{keyword}} {{anchor}} {{url_tujuan}} {{brand}}\n"
    )
    validate_article_placeholders(articles)


def test_require_keywords_and_articles():
    manual_only = parse_sites("forum-b.test | profil\n")
    require_keywords(manual_only)
    require_articles(manual_only)

    needs_contact = parse_sites("blog-c.test | artikel\n")
    with pytest.raises(InputError):
        require_keywords(needs_contact)
    with pytest.raises(InputError):
        require_articles(needs_contact)

    needs_verify = parse_sites("web-a.test | profil | https://web-a.test/profil\n")
    with pytest.raises(InputError):
        require_keywords(needs_verify)
    require_articles(needs_verify)


def test_target_dedup_key_strips_www():
    targets = parse_sites("www.web-a.test | artikel\nweb-a.test | artikel\n")
    assert targets[0].dedup_key == targets[1].dedup_key == "web-a.test"


def test_sites_rejects_host_with_backslash():
    with pytest.raises(InputError) as excinfo:
        parse_sites(r"https://..\..\evil.test/x | artikel" + "\n")
    assert "baris 1" in str(excinfo.value)


def test_sites_rejects_empty_host():
    with pytest.raises(InputError) as excinfo:
        parse_sites("https://..//x | artikel\n")
    assert "baris 1" in str(excinfo.value)


def test_sites_rejects_url_bukti_with_pipe():
    with pytest.raises(InputError) as excinfo:
        parse_sites(
            "web-a.test | artikel | https://web-a.test/a | catatan\n"
            "web-a.test | artikel | https://web-a.test/a|b | catatan\n"
        )
    message = str(excinfo.value)
    assert "baris 2" in message
    assert "url_bukti" in message


def test_sites_requires_full_columns_when_catatan_contains_pipe():
    with pytest.raises(InputError):
        parse_sites("forum-b.test | profil | catatan saja\n")


@pytest.mark.parametrize(
    "raw",
    [
        "http://127.0.0.1:8080 | artikel",
        "http://10.0.0.5 | artikel",
        "http://169.254.169.254/latest | artikel",
        "http://[::1]:8080 | artikel",
        "http://0.0.0.0 | artikel",
        "localhost:8080 | artikel",
        "https://user:pass@evil.test | artikel",
    ],
)
def test_sites_rejects_private_hosts_and_credentials(raw):
    with pytest.raises(InputError) as excinfo:
        parse_sites(raw + "\n")
    assert "baris 1" in str(excinfo.value)


def test_sites_allows_public_ip():
    targets = parse_sites("http://8.8.8.8 | artikel\n")
    assert targets[0].situs == "8.8.8.8"


def test_sites_rejects_note_in_url_column_without_fourth_column():
    with pytest.raises(InputError) as excinfo:
        parse_sites("situs-d.test | artikel | cek manual\n")
    assert "baris 1" in str(excinfo.value)


def test_sites_allows_pipe_in_note_with_empty_url_bukti():
    targets = parse_sites("forum-b.test | profil | | catatan | tambahan\n")
    assert targets[0].url_bukti is None
    assert targets[0].catatan == "catatan | tambahan"
