"""Perencanaan rotasi artikel/keyword dan penulisan draft ke folder drafts/.

Modul ini tidak melakukan request jaringan dan tidak mengirim email.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from .anchors import AnchorCycle
from .models import Article, ContactInfo, Keyword, Target

DRAFT_HEADER = "DRAFT ARTIKEL: perlu ditinjau manusia, belum dikirim"
MAX_OCCURRENCES = 3

# Karakter yang tidak aman untuk nama file. Nama situs sudah divalidasi parser,
# tapi write_draft juga dipakai langsung (tes, pemanggilan programatik), jadi
# pengaman ini menjaga satu lapis lagi.
_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')

PLACEHOLDER_PATTERNS: dict[str, re.Pattern[str]] = {
    name: re.compile(r"\{\{\s*" + name + r"\s*\}\}")
    for name in ("keyword", "anchor", "url_tujuan", "brand")
}


@dataclass(frozen=True)
class DraftPlan:
    """Rencana draft untuk satu situs."""

    keyword: Keyword
    article: Article
    anchor: str
    article_index: int


@dataclass(frozen=True)
class DraftOutcome:
    """Hasil penulisan draft."""

    path: Path
    warnings: tuple[str, ...]


def fill_placeholders(
    text: str, *, keyword: str, anchor: str, url_tujuan: str, brand: str
) -> str:
    """Ganti placeholder yang dikenal tanpa menyentuh teks lain."""
    values = {
        "keyword": keyword,
        "anchor": anchor,
        "url_tujuan": url_tujuan,
        "brand": brand,
    }
    for name, value in values.items():
        text = PLACEHOLDER_PATTERNS[name].sub(lambda _match, v=value: v, text)
    return text


def _count_occurrences(text: str, value: str) -> int:
    if not value:
        return 0
    return text.casefold().count(value.casefold())


def plan_drafts(
    targets: list[Target],
    keywords: list[Keyword],
    articles: list[Article],
    brand: str,
) -> dict[int, DraftPlan]:
    """Tentukan keyword, artikel, dan anchor untuk setiap situs artikel baru.

    Kunci dict adalah indeks baris pada ``targets``. Rotasi keyword dan artikel
    mengikuti posisi baris, sedangkan siklus anchor hanya maju untuk situs yang
    benar-benar dibuatkan draft.
    """
    cycle = AnchorCycle()
    plans: dict[int, DraftPlan] = {}
    for index, target in enumerate(targets):
        if target.jenis != "artikel" or target.url_bukti:
            continue
        keyword = keywords[index % len(keywords)]
        article_index = index % len(articles)
        plans[index] = DraftPlan(
            keyword=keyword,
            article=articles[article_index],
            anchor=cycle.next(keyword, brand),
            article_index=article_index,
        )
    return plans


def duplicate_article_warnings(
    plans: dict[int, DraftPlan], targets: list[Target]
) -> list[str]:
    """Peringatkan jika satu artikel dipakai di lebih dari satu situs."""
    usage: dict[int, list[str]] = defaultdict(list)
    for index, plan in plans.items():
        usage[plan.article_index].append(targets[index].situs)

    warnings: list[str] = []
    for plan in plans.values():
        sites = usage[plan.article_index]
        if len(sites) > 1:
            warnings.append(
                f"artikel pada baris {plan.article.start_line} dipakai di "
                f"{len(sites)} situs ({', '.join(sites)}); tambah artikel baru "
                "untuk menghindari konten duplikat"
            )
    # Satu peringatan per artikel, bukan per situs.
    return list(dict.fromkeys(warnings))


def build_body(
    plan: DraftPlan, brand: str, *, situs: str
) -> tuple[str, list[str]]:
    """Isi placeholder dan kembalikan (isi artikel, daftar peringatan)."""
    body = fill_placeholders(
        plan.article.text,
        keyword=plan.keyword.text,
        anchor=plan.anchor,
        url_tujuan=plan.keyword.url,
        brand=brand,
    )
    warnings: list[str] = []

    keyword_count = _count_occurrences(body, plan.keyword.text)
    if keyword_count > MAX_OCCURRENCES:
        warnings.append(
            f"draft {situs}: keyword muncul {keyword_count} kali "
            f"(lebih dari {MAX_OCCURRENCES})"
        )

    if plan.anchor.casefold() != plan.keyword.text.casefold():
        anchor_count = _count_occurrences(body, plan.anchor)
        if anchor_count > MAX_OCCURRENCES:
            warnings.append(
                f"draft {situs}: anchor muncul {anchor_count} kali "
                f"(lebih dari {MAX_OCCURRENCES})"
            )
    return body, warnings


def write_draft(
    *,
    target: Target,
    plan: DraftPlan,
    brand: str,
    contact: ContactInfo | None,
    drafts_dir: Path = Path("drafts"),
    created: date | None = None,
) -> DraftOutcome:
    """Tulis ``drafts/<situs>.txt`` dan kembalikan peringatannya."""
    body, warnings = build_body(plan, brand, situs=target.situs)
    created = created or datetime.now(timezone.utc).date()

    if contact is None:
        contact_label = "-"
    else:
        contact_label = f"{contact.email} (ditemukan di {contact.source_url})"

    lines = [
        DRAFT_HEADER,
        f"{'Situs':<12}: {target.situs}",
        f"{'Kontak':<12}: {contact_label}",
        f"{'Keyword':<12}: {plan.keyword.text}",
        f"{'Anchor':<12}: {plan.anchor}",
        f"{'Link tujuan':<12}: {plan.keyword.url}",
        f"{'Dibuat':<12}: {created.isoformat()}",
        "",
        "--- ISI ---",
        body,
        "",
    ]

    drafts_dir.mkdir(parents=True, exist_ok=True)
    path = drafts_dir / f"{_safe_filename(target.situs)}.txt"
    resolved = path.resolve()
    if not resolved.is_relative_to(drafts_dir.resolve()):
        raise ValueError(f"nama draft tidak aman: {target.situs!r}")
    path.write_text("\n".join(lines), encoding="utf-8")
    return DraftOutcome(path=path, warnings=tuple(warnings))


def _safe_filename(name: str) -> str:
    """Ubah nama situs menjadi nama file tunggal tanpa pemisah path."""
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", name).strip(" .")
    return cleaned or "situs-tanpa-nama"
