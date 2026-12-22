# -*- coding: utf-8 -*-
"""
riwayat.py — riwayat genangan Sentinel-1 (2017–kini) vs curah hujan IMERG per kecamatan.

Untuk setiap lintasan Sentinel-1 di atas Kalimantan Selatan:
  · genangan  = VH turun > drop_db dari acuan musim kering ORBIT YANG SAMA dan VH < abs_db,
                hanya di lahan landai (lereng < 5°), HAND < hand_max, bukan air permanen
  · teramati  = piksel lahan itu yang benar-benar tercakup lintasan
  · hujan     = akumulasi IMERG 72 jam dan 7 hari SEBELUM lintasan (rata-rata kecamatan)
Satu baris per (kecamatan, lintasan). Dihitung per BULAN dan disimpan bertambah
(api/riwayat/baris.csv), jadi run berikutnya hanya menghitung bulan yang belum ada
plus dua bulan terakhir — hemat kuota Earth Engine dan bisa dilanjutkan bila terpotong.

Ringkasan (api/riwayat.json) per kecamatan: jumlah pemotretan, jumlah genangan luar biasa
(lebih luas dari kebiasaan bulan itu, lihat tandai()), hujan 7 HARI sebelum genangan terlihat
(persentil 25 / terendah / median) dan peluang empiris "dari N pemotretan dengan hujan 7 hari
≥ X mm, M disertai genangan". Hujan 7 hari dipakai karena satelit sering memotret beberapa
hari setelah puncak hujan (banjir Jan 2021: hujan 72 jam ±17 mm, hujan 7 hari ±165 mm).
Kecamatan dengan < min_kejadian genangan memakai gabungan kecamatan sekitar (≤ tetangga_km).

Batasan (ditulis juga di halaman): satelit lewat tiap 6–12 hari, jadi banjir singkat
bisa terlewat; SAR lemah di permukiman padat (Banjarmasin) dan di bawah kanopi;
hujan yang dipakai hanya hujan DI kecamatan itu, padahal banjir sungai bisa dipicu hujan hulu.
"""
import csv
import datetime as dt
import io
import json
import math
import os
import time

from ee_umum import fc_dari_geojson, muat_geojson

KOLOM = ["k", "t", "o", "b_km2", "a_km2", "r72", "r7d"]


# ============================================================ Earth Engine
def _siapkan(ee, cfg):
    R, S = cfg["riwayat"], cfg["sar"]
    gj = muat_geojson("kecamatan_ee.geojson")
    for f in gj["features"]:
        f["properties"]["k"] = f["properties"]["kab"] + "|" + f["properties"]["kec"]
    kec = fc_dari_geojson(ee, gj, ["k"])
    aoi = kec.geometry().bounds().buffer(5000)
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    lereng = ee.Terrain.slope(merit.select("elv"))
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
    domain = lereng.lt(S["slope_max"]).And(merit.select("hnd").lt(S["hand_max"])).And(gsw.lt(S["gsw_perm"]))
    s1 = ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(aoi) \
        .filter(ee.Filter.eq("instrumentMode", "IW")) \
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH")).select("VH")
    return {"kec": kec, "aoi": aoi, "domain": domain, "s1": s1, "R": R, "S": S}


def acuan_orbit(ee, g):
    """Acuan musim kering per orbit relatif: median VH bulan kering, tahun acuan."""
    R = g["R"]
    kering = g["s1"].filter(ee.Filter.calendarRange(R["bulan_kering"][0], R["bulan_kering"][1], "month")) \
        .filterDate("%d-01-01" % R["tahun_acuan"][0], "%d-01-01" % (R["tahun_acuan"][1] + 1))
    orbits = kering.aggregate_array("relativeOrbitNumber_start").distinct()
    jumlah = ee.Dictionary.fromLists(orbits.map(lambda o: ee.Number(o).format("%d")),
                                     orbits.map(lambda o: kering.filter(ee.Filter.eq("relativeOrbitNumber_start", o)).size()))
    jumlah = jumlah.getInfo()
    sah = sorted(int(o) for o, n in jumlah.items() if n >= R["min_citra_acuan"])
    acuan = ee.Dictionary({str(o): kering.filter(ee.Filter.eq("relativeOrbitNumber_start", o)).median()
                           .focalMean(50, "circle", "meters") for o in sah})
    return sah, acuan


