# -*- coding: utf-8 -*-
"""
build_static.py — menjalankan EWS Banjir Kalimantan Selatan sebagai skrip batch di
GitHub Actions dan menulis hasilnya sebagai berkas statis untuk GitHub Pages
(pola yang sama dengan IndeksKAR: tanpa server, tanpa biaya).

  python build_static.py <mode>
    tma       hanya TMA dari data/tma/*.csv (tanpa Earth Engine; dipicu unggahan operator)
    harian    TMA + hujan IMERG/GFS/API/SMAP per kecamatan + genangan Sentinel-1 per desa
    zona      zona HAND/GFI per desa (sekali, atau bila parameter config/ berubah)
    validasi  kalibrasi HAND/GFI/gabungan terhadap banjir Jan 2021 (sekali)
    riwayat   riwayat genangan Sentinel-1 2017–kini vs hujan IMERG per kecamatan (bertambah;
              mode harian juga mencicilnya ±20 menit per run selama masih ada tunggakan)
    medan     bangun ulang cache medan (FABDEM 30 m + arah aliran MERIT -> HAND, alur, desa)
    semua     harian + zona + validasi + riwayat (+ medan bila cache belum ada)

Genangan berbasis AWLR (api/genangan.json + api/genangan/*.png) dihitung di SEMUA mode
tanpa Earth Engine, asal cache medan (MEDAN_CACHE, default ../cache/medan.npz) tersedia.

Keluaran (OUT_DIR, default ../site):
  api/tma.json · api/dinamis.json · api/zona_desa.csv · api/zona_meta.json
  api/validasi/*.csv + putusan_*.txt · api/validasi.json
  api/riwayat/baris.csv + bulan.txt + lahan.csv · api/riwayat.json
  api/genangan.json + api/genangan/*.png · status.json · health
  api/verifikasi.json (pos "ambang dalam verifikasi — cek lapangan", ikut langkah genangan)
  api/pilot_pos.json + api/pilot/pos_*.png (uji coba zona pengaruh pos & kalibrasi ambang; bila config "pilot")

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
BUTUH_EE = {"harian", "zona", "validasi", "riwayat", "medan", "semua"}
MEDAN = os.path.abspath(os.environ.get("MEDAN_CACHE", os.path.join(HERE, "..", "cache", "medan.npz")))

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

    import riwayat
    folder_riw = os.path.join(OUT, "api", "riwayat")
    # Mode harian MENCICIL riwayat yang belum lengkap (mis. sesudah wilayah diperluas ke se-Kalsel)
    # dengan anggaran waktu kecil, supaya selesai sendiri dalam beberapa hari tanpa run manual.
    cicil = MODE == "harian" and riwayat.tunggakan(cfg, folder_riw) > 2
    if MODE in ("riwayat", "semua") or cicil:
        def _riw():
            r = riwayat.hitung(ee, cfg, folder_riw, cetak=lambda *a: print(*a, flush=True),
                               anggaran_menit=cfg["riwayat"].get("anggaran_menit_harian", 20) if cicil else None)
            tulis("api/riwayat.json", r)
        langkah("api/riwayat.json", _riw)

    if MODE == "medan" or (MODE == "semua" and not os.path.exists(MEDAN)):
        import medan
        langkah("cache medan", lambda: medan.bangun(ee, cfg, MEDAN, cetak=lambda *a: print(*a, flush=True)))

    if os.path.exists(MEDAN):
        import genangan
        import medan

        _cache = {}

        def _medan():
            if "med" not in _cache:
                _cache["med"], _cache["meta"] = medan.muat(MEDAN)
            return _cache["med"], _cache["meta"]

        def _verifikasi(titik, tma_json):
            """Pos 'ambang dalam verifikasi — cek lapangan' (aturan sama dengan halaman). Gagal -> {} (tidak menahan peta)."""
            try:
                import verifikasi
                baca = lambda p: json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
                kec = baca(os.path.join(HERE, "..", "web", "data", "kecamatan_kalsel.json")) or []
                v = verifikasi.pos_diragukan(titik, tma_json, baca(os.path.join(OUT, "api", "riwayat.json")),
                                             baca(os.path.join(OUT, "api", "dinamis.json")), kec)
                for uid, e in v.items():
                    print("verifikasi pos %s %s: ambang %d tingkat di atas riwayat di %s" % (uid, e["nama"], e["level_tma"],
                          ", ".join(x[1] for x in e["kecamatan"])), flush=True)
                return v
            except Exception:
                traceback.print_exc()
                return {}

        def _gen():
            med, meta = _medan()
            p_tma = os.path.join(OUT, "api", "tma.json")
            tma_json = json.load(open(p_tma, encoding="utf-8")) if os.path.exists(p_tma) else None
            titik = json.load(open(os.path.join(HERE, "data", "awlr_titik.json"), encoding="utf-8"))
            pl, leg = genangan.muat_pl(os.path.join(HERE, "data", "pl30.png"), meta)
            ver = _verifikasi(titik, tma_json)
            # Berkas kecil untuk halaman lain (dashboard terpadu) — tanpa memuat genangan.json yang besar.
            tulis("api/verifikasi.json", {"generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                          "label": "ambang dalam verifikasi — cek lapangan",
                                          "aturan": "level menurut ambang pos >= 2 tingkat di atas tingkat riwayat genangan satelit "
                                                    "(peluang hujan 7 hari setinggi ini disertai genangan: <25 % Normal, 25–50 % Waspada, "
                                                    "50–75 % Siaga, >=75 % Awas) di kecamatan mana pun yang dikendalikan pos itu",
                                          "pos": ver})
            r = genangan.hitung(med, meta, cfg, tma_json, titik, os.path.join(OUT, "api", "genangan"),
                                ee_umum.muat_geojson("desa_ee.geojson"), cetak=lambda *a: print(*a, flush=True), pl=pl, leg=leg,
                                verifikasi=ver)
            tulis("api/genangan.json", r)
        langkah("api/genangan.json", _gen)

        if cfg.get("pilot", {}).get("pos"):
            import pilot_pos

            def _pilot():
                med, meta = _medan()
                p_tma = os.path.join(OUT, "api", "tma.json")
                tma_json = json.load(open(p_tma, encoding="utf-8")) if os.path.exists(p_tma) else None
                titik = json.load(open(os.path.join(HERE, "data", "awlr_titik.json"), encoding="utf-8"))
                tulis("api/pilot_pos.json", pilot_pos.hitung(med, meta, cfg, titik, tma_json, ee_umum.muat_geojson("desa_ee.geojson"),
                                                             os.path.join(OUT, "api", "pilot"), cetak=lambda *a: print(*a, flush=True)))
            langkah("api/pilot_pos.json", _pilot)
    else:
        print("Lewati genangan AWLR: cache medan belum ada (jalankan mode semua/medan sekali)", flush=True)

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
