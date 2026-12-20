# -*- coding: utf-8 -*-
"""
medan.py — data medan statis untuk genangan berbasis AWLR (dihitung SEKALI, disimpan di cache).

Mengapa begini (dataran rendah & rawa Kalsel):
  · Arah aliran diambil dari MERIT Hydro 90 m (jaringan sungainya sudah dikoreksi secara hidrologis).
    Menghitung ulang arah aliran dari FABDEM di rawa yang hampir datar menghasilkan alur acak.
  · Ketinggian dari FABDEM 30 m (Copernicus GLO-30 dengan bias pohon & bangunan dihapus;
    lisensi CC BY-NC-SA 4.0 — "FABDEM is produced using Copernicus WorldDEM-30 © DLR e.V.").
  · HAND30 = tinggi FABDEM piksel − tinggi muka alur (minimum FABDEM di sel alur 90 m tempat
    piksel itu mengalir). Jadi genangan mengikuti medan, bukan batas administrasi.

Grid dibuat sendiri dan BERSARANG: sel 90 m = tepat 3×3 sel 30 m (asal grid di kelipatan 0,05°).

Isi cache (npz):
  hand_cm   int16  [H30,W30]  HAND dalam cm (NODATA = 32767)
  drain90   int32  [H90*W90]  indeks datar sel alur tujuan tiap sel 90 m (-1 = tak sampai ke alur)
  alur90    bool   [H90,W90]  sel alur (akumulasi hulu >= upa_min_km2)
  upa90     float32[H90,W90]  luas tangkapan hulu (km²) — untuk menancapkan pos
  desa30    int16  [H30,W30]  indeks desa (urutan desa_ee.geojson), -1 = di luar
  air30     uint8  [H30,W30]  frekuensi air permukaan JRC GSW 1984–2021 (%) — sungai, waduk, kolam tetap
  acuan21   uint8  [H30,W30]  acuan banjir Jan 2021 dari Sentinel-1: 0 kering, 1 banjir, 255 di luar ranah uji
                              (lereng >= slope_max atau air tetap) — sama dengan acuan validasi.py
  meta      json   asal grid, resolusi, versi
"""
import json
import math
import os
import time

import numpy as np

from ee_umum import muat_geojson

NODATA = 32767
VERSI = "medan-3"
RES30 = 1.0 / 3600.0      # 1 detik busur
RES90 = 3.0 / 3600.0      # 3 detik busur (grid MERIT)

# Kode arah D8 MERIT Hydro (ESRI): 1=T, 2=TG, 4=S, 8=BD, 16=B, 32=BL, 64=U, 128=TL  (baris, kolom)
D8 = {1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1), 64: (-1, 0), 128: (-1, 1)}


# ============================================================ grid
def susun_grid(bounds, buffer_deg=0.05, kelipatan=0.05):
    """bounds = (barat, selatan, timur, utara). Asal grid dibulatkan ke kelipatan 0,05° supaya
    grid 90 m sejajar grid asli MERIT (kelipatan 3") dan grid 30 m bersarang 3×3 di dalamnya."""
    w, s, e, n = bounds
    w = math.floor((w - buffer_deg) / kelipatan) * kelipatan
    s = math.floor((s - buffer_deg) / kelipatan) * kelipatan
    e = math.ceil((e + buffer_deg) / kelipatan) * kelipatan
    n = math.ceil((n + buffer_deg) / kelipatan) * kelipatan
    w90, h90 = int(round((e - w) / RES90)), int(round((n - s) / RES90))
    return {"barat": round(w, 6), "selatan": round(s, 6), "timur": round(e, 6), "utara": round(n, 6),
            "w90": w90, "h90": h90, "w30": w90 * 3, "h30": h90 * 3}


def batas_geojson(gj):
    xs, ys = [], []

    def jalan(c):
        if isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        else:
            for k in c:
                jalan(k)
    for f in gj["features"]:
        jalan(f["geometry"]["coordinates"])
    return min(xs), min(ys), max(xs), max(ys)


