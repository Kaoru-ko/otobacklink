"""Siklus distribusi anchor.

Satu siklus terdiri dari 20 langkah agar proporsinya sesuai strategi:
brand 50%, URL telanjang 20%, generik 15%, keyword parsial 10%, dan keyword
exact 5%. Ubah ``ANCHOR_CYCLE`` atau daftar di bawah jika strategi berubah.
"""

from __future__ import annotations

from enum import StrEnum

from .models import Keyword


class AnchorKind(StrEnum):
    BRAND = "brand"
    BARE_URL = "url_telanjang"
    GENERIC = "generik"
    PARTIAL = "parsial"
    EXACT = "exact"


ANCHOR_CYCLE: tuple[AnchorKind, ...] = (
    AnchorKind.BRAND,
    AnchorKind.GENERIC,
    AnchorKind.BARE_URL,
    AnchorKind.BRAND,
    AnchorKind.PARTIAL,
    AnchorKind.BRAND,
    AnchorKind.GENERIC,
    AnchorKind.BRAND,
    AnchorKind.BARE_URL,
    AnchorKind.BRAND,
    AnchorKind.EXACT,
    AnchorKind.BRAND,
    AnchorKind.GENERIC,
    AnchorKind.BARE_URL,
    AnchorKind.BRAND,
    AnchorKind.PARTIAL,
    AnchorKind.BRAND,
    AnchorKind.BARE_URL,
    AnchorKind.BRAND,
    AnchorKind.BRAND,
)

GENERIC_ANCHORS: tuple[str, ...] = (
    "baca di sini",
    "sumber",
    "selengkapnya",
)

PARTIAL_TEMPLATES: tuple[str, ...] = (
    "panduan {keyword}",
    "info {keyword}",
)


def kind_at(step: int) -> AnchorKind:
    """Jenis anchor pada langkah ke-``step`` (mulai dari 0)."""
    return ANCHOR_CYCLE[step % len(ANCHOR_CYCLE)]


def render_anchor(
    kind: AnchorKind,
    keyword: Keyword,
    brand: str,
    *,
    generic_index: int = 0,
    partial_index: int = 0,
) -> str:
    """Bentuk teks anchor untuk satu jenis pada satu keyword."""
    if kind is AnchorKind.BRAND:
        return brand or keyword.domain
    if kind is AnchorKind.BARE_URL:
        return keyword.domain
    if kind is AnchorKind.GENERIC:
        return GENERIC_ANCHORS[generic_index % len(GENERIC_ANCHORS)]
    if kind is AnchorKind.PARTIAL:
        template = PARTIAL_TEMPLATES[partial_index % len(PARTIAL_TEMPLATES)]
        return template.format(keyword=keyword.text)
    return keyword.text


class AnchorCycle:
    """Penghasil anchor berurutan; aman dipanggil dari satu alur saja."""

    def __init__(self) -> None:
        self._step = 0
        self._generic_uses = 0
        self._partial_uses = 0

    def next(self, keyword: Keyword, brand: str) -> str:
        kind = kind_at(self._step)
        self._step += 1

        anchor = render_anchor(
            kind,
            keyword,
            brand,
            generic_index=self._generic_uses,
            partial_index=self._partial_uses,
        )
        if kind is AnchorKind.GENERIC:
            self._generic_uses += 1
        elif kind is AnchorKind.PARTIAL:
            self._partial_uses += 1
        return anchor