def luas_lahan(ee, g):
    """Luas lahan landai (domain) per kecamatan, km²."""
    fc = g["domain"].selfMask().multiply(ee.Image.pixelArea()).divide(1e6).rename("d") \
        .reduceRegions(collection=g["kec"], reducer=ee.Reducer.sum(), scale=g["R"]["skala_m"], tileScale=4)
    keluar = {}
    for f in fc.getInfo()["features"]:
        p = f["properties"]
        keluar[p["k"]] = p.get("sum", p.get("d"))      # nama properti hasil: 'sum' (satu pita, satu keluaran)
    return keluar


def bangun_bulan(ee, g, orbit_sah, acuan, awal, akhir):
    """FeatureCollection tanpa geometri: satu fitur per (kecamatan, lintasan) dalam [awal, akhir)."""
    R, S = g["R"], g["S"]
    imerg = ee.ImageCollection("NASA/GPM_L3/IMERG_V07").select("precipitation")
    kosong = ee.Image(0).float().rename("precipitation").selfMask()
    km2 = ee.Image.pixelArea().divide(1e6)

    def kunci(i):
        return i.set("kunci", ee.Date(i.get("system:time_start")).format("YYYY-MM-dd")
                     .cat("_").cat(ee.Number(i.get("relativeOrbitNumber_start")).format("%d")))

    koleksi = g["s1"].filterDate(awal, akhir) \
        .filter(ee.Filter.inList("relativeOrbitNumber_start", orbit_sah)).map(kunci)
    daftar = koleksi.aggregate_array("kunci").distinct()

    def hujan(t, jam):
        f = imerg.filterDate(t.advance(-jam, "hour"), t).map(lambda i: ee.Image(i).toFloat())
        return ee.ImageCollection(f.merge(ee.ImageCollection([kosong]))).sum().multiply(0.5)

    def per_lintasan(k):
        c = koleksi.filter(ee.Filter.eq("kunci", k))
        orb = ee.Number(c.first().get("relativeOrbitNumber_start"))
        t = ee.Date(c.aggregate_min("system:time_start"))
        vh = c.mosaic().focalMean(50, "circle", "meters")
        ref = ee.Image(acuan.get(orb.format("%d")))
        amati = vh.mask().And(ref.mask()).And(g["domain"]).unmask(0).gt(0)
        banjir = vh.subtract(ref).lt(-S["drop_db"]).And(vh.lt(S["abs_db"])).And(amati)
        banjir = banjir.updateMask(banjir.connectedPixelCount(S["conn_min"] + 17, True).gte(S["conn_min"])).unmask(0)
        r72, r7 = hujan(t, 72), hujan(t, 168)
        sah72, sah7 = r72.mask().gt(0).unmask(0), r7.mask().gt(0).unmask(0)
        citra = ee.Image.cat([
            banjir.multiply(km2).rename("b"), amati.multiply(km2).rename("a"),
            r72.unmask(0).multiply(km2).multiply(sah72).rename("r72v"), km2.multiply(sah72).rename("l72"),
            r7.unmask(0).multiply(km2).multiply(sah7).rename("r7v"), km2.multiply(sah7).rename("l7"),
        ])
        tgl = t.format("YYYY-MM-dd")
        return citra.reduceRegions(collection=g["kec"], reducer=ee.Reducer.sum(), scale=R["skala_m"], tileScale=4) \
            .map(lambda f: ee.Feature(None, f.toDictionary(["k", "b", "a", "r72v", "l72", "r7v", "l7"]))
                 .set({"t": tgl, "o": orb}))

    return ee.FeatureCollection(daftar.map(per_lintasan)).flatten()


def baris_dari_info(info):
    """Hasil getInfo -> baris CSV (dict). Hujan null bila tak ada piksel IMERG sah."""
    keluar = []
    for f in info.get("features", []):
        p = f["properties"]

        def rata(v, l):
            v, l = p.get(v), p.get(l)
            return round(v / l, 1) if (v is not None and l) else None
        keluar.append({"k": p["k"], "t": p["t"], "o": int(p["o"]),
                       "b_km2": round(p.get("b") or 0.0, 3), "a_km2": round(p.get("a") or 0.0, 3),
                       "r72": rata("r72v", "l72"), "r7d": rata("r7v", "l7")})
    return keluar


# ============================================================ penyimpanan bertambah
def baca_csv(teks):
    out = []
    for r in csv.DictReader(io.StringIO(teks)):
        def f(x):
            return None if x in ("", None) else float(x)
        out.append({"k": r["k"], "t": r["t"], "o": int(r["o"]), "b_km2": f(r["b_km2"]), "a_km2": f(r["a_km2"]),
                    "r72": f(r["r72"]), "r7d": f(r["r7d"])})
    return out


