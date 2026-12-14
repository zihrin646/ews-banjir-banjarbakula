# -*- coding: utf-8 -*-
"""
rasterkan_pl.py — ubah shapefile Penutupan Lahan (PL) KLHK menjadi raster 30 m pada grid medan.

  python backend/tools/rasterkan_pl.py <berkas.shp> [--kolom PL22_ID]

Keluaran: backend/data/pl30.png (palet 8-bit; indeks -> kode PL) + backend/data/pl30.json (legenda,
grid, sumber). Kedua berkas di-commit ke repo; tiap run genangan memakainya tanpa Earth Engine.

  · Kolom kode PL dicari otomatis (kolom angka yang nilainya kode PL KLHK), atau pakai --kolom.
  · Proyeksi dibaca dari .prj (WGS84 geografis atau UTM); selain itu ditransformasi lewat pyproj.
  · Hanya poligon yang bersinggungan dengan grid Banjarbakula yang digambar.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import numpy as np                      # noqa: E402
import shapefile                        # noqa: E402  (pyshp)
from PIL import Image, ImageDraw        # noqa: E402

from ee_umum import muat_geojson        # noqa: E402
from medan import RES30, batas_geojson, susun_grid   # noqa: E402

# Kode PL KLHK (Permen LHK P.1/2017 & pembaruannya) yang dikenal
KODE_PL = {2001: "Hutan lahan kering primer", 2002: "Hutan lahan kering sekunder", 2004: "Hutan mangrove primer",
           2005: "Hutan rawa primer", 2006: "Hutan tanaman", 2007: "Semak belukar", 2010: "Perkebunan",
           2012: "Permukiman", 2014: "Tanah terbuka", 2500: "Awan", 3000: "Savana/padang rumput",
           5001: "Tubuh air", 20041: "Hutan mangrove sekunder", 20051: "Hutan rawa sekunder",
           20071: "Semak belukar rawa", 20091: "Pertanian lahan kering", 20092: "Pertanian lahan kering campur",
           20093: "Sawah", 20094: "Tambak", 20121: "Bandara/pelabuhan", 20122: "Transmigrasi",
           20141: "Pertambangan", 50011: "Rawa"}


def cari_kolom(sf, paksa=None):
    nama = [f[0] for f in sf.fields[1:]]
    if paksa:
        return paksa
    contoh = [sf.record(i) for i in range(min(len(sf), 300))]
    terbaik, skor = None, 0
    for j, n in enumerate(nama):
        cocok = 0
        for r in contoh:
            try:
                cocok += int(float(r[j])) in KODE_PL
            except (TypeError, ValueError):
                pass
        if cocok > skor:
            terbaik, skor = n, cocok
    if not terbaik:
        raise SystemExit("Kolom kode PL tidak ditemukan. Kolom yang ada: %s — pakai --kolom" % nama)
    return terbaik


def pengubah(prj_teks):
    if not prj_teks or ("GEOGCS" in prj_teks and "PROJCS" not in prj_teks):
        return None                                             # sudah lon/lat
    from pyproj import CRS, Transformer
    return Transformer.from_crs(CRS.from_wkt(prj_teks), CRS.from_epsg(4326), always_xy=True).transform


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shp")
    ap.add_argument("--kolom")
    ap.add_argument("--keluar", default=os.path.join(os.path.dirname(HERE), "data", "pl30.png"))
    a = ap.parse_args()
    g = susun_grid(batas_geojson(muat_geojson("kecamatan_ee.geojson")))
    sf = shapefile.Reader(a.shp)
    prj = a.shp[:-4] + ".prj"
    ubah = pengubah(open(prj, encoding="utf-8", errors="ignore").read() if os.path.exists(prj) else "")
    kol = cari_kolom(sf, a.kolom)
    j = [f[0] for f in sf.fields[1:]].index(kol)
    print("Kolom kode PL:", kol, "· proyeksi:", "lon/lat" if ubah is None else "ditransformasi ke WGS84", "· poligon:", len(sf))
    img = Image.new("L", (g["w30"], g["h30"]), 0)
    dr = ImageDraw.Draw(img)
    kode_list = [0]
    n = 0
    for sr in sf.iterShapeRecords():
        try:
            kode = int(float(sr.record[j]))
        except (TypeError, ValueError):
            continue
        shp = sr.shape
        if not shp.points:
            continue
        pts = np.array(shp.points, dtype=float)
        if ubah is not None:
            x, y = ubah(pts[:, 0], pts[:, 1]); pts = np.column_stack([x, y])
        if pts[:, 0].max() < g["barat"] or pts[:, 0].min() > g["timur"] or pts[:, 1].max() < g["selatan"] or pts[:, 1].min() > g["utara"]:
            continue
        if kode not in kode_list:
            kode_list.append(kode)
            if len(kode_list) > 255:
                raise SystemExit("lebih dari 255 kelas PL")
        isi = kode_list.index(kode)
        bagian = list(shp.parts) + [len(pts)]
        for b0, b1 in zip(bagian[:-1], bagian[1:]):
            cincin = pts[b0:b1]
            xy = list(zip((cincin[:, 0] - g["barat"]) / RES30, (g["utara"] - cincin[:, 1]) / RES30))
            # pyshp: cincin luar searah jarum jam, lubang berlawanan (luas bertanda) -> lubang diisi 0
            luas = np.sum(cincin[:-1, 0] * cincin[1:, 1] - cincin[1:, 0] * cincin[:-1, 1])
            dr.polygon(xy, fill=isi if luas < 0 else 0)
        n += 1
    img.save(a.keluar, optimize=True)
    arr = np.array(img)
    leg = dict(barat=g["barat"], utara=g["utara"], w30=g["w30"], h30=g["h30"], kode=kode_list,
               nama=[KODE_PL.get(k, "lainnya/tak dikenal") if k else "di luar PL" for k in kode_list],
               sumber="Penutupan Lahan KLHK — " + os.path.basename(a.shp), kolom=kol,
               luas_km2={str(k): round(float(np.sum(arr == i)) * (RES30 * 111.32) ** 2 * np.cos(np.radians((g["utara"] + g["selatan"]) / 2)), 1) for i, k in enumerate(kode_list) if k})
    json.dump(leg, open(a.keluar[:-4] + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Tergambar %d poligon · %d kelas · %s (%.1f MB)" % (n, len(kode_list) - 1, a.keluar, os.path.getsize(a.keluar) / 1e6))
    for k, nm in zip(kode_list[1:], leg["nama"][1:]):
        print("  %6d  %-32s %9.1f km²" % (k, nm, leg["luas_km2"][str(k)]))


if __name__ == "__main__":
    main()
