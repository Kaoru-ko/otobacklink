"""Entry point CLI otobacklink."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import __version__
from .errors import InputError
from .parsers import parse_articles, parse_keywords, parse_sites
from .report import format_summary, has_internal_error, render_jsonl, render_text
from .runner import RunOptions, default_brand, process_all
from .validate import (
    require_articles,
    require_keywords,
    validate_article_placeholders,
)


class CliParser(argparse.ArgumentParser):
    """ArgumentParser yang memakai exit code 1 untuk kesalahan pemakaian."""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = CliParser(
        prog="otobacklink",
        description=(
            "Memantau backlink yang sudah dibuat manusia dan menyiapkan draft "
            "artikel untuk dikirim manual. Hanya HTTP GET; tidak membuat akun, "
            "tidak memposting, dan tidak mengirim email."
        ),
    )
    parser.add_argument(
        "-version",
        "--version",
        action="version",
        version=f"otobacklink v{__version__}",
    )

    subparsers = parser.add_subparsers(
        dest="command", metavar="perintah", parser_class=CliParser
    )
    read = subparsers.add_parser(
        "read",
        help="baca daftar situs dan verifikasi atau siapkan draft",
        description=(
            "Baca daftar situs, verifikasi backlink, cari kontak publik, dan "
            "siapkan draft artikel. Hasil ditulis ke file output."
        ),
    )
    read.add_argument(
        "sites",
        metavar="sites.txt",
        help="file daftar situs; gunakan '-' untuk membaca dari stdin",
    )
    read.add_argument(
        "-k",
        metavar="keywords.txt",
        default=None,
        help="file keyword dan URL tujuan (wajib untuk verifikasi/draft)",
    )
    read.add_argument(
        "-a",
        metavar="artikel.txt",
        default=None,
        help="file isi artikel, dipisah baris '---' (wajib untuk draft)",
    )
    read.add_argument(
        "-b",
        metavar="brand",
        default=None,
        help="nama brand untuk anchor brand dan placeholder {{brand}}",
    )
    read.add_argument(
        "-o",
        metavar="hasil.txt",
        default="hasil.txt",
        help="file output (default: hasil.txt)",
    )
    read.add_argument(
        "-c",
        metavar="N",
        type=int,
        default=5,
        help="jumlah situs yang diproses paralel (default: 5)",
    )
    read.add_argument(
        "-rl",
        metavar="N",
        type=float,
        default=1.0,
        help="maksimal request per detik per host (default: 1)",
    )
    read.add_argument(
        "-t",
        metavar="detik",
        type=float,
        default=10.0,
        help="timeout per request dalam detik (default: 10)",
    )
    read.add_argument(
        "-json",
        "--json",
        action="store_true",
        help="tulis hasil sebagai JSON Lines",
    )
    read.add_argument(
        "-silent",
        "--silent",
        action="store_true",
        help="terminal hanya menampilkan path file output",
    )
    read.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="log detail ke stderr",
    )
    read.add_argument(
        "-version",
        action="version",
        version=f"otobacklink v{__version__}",
    )
    return parser


def _read_file(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError as exc:
        raise InputError(f"tidak bisa membaca {path}: {exc.strerror or exc}") from exc


def _load_inputs(args: argparse.Namespace):
    if args.sites == "-":
        sites_text = sys.stdin.read()
        sites_source = "stdin"
    else:
        sites_text = _read_file(args.sites)
        sites_source = args.sites
    targets = parse_sites(sites_text, source=sites_source)

    keywords = None
    if args.k is None:
        require_keywords(targets)
    else:
        keywords = parse_keywords(_read_file(args.k), source=args.k)

    articles = None
    if args.a is None:
        require_articles(targets)
    else:
        articles = parse_articles(_read_file(args.a), source=args.a)
        validate_article_placeholders(articles, source=args.a)

    return targets, keywords, articles


def run_read(args: argparse.Namespace) -> int:
    targets, keywords, articles = _load_inputs(args)
    brand = args.b or default_brand(keywords, targets)
    options = RunOptions(
        brand=brand,
        concurrency=args.c,
        timeout=args.t,
        rate_limit=args.rl,
    )

    def log(message: str) -> None:
        if args.verbose:
            print(message, file=sys.stderr, flush=True)

    results: list = [None] * len(targets)
    stopped = False
    try:
        asyncio.run(
            process_all(
                targets,
                keywords,
                articles,
                options,
                log,
                results=results,
            )
        )
    except KeyboardInterrupt:
        stopped = True

    finished = [result for result in results if result is not None]
    if args.json:
        content = render_jsonl(finished)
    else:
        content = render_text(finished, total=len(targets), stopped=stopped)

    output = Path(args.o)
    output.write_text(content, encoding="utf-8")

    if stopped:
        print(f"dihentikan; hasil parsial ditulis ke {output}", file=sys.stderr)
        return 130

    if args.silent:
        print(output.as_posix())
    else:
        print(format_summary(finished))
        print(f"hasil ditulis ke {output.as_posix()}", file=sys.stderr)

    return 2 if has_internal_error(finished) else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        return run_read(args)
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"gagal menulis hasil: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
