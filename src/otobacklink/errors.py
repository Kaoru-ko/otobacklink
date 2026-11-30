"""Exception yang dipakai bersama oleh parser, validator, dan CLI."""

from __future__ import annotations


class InputError(Exception):
    """Input pengguna tidak valid. Pesannya sudah siap ditampilkan ke stderr."""


class SiteError(Exception):
    """Kegagalan internal yang terikat pada satu situs.

    Pesannya dipakai sebagai kolom keterangan pada hasil untuk situs tersebut.
    """