def tulis_csv(baris):
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=KOLOM, lineterminator="\n")
    w.writeheader()
    for r in sorted(baris, key=lambda r: (r["t"], r["k"], r["o"])):
        w.writerow({k: ("" if r[k] is None else r[k]) for k in KOLOM})
    return s.getvalue()


def daftar_bulan(mulai, sampai):
    """['2017-01', ...] sampai bulan berjalan (termasuk)."""
    y, m = int(mulai[:4]), int(mulai[5:7])
    keluar = []
    while (y, m) <= (sampai.year, sampai.month):
        keluar.append("%04d-%02d" % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return keluar


def bulan_perlu(semua_bulan, selesai, ulang_terakhir=2):
    """Bulan yang belum dihitung + n bulan terakhir (data hujan/S1 terlambat masuk)."""
    akhir = set(semua_bulan[-ulang_terakhir:]) if ulang_terakhir else set()
    return [b for b in semua_bulan if b not in selesai or b in akhir]


def _batas_bulan(b):
    y, m = int(b[:4]), int(b[5:7])
    y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
    return "%04d-%02d-01" % (y, m), "%04d-%02d-01" % (y2, m2)


def tanda_wilayah():
    """Sidik jari kecamatan_ee.geojson. Bila wilayah berubah (mis. Banjarbakula -> se-Kalsel),
    seluruh riwayat dihitung ulang: kecamatan baru tidak punya bulan lama, dan cakupan orbit
    Sentinel-1 ikut berubah."""
    import hashlib
    return hashlib.sha1(json.dumps(muat_geojson("kecamatan_ee.geojson"), sort_keys=True).encode()).hexdigest()[:16]


def _cek_wilayah(folder, cetak=print):
    p = os.path.join(folder, "wilayah.txt")
    lama = open(p, encoding="utf-8").read().strip() if os.path.exists(p) else None
    baru = tanda_wilayah()
    if lama != baru:
        if lama is not None or os.path.exists(os.path.join(folder, "bulan.txt")):
            cetak("riwayat: wilayah berubah — riwayat dihitung ulang dari awal")
        for n in ("baris.csv", "bulan.txt", "lahan.csv"):
            if os.path.exists(os.path.join(folder, n)):
                os.remove(os.path.join(folder, n))
        os.makedirs(folder, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(baru + "\n")


def tunggakan(cfg, folder, sekarang=None):
    """Jumlah bulan yang belum dihitung (tanpa Earth Engine). Dipakai mode harian untuk
    mencicil riwayat yang belum lengkap."""
    sekarang = sekarang or dt.datetime.now(dt.timezone.utc)
    p_bulan, p_w = os.path.join(folder, "bulan.txt"), os.path.join(folder, "wilayah.txt")
    if not os.path.exists(p_w) or open(p_w, encoding="utf-8").read().strip() != tanda_wilayah():
        return len(daftar_bulan(cfg["riwayat"]["mulai"], sekarang))
    selesai = set(open(p_bulan, encoding="utf-8").read().split()) if os.path.exists(p_bulan) else set()
    return sum(1 for b in daftar_bulan(cfg["riwayat"]["mulai"], sekarang) if b not in selesai)


def perbarui(ee, cfg, folder, sekarang=None, cetak=print, anggaran_menit=None):
    """Hitung bulan yang perlu, gabungkan dengan baris lama, tulis baris.csv + bulan.txt."""
    R = cfg["riwayat"]
    anggaran = anggaran_menit or R["anggaran_menit"]
    sekarang = sekarang or dt.datetime.now(dt.timezone.utc)
    os.makedirs(folder, exist_ok=True)
    _cek_wilayah(folder, cetak)
    p_baris, p_bulan = os.path.join(folder, "baris.csv"), os.path.join(folder, "bulan.txt")
    lama = baca_csv(open(p_baris, encoding="utf-8").read()) if os.path.exists(p_baris) else []
    selesai = set(open(p_bulan, encoding="utf-8").read().split()) if os.path.exists(p_bulan) else set()
    semua = daftar_bulan(R["mulai"], sekarang)
    perlu = bulan_perlu(semua, selesai)
    cetak("riwayat: %d bulan tersimpan, %d perlu dihitung" % (len(selesai), len(perlu)))
    if not perlu:
        return lama, selesai, []
    g = _siapkan(ee, cfg)
    orbit_sah, acuan = acuan_orbit(ee, g)
    cetak("riwayat: orbit acuan", orbit_sah)
    t0, gagal = time.time(), []
    per_bulan = {}
    for r in lama:
        per_bulan.setdefault(r["t"][:7], []).append(r)

    def simpan():
        semua_baris = [r for b in sorted(per_bulan) for r in per_bulan[b]]
        with open(p_baris + ".tmp", "w", encoding="utf-8") as f:
            f.write(tulis_csv(semua_baris))
        os.replace(p_baris + ".tmp", p_baris)
        with open(p_bulan, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(selesai)) + "\n")

    for i, b in enumerate(perlu):
        if (time.time() - t0) / 60 > anggaran:
            cetak("riwayat: anggaran waktu habis; %d bulan dilanjutkan pada run berikutnya" % (len(perlu) - i))
            break
        awal, akhir = _batas_bulan(b)
        try:
            info = bangun_bulan(ee, g, orbit_sah, acuan, awal, akhir).getInfo()
            per_bulan[b] = baris_dari_info(info)
            selesai.add(b)
            cetak("riwayat: %s · %d baris (%.0f s)" % (b, len(per_bulan[b]), time.time() - t0))
        except Exception as e:     # satu bulan gagal (mis. batas waktu) tidak menghentikan yang lain
            gagal.append(b)
            cetak("riwayat: %s GAGAL: %s" % (b, str(e)[:200]))
        if i % 6 == 5:
            simpan()
    simpan()
    return [r for b in sorted(per_bulan) for r in per_bulan[b]], selesai, gagal


# ============================================================ ringkasan (murni Python, diuji tanpa EE)
def _persentil(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    pos = (len(xs) - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return round(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo), 1)


def _kuantil(xs, q, d=3):
    """Seperti _persentil tetapi untuk fraksi (3 desimal). Kosong -> None, bukan 0."""
    xs = sorted(xs)
    if not xs:
        return None
    pos = (len(xs) - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return round(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo), d)


def _median(xs):
    return _persentil(xs, 0.5)


def pusat_kecamatan(gj):
    """Titik pusat kasar (rata-rata simpul cincin luar) per 'kab|kec'."""
    out = {}
    for f in gj["features"]:
        g = f["geometry"]
        cincin = g["coordinates"][0] if g["type"] == "Polygon" else max(g["coordinates"], key=lambda p: len(p[0]))[0]
        xs, ys = [c[0] for c in cincin], [c[1] for c in cincin]
        out[f["properties"]["kab"] + "|" + f["properties"]["kec"]] = (sum(ys) / len(ys), sum(xs) / len(xs))
    return out


def _jarak_km(a, b):
    r = math.pi / 180
    dlat, dlon = (b[0] - a[0]) * r, (b[1] - a[1]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def tandai(baris, lahan, R):
    """Tandai genangan LUAR BIASA per kecamatan.

    Sawah yang digenangi dan rawa pasang surut basah setiap musim hujan, jadi
    pembandingnya adalah genangan KHAS BULAN KALENDER YANG SAMA di kecamatan itu
    (median 2017–kini), bukan musim kemarau. Genangan dihitung banjir bila:
      · melebihi kebiasaan bulan itu >= anomali_min (fraksi lahan) dan >= banjir_km2_min, dan
      · hujan 7 hari sebelum pemotretan >= hujan7_min. Tanpa syarat ini, gambut kering
        dan bekas terbakar (Sep–Okt 2019, 2023, 2026) ikut terbaca sebagai air.
    Pemotretan dengan fraksi > frac_maks dibuang (artefak mosaik).
    """
    per = {}
    for r in baris:
        dom = lahan.get(r["k"])
        if not dom or r["a_km2"] is None or r["a_km2"] < R["cakupan_min"] * dom:
            continue
        f = (r["b_km2"] or 0.0) / r["a_km2"]
        if f > R["frac_maks"]:
            continue
        per.setdefault(r["k"], []).append(dict(r, frac=f))
    for k, rs in per.items():
        semua = _median([r["frac"] for r in rs]) or 0.0
        bulan = {}
        for r in rs:
            bulan.setdefault(r["t"][5:7], []).append(r["frac"])
        khas = {m: (_median(v) if len(v) >= R["min_sampel_bulan"] else semua) for m, v in bulan.items()}
        for r in rs:
            r["khas"] = khas[r["t"][5:7]]
            r["anomali"] = r["frac"] - r["khas"]
            luar_biasa = r["anomali"] >= R["anomali_min"] and r["b_km2"] >= R["banjir_km2_min"]
            basah = r["r7d"] is not None and r["r7d"] >= R["hujan7_min"]
            r["banjir"] = luar_biasa and basah
            r["kering"] = luar_biasa and not basah        # kemungkinan lahan kering/terbakar
    return per


def _statistik(rs, R):
    h7 = [r["r7d"] for r in rs if r["banjir"] and r["r7d"] is not None]
    h72 = [r["r72"] for r in rs if r["banjir"] and r["r72"] is not None]
    tabel = []
    for x in R["ambang_mm"]:
        lewat = [r for r in rs if r["r7d"] is not None and r["r7d"] >= x]
        tabel.append([x, len(lewat), sum(1 for r in lewat if r["banjir"])])
    # Kurva untuk simulasi "bila hujan naik" berbasis riwayat: di antara pemotretan dengan hujan
    # 7 hari >= x mm, fraksi lahan landai yang basah (median, persentil 90) dan kelebihannya di
    # atas kebiasaan bulan itu. Halaman memakai baris x terbesar <= hujan skenario (n >= 3).
    kurva = []
    for x in R["ambang_mm"]:
        lewat = [r for r in rs if r["r7d"] is not None and r["r7d"] >= x]
        fr = [r["frac"] for r in lewat]
        an = [max(0.0, r["anomali"]) for r in lewat]
        kurva.append([x, len(lewat), _kuantil(fr, 0.5), _kuantil(fr, 0.9), _kuantil(an, 0.5), _kuantil(an, 0.9)])
    return {"n_lintasan": len(rs), "n_banjir": sum(1 for r in rs if r["banjir"]),
            "n_anomali_kering": sum(1 for r in rs if r["kering"]),
            "hujan7_p25": _persentil(h7, 0.25), "hujan7_min": min(h7) if h7 else None, "hujan7_median": _median(h7),
            "hujan72_median": _median(h72), "tabel": tabel, "kurva": kurva}


def ringkas(baris, lahan, gj_kec, R, sekarang=None):
    per = tandai(baris, lahan, R)
    pusat = pusat_kecamatan(gj_kec)
    keluar = {"generated": (sekarang or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "periode": [min((r["t"] for r in baris), default=None), max((r["t"] for r in baris), default=None)],
              "parameter": {k: R[k] for k in ("cakupan_min", "anomali_min", "banjir_km2_min", "hujan7_min",
                                               "tetangga_km", "min_kejadian", "ambang_mm")},
              "kecamatan": {}}
    for k in pusat:
        rs = per.get(k, [])
        st = _statistik(rs, R)
        kejadian = sorted((r for r in rs if r["banjir"]), key=lambda r: r["t"], reverse=True)
        st.update({"lahan_km2": round(lahan[k], 2) if lahan.get(k) else None,
                   "kejadian": [[r["t"], round(r["b_km2"], 2), round(r["frac"], 3), round(r["anomali"], 3), r["r72"], r["r7d"]]
                                for r in kejadian[:40]],
                   "sumber": "kecamatan"})
        if st["n_banjir"] < R["min_kejadian"]:
            sekitar = sorted((j for j in pusat if j != k and _jarak_km(pusat[k], pusat[j]) <= R["tetangga_km"]),
                             key=lambda j: _jarak_km(pusat[k], pusat[j]))
            gab = rs + [r for j in sekitar for r in per.get(j, [])]
            sg = _statistik(gab, R)
            if sekitar and sg["n_banjir"] >= R["min_kejadian"]:
                st["sekitar"] = {"kecamatan": [j.split("|")[1] for j in sekitar], **sg}
                st["sumber"] = "sekitar"
        keluar["kecamatan"][k] = st
    return keluar


def hitung(ee, cfg, folder, cetak=print, anggaran_menit=None):
    """Langkah build_static: perbarui baris bertambah lalu ringkas."""
    R = cfg["riwayat"]
    baris, selesai, gagal = perbarui(ee, cfg, folder, cetak=cetak, anggaran_menit=anggaran_menit)
    p_lahan = os.path.join(folder, "lahan.csv")
    if os.path.exists(p_lahan):
        lahan = {r["k"]: float(r["km2"]) for r in csv.DictReader(open(p_lahan, encoding="utf-8"))}
    else:
        lahan = luas_lahan(ee, _siapkan(ee, cfg))
        with open(p_lahan, "w", encoding="utf-8") as f:
            f.write("k,km2\n" + "".join("%s,%.3f\n" % (k, v or 0) for k, v in sorted(lahan.items())))
    hasil = ringkas(baris, lahan, muat_geojson("kecamatan_ee.geojson"), R)
    hasil["bulan_dihitung"] = len(selesai)
    hasil["bulan_total"] = len(daftar_bulan(R["mulai"], dt.datetime.now(dt.timezone.utc)))
    hasil["bulan_gagal"] = gagal
    return hasil

