# -*- coding: utf-8 -*-
"""
siapkan_wilayah.py — batas desa/kecamatan se-Kalimantan Selatan untuk EWS Banjir.

Sumber : shapefile Batas Desa/Kelurahan BIG (Maret 2020, UTM 50S), kolom KDEPUM = kode
         Kemendagri desa (63.xx.yy.zzzz), WADMKD = nama desa, TIPADM 1 desa / 2 kelurahan /
         999 area tak terdefinisi. Nama kecamatan TIDAK ada di shapefile -> diambil dari daftar
         kode wilayah Kemendagri (github.com/cahyadsn/wilayah, MIT, berkas wilayah_2020.sql).
Aturan :
  · desa/kelurahan (TIPADM 1/2, kode 63.*) -> satu fitur per kode (bagian-bagiannya digabung)
  · segmen sengketa (kode "A/B")            -> fitur tersendiri "A / B (sengketa)": tidak
    diberikan ke salah satu desa, supaya luas & jiwa tidak berat sebelah; kec/kab dari kode A
  · area tak terdefinisi (TIPADM 999/4)     -> fitur "Area tak terdefinisi" per kecamatan bila
    kodenya memuat kecamatan, selain itu per kabupaten; dibuang bila kabupatennya tak diketahui
  · kode di luar Kalsel (62.*, 64.*)        -> dibuang
  · data penduduk rinci desa Banjarbakula (web/data/desa_banjarbakula.min.geojson) digabung
    lewat kode; desa lain diberi pend = null ("belum tersedia")

Keluaran:
  backend/data/desa_ee.geojson        (kode, desa, kec, kab)      — untuk Earth Engine & raster
  backend/data/kecamatan_ee.geojson   (kab, kec)                  — poligon kecamatan
  web/data/desa_kalsel.min.geojson    (+ penduduk, luas, lat, lon, jenis)
  web/data/kecamatan_kalsel.json      [{kec, kab, lat, lon}]
  web/data/kecamatan_garis.min.geojson garis batas kecamatan

Pakai:
  python backend/tools/siapkan_wilayah.py <desa.shp> <wilayah_2020.sql>
"""
import collections
import json
import warnings
import os
import re
import sys

import shapefile                                   # pyshp
from pyproj import Transformer
from shapely.geometry import shape, mapping, MultiPolygon, Polygon
from shapely.ops import transform, unary_union

warnings.filterwarnings("ignore", category=DeprecationWarning)
AKAR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

KAB = {"63.01": "TANAH LAUT", "63.02": "KOTABARU", "63.03": "BANJAR", "63.04": "BARITO KUALA",
       "63.05": "TAPIN", "63.06": "HULU SUNGAI SELATAN", "63.07": "HULU SUNGAI TENGAH",
       "63.08": "HULU SUNGAI UTARA", "63.09": "TABALONG", "63.10": "TANAH BUMBU", "63.11": "BALANGAN",
       "63.71": "KOTA BANJARMASIN", "63.72": "KOTA BANJARBARU"}
NAMA_KAB_SHP = {"Tanah Laut": "63.01", "Kotabaru": "63.02", "Kota Baru": "63.02", "Banjar": "63.03",
                "Barito Kuala": "63.04", "Tapin": "63.05", "Hulu Sungai Selatan": "63.06",
                "Hulu Sungai Tengah": "63.07", "Hulu Sungai Utara": "63.08", "Tabalong": "63.09",
                "Tanah Bumbu": "63.10", "Balangan": "63.11", "Kota Banjarmasin": "63.71",
                "Kota Banjarbaru": "63.72"}
TOL_EE_M, TOL_KEC_M, TOL_WEB_M = 40.0, 80.0, 40.0    # toleransi penyederhanaan (meter, UTM)


def baca_kecamatan(sql_path):
    teks = open(sql_path, encoding="utf-8", errors="replace").read()
    return {k: v for k, v in re.findall(r"\('(63\.\d\d\.\d\d)',\s*'([^']*)'\)", teks)}


def bersih_nama(s):
    s = re.sub(r"^(Kelurahan|Desa)\s+", "", (s or "").strip(), flags=re.I)
    return re.sub(r"\s+", " ", s).upper()


def poligon_saja(g):
    """Ambil bagian poligon saja (buffer(0) bisa menghasilkan GeometryCollection)."""
    if g.is_empty:
        return g
    if isinstance(g, (Polygon, MultiPolygon)):
        return g
    bag = [p for p in getattr(g, "geoms", []) if isinstance(p, (Polygon, MultiPolygon))]
    return unary_union(bag) if bag else Polygon()


