# -*- coding: utf-8 -*-
"""
zona.py — zona rawan genangan HAND + GFI per desa se-Kalimantan Selatan (±2.600 desa/kelurahan/wilayah sengketa).

Port Python dari gee_zona_hand_gfi_desa_banjarbakula.js. Keluaran CSV dengan
kolom yang sama, sehingga HTML membacanya tanpa perubahan:
  kode, desa, kec, kab, km2_lahan, km2_{h,g,s}{1,2,3}, pop_ghsl, pop_{h,g,s}{1,2,3},
  gfi_ambang, gfi_status, sumber, dibuat_utc
Zona berjenjang KUMULATIF (Z1 ⊂ Z2 ⊂ Z3), dibatasi lereng < 5° dan bukan air permanen.

GFI = ln(hr/H), hr = a·A^n, A = focal_max 'upa' MERIT radius 2 km (km²),
H = max(HAND, 0,05 m) — SAMA dengan gee_validasi_banjir2021.js, supaya ambang
hasil validasi berlaku langsung. Pendekatan, bukan GFI baku.
Ambang GFI: manual (config zona.gfi_ambang_manual, dari validasi) atau, bila
kosong, dipadankan LUASNYA dengan zona HAND se-Kalsel (belum terkalibrasi).
"""
import csv
import datetime as dt
import io

from ee_umum import fc_dari_geojson, muat_geojson, angka_atau_none

NAMA = ["h1", "h2", "h3", "g1", "g2", "g3", "s1", "s2", "s3"]
UMUR = ["wp_total", "wp_lk", "wp_pr", "wp_b04", "wp_a514", "wp_l65"]
KOLOM = (["kode", "desa", "kec", "kab", "km2_lahan"] + ["km2_" + n for n in NAMA] + ["pop_ghsl"] +
         ["pop_" + n for n in NAMA] + UMUR + ["gfi_ambang", "gfi_status", "sumber", "dibuat_utc"])
# Kelompok umur WorldPop (pita M_x/F_x = jiwa usia x..x+4; M_0 = <1 th, M_1 = 1–4 th, M_80 = 80+)
_B04, _A514, _L65 = ["0", "1"], ["5", "10"], ["65", "70", "75", "80"]
_SEMUA_UMUR = ["0", "1"] + [str(u) for u in range(5, 85, 5)]


