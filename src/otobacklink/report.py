"""Penulisan hasil.txt, JSON Lines, dan ringkasan terminal."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timezone

from . import __version__
from .models import Result, Status

COLUMNS = ("situs", "jenis", "url", "anchor", "rel", "keterangan")
# Status dipadatkan ke 13 karakter (lebar "[DRAFT_READY]") + satu spasi.
STATUS_WIDTH = 13


def _cell(value: str | None) -> str:
    return value if value else "-"


def format_row(result: Result) -> str:
    """Satu baris hasil dalam format spesifikasi bagian 5."""
    status = f"[{result.status}]".ljust(STATUS_WIDTH)
    cells = [_cell(getattr(result, column)) for column in COLUMNS]
    return status + " " + " | ".join(cells)


def render_text(
    results: Iterable[Result],
    *,
    total: int,
    stopped: bool = False,
    today: date | None = None,
) -> str:
    """Susun isi hasil.txt lengkap."""
    today = today or datetime.now(timezone.utc).date()
    header = f"# otobacklink v{__version__} | {today.isoformat()} | {total} situs"
    lines = [header]
    if stopped:
        lines.append("# DIHENTIKAN")
    lines.extend(format_row(result) for result in results)
    return "\n".join(lines) + "\n"


def render_jsonl(results: Iterable[Result]) -> str:
    """Satu objek JSON per baris, urutan sama dengan hasil teks."""
    return "".join(
        json.dumps(result.as_json_dict(), ensure_ascii=False) + "\n"
        for result in results
    )


def summary_counts(results: Iterable[Result]) -> dict[Status, int]:
    """Hitung jumlah per status untuk ringkasan terminal."""
    return dict(Counter(result.status for result in results))


def format_summary(results: Iterable[Result]) -> str:
    """Ringkasan seperti 'LIVE 1 | MANUAL 1 | DRAFT_READY 1'."""
    counts = summary_counts(results)
    order = list(Status)
    parts = [
        f"{status} {counts.pop(status)}"
        for status in order
        if status in counts
    ]
    return " | ".join(parts) if parts else "tidak ada situs"


def has_internal_error(results: Iterable[Result]) -> bool:
    """True jika ada situs yang gagal karena error internal (exit code 2)."""
    return any(result.internal_error for result in results)
