"""Satu siklus `otobacklink read`: orkestrasi VERIFY, CONTACT, dan DRAFT.

Hanya HTTP GET lewat :class:`HttpClient`. Modul ini tidak mengirim email,
tidak membuat akun, dan tidak membuka browser.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .contacts import find_contact
from .drafts import DraftPlan, plan_drafts, write_draft
from .errors import RobotsBlocked, SiteError
from .http import HttpClient
from .models import Article, Keyword, Result, Status, Target
from .verify import LinkCheck, verify_link


@dataclass(frozen=True)
class RunOptions:
    """Pengaturan satu run yang berasal dari flag CLI."""

    brand: str
    drafts_dir: Path = Path("drafts")
    concurrency: int = 5
    timeout: float = 10.0
    rate_limit: float = 1.0
    contact: str | None = None


Logger = Callable[[str], None]


def default_brand(keywords: list[Keyword] | None, targets: list[Target]) -> str:
    """Brand bawaan: host domain tujuan pertama; jika tidak ada, host situs pertama."""
    if keywords:
        return keywords[0].domain
    return targets[0].situs


def keyword_for(keywords: list[Keyword], index: int) -> Keyword:
    """Keyword untuk situs pada posisi ``index`` secara bergilir."""
    return keywords[index % len(keywords)]


def _with_note(target: Target, note: str) -> str:
    return f"{note}; catatan: {target.catatan}" if target.catatan else note


def _skipped(target: Target, earlier: Target) -> Result:
    return Result(
        status=Status.SKIPPED,
        situs=target.situs,
        jenis=target.jenis,
        keterangan=f"situs sudah ada di baris {earlier.line_no}",
    )


def assign_skipped(targets: list[Target]) -> dict[int, Result]:
    """Tandai situs duplikat; hanya kemunculan pertama yang diproses."""
    first_seen: dict[str, Target] = {}
    skipped: dict[int, Result] = {}
    for index, target in enumerate(targets):
        earlier = first_seen.get(target.dedup_key)
        if earlier is not None:
            skipped[index] = _skipped(target, earlier)
        else:
            first_seen[target.dedup_key] = target
    return skipped


def _manual(target: Target) -> Result:
    if target.jenis == "profil":
        note = "buat profil manual, lalu isi url_bukti di sites.txt"
    else:
        note = "buat artikel manual, lalu isi url_bukti di sites.txt"
    return Result(
        status=Status.MANUAL,
        situs=target.situs,
        jenis=target.jenis,
        keterangan=_with_note(target, note),
    )


def _verify_result(target: Target, check: LinkCheck) -> Result:
    return Result(
        status=check.status,
        situs=target.situs,
        jenis=target.jenis,
        url=target.url_bukti,
        rel=check.rel,
        matched_url=check.href,
        keterangan=_with_note(target, check.keterangan),
    )


def _blocked(target: Target, exc: RobotsBlocked) -> Result:
    return Result(
        status=Status.BLOCKED_ROBOTS,
        situs=target.situs,
        jenis=target.jenis,
        url=target.url_bukti,
        keterangan=str(exc),
    )


async def process_target(
    client: HttpClient,
    target: Target,
    *,
    keyword: Keyword | None,
    plan: DraftPlan | None,
    options: RunOptions,
    log: Logger,
) -> Result:
    """Proses satu situs sesuai cabang alur di bagian 6 spesifikasi."""
    if target.jenis == "profil" and not target.url_bukti:
        return _manual(target)

    if target.url_bukti:
        if keyword is None:
            # Dijaga oleh validasi CLI; ini hanya pengaman.
            raise SiteError("url_bukti butuh keyword dengan url_tujuan")
        try:
            check = await verify_link(client, target.url_bukti, keyword.url)
        except RobotsBlocked as exc:
            log(f"{target.situs}: tidak diakses, {exc}")
            return _blocked(target, exc)
        except SiteError as exc:
            log(f"{target.situs}: verifikasi gagal, {exc}")
            return Result(
                status=Status.UNREACHABLE,
                situs=target.situs,
                jenis=target.jenis,
                url=target.url_bukti,
                keterangan=str(exc),
            )
        log(f"{target.situs}: verifikasi {check.status}")
        return _verify_result(target, check)

    try:
        search = await find_contact(client, target.base_url)
    except RobotsBlocked as exc:
        log(f"{target.situs}: tidak diakses, {exc}")
        return _blocked(target, exc)
    except SiteError as exc:
        log(f"{target.situs}: homepage gagal, {exc}")
        return Result(
            status=Status.UNREACHABLE,
            situs=target.situs,
            jenis=target.jenis,
            keterangan=_with_note(target, str(exc)),
        )

    if search.found is None:
        log(f"{target.situs}: kontak publik tidak ditemukan")
        return Result(
            status=Status.NO_CONTACT,
            situs=target.situs,
            jenis=target.jenis,
            keterangan=_with_note(
                target, "kontak publik tidak ditemukan, cari manual"
            ),
        )

    if plan is None:
        raise SiteError("rencana draft tidak tersedia untuk situs artikel baru")
    outcome = write_draft(
        target=target,
        plan=plan,
        brand=options.brand,
        contact=search.found,
        drafts_dir=options.drafts_dir,
    )
    log(f"{target.situs}: draft ditulis ke {outcome.path}")
    parts = [
        f"draft di {outcome.path.as_posix()}, kirim manual setelah disetujui"
    ]
    parts.extend(outcome.warnings)
    return Result(
        status=Status.DRAFT_READY,
        situs=target.situs,
        jenis=target.jenis,
        anchor=plan.anchor,
        keterangan="; ".join(parts),
    )


async def process_all(
    targets: list[Target],
    keywords: list[Keyword] | None,
    articles: list[Article] | None,
    options: RunOptions,
    log: Logger,
    results: list[Result | None] | None = None,
    client: HttpClient | None = None,
) -> list[Result | None]:
    """Proses semua situs paralel dengan batas ``-c``; hasil disimpan per posisi."""
    if results is None:
        results = [None] * len(targets)

    plans: dict[int, DraftPlan] = {}
    if keywords and articles:
        plans = plan_drafts(targets, keywords, articles, options.brand)

    for index, skipped in assign_skipped(targets).items():
        results[index] = skipped

    semaphore = asyncio.Semaphore(max(1, options.concurrency))

    async def handle(index: int, target: Target, active: HttpClient) -> None:
        if results[index] is not None:
            return
        async with semaphore:
            if results[index] is not None:
                return
            keyword = keyword_for(keywords, index) if keywords else None
            try:
                results[index] = await process_target(
                    active,
                    target,
                    keyword=keyword,
                    plan=plans.get(index),
                    options=options,
                    log=log,
                )
            except Exception as exc:  # noqa: BLE001 - dicatat per situs, bukan dihentikan
                log(f"{target.situs}: error internal, {exc!r}")
                results[index] = Result(
                    status=Status.UNREACHABLE,
                    situs=target.situs,
                    jenis=target.jenis,
                    keterangan=f"error internal: {exc!r}",
                    internal_error=True,
                )

    async def run_with(active: HttpClient) -> None:
        await asyncio.gather(
            *(
                handle(index, target, active)
                for index, target in enumerate(targets)
            )
        )

    if client is not None:
        await run_with(client)
        return results

    async with HttpClient(
        timeout=options.timeout,
        rate_limit=options.rate_limit,
        contact=options.contact,
    ) as active:
        await run_with(active)
    return results
