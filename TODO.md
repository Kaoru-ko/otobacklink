# TODO otobacklink: rencana kerja 2026-12-02

Keadaan awal: v0.1.0, 82 tes lolos, commit `64fc16e`.
Progres 2026-12-02: seluruh P0 selesai, 105 tes lolos, commit `8a31ee0`.
Semua temuan di bawah sudah diverifikasi dengan uji lokal pada 2026-12-01
(lihat `D:\akulahaku\.claude\06_mistakes.md`, 9 entri status open).

Mulai dengan:

```powershell
cd D:\akulahaku\otobacklink
.\.venv\Scripts\Activate.ps1
python -m pytest -q
```

Aturan kerja: satu perbaikan satu commit, tambahkan tes regresi dulu sebelum
mengubah kode, jangan ubah format output yang disepakati tanpa bertanya.

---

## P0 - Keamanan dan akurasi (kerjakan dulu, sebelum tool dipakai pada data nyata)

- [x] **Sanitasi nama file draft (path traversal).** Terbukti menulis di luar
      `drafts/` di Windows.
      Ubah: `parsers._normalize_site()` tolak host yang memuat `\`, `/`, `:`,
      karakter kontrol, atau kosong. `drafts.write_draft()` sanitasi nama file
      dan tolak path yang resolve-nya keluar dari `drafts_dir`.
      Tes: host aneh ditolak dengan nomor baris; `write_draft` selalu di dalam
      direktori target.

- [x] **Blokir host privat dan credential (SSRF).** `127.0.0.1`, `10.0.0.5`,
      `169.254.169.254` dan `user:pass@host` saat ini lolos.
      Ubah: tolak localhost, IP privat/link-local, dan URL ber-credential di
      parser. Opsional: validasi alamat hasil resolusi DNS di `http.py`.
      Tes: tabel rentang IP terlarang + URL ber-credential.

- [x] **Redirect lintas host harus cek robots host tujuan.**
      Saat ini `new.test/robots.txt` berisi `Disallow: /` tidak pernah dibaca.
      Ubah: tangani redirect manual (maks 3), periksa robots tiap origin baru,
      rate limit per origin.
      Tes: respx dengan redirect lintas host + robots melarang.

- [x] **Jangan simpulkan NOT_FOUND dari halaman terpotong 2 MB.**
      Ubah: tandai respons yang melewati batas, lalu laporkan status/keterangan
      khusus (mis. `RESPONSE_TOO_LARGE` atau keterangan `pemindaian tidak
      lengkap`) alih-alih `NOT_FOUND`.
      Tes: halaman >2 MB dengan link di akhir.

- [x] **Klasifikasi `rel` multi-nilai.** `sponsored` dan `ugc` saat ini
      dilabeli `dofollow`.
      Ubah: klasifikasi token (FOLLOW, NOFOLLOW, SPONSORED, UGC), case-insensitive,
      simpan token asli.
      Catatan: mengubah isi kolom `rel` di `hasil.txt` = perubahan format output.
      Lihat bagian "Butuh keputusanmu" sebelum mengerjakan.

- [x] **Sanitasi `|` di `url_bukti`.** Saat ini terpotong diam-diam dan
      menghasilkan kolom bergeser. Tolak dengan pesan nomor baris.

## P1 - Fungsi monitoring (inti nilai produk)

- [ ] **SQLite untuk histori run.** Tabel minimal: `runs`, `checks`
      (waktu, situs, url_bukti, url_tujuan, status, rel, matched_url).
      Temuan pertama LIVE, tanggal hilang, tanggal kembali.

- [ ] **Perintah `diff` / `--since`.** Tampilkan hanya yang berubah sejak run
      terakhir: baru LIVE, LOST, RESTORED, rel berubah.

- [ ] **Sambungkan `duplicate_article_warnings()` ke runner.** Fungsi sudah ada
      dan diuji, tapi tidak pernah dipanggil.

- [ ] **Ambil anchor text link yang ditemukan.** Simpan teks `<a>` dan `alt`
      gambar di `LinkCheck`, lalu isi `Result.anchor` untuk status LIVE.
      Catatan: ini mengubah makna kolom `anchor` (lihat "Butuh keputusanmu").

## P2 - Repo dan kualitas kode

- [ ] **LICENSE.** README dan folder belum menyebut lisensi. Pilih satu
      (MIT paling sederhana) atau tandai proprietary secara eksplisit.

- [ ] **GitHub Actions:** `pytest` pada setiap push/PR.

- [ ] **Ruff dan mypy.** Tambah ke `[project.optional-dependencies].dev`,
      rapikan temuan, lalu jalankan di CI.

- [ ] **CHANGELOG.md** untuk v0.1.0 dan seterusnya.

- [ ] **Flag gaya argparse:** tambahkan alias `--json`, `--rate-limit`,
      `--silent`, `--output` tanpa menghapus `-json`, `-rl`, `-silent`, `-o`.

## P3 - Nanti (jangan dikerjakan sebelum P0 selesai)

- [ ] Laporan CSV, Markdown, atau HTML.
- [ ] Config file `otobacklink.toml` supaya flag tidak diulang.
- [ ] Cache robots.txt di disk dengan TTL + conditional GET (ETag).
- [ ] Hormati `Crawl-delay` dan `Retry-After`, tambah retry dengan backoff.
- [ ] Status alur outreach (DRAFT_READY -> SENT -> REPLIED -> PUBLISHED) dengan
      perintah `mark` dan cool-down.
- [ ] Dedupe memakai registrable domain (butuh dependency baru, tanya dulu).

## Ditolak - jangan dikerjakan

- Browser headless / Playwright untuk memeriksa link JavaScript. Bertabrakan
  dengan batasan v1 di `PROMPT_otobacklink.md` bagian 2.
- Auto-register, auto-post, auto-send email, proxy rotation. Batasan keras.

## Butuh keputusanmu dulu

1. ~~**Isi kolom `rel`.**~~ Diputuskan: token asli (mis. `sponsored`,
   `ugc nofollow`) dan `dofollow` hanya bila atribut rel tidak ada. Spesifikasi
   di `PROMPT_otobacklink.md` bagian 7 perlu diperbarui agar cocok.
2. **Makna kolom `anchor` pada status LIVE.** Sekarang kolom itu hanya untuk
   anchor yang disarankan (DRAFT_READY). Boleh diisi anchor aktual, atau perlu
   kolom terpisah `anchor_actual`?
3. ~~**Status untuk respons terpotong.**~~ Diputuskan: keterangan
   "pemindaian tidak lengkap" di `UNREACHABLE`, tanpa menambah status baru.
4. **Perubahan nama perintah** (`read` -> `check`/`audit`) dan lisensi repo.

## Setelah dikerjakan

```powershell
python -m pytest -q
python -m otobacklink read contoh/sites.txt -k contoh/keywords.txt -a contoh/artikel.txt -o hasil.txt
git status --short
```

Perbarui `.claude/06_mistakes.md` (ubah status entri jadi `fixed`), dan laporkan
apa yang berubah serta apa yang belum diuji.