def bulatkan(geom, d=5):
    def r(x, y, z=None):
        return (round(x, d), round(y, d))
    return transform(r, geom)


def main(shp, sql):
    nama_kec = baca_kecamatan(sql)
    ke_wgs = Transformer.from_crs(32750, 4326, always_xy=True).transform
    rd = shapefile.Reader(shp, encoding="utf-8")

    bagian = collections.defaultdict(list)     # kode -> [geom UTM]
    info = {}
    tak_tahu = collections.defaultdict(list)   # kunci wilayah -> [geom]
    dibuang = collections.Counter()
    yatim = []                                  # area tak terdefinisi tanpa kode kabupaten
    for sr in rd.iterShapeRecords():
        d = sr.record.as_dict()
        g = poligon_saja(shape(sr.shape.__geo_interface__).buffer(0))
        if g.is_empty:
            continue
        kode = (d["KDEPUM"] or "").strip()
        if d["TIPADM"] in (1, 2):
            kode_a = kode.split("/")[0]
            if not kode_a.startswith("63."):
                dibuang["di luar Kalsel"] += 1
                continue
            bagian[kode].append(g)
            info.setdefault(kode, d)
        else:
            m = re.match(r"^(63\.\d\d)(?:\.(\d\d))?", kode)
            kab = m.group(1) if m else NAMA_KAB_SHP.get((d["WADMKK"] or "").split("/")[0].strip())
            if not kab or kab not in KAB:
                yatim.append(g)                  # kabupaten ditentukan dari tetangga, di bawah
                continue
            kec = kab + "." + m.group(2) if m and m.group(2) else None
            tak_tahu[(kab, kec)].append(g)

    # area tanpa kode (mis. genangan waduk, celah antar-delineasi): kabupaten = tetangga dengan
    # batas bersama terpanjang; yang tidak bersentuhan dengan desa Kalsel mana pun (laut, luar
    # provinsi) dibuang
    from shapely.strtree import STRtree
    kunci_desa = [k for k in bagian]
    geo_desa = [unary_union(bagian[k]) for k in kunci_desa]
    pohon = STRtree(geo_desa)
    for g in yatim:
        terbaik, panjang = None, 0.0
        cincin = g.buffer(30)
        for i in pohon.query(cincin):
            L = geo_desa[i].intersection(cincin).area
            if L > panjang:
                terbaik, panjang = kunci_desa[i].split("/")[0], L
        if terbaik is None:
            dibuang["tak terdefinisi, tak bersebelahan dengan desa Kalsel"] += 1
            continue
        tak_tahu[(terbaik[:5], terbaik[:8])].append(g)

    fitur = []                                  # (props, geom UTM)
    for kode, gs in bagian.items():
        g = poligon_saja(unary_union(gs))
        kodes = kode.split("/")
        a = kodes[0]
        kab, kec = a[:5], a[:8]
        d = info[kode]
        if len(kodes) == 1:
            p = {"kode": a.replace(".", ""), "desa": bersih_nama(d["WADMKD"] or d["NAMOBJ"]),
                 "jenis": "kelurahan" if d["TIPADM"] == 2 else "desa"}
        else:
            nm = [bersih_nama(x) for x in (d["WADMKD"] or d["NAMOBJ"] or "").split("/")]
            p = {"kode": "/".join(k.replace(".", "") for k in kodes),
                 "desa": " / ".join(nm) + " (SENGKETA)", "jenis": "sengketa"}
        p["kec"] = nama_kec.get(kec, kec).upper()
        p["kab"] = KAB[kab]
        fitur.append((p, g))
    for (kab, kec), gs in tak_tahu.items():
        g = poligon_saja(unary_union(gs))
        if g.area < 1e4:                         # < 1 ha: serpihan
            continue
        kode = "X" + (kec or kab).replace(".", "")
        fitur.append(({"kode": kode, "desa": "AREA TAK TERDEFINISI", "jenis": "tak_terdefinisi",
                       "kec": nama_kec.get(kec, "–").upper() if kec else "–", "kab": KAB[kab]}, g))
    # nama kecamatan Banjarbakula yang sudah dipakai (kunci riwayat 'kab|kec') diutamakan
    jalur_lama = os.path.join(AKAR, "backend", "data", "desa_ee.geojson")
    kec_lama = {}
    if os.path.exists(jalur_lama):
        for f in json.load(open(jalur_lama, encoding="utf-8"))["features"]:
            q = f["properties"]
            if q["kode"].isdigit() and len(q["kode"]) == 10:
                kec_lama.setdefault(q["kode"][:6], q["kec"])
    for p, _ in fitur:
        k6 = p["kode"].split("/")[0].lstrip("X")[:6]
        if len(k6) == 6 and k6 in kec_lama and p["kec"] != "–":
            p["kec"] = kec_lama[k6]
    fitur.sort(key=lambda x: (x[0]["kab"], x[0]["kec"], x[0]["desa"], x[0]["kode"]))

    # ---- penduduk Banjarbakula
    pend = {}
    jalur_bb = os.path.join(AKAR, "web", "data", "desa_banjarbakula.min.geojson")
    if os.path.exists(jalur_bb):
        for f in json.load(open(jalur_bb, encoding="utf-8"))["features"]:
            q = dict(f["properties"])
            pend[q["kode"]] = q
    KOL_PEND = ["pend", "kk", "lk", "pr", "b04", "a514", "l65", "pdd", "kerja"]

    def fc(features):
        return {"type": "FeatureCollection", "features": features}

    ee_f, web_f = [], []
    for p, g in fitur:
        g_ee = bulatkan(transform(ke_wgs, poligon_saja(g.simplify(TOL_EE_M, preserve_topology=True))), 5)
        g_web = bulatkan(transform(ke_wgs, poligon_saja(g.simplify(TOL_WEB_M, preserve_topology=True))), 4)
        ee_f.append({"type": "Feature", "properties": {k: p[k] for k in ("kode", "desa", "kec", "kab")},
                     "geometry": mapping(g_ee)})
        c = transform(ke_wgs, g.representative_point())
        q = dict(p, luas=round(g.area / 1e6, 3), lat=round(c.y, 5), lon=round(c.x, 5))
        lama = pend.get(p["kode"])
        for k in KOL_PEND:
            q[k] = lama.get(k) if lama else None
        if lama:                                 # nama desa Banjarbakula yang sudah dikenal publik
            q["desa"] = lama["desa"]
        web_f.append({"type": "Feature", "properties": q, "geometry": mapping(g_web)})
    for f, w in zip(ee_f, web_f):
        f["properties"]["desa"] = w["properties"]["desa"]

    # ---- kecamatan
    per_kec = collections.defaultdict(list)
    for p, g in fitur:
        if p["kec"] != "–":
            per_kec[(p["kab"], p["kec"])].append(g)
    kec_ee, kec_titik, kec_garis = [], [], []
    for (kab, kec), gs in sorted(per_kec.items()):
        g = poligon_saja(unary_union(gs).buffer(1).buffer(-1))
        g_ee = bulatkan(transform(ke_wgs, poligon_saja(g.simplify(TOL_KEC_M, preserve_topology=True))), 5)
        kec_ee.append({"type": "Feature", "properties": {"kab": kab, "kec": kec}, "geometry": mapping(g_ee)})
        c = transform(ke_wgs, g.representative_point())
        kec_titik.append({"kec": kec, "kab": kab, "lat": round(c.y, 4), "lon": round(c.x, 4)})
        gw = bulatkan(transform(ke_wgs, poligon_saja(g.simplify(TOL_WEB_M * 1.5, preserve_topology=True))), 4)
        polys = [gw] if isinstance(gw, Polygon) else list(gw.geoms)
        for pg in polys:
            if pg.area > 1e-6:
                kec_garis.append({"type": "Feature", "properties": {"kec": kec},
                                  "geometry": {"type": "LineString", "coordinates": list(pg.exterior.coords)}})

    def tulis(rel, obj):
        jalur = os.path.join(AKAR, rel)
        with open(jalur, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
        print("%-42s %7.0f KB" % (rel, os.path.getsize(jalur) / 1024))

    tulis("backend/data/desa_ee.geojson", fc(ee_f))
    tulis("backend/data/kecamatan_ee.geojson", fc(kec_ee))
    tulis("web/data/desa_kalsel.min.geojson", fc(web_f))
    tulis("web/data/kecamatan_kalsel.json", kec_titik)
    tulis("web/data/kecamatan_garis.min.geojson", fc(kec_garis))
    jenis = collections.Counter(p["jenis"] for p, _ in fitur)
    print("fitur:", len(fitur), dict(jenis), "| kecamatan:", len(kec_ee),
          "| penduduk tergabung:", sum(1 for w in web_f if w["properties"]["pend"] is not None),
          "| dibuang:", dict(dibuang))
    luas = collections.defaultdict(float)
    for p, g in fitur:
        luas[p["kab"]] += g.area / 1e6
    for k in sorted(luas):
        print("   %-22s %8.1f km²  %4d fitur" % (k, luas[k], sum(1 for p, _ in fitur if p["kab"] == k)))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