def bangun(ee, cfg, desa_gj=None, ambang_tetap=None):
    """desa_gj: subset desa (satu kabupaten); ambang_tetap: ambang GFI yang sudah dihitung untuk
    SELURUH wilayah, supaya tiap potongan memakai ambang yang sama."""
    Z = cfg["zona"]
    semua = muat_geojson("desa_ee.geojson")
    desa = fc_dari_geojson(ee, desa_gj or semua, ["kode", "desa", "kec", "kab"])
    geom = fc_dari_geojson(ee, muat_geojson("kecamatan_ee.geojson"), ["kec"]).geometry()
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    hand, upa = merit.select("hnd"), merit.select("upa")
    lereng = ee.Terrain.slope(merit.select("elv"))
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater")
    permanen = gsw.select("occurrence").unmask(0).gte(Z["gsw_permanen"])
    musiman = gsw.select("seasonality").unmask(0).gte(Z["gsw_musiman_bulan"]).And(permanen.Not())
    pop = ee.Image("JRC/GHSL/P2023A/GHS_POP/2020").select("population_count")
    domain = permanen.Not().And(lereng.lt(Z["lereng_maks"]))

    k1, k2, k3 = Z["hand_kelas"]
    zh1 = hand.lt(k1).Or(musiman).And(domain)
    zh2 = hand.lt(k2).Or(zh1).And(domain)
    zh3 = hand.lt(k3).Or(zh2).And(domain)

    A = upa.focalMax(Z["radius_alur_m"], "circle", "meters")
    gfi = A.pow(Z["gfi_n"]).multiply(Z["gfi_a"]).divide(hand.max(Z["gfi_h_lantai"])).log().rename("gfi")

    skala = Z["skala_m"]
    if ambang_tetap is not None:
        ambang, status = ee.List(list(ambang_tetap[0])), ambang_tetap[1]
    elif Z.get("gfi_ambang_manual"):
        ambang = ee.List(Z["gfi_ambang_manual"])
        status = "terkalibrasi"
    else:
        luas = ee.Image.cat(zh1, zh2, zh3, domain).rename(["z1", "z2", "z3", "dom"]) \
            .multiply(ee.Image.pixelArea()).reduceRegion(
                reducer=ee.Reducer.sum(), geometry=geom, scale=skala, maxPixels=int(1e10), tileScale=4)
        dom = ee.Number(luas.get("dom"))

        def persentil(z):
            p = ee.Number(100).subtract(ee.Number(luas.get(z)).divide(dom).multiply(100)).max(0).min(100)
            # Reduser satu-keluaran pada citra satu-pita: kunci hasil = nama pita ("gfi"),
            # bukan nama keluaran -> ambil nilai pertama, apa pun kuncinya.
            hasil = gfi.updateMask(domain).reduceRegion(
                reducer=ee.Reducer.percentile([p]),
                geometry=geom, scale=skala, maxPixels=int(1e10), tileScale=4)
            return ee.Number(ee.Dictionary(hasil).values().get(0))
        ambang = ee.List([persentil("z1"), persentil("z2"), persentil("z3")])
        status = "padanan_luas_HAND"

    zg1 = gfi.gte(ee.Number(ambang.get(0))).And(domain)
    zg2 = gfi.gte(ee.Number(ambang.get(1))).Or(zg1).And(domain)
    zg3 = gfi.gte(ee.Number(ambang.get(2))).Or(zg2).And(domain)
    zona = ee.Image.cat(zh1, zh2, zh3, zg1, zg2, zg3, zh1.And(zg1), zh2.And(zg2), zh3.And(zg3)) \
        .rename(NAMA).unmask(0)

    km2 = zona.addBands(domain.rename("dom").unmask(0)).multiply(ee.Image.pixelArea()).divide(1e6) \
        .reduceRegions(collection=desa, reducer=ee.Reducer.sum(), scale=skala, tileScale=8) \
        .map(lambda f: ee.Feature(None, f.toDictionary()))
    frac = zona.reproject(crs="EPSG:32750", scale=skala) \
        .reduceResolution(reducer=ee.Reducer.mean(), maxPixels=1024).reproject(pop.projection())
    pop_img = frac.multiply(pop).rename(["pop_" + n for n in NAMA]).addBands(pop.rename("pop_ghsl"))
    pend = pop_img.reduceRegions(collection=desa, reducer=ee.Reducer.sum(),
                                 # GHSL memakai Mollweide (ESRI:54009) yang didefinisikan lewat WKT:
                                 # projection().crs() bernilai null -> pakai objek Projection-nya.
                                 crs=pop.projection(), tileScale=8) \
        .map(lambda f: ee.Feature(None, f.toDictionary()))
    # Struktur umur & jenis kelamin per desa: WorldPop 2020 (100 m, tanpa kendala). Dipakai sebagai
    # PROPORSI (balita/anak/lansia/laki/perempuan) terhadap jumlah jiwa desa — untuk desa yang
    # belum punya data Dukcapil rinci (di luar Banjarbakula).
    wp = ee.ImageCollection("WorldPop/GP/100m/pop_age_sex") \
        .filter(ee.Filter.eq("country", "IDN")).filter(ee.Filter.eq("year", 2020)).first()
    jumlah = lambda pita: ee.Image.cat([wp.select(b) for b in pita]).reduce(ee.Reducer.sum())
    umur_img = ee.Image.cat(
        wp.select("population"),
        jumlah(["M_" + u for u in _SEMUA_UMUR]), jumlah(["F_" + u for u in _SEMUA_UMUR]),
        jumlah(["M_" + u for u in _B04] + ["F_" + u for u in _B04]),
        jumlah(["M_" + u for u in _A514] + ["F_" + u for u in _A514]),
        jumlah(["M_" + u for u in _L65] + ["F_" + u for u in _L65])).rename(UMUR)
    # Koleksi WorldPop menyimpan proyeksi per pita (tak seragam): Image.projection() pada citra
    # multipita gagal ("bands ... contain different projections") -> ambil dari satu pita.
    umur = umur_img.reduceRegions(collection=desa, reducer=ee.Reducer.sum(), crs=wp.select("population").projection(),
                                  tileScale=8) \
        .map(lambda f: ee.Feature(None, f.toDictionary()))
    return {"km2": km2, "pop": pend, "umur": umur, "ambang": ambang, "status": status}


