# otobacklink

CLI Python untuk memantau backlink yang **sudah dibuat manusia** dan menyiapkan
draft artikel untuk **dikirim manual**. Satu perintah, flag singkat, output ke
file, dan bisa dipakai dalam pipeline.

`otobacklink` tidak membuat akun, tidak memposting, tidak mengirim email, dan
tidak membuka browser. Semua aksi di situs pihak lain tetap dilakukan manusia.

## Install

Butuh Python 3.11+.

### Windows (PowerShell)

Jalankan perintah satu per satu; jangan mencampur perintah PowerShell dan
komentar gaya bash.

```powershell
cd D:\akulahaku\otobacklink
python -m venv .venv
.\.venv\Scripts\activate
pip install -e ".[dev]"
```

Awalan `.\` wajib. PowerShell tidak menjalankan perintah dari folder saat ini
tanpa itu, sehingga `.venv\Scripts\activate` gagal dengan pesan "module could
not be loaded".

Setelah aktivasi, prompt diawali `(.venv)`. Untuk keluar: `deactivate`.

Jika aktivasi ditolak dengan pesan tentang `running scripts is disabled`, izinkan
hanya untuk sesi itu:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### Linux dan macOS

```bash
cd otobacklink
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Jika perintah `otobacklink` tidak dikenali

Penyebab paling umum: venv belum aktif, atau pip memasang paket ke Python
pengguna, bukan ke venv. Pesan `Defaulting to user installation` dan
`script otobacklink.exe ... is not on PATH` berarti ini yang terjadi.

Cek dengan:

```powershell
python -c "import sys; print(sys.prefix)"
Get-Command otobacklink -ErrorAction SilentlyContinue
```

Jika `sys.prefix` bukan folder `.venv` di dalam proyek, aktifkan venv lalu
install ulang. Tanpa itu pun, program selalu bisa dijalankan lewat module:

```powershell
python -m otobacklink -version
python -m otobacklink read contoh/sites.txt -k contoh/keywords.txt -a contoh/artikel.txt -o hasil.txt
```

## Perintah

```
otobacklink read <sites.txt | -> [-k keywords.txt] [-a artikel.txt] [-b brand]
            [-o hasil.txt] [-c 5] [-rl 1] [-t 10]
            [-json] [-silent] [-v] [-version] [-h]
```

| Flag | Default | Fungsi |
|---|---|---|
| `read <file>` | wajib | File daftar situs. Gunakan `-` untuk membaca dari stdin. |
| `-k` | kosong | File keyword dan URL tujuan. Wajib jika ada situs yang perlu diverifikasi atau dibuatkan draft. |
| `-a` | kosong | File isi artikel. Wajib jika ada situs artikel tanpa `url_bukti`. |
| `-b` | domain tujuan pertama | Nama brand untuk anchor brand dan placeholder `{{brand}}`. |
| `-o` | `hasil.txt` | File output. |
| `-c` | 5 | Jumlah situs yang diproses paralel. |
| `-rl` | 1 | Maksimal request per detik per host. |
| `-t` | 10 | Timeout per request dalam detik. |
| `-json` | nonaktif | Output JSON Lines, satu objek per situs. |
| `-silent` | nonaktif | Terminal hanya menampilkan path file output. |
| `-v` | nonaktif | Log detail ke stderr. |
| `-version` | | Tampilkan versi. |
| `-h` | | Tampilkan bantuan. |

Contoh:

```bash
otobacklink read contoh/sites.txt -k contoh/keywords.txt -a contoh/artikel.txt -o hasil.txt
otobacklink read contoh/sites.txt -k contoh/keywords.txt -json -o hasil.jsonl
```

PowerShell tidak mengenal `cat file |`. Untuk membaca situs dari stdin di
Windows, pakai:

```powershell
Get-Content contoh/sites.txt | otobacklink read - -k contoh/keywords.txt -a contoh/artikel.txt -silent
```

Tanpa venv aktif, ganti `otobacklink` dengan `python -m otobacklink`.

