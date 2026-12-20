# -*- coding: utf-8 -*-
"""
dinamis.py — data harian EWS Banjir Kalimantan Selatan dari Earth Engine.

Port Python dari gee_ews_banjir_kalsel.js (versi 25 Nov 2026), dengan semua
pengamannya dipertahankan:
  · IMERG tanpa .unmask(0) — jendela tanpa data termasker -> null, bukan 0 mm
  · dummy termasker supaya koleksi kosong tidak mematikan seluruh ekspor
  · GFS: run terbaru via aggregate_max (bukan .first().get()), jendela 30 jam
  · SAR: change detection PER ORBIT RELATIF, hanya era S1C/D (>= era_mulai)
  · imerg_last / s1_last = waktu PENGAMATAN, bukan waktu skrip dijalankan

Bedanya: dihitung per KECAMATAN (47) untuk hujan, dan per DESA (592) untuk
genangan SAR, plus cakupan lintasan SAR per desa: desa yang tak terlewati
lintasan 12 hari terakhir = tidak diketahui (None), bukan "tidak tergenang".
"""
import datetime as dt
import time

from ee_umum import fc_dari_geojson, muat_geojson, angka_atau_none

CAKUPAN_MIN = 0.5      # fraksi desa yang harus teramati SAR agar nilainya dipakai
TIDAK_ADA = "tidak ada"


