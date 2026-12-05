# -*- coding: utf-8 -*-
"""
validasi.py — kalibrasi HAND, GFI dan gabungannya terhadap banjir Kalsel Januari 2021.

Port Python dari gee_validasi_banjir2021.js (versi 5 Des 2026). Pengaman yang
dipertahankan dari jalannya 24 Nov 2026:
  1. orbit tanpa pasangan baseline dibuang (median koleksi kosong -> subtract gagal)
  2. pita dirakit dengan ee.Image.cat
  3. bestEffort = False (skala tidak boleh diperkasar diam-diam)
  4. pita yang seluruhnya termasker = 0 km² (bukan galat)
  5./6. ejaan GAUL: 'Tanahbumbu' tanpa spasi, 'Kota Baru' berspasi
  ACUAN TANPA MASKER HAND (jebakan sirkularitas — jangan ditambahkan).

Bedanya: semua pita dijumlahkan PER KABUPATEN sekali (reduceRegions), lalu
tabel Kalsel (13 kab/kota) dan Banjarbakula (5 kab/kota GAUL) dirakit di Python
dari jumlah yang sama — tidak perlu menjalankan ulang dengan sakelar wilayah.
Keluaran CSV berformat sama dengan ekspor Drive, dibaca baca_validasi.py.
"""
import contextlib
import csv
import io
import os

import baca_validasi as BV

TAK_TERDAMPAK_GAUL = ["Tanahbumbu", "Tanah Bumbu", "Kota Baru", "Kotabaru"]


def tag(nama, t):
    return nama + "_" + str(t).replace(".", "p").replace("-", "m")


def tag_gab(op, h, g):
    return op + "_" + tag("h", h) + "_" + tag("g", g)


def cat_pohon(ee, pita, lebar=8):
    """ee.Image.cat atas ratusan pita, dirangkai BERTINGKAT (kelompok 8).
    cat() Python merangkai addBands secara berantai; rantai 252 tingkat bisa
    memicu RecursionError saat graf diserialisasi. Bertingkat: kedalaman ~24."""
    pita = list(pita)
    while len(pita) > 1:
        pita = [ee.Image.cat(*pita[i:i + lebar]) for i in range(0, len(pita), lebar)]
    return pita[0]


def bangun(ee, cfg):
    V, S, Z = cfg["validasi"], cfg["sar"], cfg["zona"]
    kalsel = ee.FeatureCollection("FAO/GAUL/2015/level2").filter(ee.Filter.eq("ADM1_NAME", "Kalimantan Selatan"))
    geom = kalsel.geometry()
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    hand, upa = merit.select("hnd"), merit.select("upa")
    slope = ee.Terrain.slope(ee.Image("USGS/SRTMGL1_003"))
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence")
    basis = ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(geom) \
        .filter(ee.Filter.eq("instrumentMode", "IW")) \
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH")).select("VH")
    after = basis.filterDate(*V["event"])
    before = basis.filterDate(*V["baseline"])
    orbit = after.aggregate_array("relativeOrbitNumber_start").distinct() \
        .filter(ee.Filter.inList("item", before.aggregate_array("relativeOrbitNumber_start").distinct()))

    def per_orbit(orb):
        aft = after.filter(ee.Filter.eq("relativeOrbitNumber_start", orb))
        lintas = aft.first().get("orbitProperties_pass")
        bef = before.filter(ee.Filter.eq("relativeOrbitNumber_start", orb)) \
            .filter(ee.Filter.eq("orbitProperties_pass", lintas))
        bdb = bef.median().focalMean(50, "circle", "meters")
        adb = aft.median().focalMean(50, "circle", "meters")
        return adb.subtract(bdb).lt(-S["drop_db"]).And(adb.lt(S["abs_db"])).rename("banjir").toByte()

    acuan = ee.ImageCollection(orbit.map(per_orbit)).max() \
        .where(gsw.gt(S["gsw_perm"]), 0).updateMask(slope.lt(S["slope_max"])).selfMask()
    acuan = acuan.updateMask(acuan.connectedPixelCount(S["conn_min"] + 17, True).gte(S["conn_min"]))
    domain = slope.lt(S["slope_max"]).And(gsw.gt(S["gsw_perm"]).Not())

    A = upa.focalMax(Z["radius_alur_m"], "circle", "meters")
    gfi = A.pow(Z["gfi_n"]).multiply(Z["gfi_a"]).divide(hand.max(Z["gfi_h_lantai"])).log()

    luas = ee.Image.pixelArea().divide(1e6)
    banjir = acuan.unmask(0).gt(0).And(domain)

    def pita3(zona, t):
        return [luas.updateMask(banjir.And(zona)).rename(t + "_hit"),
                luas.updateMask(banjir.And(zona.Not())).rename(t + "_miss"),
                luas.updateMask(banjir.Not().And(zona)).rename(t + "_fa")]

    tunggal = [luas.updateMask(banjir).rename("acuan_km2")]
    for t in V["ambang_hand"]:
        tunggal += pita3(hand.lt(t).And(domain), tag("hand", t))
    for t in V["ambang_gfi"]:
        tunggal += pita3(gfi.gt(t).And(domain), tag("gfi", t))
    gabung = []
    for op in ("irisan", "gabungan"):
        for h in V["gab_hand"]:
            for g in V["gab_gfi"]:
                zh, zg = hand.lt(h), gfi.gt(g)
                gabung += pita3((zh.And(zg) if op == "irisan" else zh.Or(zg)).And(domain), tag_gab(op, h, g))

    def jumlah(pita):
        return cat_pohon(ee, pita).reduceRegions(collection=kalsel.select(["ADM2_NAME"]),
                                                reducer=ee.Reducer.sum(), scale=V["skala_m"],
                                                tileScale=V["tile_scale"])
    return {"tunggal": jumlah(tunggal), "gabung": jumlah(gabung),
            "info": ee.Dictionary({"citra_kejadian": after.size(), "citra_baseline": before.size(),
                                   "orbit_berpasangan": orbit})}