Jika variabel `OTOBACKLINK_CONTACT` diset (misalnya alamat email pengelola),
nilai itu ditambahkan ke User-Agent sebagai `(+kontak)`.

## Format input

### sites.txt

Satu situs per baris, kolom dipisah `|`. Baris kosong dan baris berawalan `#`
diabaikan.

```
# format: situs | jenis | url_bukti | catatan
web-a.test | artikel | https://web-a.test/artikel-kursus | artikel sudah terbit
forum-b.test | profil |  | belum dibuat
blog-c.test | artikel |  | kontributor tamu, belum dihubungi
situs-d.test | artikel |  | cek manual
```

- `situs`: domain atau URL. Tanpa skema, dianggap `https://`.
- `jenis`: `profil` atau `artikel`. Nilai lain adalah error.
- `url_bukti`: halaman yang sudah dibuat manusia dan seharusnya memuat link.
  Kosong jika belum ada.
- `catatan`: teks bebas, hanya ditampilkan di output.

### keywords.txt

```
# format: keyword | url_tujuan
kursus bahasa inggris online | https://situskamu.test/kursus
belajar bahasa inggris gratis | https://situskamu.test/gratis
```

Keyword dibagikan bergilir: situs ke-1 memakai keyword ke-1, dan seterusnya.

### artikel.txt

Satu file boleh berisi beberapa artikel, dipisah baris yang hanya berisi `---`.
Placeholder yang dikenal: `{{keyword}}`, `{{anchor}}`, `{{url_tujuan}}`,
`{{brand}}`. Placeholder lain ditolak saat validasi, lengkap dengan nomor baris.

```
Judul: Tips memilih kursus bahasa Inggris online

Belajar bahasa Inggris kini makin mudah. Banyak pelajar memilih {{keyword}}.
Untuk melihat daftar materi, silakan lihat {{anchor}} dari {{brand}}.
---
Judul: Cara belajar bahasa Inggris tanpa biaya

...
```

## Format output

Baris pertama header, lalu satu baris per situs dengan urutan sama seperti input:

```
# otobacklink v0.1.1 | 2026-11-30 | 5 situs
[LIVE]        web-a.test | artikel | https://web-a.test/artikel-kursus | kursus bahasa inggris online | dofollow | link ke url tujuan ditemukan di halaman
[LIVE]        forum-b.test | artikel | https://forum-b.test/sponsor | insert | sponsored | link ke url tujuan ditemukan di halaman (rel=sponsored, tidak diikuti)
[MANUAL]      profil-c.test | profil | - | - | - | buat profil manual, lalu isi url_bukti di sites.txt
[DRAFT_READY] blog-c.test | artikel | - | belajar bahasa inggris gratis | - | draft di drafts/blog-c.test.txt, kirim manual setelah disetujui
[NO_CONTACT]  situs-d.test | artikel | - | - | - | kontak publik tidak ditemukan, cari manual
```

Dengan `-json`, setiap baris adalah objek JSON dengan field `status`, `situs`,
`jenis`, `url`, `anchor`, `rel`, `matched_url`, `keterangan`, `checked_at`
(UTC, ISO 8601).

Kolom `rel` berisi token asli atribut `rel` yang ditemukan, huruf kecil dan
berurutan. Jika tautan tidak punya atribut `rel`, nilainya `dofollow`. Tautan
dengan `nofollow`, `sponsored`, atau `ugc` tidak diikuti mesin pencari; kolom
`keterangan` menambahkan `(rel=..., tidak diikuti)`. Contoh: `sponsored`,
`nofollow sponsored`, `ugc`. `LIVE` hanya berarti link ditemukan, bukan berarti
halaman sudah terindeks Google.

Draft ditulis ke `drafts/<situs>.txt` dan berisi header peninjauan, kontak yang
ditemukan beserta halaman asalnya, keyword, anchor, link tujuan, lalu isi artikel
dengan placeholder terisi. File ini hanya untuk dikirim manual oleh manusia.

### Status