def rakit_csv(km2_info, pop_info, ambang, status, umur_info=None):
    """Gabungkan hasil reduceRegions per kode desa menjadi CSV (teks). umur_info (WorldPop)
    boleh tidak ada: kolom wp_* lalu kosong = 'belum tersedia', bukan 0."""
    pop = {str(f["properties"]["kode"]): f["properties"] for f in pop_info["features"]}
    umur = {str(f["properties"]["kode"]): f["properties"] for f in (umur_info or {}).get("features", [])}
    waktu = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M")
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=KOLOM, lineterminator="\n")
    w.writeheader()
    for f in km2_info["features"]:
        p = f["properties"]
        kode = str(p["kode"])
        q = pop.get(kode, {})
        r = {"kode": kode, "desa": p.get("desa"), "kec": p.get("kec"), "kab": p.get("kab"),
             "km2_lahan": angka_atau_none(p.get("dom"), 4)}
        for n in NAMA:
            r["km2_" + n] = angka_atau_none(p.get(n), 4)
            r["pop_" + n] = angka_atau_none(q.get("pop_" + n), 1)
        r["pop_ghsl"] = angka_atau_none(q.get("pop_ghsl"), 1)
        u = umur.get(kode, {})
        for k in UMUR:
            r[k] = angka_atau_none(u.get(k), 1)
        r["gfi_ambang"] = ";".join("%.3f" % a for a in ambang) if ambang else ""
        r["gfi_status"] = status
        r["sumber"] = "GEE HAND+GFI per desa (MERIT 90 m, GHSL 2020; umur WorldPop 2020)"
        r["dibuat_utc"] = waktu
        w.writerow({k: ("" if v is None else v) for k, v in r.items()})
    return buf.getvalue()


def hitung(ee, cfg):
    """Ambang GFI dihitung sekali untuk seluruh wilayah; statistik per desa diminta per
    kabupaten (±2.600 desa se-Kalsel dalam satu getInfo berisiko melewati batas waktu EE)."""
    from ee_umum import per_kab, gabung_info
    g = bangun(ee, cfg, desa_gj={"type": "FeatureCollection", "features": []})
    ambang = g["ambang"].getInfo()
    km2, pop, umur = [], [], []
    for kab, gj in per_kab(muat_geojson("desa_ee.geojson")):
        h = bangun(ee, cfg, desa_gj=gj, ambang_tetap=(ambang, g["status"]))
        km2.append(h["km2"].getInfo()); pop.append(h["pop"].getInfo())
        try:                         # struktur umur tidak boleh menggagalkan zona
            umur.append(h["umur"].getInfo())
        except Exception as e:
            print("zona: umur WorldPop %s GAGAL: %s" % (kab, str(e)[:200]), flush=True)
        print("zona: %s · %d desa" % (kab, len(gj["features"])), flush=True)
    return rakit_csv(gabung_info(km2), gabung_info(pop), ambang, g["status"], gabung_info(umur))
