# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/).
Versi mengikuti [Semantic Versioning](https://semver.org/lang/id/).

## [0.1.1] - 2026-12-02

Rilis keamanan. Perbaikan yang mengubah perilaku dan format kolom `rel`.

### Keamanan

- Nama file draft disanitasi dan path hasil resolve wajib berada di dalam
  `drafts/`. Sebelumnya daftar situs bermuatan `https://..\..\..\escape.test/x`
  bisa menulis draft di luar folder itu (path traversal).
- Parser menolak host dengan backslash, garis miring, titik dua, karakter
  kontrol, host kosong, IP privat/loopback/link-local, serta URL ber-kredensial.
- Redirect kini diikuti manual: setiap origin baru diperiksa `robots.txt` dan
  rate limit-nya sendiri, maksimal 3 hop, dan redirect ke alamat privat ditolak.
- Halaman yang melewati batas 2 MB tidak lagi disimpulkan `NOT_FOUND`. Hasilnya
  `UNREACHABLE` dengan keterangan pemindaian tidak lengkap.
- Baris `sites.txt` dengan lebih dari tiga tanda `|` saat `url_bukti` terisi,
  atau dengan catatan yang bergeser ke kolom `url_bukti`, ditolak dengan nomor
  baris.

### Perubahan

- Kolom `rel` kini berisi token asli atribut `rel`, huruf kecil dan tanpa
  duplikat. `dofollow` hanya dipakai bila atribut `rel` tidak ada.
- `sponsored` dan `ugc` tidak lagi dilabeli `dofollow`. Keterangan menambahkan
  `(rel=..., tidak diikuti)`.
- Aturan host aman dipindah ke `security.py` dan dipakai parser dan klien HTTP.

### Internal

- `Page.truncated` menandai respons yang terpotong.
- Tes: 105 (sebelumnya 82), termasuk `test_redirects.py` dan kasus regresi
  untuk path traversal, SSRF, serta pemindaian terpotong.

## [0.1.0] - 2026-11-30

Rilis awal.

- Perintah `read` dengan input `sites.txt`, `keywords.txt`, dan `artikel.txt`.
- Status `LIVE`, `LINK_DOMAIN_ONLY`, `NOT_FOUND`, `UNREACHABLE`,
  `BLOCKED_ROBOTS`, `MANUAL`, `DRAFT_READY`, `NO_CONTACT`, `SKIPPED`.
- Verifikasi link, pencarian kontak publik, draft artikel dengan siklus anchor
  20 langkah.
- Output `hasil.txt`, JSON Lines, ringkasan terminal, exit code 0/1/2/130, dan
  dukungan stdin.
