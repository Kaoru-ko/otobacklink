import json
from pathlib import Path

import pytest

from otobacklink import cli, __version__
from otobacklink.models import Result, Status

SITES = (
    "web-a.test | artikel | https://web-a.test/artikel-kursus | live\n"
    "forum-b.test | profil | | belum dibuat\n"
)
KEYWORDS = "kursus | https://situskamu.test/kursus\n"
ARTICLES = "Judul\n\n{{anchor}} dari {{brand}}\n"


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["-version"])
    assert excinfo.value.code == 0
    assert f"otobacklink v{__version__}" in capsys.readouterr().out


def test_invalid_sites_exit_1(tmp_path, capsys):
    sites = _write(tmp_path, "sites.txt", "web-a.test\n")
    code = cli.main(["read", str(sites)])
    assert code == 1
    assert "baris 1" in capsys.readouterr().err


def test_missing_keywords_exit_1(tmp_path, capsys):
    sites = _write(tmp_path, "sites.txt", SITES)
    code = cli.main(["read", str(sites)])
    assert code == 1
    assert "-k" in capsys.readouterr().err


def _fake_process_all(populate):
    async def fake(targets, keywords, articles, options, log, results=None, client=None):
        populate(targets, results)
        return results

    return fake


def test_output_keeps_input_order_and_summary(tmp_path, monkeypatch, capsys):
    sites = _write(tmp_path, "sites.txt", SITES)
    keywords = _write(tmp_path, "keywords.txt", KEYWORDS)
    articles = _write(tmp_path, "artikel.txt", ARTICLES)
    out = tmp_path / "hasil.txt"

    def populate(targets, results):
        results[0] = Result(
            status=Status.LIVE,
            situs=targets[0].situs,
            jenis=targets[0].jenis,
            url=targets[0].url_bukti,
            rel="dofollow",
            matched_url="https://situskamu.test/kursus",
            keterangan="link ke url tujuan ditemukan di halaman",
        )
        results[1] = Result(
            status=Status.MANUAL, situs=targets[1].situs, jenis=targets[1].jenis
        )

    monkeypatch.setattr(cli, "process_all", _fake_process_all(populate))
    code = cli.main(
        [
            "read",
            str(sites),
            "-k",
            str(keywords),
            "-a",
            str(articles),
            "-o",
            str(out),
        ]
    )

    assert code == 0
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith(f"# otobacklink v{__version__} | ")
    assert lines[1].startswith("[LIVE]")
    assert lines[2].startswith("[MANUAL]")
    captured = capsys.readouterr()
    assert "LIVE 1 | MANUAL 1" in captured.out
    assert out.as_posix() in captured.err


def test_json_output_one_object_per_line(tmp_path, monkeypatch):
    sites = _write(tmp_path, "sites.txt", SITES)
    keywords = _write(tmp_path, "keywords.txt", KEYWORDS)
    out = tmp_path / "hasil.jsonl"

    def populate(targets, results):
        results[0] = Result(
            status=Status.MANUAL, situs=targets[0].situs, jenis=targets[0].jenis
        )
        results[1] = Result(
            status=Status.MANUAL, situs=targets[1].situs, jenis=targets[1].jenis
        )

    monkeypatch.setattr(cli, "process_all", _fake_process_all(populate))
    code = cli.main(["read", str(sites), "-k", str(keywords), "-json", "-o", str(out)])

    assert code == 0
    objs = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [obj["situs"] for obj in objs] == ["web-a.test", "forum-b.test"]


def test_silent_prints_only_output_path(tmp_path, monkeypatch, capsys):
    sites = _write(tmp_path, "sites.txt", SITES)
    keywords = _write(tmp_path, "keywords.txt", KEYWORDS)
    out = tmp_path / "hasil.txt"

    def populate(targets, results):
        results[0] = Result(
            status=Status.MANUAL, situs=targets[0].situs, jenis=targets[0].jenis
        )
        results[1] = Result(
            status=Status.MANUAL, situs=targets[1].situs, jenis=targets[1].jenis
        )

    monkeypatch.setattr(cli, "process_all", _fake_process_all(populate))
    code = cli.main(["read", str(sites), "-k", str(keywords), "-silent", "-o", str(out)])

    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == out.as_posix()
    assert captured.err == ""


def test_internal_error_returns_2_but_still_writes(tmp_path, monkeypatch):
    sites = _write(tmp_path, "sites.txt", SITES)
    keywords = _write(tmp_path, "keywords.txt", KEYWORDS)
    out = tmp_path / "hasil.txt"

    def populate(targets, results):
        results[0] = Result(
            status=Status.UNREACHABLE,
            situs=targets[0].situs,
            jenis=targets[0].jenis,
            keterangan="error internal: boom",
            internal_error=True,
        )
        results[1] = Result(
            status=Status.MANUAL, situs=targets[1].situs, jenis=targets[1].jenis
        )

    monkeypatch.setattr(cli, "process_all", _fake_process_all(populate))
    code = cli.main(["read", str(sites), "-k", str(keywords), "-o", str(out)])

    assert code == 2
    assert out.is_file()


def test_keyboard_interrupt_writes_partial_with_marker(tmp_path, monkeypatch, capsys):
    sites = _write(tmp_path, "sites.txt", SITES)
    keywords = _write(tmp_path, "keywords.txt", KEYWORDS)
    out = tmp_path / "hasil.txt"

    async def interrupted(targets, keywords, articles, options, log, results=None, client=None):
        results[0] = Result(
            status=Status.MANUAL, situs=targets[0].situs, jenis=targets[0].jenis
        )
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "process_all", interrupted)
    code = cli.main(["read", str(sites), "-k", str(keywords), "-o", str(out)])

    content = out.read_text(encoding="utf-8")
    assert code == 130
    assert content.splitlines()[1] == "# DIHENTIKAN"
    assert "[MANUAL]" in content


def test_stdin_input(tmp_path, monkeypatch, capsys):
    out = tmp_path / "hasil.txt"

    def populate(targets, results):
        results[0] = Result(
            status=Status.MANUAL, situs=targets[0].situs, jenis=targets[0].jenis
        )

    monkeypatch.setattr(cli, "process_all", _fake_process_all(populate))
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("forum-b.test | profil\n"))
    code = cli.main(["read", "-", "-silent", "-o", str(out)])

    assert code == 0
    assert "[MANUAL]      forum-b.test" in out.read_text(encoding="utf-8")
