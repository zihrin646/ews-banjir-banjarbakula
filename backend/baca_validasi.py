# -*- coding: utf-8 -*-
"""
baca_validasi.py — baca hasil gee_validasi_banjir2021.js dan beri putusan.

  python tools/baca_validasi.py <sapuan.csv> [<per_kabupaten.csv>] [<gabungan.csv>]

Masukan adalah dua CSV yang diekspor skrip GEE ke Google Drive:
  validasi2021_sapuan_ambang.csv
  validasi2021_genangan_per_kabupaten.csv
  validasi2021_sapuan_gabungan.csv          (opsional, bagian 5b: irisan/gabungan HAND+GFI)

Keluaran: ambang HAND terbaik menurut CSI, perbandingan HAND vs GFI, dan
uji-silang acuan SAR terhadap laporan lapangan.

ATURAN PENTING: bila uji-silang GAGAL, skrip ini MENOLAK memberi
rekomendasi ambang. Acuan yang salah menghasilkan kalibrasi yang salah,
dan angka yang terlihat rapi justru paling berbahaya.
"""
import csv, io, sys, os

# 11 dari 13 kab/kota dilaporkan terdampak (BNPB/pemberitaan, Jan 2021).
# Dua ini TIDAK termasuk — dipakai sebagai kontrol negatif.
# CATATAN: norm() membuang kata "kota", sehingga "Kota Baru" menjadi "baru"
# dan "Kotabaru" juga menjadi "baru" — keduanya harus ada di himpunan ini.
# GAUL menulis wilayah ini "Kota Baru"; sumber lain menulis "Kotabaru".
TAK_TERDAMPAK = {'tanahbumbu', 'kotabaru', 'baru'}
def norm(s):
    # Urutan penting: 'kabupaten' harus dibuang SEBELUM 'kab', kalau tidak
    # 'kabupaten' menyisakan 'upaten'. GAUL sendiri tidak memakai singkatan,
    # tetapi CSV yang disunting tangan sering memakai "Kab." / "Kab ".
    s = str(s or '').lower().strip()
    for x in ('kabupaten', 'kab.', 'kab ', 'kota', '.', '-'):
        s = s.replace(x, '')
    return ''.join(s.split())

def angka(x, d=None):
    try:
        return float(str(x).replace(',', '.'))
    except (TypeError, ValueError):
        return d