# ============================================================ unduh dari Earth Engine (petak)
def unduh(ee, citra, g, res, petak=1500, dtype="float32", cetak=print):
    """Ambil satu pita citra ke numpy pada grid g (EPSG:4326) lewat ee.data.computePixels, per petak."""
    W = int(round((g["timur"] - g["barat"]) / res))
    H = int(round((g["utara"] - g["selatan"]) / res))
    keluar = np.zeros((H, W), dtype=dtype)
    for r0 in range(0, H, petak):
        for c0 in range(0, W, petak):
            h, w = min(petak, H - r0), min(petak, W - c0)
            for coba in range(3):
                try:
                    arr = ee.data.computePixels({
                        "expression": citra,
                        "fileFormat": "NUMPY_NDARRAY",
                        "grid": {"dimensions": {"width": w, "height": h},
                                 "affineTransform": {"scaleX": res, "shearX": 0, "translateX": g["barat"] + c0 * res,
                                                     "shearY": 0, "scaleY": -res, "translateY": g["utara"] - r0 * res},
                                 "crsCode": "EPSG:4326"}})
                    break
                except Exception as e:      # batas laju / galat sementara
                    if coba == 2:
                        raise
                    cetak("  ulang petak", r0, c0, str(e)[:120]); time.sleep(5 * (coba + 1))
            nama = arr.dtype.names[0] if arr.dtype.names else None
            keluar[r0:r0 + h, c0:c0 + w] = arr[nama] if nama else arr
    return keluar


# ============================================================ hidrologi (numpy murni, teruji tanpa EE)
def hilir(dir90):
    """Indeks datar sel hilir tiap sel (atau dirinya sendiri bila muara/cekungan/di luar grid)."""
    H, W = dir90.shape
    idx = np.arange(H * W, dtype=np.int64).reshape(H, W)
    nxt = idx.copy()
    for kode, (dr, dc) in D8.items():
        r, c = np.nonzero(dir90 == kode)
        rr, cc = r + dr, c + dc
        ok = (rr >= 0) & (rr < H) & (cc >= 0) & (cc < W)
        nxt[r[ok], c[ok]] = idx[rr[ok], cc[ok]]
    return nxt.ravel()


def alur_tujuan(nxt, alur):
    """Lompat-ganda (pointer doubling): tiap sel diikuti ke hilir sampai sel alur PERTAMA.
    Sel alur menunjuk dirinya sendiri, jadi menjadi titik tetap. Hasil -1 bila jalurnya
    berakhir di cekungan/batas grid tanpa pernah melewati alur."""
    a = alur.ravel()
    p = np.where(a, np.arange(a.size, dtype=np.int64), nxt.astype(np.int64))
    for _ in range(40):                # 2^40 langkah — jauh melebihi panjang jalur mana pun
        q = p[p]
        if np.array_equal(q, p):
            break
        p = q
    return np.where(a[p], p, -1).astype(np.int32)


def muka_alur(z30, alur90):
    """Tinggi muka alur per sel 90 m = minimum FABDEM pada 3×3 sel 30 m di dalamnya."""
    H, W = alur90.shape
    blok = z30[:H * 3, :W * 3].reshape(H, 3, W, 3)
    zmin = np.nanmin(np.nanmin(blok, axis=3), axis=1)
    return np.where(alur90, zmin, np.nan).ravel()


def tujuan_blok(drain90, w90, r0, r1, W30):
    """Sel alur tujuan (indeks 90 m) untuk baris 30 m r0..r1, tanpa larik indeks int64 penuh:
    tiap sel 90 m diulang 3×3 (grid 30 m bersarang tepat di dalam grid 90 m)."""
    d2 = drain90.reshape(-1, w90)
    a, b = r0 // 3, (r1 + 2) // 3
    blok = np.repeat(np.repeat(d2[a:b], 3, axis=0), 3, axis=1)
    o = r0 - a * 3
    return blok[o:o + (r1 - r0), :W30]


BLOK_BARIS = 1152          # kelipatan 3; ±10 juta piksel per potongan pada grid se-Kalsel


def baris_blok(H, n=None):
    """Potongan baris (kelipatan 3) supaya larik 30 m se-Kalsel (±100 juta piksel) diproses bertahap."""
    n = n or BLOK_BARIS
    for r0 in range(0, H, n):
        yield r0, min(H, r0 + n)


