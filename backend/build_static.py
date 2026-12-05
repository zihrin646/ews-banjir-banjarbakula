# -*- coding: utf-8 -*-
"""
build_static.py — menjalankan EWS Banjir Banjarbakula sebagai skrip batch di
GitHub Actions dan menulis hasilnya sebagai berkas statis untuk GitHub Pages
(pola yang sama dengan IndeksKAR: tanpa server, tanpa biaya).

  python build_static.py <mode>
    tma       hanya TMA dari data/tma/*.csv (tanpa Earth Engine; dipicu unggahan operator)
    harian    TMA + hujan IMERG/GFS/API/SMAP per kecamatan + genangan Sentinel-1 per desa
    zona      zona HAND/GFI per desa (sekali, atau bila parameter config/ berubah)
    validasi  kalibrasi HAND/GFI/gabungan terhadap banjir Jan 2021 (sekali)
    riwayat   riwayat genangan Sentinel-1 2017–kini vs hujan IMERG per kecamatan (bertambah)
    semua     harian + zona + validasi + riwayat

Keluaran (OUT_DIR, default ../site):
  api/tma.json · api/dinamis.json · api/zona_desa.csv · api/zona_meta.json
  api/validasi/*.csv + putusan_*.txt · api/validasi.json
  api/riwayat/baris.csv + bulan.txt + lahan.csv · api/riwayat.json · status.json · health

Langkah yang gagal TIDAK menimpa berkas lama: halaman tetap menampilkan data
sah terakhir, dan umurnya terlihat dari 'generated'.
"""
import datetime as dt
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.abspath(os.environ.get("OUT_DIR", os.path.join(HERE, "..", "site")))
MODE = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("MODE", "harian")).strip().lower()
BUTUH_EE = {"harian", "zona", "validasi", "riwayat", "semua"}

STATUS = {"mode": MODE, "mulai": dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat() + "Z", "langkah": []}


def tulis(rel, isi):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        if isinstance(isi, str):
            f.write(isi)
        else:
            json.dump(isi, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, p)


def langkah(nama, fn):
    t0 = time.time()
    try:
        fn()
        info = {"langkah": nama, "ok": True}
    except Exception as e:          # satu langkah gagal tidak menggagalkan yang lain
        traceback.print_exc()
        info = {"langkah": nama, "ok": False, "error": str(e)[:400]}
    info["detik"] = round(time.time() - t0, 1)
    STATUS["langkah"].append(info)
    print(("OK    " if info["ok"] else "GAGAL ") + nama, "(%.1fs)" % info["detik"], info.get("error", ""), flush=True)


def main():
    import ee_umum
    import tma
    cfg = ee_umum.muat_konfig()
    ee = None
    if MODE in BUTUH_EE:
        ee = ee_umum.init_ee()
        print("Earth Engine siap · proyek", os.environ.get("EE_PROJECT", "indekskar"), "· mode", MODE, flush=True)

    langkah("api/tma.json", lambda: tulis("api/tma.json", tma.rakit()))

    if MODE in ("harian", "semua"):
        import dinamis
        langkah("api/dinamis.json", lambda: tulis("api/dinamis.json", dinamis.hitung(ee, cfg)))

    if MODE in ("zona", "semua"):
        import zona

        def _zona():
            teks = zona.hitung(ee, cfg)
            tulis("api/zona_desa.csv", teks)
            tulis("api/zona_meta.json", {"generated": dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                          "parameter": cfg["zona"]})
        langkah("api/zona_desa.csv", _zona)

    if MODE in ("validasi", "semua"):
        import validasi

        def _val():
            r = validasi.hitung(ee, cfg, os.path.join(OUT, "api", "validasi"))
            r["generated"] = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%SZ")
            tulis("api/validasi.json", r)
        langkah("api/validasi.json", _val)

    if MODE in ("riwayat", "semua"):
        import riwayat

        def _riw():
            r = riwayat.hitung(ee, cfg, os.path.join(OUT, "api", "riwayat"),
                               cetak=lambda *a: print(*a, flush=True))
            tulis("api/riwayat.json", r)
        langkah("api/riwayat.json", _riw)

    tulis("health", {"ok": True, "ee": ee is not None, "mode": MODE,
                     "generated": dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat() + "Z"})
    STATUS["selesai"] = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).isoformat() + "Z"
    STATUS["gagal"] = sum(1 for s in STATUS["langkah"] if not s["ok"])
    tulis("status.json", json.dumps(STATUS, ensure_ascii=False, indent=1))
    print("Selesai: %d langkah, %d gagal" % (len(STATUS["langkah"]), STATUS["gagal"]))
    if STATUS["langkah"] and STATUS["gagal"] == len(STATUS["langkah"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
