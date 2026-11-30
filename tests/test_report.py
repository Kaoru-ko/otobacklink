import json
from datetime import date

from otobacklink import __version__
from otobacklink.models import Result, Status
from otobacklink.report import (
    format_row,
    format_summary,
    has_internal_error,
    render_jsonl,
    render_text,
)


def _live() -> Result:
    return Result(
        status=Status.LIVE,
        situs="web-a.test",
        jenis="artikel",
        url="https://web-a.test/artikel-kursus",
        rel="dofollow",
        matched_url="https://situskamu.test/kursus",
        keterangan="link ke url tujuan ditemukan di halaman",
    )


def test_render_text_header_and_row_format():
    content = render_text([_live()], total=1, today=date(2026, 11, 30))
    lines = content.splitlines()
    assert lines[0] == f"# otobacklink v{__version__} | 2026-11-30 | 1 situs"
    assert lines[1] == (
        "[LIVE]        web-a.test | artikel | https://web-a.test/artikel-kursus "
        "| - | dofollow | link ke url tujuan ditemukan di halaman"
    )
    assert content.endswith("\n")


def test_format_row_pads_short_status_to_align():
    manual = Result(status=Status.MANUAL, situs="forum-b.test", jenis="profil")
    draft = Result(
        status=Status.DRAFT_READY,
        situs="blog-c.test",
        jenis="artikel",
        anchor="belajar gratis",
    )
    assert format_row(manual).startswith("[MANUAL]      forum-b.test")
    assert format_row(draft).startswith("[DRAFT_READY] blog-c.test")


def test_render_text_marks_partial_result():
    content = render_text([_live()], total=3, stopped=True)
    assert content.splitlines()[1] == "# DIHENTIKAN"


def test_render_jsonl_has_one_object_per_line_with_all_fields():
    result = _live()
    content = render_jsonl([result])
    assert content.count("\n") == 1
    obj = json.loads(content)
    assert set(obj) == {
        "status",
        "situs",
        "jenis",
        "url",
        "anchor",
        "rel",
        "matched_url",
        "keterangan",
        "checked_at",
    }
    assert obj["status"] == "LIVE"
    assert obj["situs"] == "web-a.test"


def test_render_jsonl_is_valid_for_many_results():
    results = [
        _live(),
        Result(status=Status.NO_CONTACT, situs="situs-d.test", jenis="artikel"),
    ]
    lines = render_jsonl(results).splitlines()
    assert [json.loads(line)["status"] for line in lines] == [
        "LIVE",
        "NO_CONTACT",
    ]


def test_summary_counts_in_status_order():
    results = [
        _live(),
        Result(status=Status.MANUAL, situs="forum-b.test", jenis="profil"),
        Result(status=Status.DRAFT_READY, situs="blog-c.test", jenis="artikel"),
        Result(status=Status.NO_CONTACT, situs="situs-d.test", jenis="artikel"),
    ]
    assert format_summary(results) == "LIVE 1 | MANUAL 1 | DRAFT_READY 1 | NO_CONTACT 1"


def test_internal_error_flag():
    ok = _live()
    broken = Result(
        status=Status.UNREACHABLE,
        situs="x.test",
        jenis="artikel",
        keterangan="error internal: boom",
        internal_error=True,
    )
    assert not has_internal_error([ok])
    assert has_internal_error([ok, broken])