# ----------------------------------------------------------- perakitan (tanpa EE)
def per_kab(fc_info):
    """{kab: {pita: km2}} — pita yang tak muncul (seluruhnya termasker) = 0."""
    return {f["properties"]["ADM2_NAME"]: {k: (v or 0.0) for k, v in f["properties"].items() if k != "ADM2_NAME"}
            for f in fc_info["features"]}


def metrik(hit, miss, fa):
    return {"hit_km2": hit, "miss_km2": miss, "fa_km2": fa,
            "POD": hit / max(hit + miss, 1e-9), "FAR": fa / max(hit + fa, 1e-9),
            "CSI": hit / max(hit + miss + fa, 1e-9)}


def jumlah_pita(pk, kabs, t):
    return [sum(pk[k].get(t + s, 0.0) for k in kabs) for s in ("_hit", "_miss", "_fa")]


def csv_teks(baris, kolom):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=kolom, lineterminator="\n")
    w.writeheader()
    w.writerows(baris)
    return buf.getvalue()


def rakit(tunggal_info, gabung_info, cfg):
    V = cfg["validasi"]
    tk, gk = per_kab(tunggal_info), per_kab(gabung_info)
    wilayah = {"kalsel": sorted(tk), "banjarbakula": [k for k in sorted(tk) if k in V["banjarbakula_gaul"]]}
    per_kabupaten = sorted(({"kab": k, "genangan_km2": tk[k].get("acuan_km2", 0.0),
                             "dilaporkan": "tidak" if k in TAK_TERDAMPAK_GAUL else "ya"} for k in tk),
                           key=lambda r: -r["genangan_km2"])
    berkas = {"validasi2021_genangan_per_kabupaten.csv":
              csv_teks(per_kabupaten, ["kab", "genangan_km2", "dilaporkan"])}
    for w, kabs in wilayah.items():
        suf = "" if w == "kalsel" else "_banjarbakula"
        s = []
        for nama, daftar in (("hand", V["ambang_hand"]), ("gfi", V["ambang_gfi"])):
            for t in daftar:
                s.append({"indeks": nama, "ambang": t, **metrik(*jumlah_pita(tk, kabs, tag(nama, t)))})
        g = []
        for op in ("irisan", "gabungan"):
            for h in V["gab_hand"]:
                for gg in V["gab_gfi"]:
                    g.append({"indeks": op, "ambang_hand": h, "ambang_gfi": gg,
                              **metrik(*jumlah_pita(gk, kabs, tag_gab(op, h, gg)))})
        k_s = ["indeks", "ambang", "hit_km2", "miss_km2", "fa_km2", "POD", "FAR", "CSI"]
        k_g = ["indeks", "ambang_hand", "ambang_gfi", "hit_km2", "miss_km2", "fa_km2", "POD", "FAR", "CSI"]
        berkas["validasi2021_sapuan_ambang%s.csv" % suf] = csv_teks(s, k_s)
        berkas["validasi2021_sapuan_gabungan%s.csv" % suf] = csv_teks(g, k_g)
    return berkas, wilayah


def putusan(folder, suf=""):
    """Jalankan baca_validasi.py atas CSV yang baru ditulis; kembalikan (kode, teks)."""
    a = [os.path.join(folder, "validasi2021_sapuan_ambang%s.csv" % suf),
         os.path.join(folder, "validasi2021_genangan_per_kabupaten.csv"),
         os.path.join(folder, "validasi2021_sapuan_gabungan%s.csv" % suf)]
    out = io.StringIO()
    import sys
    lama = sys.argv
    try:
        sys.argv = ["baca_validasi.py"] + a
        with contextlib.redirect_stdout(out):
            kode = BV.main()
    finally:
        sys.argv = lama
    return (kode or 0), out.getvalue()


def hitung(ee, cfg, folder):
    g = bangun(ee, cfg)
    info = g["info"].getInfo()
    berkas, wilayah = rakit(g["tunggal"].getInfo(), g["gabung"].getInfo(), cfg)
    os.makedirs(folder, exist_ok=True)
    for nama, isi in berkas.items():
        with open(os.path.join(folder, nama), "w", encoding="utf-8") as f:
            f.write(isi)
    ringkas = {"info": info, "wilayah": {}}
    for w in wilayah:
        kode, teks = putusan(folder, "" if w == "kalsel" else "_banjarbakula")
        with open(os.path.join(folder, "putusan_%s.txt" % w), "w", encoding="utf-8") as f:
            f.write(teks)
        ringkas["wilayah"][w] = {"kab": wilayah[w], "kode_keluar": kode, "putusan": teks}
    return ringkas
