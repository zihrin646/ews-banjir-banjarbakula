# EWS Banjir Banjarbakula — versi publik (GitHub Actions + GitHub Pages)

Peringatan dini banjir per desa/kelurahan untuk 47 kecamatan Kawasan Metropolitan
Banjarbakula (Permen ATR/BPN 7/2025). Polanya sama dengan IndeksKAR: **tidak ada yang
dijalankan di laptop dan tanpa biaya**. GitHub Actions menghitung data dengan Earth
Engine sesuai jadwal, menyimpan hasilnya sebagai berkas statis di GitHub Pages, dan
halaman publik hanya membaca berkas itu.

| Bagian | Jalan di | Kapan |
|---|---|---|
| TMA AWLR resmi (CSV operator di `data/tma/`) | GitHub Actions, tanpa EE | Tiap kali operator mengunggah berkas (± 2–3 menit) |
| Hujan IMERG 24/72 j, prakiraan GFS 72 j, API, lengas SMAP per kecamatan; genangan Sentinel-1 per desa | GitHub Actions + EE | 05:30, 11:30, 17:30 WITA |
| Zona HAND/GFI per desa | GitHub Actions + EE | Manual (sekali, atau bila parameter berubah) |
| Validasi HAND/GFI/gabungan vs banjir Jan 2021 (Kalsel + Banjarbakula) | GitHub Actions + EE | Manual (sekali) |
| Peta, pemicu, simulasi hujan naik, detail desa, tombol WA | Peramban pengunjung | Real-time |

Alamat setelah aktif:
- Halaman: `https://zihrin.github.io/ews-banjir-banjarbakula/`
- Data: `…/api/tma.json` · `…/api/dinamis.json` · `…/api/zona_desa.csv` · `…/api/validasi.json`
- Ringkasan jalannya pekerjaan terakhir: `…/status.json`

## Pemasangan (sekali saja)

1. **Buat repo** publik `ews-banjir-banjarbakula` di akun GitHub `zihrin`, lalu unggah seluruh isi folder
   ini (Add file → Upload files; seret semua folder dan berkas sekaligus).
2. **Secret Earth Engine.** Settings → Secrets and variables → Actions → New repository secret:
   nama `EE_KEY_JSON`, isi = isi berkas kunci JSON service account yang SAMA dengan repo IndeksKAR
   (`indekskar-bot@indekskar.iam.gserviceaccount.com`). GitHub tidak bisa menyalin secret antar-repo;
   bila berkas JSON-nya tidak ada lagi, buat kunci baru untuk service account itu di Cloud Console
   (IAM → Service Accounts → Keys → Add key → JSON).
3. **Jalankan pertama kali.** Tab Actions → *EWS Banjir Banjarbakula* → Run workflow → mode **semua**
   (harian + zona + validasi; ± 20–60 menit).
4. **Aktifkan Pages.** Settings → Pages → Source: *Deploy from a branch* → `gh-pages` / `(root)`.
   Cabang `gh-pages` baru muncul setelah langkah 3 selesai.
5. **Periksa `status.json`.** Setiap langkah tercatat `ok: true/false`. Langkah yang gagal tidak
   menimpa data lama; pesan galatnya ada di log tab Actions.

## Tugas operator: memperbarui TMA

1. Isi templat yang sama dengan dashboard EWS utama (`ID, Nama Pos, TMA, Waktu`, baris
   `# Tanggal: YYYY-MM-DD`), simpan sebagai `input_TMA_YYYY-MM-DD.csv`.
2. Di repo: buka folder `data/tma` → Add file → Upload files → Commit.
3. Dalam beberapa menit halaman publik memakai TMA baru (riwayat 90 hari disimpan).

TMA dalam meter (koma desimal boleh; akhiran `cm` dikonversi). Kolom Waktu boleh jam saja
(`07:00`), tanggal+jam, atau kosong (ditandai "jam tak diketahui"). Pos dicocokkan lewat ID,
lalu nama.

## Parameter

`config/ews.json`: ambang SAR, jendela hujan, kelas HAND, rumus GFI, ambang validasi.
Setelah validasi dijalankan dan `api/validasi/putusan_*.txt` memberi ambang GFI yang sah,
isi `zona.gfi_ambang_manual` lalu jalankan workflow mode **zona**.

## Kuota

Project EE `indekskar` (noncommercial, Community) dipakai bersama IndeksKAR: 150 EECU-jam/bulan.
Jalur harian ringan (wilayah Banjarbakula saja); zona dan validasi lebih berat tetapi hanya sekali.
Pantau di Cloud Console → Earth Engine → Quotas.

## Menempel di situs lain (mis. itto-pd92722.com)

Salin `index.html` dari cabang `gh-pages`; ia sudah berisi
`window.EWS_API = "https://zihrin.github.io/ews-banjir-banjarbakula"`.

## Batasan yang perlu disebut

- Kode Earth Engine di `backend/` adalah porting Python dari skrip JS yang sudah teruji
  (`gee_ews_banjir_kalsel.js`, `gee_validasi_banjir2021.js`, `gee_zona_hand_gfi_desa_banjarbakula.js`).
  Nama metode sudah diperiksa terhadap klien `earthengine-api` 1.7, tetapi graf EE belum pernah
  dijalankan ke server. Jalankan pertama dan baca `status.json` sebelum dipublikasikan luas.
- TMA tidak dari satelit; tanpa unggahan operator, TMA menjadi basi dan ditandai ⚠.
- SAR meremehkan genangan di permukiman padat dan di bawah kanopi; revisit ± 6–12 hari.
- GFI adalah pendekatan (focal_max 2 km), bukan GFI dengan penelusuran arah aliran.
- WA Business API belum aktif; tombol WA membuka WhatsApp dengan pesan siap kirim.

## Uji

```
node tests/uji_bb.js            # logika halaman (96 uji)
python tests/uji_backend.py     # backend tanpa Earth Engine (42 uji)
python tests/uji_situs.py       # halaman vs API statis lokal (butuh Playwright + Chrome)
```