def hitung_hand(z30, drain90, zalur90, w90):
    """HAND 30 m (cm, int16). Piksel yang jalurnya tak sampai alur atau tanpa tinggi -> NODATA."""
    H30, W30 = z30.shape
    zal = zalur90.astype(np.float32)
    keluar = np.empty((H30, W30), dtype=np.int16)
    for r0, r1 in baris_blok(H30):
        tujuan = tujuan_blok(drain90, w90, r0, r1, W30)
        zt = np.where(tujuan >= 0, zal[np.clip(tujuan, 0, None)], np.float32(np.nan))
        hand = (z30[r0:r1] - zt) * np.float32(100.0)
        keluar[r0:r1] = np.where(np.isfinite(hand), np.clip(hand, 0, 30000), NODATA).astype(np.int16)
    return keluar


def tancap_pos(pos, g, alur90, upa90, radius_km=2.0):
    """Tancapkan pos AWLR ke sel alur dengan tangkapan hulu terbesar dalam radius_km."""
    H, W = alur90.shape
    rpx = max(1, int(round(radius_km / (RES90 * 111.32))))
    keluar = {}
    for p in pos:
        if p.get("lat") is None or p.get("lon") is None:
            continue
        r = int((g["utara"] - p["lat"]) / RES90)
        c = int((p["lon"] - g["barat"]) / RES90)
        if not (0 <= r < H and 0 <= c < W):
            continue
        r0, r1, c0, c1 = max(0, r - rpx), min(H, r + rpx + 1), max(0, c - rpx), min(W, c + rpx + 1)
        jendela = np.where(alur90[r0:r1, c0:c1], upa90[r0:r1, c0:c1], -1.0)
        if jendela.max() <= 0:
            continue
        # Sungai utama di sekitar pos (tangkapan >= 50 % maksimum di jendela), lalu sel TERDEKAT.
        rr_, cc_ = np.nonzero(jendela >= 0.5 * jendela.max())
        j = np.argmin(np.hypot(r0 + rr_ - r, c0 + cc_ - c))
        rr, cc = rr_[j], cc_[j]
        keluar[str(p["uid"])] = {"baris": int(r0 + rr), "kolom": int(c0 + cc), "upa_km2": round(float(jendela[rr, cc]), 1),
                                 "geser_km": round(math.hypot(r0 + rr - r, c0 + cc - c) * RES90 * 111.32, 2)}
    return keluar


def rasterkan_desa(gj, g):
    """Indeks desa per piksel 30 m (PIL; tanpa GDAL). Lubang poligon dihormati."""
    from PIL import Image, ImageDraw
    W, H = g["w30"], g["h30"]
    img = Image.new("I", (W, H), -1)
    d = ImageDraw.Draw(img)

    def px(cincin):
        return [((x - g["barat"]) / RES30, (g["utara"] - y) / RES30) for x, y in cincin]
    def luas(f):                       # luas kasar (derajat²) dari cincin luar
        geo = f["geometry"]
        polis = [geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]
        tot = 0.0
        for poli in polis:
            xs, ys = zip(*[(p[0], p[1]) for p in poli[0]])
            tot += abs(sum(xs[k] * ys[k + 1] - xs[k + 1] * ys[k] for k in range(len(xs) - 1))) / 2
        return tot
    # Yang besar dulu: desa/sengketa kecil yang berada di LUBANG desa lain (enklave) digambar
    # belakangan, sehingga tidak tertimpa isian -1 lubang tetangganya.
    urutan = sorted(range(len(gj["features"])), key=lambda i: -luas(gj["features"][i]))
    for i in urutan:
        geo = gj["features"][i]["geometry"]
        polis = [geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]
        for poli in polis:
            d.polygon(px(poli[0]), fill=i)
            for lubang in poli[1:]:
                d.polygon(px(lubang), fill=-1)
    return np.array(img, dtype=np.int32).astype(np.int16)