def bangun(ee, cfg, now_ms=None, desa_gj=None):
    """Susun graf komputasi (tanpa getInfo). Dipisah supaya bisa diuji.
    desa_gj: subset desa (mis. satu kabupaten); default semua desa."""
    S, Hj = cfg["sar"], cfg["hujan"]
    now = ee.Date(now_ms if now_ms is not None else int(time.time() * 1000))
    H24, H72 = now.advance(-24, "hour"), now.advance(-72, "hour")

    kec = fc_dari_geojson(ee, muat_geojson("kecamatan_ee.geojson"), ["kab", "kec"])
    desa = fc_dari_geojson(ee, desa_gj or muat_geojson("desa_ee.geojson"), ["kode"])
    aoi = kec.geometry().bounds().buffer(5000)

    imerg = ee.ImageCollection("NASA/GPM_L3/IMERG_V07")
    # SMAP L4: versi 007 berhenti diperbarui; 008 masih jalan tetapi masuk EE tertunda berminggu-minggu.
    # Gabungkan keduanya dan pakai hari terakhir yang ada (tanggalnya dilaporkan sebagai smap_last).
    smap = ee.ImageCollection("NASA/SMAP/SPL4SMGP/008").select("sm_surface") \
        .merge(ee.ImageCollection("NASA/SMAP/SPL4SMGP/007").select("sm_surface"))
    smap_jendela = smap.filterDate(now.advance(-120, "day"), now)
    s1 = ee.ImageCollection("COPERNICUS/S1_GRD")
    gfs = ee.ImageCollection("NOAA/GFS0P25")
    # IMERG di EE tertunda ±1,5 hari. Jendela "sekarang-24 jam" selalu kosong dan
    # "sekarang-72 jam" hanya berisi ±36 jam. Jendela teramati karena itu diakhiri pada
    # citra IMERG TERAKHIR yang tersedia (imerg_last), bukan pada waktu skrip jalan.
    imerg9 = imerg.filterDate(now.advance(-9, "day"), now)
    t_imerg = ee.Date(ee.Algorithms.If(imerg9.size().gt(0), imerg9.aggregate_max("system:time_start"),
                                       now.millis())).advance(30, "minute")   # tanpa citra: jendela kosong -> null
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence")
    slope = ee.Terrain.slope(ee.Image("USGS/SRTMGL1_003"))
    hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")

    def dummy(nama, tipe="float"):
        return getattr(ee.Image(0), tipe)().rename(nama).selfMask()

    def lengkapi(f, nama):
        """Gabung koleksi + citra kosong bertopeng, semua dipaksa Float.

        EE menolak merge koleksi dengan tipe pita berbeda (mis. mask() = Float<0,1>
        vs Float, atau double vs float) -> cast seragam sebelum digabung.
        """
        return ee.ImageCollection(f.map(lambda i: ee.Image(i).toFloat())
                                  .merge(ee.ImageCollection([dummy(nama)])))

    def rain_accum(a, b):
        f = imerg.filterDate(a, b).select("precipitation")
        return lengkapi(f, "precipitation").sum().multiply(0.5)

    def api_image():
        def hari(n):
            n = ee.Number(n)
            d = now.advance(n.multiply(-1), "day")
            return rain_accum(d, d.advance(1, "day")).multiply(ee.Number(Hj["api_decay"]).pow(n))
        return ee.ImageCollection(ee.List.sequence(1, Hj["api_hari"]).map(hari)).sum()

    def soil_image():
        # Hari terakhir yang tersedia dalam 120 hari (8 citra 3-jam). Umurnya dilaporkan,
        # dan halaman menandai nilai yang lebih tua dari 10 hari sebagai tertunda.
        f = smap_jendela.sort("system:time_start", False).limit(8)
        return lengkapi(f, "sm_surface").mean()

    latest_run = gfs.filterDate(now.advance(-30, "hour"), now).aggregate_max("creation_time")

    def forecast_rain():
        run = gfs.filter(ee.Filter.eq("creation_time", latest_run)) \
            .filter(ee.Filter.lte("forecast_hours", Hj["gfs_jam"])) \
            .filter(ee.Filter.gt("forecast_hours", 0))
        enam = run.filter(ee.Filter.inList("forecast_hours", ee.List.sequence(6, Hj["gfs_jam"], 6)))
        f = enam.select("total_precipitation_surface")
        return lengkapi(f, "total_precipitation_surface").sum()

    hujan = ee.Image.cat([
        rain_accum(t_imerg.advance(-24, "hour"), t_imerg).rename("rain24_mm"),
        rain_accum(t_imerg.advance(-72, "hour"), t_imerg).rename("rain72_mm"),
        rain_accum(t_imerg.advance(-168, "hour"), t_imerg).rename("rain7d_mm"),
        forecast_rain().rename("rain_fcst72_mm"),
        api_image().rename("api_index"),
        soil_image().rename("soil_moisture"),
    ])
    # Skala 1 km: piksel IMERG (11 km)/GFS (28 km) di-resample sehingga
    # kecamatan kecil di Banjarmasin tetap mendapat nilai (bukan null karena
    # tak ada pusat piksel yang jatuh di dalamnya).
    statistik_kec = hujan.reduceRegions(collection=kec, reducer=ee.Reducer.mean(), scale=1000, tileScale=4)

    # ---- Genangan SAR (floodImage) ----
    def s1_base():
        return s1.filterBounds(aoi) \
            .filter(ee.Filter.eq("instrumentMode", "IW")) \
            .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH")) \
            .filterDate(S["era_mulai"], now).select("VH")

    base = s1_base()
    after = base.filterDate(now.advance(-S["hari_setelah"], "day"), now)
    orbits = after.aggregate_array("relativeOrbitNumber_start").distinct()

    def per_orbit(orb):
        aft = after.filter(ee.Filter.eq("relativeOrbitNumber_start", orb))
        lintas = aft.first().get("orbitProperties_pass")
        bef = base.filterDate(now.advance(-S["baseline_hari"][0], "day"), now.advance(-S["baseline_hari"][1], "day")) \
            .filter(ee.Filter.eq("relativeOrbitNumber_start", orb)) \
            .filter(ee.Filter.eq("orbitProperties_pass", lintas))
        bdb = bef.median().focalMean(50, "circle", "meters")
        adb = aft.median().focalMean(50, "circle", "meters")
        return adb.subtract(bdb).lt(-S["drop_db"]).And(adb.lt(S["abs_db"])).rename("flood").toByte()

    # Orbit tanpa pasangan baseline: median koleksi kosong tak berpita -> subtract gagal.
    # Disaring dulu (pelajaran dari gee_validasi_banjir2021.js).
    orbit_base = base.filterDate(now.advance(-S["baseline_hari"][0], "day"), now.advance(-S["baseline_hari"][1], "day")) \
        .aggregate_array("relativeOrbitNumber_start").distinct()
    orbits_ok = orbits.filter(ee.Filter.inList("item", orbit_base))
    banjir = ee.Image(ee.Algorithms.If(orbits_ok.size().gt(0),
                                       ee.ImageCollection(orbits_ok.map(per_orbit)).max(),
                                       ee.Image(0).rename("flood").toByte()))
    banjir = banjir.where(gsw.gt(S["gsw_perm"]), 0).updateMask(slope.lt(S["slope_max"])) \
        .updateMask(hand.lt(S["hand_max"])).selfMask()
    banjir = banjir.updateMask(banjir.connectedPixelCount(S["conn_min"] + 17, True).gte(S["conn_min"]))
    # Jejak lintasan berpasangan: piksel yang benar-benar teramati 12 hari terakhir.
    jejak = after.filter(ee.Filter.inList("relativeOrbitNumber_start", orbits_ok)) \
        .map(lambda i: ee.Image(i).select(0).mask().rename("obs"))
    teramati = lengkapi(jejak, "obs").max().unmask(0).gt(0)
    km2 = ee.Image.pixelArea().divide(1e6)
    luas = ee.Image.cat([
        banjir.unmask(0).multiply(km2).rename("s1_km2"),
        teramati.multiply(km2).rename("s1_teramati_km2"),
        km2.rename("luas_km2"),
    ])
    statistik_desa = luas.reduceRegions(collection=desa, reducer=ee.Reducer.sum(), scale=40, tileScale=8) \
        .map(lambda f: ee.Feature(None, f.toDictionary()))          # tanpa geometri: muatan kecil

    # Penanda TIDAK_ADA (teks), bukan None: di klien Python, None sebagai argumen
    # ee.Algorithms bisa terbaca "argumen tidak diisi". Diubah ke null di rakit().
    imerg72 = imerg9
    gfs30 = gfs.filterDate(now.advance(-30, "hour"), now)
    meta = ee.Dictionary({
        "imerg_last": ee.Algorithms.If(imerg72.size().gt(0),
                                       ee.Date(imerg72.aggregate_max("system:time_start")).format("YYYY-MM-dd HH:mm"), TIDAK_ADA),
        "gfs_run": ee.Algorithms.If(gfs30.size().gt(0),
                                    ee.Date(gfs30.aggregate_max("creation_time")).format("YYYY-MM-dd HH:mm"), TIDAK_ADA),
        "s1_scenes": after.size(),
        "s1_orbit_berpasangan": orbits_ok.size(),
        "s1_last": ee.Algorithms.If(after.size().gt(0),
                                    ee.Date(after.aggregate_max("system:time_start")).format("YYYY-MM-dd"), TIDAK_ADA),
        "smap_last": ee.Algorithms.If(smap_jendela.size().gt(0),
                                      ee.Date(smap_jendela.aggregate_max("system:time_start")).format("YYYY-MM-dd"), TIDAK_ADA),
        "waktu_utc": now.format("YYYY-MM-dd HH:mm"),
    })
    return {"kec": statistik_kec, "desa": statistik_desa, "meta": meta}