def baca(path):
    with io.open(path, newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def kolom(baris, *nama):
    """Ambil kolom pertama yang cocok (GEE kadang menambah prefiks)."""
    for n in nama:
        for k in baris:
            if k.lower().strip() == n.lower():
                return baris[k]
    return None

# ---------------------------------------------------------------- sapuan
def analisis_sapuan(rows):
    per = {}
    for r in rows:
        ind = str(kolom(r, 'indeks') or '').strip().lower()
        t   = angka(kolom(r, 'ambang'))
        csi = angka(kolom(r, 'CSI')); pod = angka(kolom(r, 'POD'))
        far = angka(kolom(r, 'FAR'))
        hit = angka(kolom(r, 'hit_km2'), 0.0)
        mis = angka(kolom(r, 'miss_km2'), 0.0)
        fa  = angka(kolom(r, 'fa_km2'), 0.0)
        if ind not in ('hand', 'gfi') or t is None or csi is None:
            continue
        per.setdefault(ind, []).append(
            {'t': t, 'CSI': csi, 'POD': pod, 'FAR': far,
             'hit': hit, 'miss': mis, 'fa': fa})
    for ind in per:
        per[ind].sort(key=lambda r: r['t'])
    return per

def tabel(nama, rows, satuan):
    print('\n=== SAPUAN AMBANG %s ===' % nama.upper())
    print('  %8s %10s %10s %10s %7s %7s %7s'
          % ('AMBANG', 'HIT km2', 'MISS km2', 'FA km2', 'POD', 'FAR', 'CSI'))
    best = max(rows, key=lambda r: r['CSI'])
    for r in rows:
        tanda = '  <== CSI tertinggi' if r is best else ''
        print('  %8.2f %10.1f %10.1f %10.1f %7.3f %7.3f %7.3f%s'
              % (r['t'], r['hit'], r['miss'], r['fa'],
                 r['POD'], r['FAR'], r['CSI'], tanda))
    print('  ambang terbaik: %.2f %s  (CSI %.3f · POD %.3f · FAR %.3f)'
          % (best['t'], satuan, best['CSI'], best['POD'], best['FAR']))
    return best

# ------------------------------------------------------------ gabungan
# Bagian 5b skrip GEE: irisan (HAND<h DAN GFI>g) dan gabungan (HAND<h ATAU GFI>g).
AMBANG_BERARTI = 0.02   # kenaikan CSI minimum agar kombinasi layak dipakai

def analisis_gabungan(rows):
    per = {}
    for r in rows:
        op = str(kolom(r, 'indeks') or '').strip().lower()
        h = angka(kolom(r, 'ambang_hand')); g = angka(kolom(r, 'ambang_gfi'))
        csi = angka(kolom(r, 'CSI'))
        if op not in ('irisan', 'gabungan') or h is None or g is None or csi is None:
            continue
        per.setdefault(op, []).append({'h': h, 'g': g, 'CSI': csi,
            'POD': angka(kolom(r, 'POD')), 'FAR': angka(kolom(r, 'FAR'))})
    return per

def di_tepi_grid(best, baris):
    hs = sorted({r['h'] for r in baris}); gs = sorted({r['g'] for r in baris})
    tepi = []
    if len(hs) > 1 and (best['h'] <= hs[0] + 1e-9 or best['h'] >= hs[-1] - 1e-9):
        tepi.append('HAND %.2f m' % best['h'])
    if len(gs) > 1 and (best['g'] <= gs[0] + 1e-9 or best['g'] >= gs[-1] - 1e-9):
        tepi.append('GFI %.2f' % best['g'])
    return tepi

def putusan_gabungan(gab, bh, bg, gfi_tepi):
    print('\n=== SAPUAN GABUNGAN HAND + GFI ===')
    hasil = {}
    for op in ('irisan', 'gabungan'):
        if op not in gab:
            continue
        rows = sorted(gab[op], key=lambda r: -r['CSI'])
        print('  %s (%s) — 5 terbaik:' % (op.upper(),
              'HAND<h DAN GFI>g' if op == 'irisan' else 'HAND<h ATAU GFI>g'))
        for r in rows[:5]:
            print('    HAND %5.2f m · GFI %6.2f   CSI %.3f · POD %.3f · FAR %.3f'
                  % (r['h'], r['g'], r['CSI'], r['POD'], r['FAR']))
        hasil[op] = (rows[0], di_tepi_grid(rows[0], gab[op]))
    if not hasil:
        print('  !! tidak ada baris irisan/gabungan yang dikenali')
        return
    op, (best, tepi) = max(hasil.items(), key=lambda kv: kv[1][0]['CSI'])
    tunggal, nama_t = bh, 'HAND %.2f m' % bh['t']
    if bg and not gfi_tepi and bg['CSI'] > bh['CSI']:
        tunggal, nama_t = bg, 'GFI %.2f' % bg['t']
    print('\n  Kombinasi terbaik : %s HAND %.2f m / GFI %.2f  (CSI %.3f)'
          % (op, best['h'], best['g'], best['CSI']))
    print('  Tunggal terbaik   : %s  (CSI %.3f)%s' % (nama_t, tunggal['CSI'],
          '  [GFI tunggal belum sah: optimum di tepi sapuan]' if gfi_tepi else ''))
    if tepi:
        print('\n  !! PUTUSAN KOMBINASI DITAHAN — optimum di TEPI grid (%s).' % ', '.join(tepi))
        print('     Lebarkan GAB_HAND / GAB_GFI di gee_validasi_banjir2021.js lalu jalankan ulang.')
        return
    d = best['CSI'] - tunggal['CSI']
    if d > AMBANG_BERARTI:
        print('\n  -> Kombinasi %s unggul berarti (+%.3f). Layak dipakai di zonasi:' % (op, d))
        print('     zona = HAND < %.2f m %s GFI > %.2f' % (best['h'], 'DAN' if op == 'irisan' else 'ATAU', best['g']))
    else:
        print('\n  -> Kombinasi hanya %+.3f dibanding metode tunggal — tidak berarti.' % d)
        print('     Tetap metode tunggal; kombinasi menambah satu ambang yang harus dirawat.')
    print('     (Satu kejadian saja; ulangi pada kejadian lain sebelum dipublikasikan.)')

# ------------------------------------------------------------ uji-silang
def uji_silang(rows):
    print('\n=== UJI-SILANG ACUAN SAR vs LAPORAN LAPANGAN ===')
    data = []
    for r in rows:
        kab = kolom(r, 'kab')
        km2 = angka(kolom(r, 'genangan_km2'), 0.0)
        if kab is None:
            continue
        data.append((kab, km2, norm(kab) in TAK_TERDAMPAK))
    if not data:
        print('  !! tabel per kabupaten kosong / kolom tidak dikenali')
        return False
    data.sort(key=lambda x: -x[1])
    total = sum(d[1] for d in data) or 1e-9
    print('  %-24s %12s %8s  %s' % ('KABUPATEN', 'GENANGAN', 'PANGSA', 'LAPORAN'))
    for kab, km2, kontrol in data:
        print('  %-24s %9.1f km2 %7.1f%%  %s'
              % (kab, km2, 100 * km2 / total,
                 'TIDAK terdampak' if kontrol else 'terdampak'))
    kontrol = [d for d in data if d[2]]
    if not kontrol:
        print('\n  !! kontrol negatif (Tanah Bumbu / Kotabaru) tidak ditemukan '
              'di tabel — periksa penamaan kabupaten')
        return False
    pangsa = 100 * sum(d[1] for d in kontrol) / total
    peringkat = [i for i, d in enumerate(data) if d[2]]
    print('\n  Kontrol negatif menyumbang %.1f%% total genangan, '
          'peringkat ke-%s dari %d'
          % (pangsa, ' & '.join(str(i + 1) for i in peringkat), len(data)))
    lulus = pangsa < 15.0 and min(peringkat) >= len(data) // 2
    print('  PUTUSAN: %s' % ('LULUS — acuan SAR konsisten dengan laporan lapangan'
          if lulus else
          'GAGAL — dua wilayah yang dilaporkan TIDAK terdampak justru '
          'menonjol di acuan SAR'))
    return lulus

# ------------------------------------------------------------------ main
def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    per = analisis_sapuan(baca(sys.argv[1]))
    if 'hand' not in per:
        sys.exit('!! tidak ada baris indeks="hand" di %s' % sys.argv[1])

    silang = None
    if len(sys.argv) > 2 and os.path.exists(sys.argv[2]):
        silang = uji_silang(baca(sys.argv[2]))
    gab = None
    if len(sys.argv) > 3 and os.path.exists(sys.argv[3]):
        gab = analisis_gabungan(baca(sys.argv[3]))

    bh = tabel('HAND', per['hand'], 'm')
    bg = tabel('GFI', per['gfi'], '') if 'gfi' in per else None

    print('\n' + '=' * 62)
    print('PUTUSAN KALIBRASI')
    print('=' * 62)

    if silang is False:
        print('\n  DIHENTIKAN. Uji-silang acuan GAGAL, jadi ambang mana pun yang')
        print('  terlihat "terbaik" di atas hanyalah cocok terhadap peta yang')
        print('  keliru. Perbaiki dulu acuannya sebelum menyetel ambang:')
        print('    - jendela baseline mungkin kena musim hujan (coba Jul-Sep)')
        print('    - orbit relatif mungkin tidak berpasangan (periksa cetakan')
        print('      "Orbit relatif berpasangan" di Code Editor)')
        print('    - genangan mungkin surut sebelum lintasan satelit')
        return 1
    if silang is None:
        print('\n  CATATAN: tabel per kabupaten tidak diberikan, jadi acuan SAR')
        print('  belum diuji-silang. Jalankan lagi dengan CSV kedua sebelum')
        print('  memakai angka di bawah untuk keputusan.')

    lama = 2.0
    baris_lama = min(per['hand'], key=lambda r: abs(r['t'] - lama))
    print('\n  Ambang kelas 1 sekarang : %.2f m  (CSI %.3f)'
          % (baris_lama['t'], baris_lama['CSI']))
    print('  Ambang CSI-optimal      : %.2f m  (CSI %.3f)' % (bh['t'], bh['CSI']))
    beda = bh['CSI'] - baris_lama['CSI']
    if abs(bh['t'] - baris_lama['t']) < 1e-9:
        print('\n  -> Ambang 2 m ternyata SUDAH optimal. Tidak perlu diubah.')
    elif beda < 0.02:
        print('\n  -> Selisih CSI hanya %.3f. Peningkatannya tidak berarti;'
              % beda)
        print('     mempertahankan 2 m dapat dibenarkan demi kesinambungan.')
    else:
        print('\n  -> Ubah HAND_K1 di gee_zona_rawan_banjir.js menjadi %.2f m'
              % bh['t'])
        print('     (CSI naik %.3f, dari %.3f ke %.3f).'
              % (beda, baris_lama['CSI'], bh['CSI']))

    gfi_tepi = False
    if bg:
        ts = sorted(r['t'] for r in per['gfi'])
        gfi_tepi = bg['t'] <= ts[0] + 1e-9 or bg['t'] >= ts[-1] - 1e-9
    if gab:
        putusan_gabungan(gab, bh, bg, gfi_tepi)

    if bg:
        print('\n  CSI maksimum HAND : %.3f (ambang %.2f m)' % (bh['CSI'], bh['t']))
        print('  CSI maksimum GFI  : %.3f (ambang %.2f)'   % (bg['CSI'], bg['t']))

        # OPTIMUM DI TEPI SAPUAN = OPTIMUM BELUM DITEMUKAN.
        # Bila CSI terbaik jatuh pada ambang paling ujung yang diuji, kurva
        # masih menanjak ke luar rentang: yang ditemukan adalah BATAS sapuan,
        # bukan puncaknya. Membandingkan dua indeks ketika salah satunya
        # terpotong akan memberi kesimpulan yang terdengar rapi tetapi salah.
        def di_tepi(best, baris):
            ts = sorted(r['t'] for r in baris)
            return best['t'] <= ts[0] + 1e-9 or best['t'] >= ts[-1] - 1e-9
        tepi_h = di_tepi(bh, per['hand'])
        tepi_g = di_tepi(bg, per['gfi'])
        if tepi_h or tepi_g:
            print('\n  !! PERBANDINGAN DITAHAN — optimum berada di TEPI sapuan:')
            if tepi_h:
                print('     HAND terbaik pada %.2f m, ujung rentang yang diuji.' % bh['t'])
            if tepi_g:
                print('     GFI terbaik pada %.2f, ujung rentang yang diuji.' % bg['t'])
            print('     Kurva CSI masih menanjak ke luar rentang, jadi yang')
            print('     ditemukan adalah batas sapuan, BUKAN puncaknya.')
            print('     Lebarkan daftar ambangnya di gee_validasi_banjir2021.js')
            print('     lalu jalankan ulang sebelum menyimpulkan mana yang unggul.')
            print('\n  Ingat: GFI di skrip GEE memakai pendekatan luas tangkapan')
            print('  (focal_max 2 km), bukan penelusuran arah aliran. Perbandingan')
            print('  ini indikatif; jangan dipublikasikan sebagai nilai GFI baku.')
            return

        d = bg['CSI'] - bh['CSI']
        if d > 0.05:
            print('  -> GFI unggul meyakinkan (+%.3f). Pindah ke GFI setimpal.' % d)
        elif d > 0.0:
            print('  -> GFI unggul tipis (+%.3f). Tidak sebanding dengan' % d)
            print('     kerumitannya; tetap di HAND.')
        else:
            print('  -> HAND unggul (%.3f). Tetap di HAND; catat ini sebagai'
                  % -d)
            print('     temuan — GFI tidak selalu lebih baik di lahan sangat datar.')
        print('\n  Ingat: GFI di skrip GEE memakai pendekatan luas tangkapan')
        print('  (focal_max 2 km), bukan penelusuran arah aliran. Perbandingan')
        print('  ini indikatif; jangan dipublikasikan sebagai nilai GFI baku.')

    print('\n  Langkah berikutnya bila ambang diubah:')
    print('    1. setel HAND_K1 (dan K2/K3 proporsional) di gee_zona_rawan_banjir.js')
    print('    2. turunkan MIN_KM2 ke 0.05 agar kelas 2 dan 3 tidak terbuang')
    print('    3. jalankan ulang, ekspor GeoJSON')
    print('    4. python tools/ramping_zona.py')
    print('    5. unggah data/zona_rawan_banjir.min.geojson ke /htdocs/data/')
    return 0

if __name__ == '__main__':
    sys.exit(main())