| Status | Arti |
|---|---|
| `LIVE` | Link ke URL tujuan ada di halaman bukti |
| `LINK_DOMAIN_ONLY` | Ada link ke domain tujuan, tetapi bukan ke halaman tujuan |
| `NOT_FOUND` | Halaman bisa diakses, tidak ada link |
| `UNREACHABLE` | Gagal diakses: timeout, status ≥ 400, bukan HTML, atau robots.txt tidak terbaca |
| `BLOCKED_ROBOTS` | robots.txt melarang akses, halaman tidak dibuka |
| `MANUAL` | Profil/artikel belum dibuat manusia |
| `DRAFT_READY` | Draft dibuat dan kontak publik ditemukan |
| `NO_CONTACT` | Tidak ada kontak publik tertulis di halaman |
| `SKIPPED` | Duplikat situs, sudah diproses di baris sebelumnya |

### Anchor

Siklus 20 langkah bergilir per situs: brand 10 (50%), URL telanjang 4 (20%),
generik 3 (15%), keyword parsial 2 (10%), keyword exact 1 (5%). Daftar dan
siklusnya ada di `src/otobacklink/anchors.py`.

## Batasan (tidak bisa dinegosiasikan)

- Hanya HTTP `GET` (dan `HEAD` bila perlu). Tidak ada `POST`, `PUT`, `PATCH`,
  atau `DELETE`; tidak ada pengisian form.
- Tidak membuat akun, tidak login, tidak memposting ke forum, komentar, profil,
  atau platform apa pun.
- Tidak mengirim email. Hasil hanya ditulis ke `drafts/` dan file output.
- Tidak menebak alamat email. Alamat hanya diambil dari `mailto:` atau teks yang
  benar-benar tertulis di halaman.
- Patuh `robots.txt`. Jika larangan berlaku, status `BLOCKED_ROBOTS` dan halaman
  tidak diakses. Jika robots.txt tidak terbaca (5xx/timeout), halaman tidak
  diakses dan ditandai `UNREACHABLE`.
- Tidak melewati CAPTCHA, tidak memakai proxy rotation, tidak menghindari
  pembatasan akses.
- Tidak menjalankan JavaScript, tidak memakai browser headless. Hanya HTML statis.
- Tidak menyimpan cookie atau kredensial.

## Perilaku HTTP

- User-Agent `otobacklink/<versi>`, ditambah `(+kontak)` jika
  `OTOBACKLINK_CONTACT` diset. Tidak menyamar sebagai browser.
- Redirect maksimal 3, batas respons 2 MB, hanya `text/html` yang diproses.
- robots.txt di-cache per host selama satu run. 4xx (kecuali 429) berarti boleh;
  429, 5xx, timeout, dan kegagalan koneksi berarti tidak boleh untuk run itu.
- Rate limit per host mengikuti `-rl`, concurrency global mengikuti `-c`.

## Exit code

| Exit code | Arti |
|---|---|
| 0 | Selesai; semua situs diproses, termasuk yang `UNREACHABLE`/`NOT_FOUND` |
| 1 | Input tidak valid; pesan menyebut file dan nomor baris |
| 2 | Selesai, tetapi ada error internal pada beberapa situs; hasil tetap ditulis |
| 130 | Dihentikan dengan Ctrl+C; hasil parsial ditulis dengan header `# DIHENTIKAN` |

## Tes

```bash
pytest
```

Tes memakai `respx` untuk semua HTTP dan domain `.test`; tidak ada request
sungguhan dan tidak ada email.

## Struktur

```
src/otobacklink/
├── cli.py        argparse dan entry point
├── models.py     dataclass Target, Keyword, Article, Result, Status
├── parsers.py    baca sites.txt, keywords.txt, artikel.txt
├── validate.py   validasi silang dan placeholder
├── http.py       klien httpx, cache robots, rate limit, batas ukuran
├── verify.py     alur VERIFY
├── contacts.py   alur CONTACT
├── drafts.py     alur DRAFT dan penulisan drafts/
├── anchors.py    siklus anchor dan daftar generik
├── report.py     hasil.txt, JSON Lines, ringkasan
└── runner.py     orkestrasi satu run
```
