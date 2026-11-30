"""Validasi silang antar file input dan placeholder artikel."""

from __future__ import annotations

import re

from .errors import InputError
from .models import Article, Target
from .parsers import ALLOWED_PLACEHOLDERS

PLACEHOLDER_RE = re.compile(r"\{\{([^{}]*)\}\}")


def require_keywords(targets: list[Target]) -> None:
    """-k wajib jika ada situs yang diverifikasi atau dibuatkan draft."""
    if any(target.url_bukti or target.jenis == "artikel" for target in targets):
        raise InputError(
            "argumen: -k (keywords.txt) wajib diisi karena ada situs yang perlu "
            "diverifikasi atau dibuatkan draft"
        )


def require_articles(targets: list[Target]) -> None:
    """-a wajib jika ada situs artikel yang belum punya url_bukti."""
    if any(target.jenis == "artikel" and not target.url_bukti for target in targets):
        raise InputError(
            "argumen: -a (artikel.txt) wajib diisi karena ada situs artikel "
            "tanpa url_bukti"
        )


def validate_article_placeholders(
    articles: list[Article], source: str = "artikel.txt"
) -> None:
    """Tolak placeholder yang tidak dikenal, dengan nomor baris."""
    errors: list[str] = []
    for article in articles:
        for match in PLACEHOLDER_RE.finditer(article.text):
            name = match.group(1).strip()
            if name in ALLOWED_PLACEHOLDERS:
                continue
            line_no = article.start_line + article.text[: match.start()].count("\n")
            errors.append(
                f"{source}:baris {line_no}: placeholder {match.group(0)!r} tidak dikenal "
                "(yang dikenal: {{keyword}}, {{anchor}}, {{url_tujuan}}, {{brand}})"
            )
    if errors:
        detail = "\n".join(f"  {error}" for error in errors)
        raise InputError(f"{source}: input tidak valid:\n{detail}")