# ============================================================ acuan banjir 2021 (Sentinel-1)
def citra_acuan_2021(ee, cfg, g):
    """Citra uint8 acuan banjir Kalsel 13–26 Jan 2021 — resep SAMA dengan validasi.bangun()
    (selisih VH kejadian − musim kering per orbit relatif, ambang drop & absolut, buang air
    tetap JRC, lereng >= slope_max, gugus < conn_min piksel). 255 = di luar ranah uji."""
    V, S = cfg["validasi"], cfg["sar"]
    kotak = ee.Geometry.Rectangle([g["barat"], g["selatan"], g["timur"], g["utara"]])
    slope = ee.Terrain.slope(ee.Image("USGS/SRTMGL1_003"))
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
    basis = ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(kotak) \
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

    domain = slope.lt(S["slope_max"]).And(gsw.gt(S["gsw_perm"]).Not())
    acuan = ee.ImageCollection(orbit.map(per_orbit)).max().unmask(0).And(domain).selfMask()
    acuan = acuan.updateMask(acuan.connectedPixelCount(S["conn_min"] + 17, True).gte(S["conn_min"]))
    return ee.Image(255).where(domain, acuan.unmask(0).gt(0)).toUint8()


# ============================================================ langkah build
def bangun(ee, cfg, jalur, cetak=print):
    M = cfg["medan"]
    t0 = time.time()
    gj_kec = muat_geojson("kecamatan_ee.geojson")
    g = susun_grid(batas_geojson(gj_kec), M["buffer_deg"])
    cetak("medan: grid 90 m %d×%d, 30 m %d×%d" % (g["w90"], g["h90"], g["w30"], g["h30"]))
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    dir90 = unduh(ee, merit.select("dir").unmask(0).toInt16(), g, RES90, dtype="int16", cetak=cetak)
    upa90 = unduh(ee, merit.select("upa").unmask(0).toFloat(), g, RES90, cetak=cetak)
    fab = ee.ImageCollection("projects/sat-io/open-datasets/FABDEM").mosaic().select(0).toFloat()
    z30 = unduh(ee, fab.unmask(-9999), g, RES30, cetak=cetak)
    z30[z30 <= -9000] = np.nan
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0).toUint8()
    air30 = unduh(ee, gsw, g, RES30, dtype="uint8", cetak=cetak)
    acuan21 = None
    if "validasi" in cfg and "sar" in cfg:
        try:                                  # acuan uji 2021 tidak boleh menggagalkan cache medan
            acuan21 = unduh(ee, citra_acuan_2021(ee, cfg, g), g, RES30, petak=750, dtype="uint8", cetak=cetak)
            cetak("medan: acuan Sentinel-1 Jan 2021 — %.1f %% piksel banjir" % (100.0 * float(np.mean(acuan21 == 1))))
        except Exception as e:
            cetak("medan: acuan Sentinel-1 2021 GAGAL, uji dilewati:", str(e)[:300])
    cetak("medan: unduh selesai (%.0f s)" % (time.time() - t0))
    alur90 = upa90 >= M["upa_min_km2"]
    drain90 = alur_tujuan(hilir(dir90), alur90)
    hand_cm = hitung_hand(z30, drain90, muka_alur(z30, alur90), g["w90"])
    desa30 = rasterkan_desa(muat_geojson("desa_ee.geojson"), g)
    meta = dict(g, versi=VERSI, upa_min_km2=M["upa_min_km2"], dibuat=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                sumber="FABDEM V1-2 (Copernicus WorldDEM-30 © DLR e.V., CC BY-NC-SA 4.0) + MERIT Hydro v1.0.1 (dir, upa)"
                       " + JRC Global Surface Water v1.4 (occurrence)",
                sah_pct=round(100.0 * float(np.mean(hand_cm != NODATA)), 1))
    os.makedirs(os.path.dirname(jalur) or ".", exist_ok=True)
    np.savez_compressed(jalur + ".tmp.npz", hand_cm=hand_cm, drain90=drain90, alur90=alur90,
                        upa90=upa90.astype(np.float32), desa30=desa30, air30=air30,
                        **({"acuan21": acuan21} if acuan21 is not None else {}), meta=json.dumps(meta))
    os.replace(jalur + ".tmp.npz", jalur)
    cetak("medan: tersimpan %s (%.1f MB, %.0f s, HAND sah %.1f %%)" % (jalur, os.path.getsize(jalur) / 1e6,
                                                                     time.time() - t0, meta["sah_pct"]))
    return meta


def muat(jalur):
    d = np.load(jalur)
    return {k: d[k] for k in d.files if k != "meta"}, json.loads(str(d["meta"]))