KOLOM_KEC = ["rain24_mm", "rain72_mm", "rain7d_mm", "rain_fcst72_mm", "api_index", "soil_moisture"]


def rakit(kec_info, desa_info, meta):
    """Ubah hasil getInfo menjadi JSON untuk HTML. Murni Python, diuji tanpa EE."""
    keluar = {"generated": dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "sumber": "Earth Engine: IMERG V07, GFS 0.25, SMAP L4 v008/007, Sentinel-1 GRD (era S1C/D)",
              **{k: (None if meta.get(k) == TIDAK_ADA else meta.get(k))
                 for k in ["imerg_last", "gfs_run", "s1_scenes", "s1_orbit_berpasangan", "s1_last", "smap_last", "waktu_utc"]},
              "kecamatan": [], "desa": {}}
    for f in kec_info["features"]:
        p = f["properties"]
        r = {"kab": p.get("kab"), "kec": p.get("kec")}
        for k in KOLOM_KEC:
            r[k] = angka_atau_none(p.get(k), 3 if k == "soil_moisture" else 1)
        r["komponen_hilang"] = [k for k in KOLOM_KEC if r[k] is None]
        keluar["kecamatan"].append(r)
    ada_s1 = (meta.get("s1_orbit_berpasangan") or 0) > 0
    for f in desa_info["features"]:
        p = f["properties"]
        luas = angka_atau_none(p.get("luas_km2"))
        obs = angka_atau_none(p.get("s1_teramati_km2"))
        cak = round(obs / luas, 3) if (obs is not None and luas) else None
        km2 = angka_atau_none(p.get("s1_km2"), 4)
        # Tanpa lintasan berpasangan, atau desa tak tercakup lintasan: tidak diketahui.
        if not ada_s1 or cak is None or cak < CAKUPAN_MIN:
            km2 = None
        keluar["desa"][str(p["kode"])] = {"s1_km2": km2, "s1_cakupan": cak}
    return keluar


def hitung(ee, cfg):
    """Hujan per kecamatan + meta sekali; genangan SAR per desa diminta PER KABUPATEN
    (se-Kalsel ±2.600 desa dalam satu getInfo berisiko melewati batas waktu EE).
    Waktu acuan 'now' dibekukan supaya semua potongan memakai jendela yang sama."""
    from ee_umum import per_kab, gabung_info
    now_ms = int(time.time() * 1000)
    g = bangun(ee, cfg, now_ms=now_ms, desa_gj={"type": "FeatureCollection", "features": []})
    kec_info, meta = g["kec"].getInfo(), g["meta"].getInfo()
    potongan = []
    for kab, gj in per_kab(muat_geojson("desa_ee.geojson")):
        try:
            potongan.append(bangun(ee, cfg, now_ms=now_ms, desa_gj=gj)["desa"].getInfo())
        except Exception as e:      # satu kabupaten gagal -> desanya 'tidak diketahui', bukan 0
            print("dinamis: SAR per desa %s GAGAL: %s" % (kab, str(e)[:200]), flush=True)
    return rakit(kec_info, gabung_info(potongan), meta)
