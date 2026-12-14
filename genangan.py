# -*- coding: utf-8 -*-
"""
genangan.py — sebaran & kedalaman genangan dari kenaikan muka air pos AWLR (tanpa Earth Engine).

Metode (HAND-FIM): pos AWLR kita berskema RELATIF (tinggi nol papan duga terhadap laut tidak
diketahui), jadi yang dipakai adalah KENAIKAN muka air di atas batas normal pos:
    Δh_pos = TMA − batas_atas_normal          (≤ 0 -> tidak menambah genangan)
Δh diinterpolasi ke sel alur sungai (IDW, jarak ≤ radius_km dari pos yang sudah ditancapkan
ke alur). Piksel 30 m tergenang bila HAND-nya < Δh alur tempat ia mengalir; kedalaman = Δh − HAND.
Batas desa hanya dipakai SESUDAHNYA untuk statistik — sebaran tidak dipotong batas administrasi.
Air tetap (frekuensi JRC GSW >= air_tetap_pct: badan sungai, waduk Riam Kanan, kolam) bukan genangan:
diberi nilai -1, tidak dicat, tidak dihitung sebagai luas tergenang maupun kerugian.

Prinsip "nol bukan netral":
  · Pos tanpa bacaan / bacaan basi (> tma_maks_jam) / skema elevasi (bendungan) TIDAK dipakai;
    alur yang hanya terjangkau pos seperti itu -> "tidak diketahui", bukan "tidak tergenang".
  · Skenario seragam (+0,5 / +1 / +1,5 / +2 m di semua alur) dihitung terpisah sebagai simulasi.
"""
import datetime as dt
import json
import os

import numpy as np

from medan import NODATA, RES30

KELAS_DALAM = [0.5, 1.0, 2.0]          # batas kelas kedalaman (m): <0,5 · 0,5–1 · 1–2 · >2
WARNA = [(158, 202, 225, 170), (66, 146, 198, 190), (8, 81, 156, 210), (8, 48, 107, 230)]
WARNA_TAK_TAHU = (0, 0, 0, 0)          # tak diketahui: transparan (dilaporkan di teks, tidak dicat)


# ============================================================ Δh pos
def kenaikan_pos(tma_json, titik, tancap, sekarang, maks_jam):
    """Δh tiap pos yang tertancap. Kembalikan (dipakai{uid: Δh}, laporan[list])."""
    meta = {str(t["uid"]): t for t in titik}
    bacaan = {str(p["uid"]): p for p in (tma_json or {}).get("pos", [])}
    dipakai, laporan = {}, []
    for uid, tc in tancap.items():
        t, b = meta.get(uid, {}), bacaan.get(uid)
        r = {"uid": int(uid), "nama": t.get("nama"), "status": None, "dh": None}
        if t.get("skema") != "relatif" or t.get("normalHi") is None:
            r["status"] = "skema bukan relatif (bendungan) — tidak dipakai"
        elif not b or b.get("tma") is None:
            r["status"] = "tanpa bacaan"
        else:
            umur = (sekarang - dt.datetime.fromisoformat(b["waktu"])).total_seconds() / 3600
            if umur > maks_jam:
                r["status"] = "basi (%.0f jam)" % umur
            else:
                r["dh"] = round(max(0.0, b["tma"] - t["normalHi"]), 3)
                r["status"] = "dipakai"
                dipakai[uid] = r["dh"]
        laporan.append(r)
    return dipakai, laporan


def stage_alur(alur90, tancap, dh_pos, radius_km, semua_pos=None):
    """Δh per sel alur (IDW pangkat 2, ≤ radius_km). NaN = tidak diketahui.
    semua_pos: pos tertancap mana pun (termasuk basi) — sel alur yang hanya dekat pos tanpa
    data ditandai tak diketahui; sel alur yang jauh dari semua pos juga tak diketahui."""
    H, W = alur90.shape
    r, c = np.nonzero(alur90)
    km = RES90_KM = (3.0 / 3600.0) * 111.32
    num = np.zeros(r.size); den = np.zeros(r.size)
    for uid, dh in dh_pos.items():
        p = tancap[uid]
        d = np.hypot(r - p["baris"], c - p["kolom"]) * km
        w = np.where(d <= radius_km, 1.0 / np.maximum(d, RES90_KM) ** 2, 0.0)
        num += w * dh; den += w
    nilai = np.full(H * W, np.nan, dtype=np.float32)
    flat = r * W + c
    nilai[flat] = np.where(den > 0, num / np.where(den > 0, den, 1), np.nan)
    return nilai


AIR_TETAP = -1.0


def petakan(med, stage90, air_tetap_pct=50):
    """Kedalaman genangan 30 m (m). NaN = tidak diketahui; 0 = tidak tergenang; -1 = air tetap."""
    hand = med["hand_cm"]; drain = med["drain90"]
    H30, W30 = hand.shape; w90 = med["alur90"].shape[1]
    r = (np.arange(H30) // 3)[:, None]; c = (np.arange(W30) // 3)[None, :]
    tujuan = drain[r * w90 + c]
    st = np.where(tujuan >= 0, stage90[np.clip(tujuan, 0, None)], np.nan)
    h = np.where(hand == NODATA, np.nan, hand / 100.0)
    dalam = st - h
    dalam = np.where(np.isnan(st) | np.isnan(h), np.nan, np.clip(dalam, 0, None)).astype(np.float32)
    if "air30" in med:
        dalam[med["air30"] >= air_tetap_pct] = AIR_TETAP
    return dalam


# ============================================================ keluaran
def statistik_desa(dalam, desa30, n_desa, lat_tengah):
    """Per desa: km² tergenang, km² per kelas kedalaman, kedalaman rata-rata, km² tak diketahui."""
    km2_px = (RES30 * 111.32) * (RES30 * 111.32 * np.cos(np.radians(lat_tengah)))
    d = desa30.ravel().astype(np.int64); v = dalam.ravel()
    ok = d >= 0
    d, v = d[ok], v[ok]
    tahu = ~np.isnan(v)
    basah = tahu & (v > 0)
    hasil = {"km2": np.bincount(d[basah], minlength=n_desa) * km2_px,
             "air_tetap_km2": np.bincount(d[tahu & (v < 0)], minlength=n_desa) * km2_px,
             "tak_tahu_km2": np.bincount(d[~tahu], minlength=n_desa) * km2_px,
             "jumlah_dalam": np.bincount(d[basah], weights=v[basah], minlength=n_desa)}
    batas = [0.0] + KELAS_DALAM + [1e9]
    kelas = []
    for a, b in zip(batas[:-1], batas[1:]):
        m = basah & (v > a) & (v <= b) if a > 0 else basah & (v <= b)
        kelas.append(np.bincount(d[m], minlength=n_desa) * km2_px)
    return hasil, kelas, km2_px


def png(dalam, jalur, faktor=2):
    """PNG RGBA (faktor 2 -> 60 m) untuk overlay Leaflet; kedalaman maksimum per blok."""
    from PIL import Image
    H, W = dalam.shape
    H2, W2 = H // faktor, W // faktor
    blok = dalam[:H2 * faktor, :W2 * faktor].reshape(H2, faktor, W2, faktor)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)      # blok tanpa nilai -> NaN (tak diketahui)
        mx = np.nanmax(np.nanmax(blok, axis=3), axis=1)
    rgba = np.zeros((H2, W2, 4), dtype=np.uint8)
    rgba[np.isnan(mx)] = WARNA_TAK_TAHU
    k = np.digitize(np.nan_to_num(mx, nan=-1), KELAS_DALAM)
    for i, w in enumerate(WARNA):
        rgba[(mx > 0) & (k == i)] = w
    Image.fromarray(rgba, "RGBA").save(jalur, optimize=False)


def muat_pl(jalur_png, meta):
    """Raster PL KLHK 30 m pada grid medan (PNG palet 8-bit + JSON legenda). None bila belum ada."""
    jj = jalur_png[:-4] + ".json"
    if not (os.path.exists(jalur_png) and os.path.exists(jj)):
        return None, None
    from PIL import Image
    leg = json.load(open(jj, encoding="utf-8"))
    if (leg["barat"], leg["utara"], leg["w30"], leg["h30"]) != (meta["barat"], meta["utara"], meta["w30"], meta["h30"]):
        raise ValueError("grid PL tidak sama dengan grid medan — rasterisasi ulang PL")
    return np.array(Image.open(jalur_png)), leg


def ekonomi(dalam, pl, leg, desa30, n_desa, E, km2_px):
    """Luas lahan usaha tergenang per kelas kedalaman & kerugian (Rp) per desa dan total.
    Nilai indikatif dari config 'ekonomi' (sumber tiap angka ikut dicantumkan)."""
    v = dalam.ravel(); d = desa30.ravel().astype(np.int64); p = pl.ravel()
    basah = ~np.isnan(v) & (v > 0) & (d >= 0)
    k = np.digitize(np.nan_to_num(v, nan=0), KELAS_DALAM)            # 0..3
    kode_ke_idx = {int(c): i for i, c in enumerate(leg["kode"])}
    per_desa = [dict() for _ in range(n_desa)]
    total = {}
    for nama, K in E["kelas"].items():
        idx = [kode_ke_idx[c] for c in K["kode_pl"] if c in kode_ke_idx]
        if not idx:
            continue
        m = basah & np.isin(p, idx)
        ha = np.stack([np.bincount(d[m & (k == j)], minlength=n_desa) * km2_px * 100 for j in range(4)])  # [4, n_desa]
        if "nilai_rp_ha" in K:
            rp = (ha * (K["nilai_rp_ha"] * np.array(K["rusak"]))[:, None]).sum(axis=0)
        else:
            rp = (ha * (E["rumah_per_ha_permukiman"] * np.array(K["nilai_rp_rumah"]))[:, None]).sum(axis=0)
        for i in np.nonzero(ha.sum(axis=0) > 0)[0]:
            per_desa[i][nama] = {"ha": [round(float(x), 2) for x in ha[:, i]], "rp": int(rp[i])}
        total[nama] = {"ha": round(float(ha.sum()), 1), "rp": int(rp.sum()), "satuan": K["satuan"], "dasar": K["dasar"]}
    return per_desa, total


# ============================================================ uji terhadap banjir Jan 2021 (Sentinel-1)
def _metrik(hit, miss, fa):
    pod = hit / (hit + miss) if hit + miss else None
    far = fa / (hit + fa) if hit + fa else None
    csi = hit / (hit + miss + fa) if hit + miss + fa else None
    r = lambda x: None if x is None else round(float(x), 3)
    return {"hit_km2": round(float(hit), 1), "miss_km2": round(float(miss), 1), "fa_km2": round(float(fa), 1),
            "POD": r(pod), "FAR": r(far), "CSI": r(csi)}


def uji_2021(med, km2_px, kab_idx, kab_nama, G, rendah_cm):
    """Bandingkan skenario kenaikan seragam dengan acuan Sentinel-1 13–26 Jan 2021.
    Ranah uji = di dalam Banjarbakula, lereng < slope_max, bukan air tetap (sama dengan validasi.py).
    Prediksi kenaikan seragam s: piksel diketahui (punya alur tujuan) dengan HAND < s. Karena itu
    seluruh kurva s = 0..maks cukup dihitung dari histogram HAND (cm) — tanpa memetakan ulang."""
    if "acuan21" not in med:
        return None
    ac = med["acuan21"]; hand = med["hand_cm"]; desa = med["desa30"]
    H30, W30 = hand.shape; w90 = med["alur90"].shape[1]
    r = (np.arange(H30) // 3)[:, None]; c = (np.arange(W30) // 3)[None, :]
    tahu = (med["drain90"][r * w90 + c] >= 0) & (hand != NODATA)
    ranah = (desa >= 0) & (ac != 255)
    if "air30" in med:
        ranah &= med["air30"] < G.get("air_tetap_pct", 50)
    banjir = ranah & (ac == 1)
    maks = int(round(G.get("uji_maks_m", 5.0) * 100))
    hc = np.clip(hand, 0, maks + 1).astype(np.int64)

    def kurva(ekstra):
        m = ranah & tahu & ekstra
        nb = np.bincount(hc[m & banjir], minlength=maks + 2)       # piksel banjir per HAND (cm)
        nk = np.bincount(hc[m & ~banjir], minlength=maks + 2)
        return np.cumsum(nb), np.cumsum(nk)       # [k] = piksel dengan HAND <= k cm

    total_banjir = float(np.sum(banjir))
    semua = kurva(np.ones_like(ranah))
    tanpa_rendah = kurva(hand > rendah_cm)

    def pada(cb, s_m):
        k = int(round(s_m * 100)) - 1                              # HAND < s  <=>  HAND <= s − 1 cm
        hit = cb[0][k] if k >= 0 else 0; fa = cb[1][k] if k >= 0 else 0
        miss = total_banjir - hit
        return _metrik(hit * km2_px, miss * km2_px, fa * km2_px)

    langkah = [round(float(x), 2) for x in np.arange(0.1, G.get("uji_maks_m", 5.0) + 1e-9, 0.1)]
    kurva_out = [dict(dh_m=s, **pada(semua, s)) for s in langkah]
    kurva_tr = [dict(dh_m=s, **pada(tanpa_rendah, s)) for s in langkah]
    terbaik = max(kurva_out, key=lambda x: x["CSI"] or 0)
    terbaik_tr = max(kurva_tr, key=lambda x: x["CSI"] or 0)
    skenario = {"s%03d" % round(s * 100): pada(semua, s) for s in G["skenario_m"]}
    # per kabupaten: luas acuan vs prediksi pada kenaikan terbaik
    pred = ranah & tahu & (hand < int(round(terbaik["dh_m"] * 100)))
    kk = kab_idx[np.clip(desa, 0, None)]
    nk = len(kab_nama)
    f = lambda m: np.bincount(kk[m], minlength=nk) * km2_px
    ac_k, hit_k, pr_k = f(banjir), f(banjir & pred), f(pred)
    per_kab = [{"kab": kab_nama[i], "acuan_km2": round(float(ac_k[i]), 1), "prediksi_km2": round(float(pr_k[i]), 1),
                **_metrik(hit_k[i], ac_k[i] - hit_k[i], pr_k[i] - hit_k[i])} for i in range(nk)]
    return {"periode": "13–26 Jan 2021", "acuan_km2": round(total_banjir * km2_px, 1),
            "ranah_km2": round(float(np.sum(ranah)) * km2_px, 1),
            "tak_tahu_dalam_banjir_km2": round(float(np.sum(banjir & ~tahu)) * km2_px, 1),
            "skenario": skenario, "terbaik": terbaik, "terbaik_tanpa_rendah": terbaik_tr,
            "per_kab": per_kab, "kurva": kurva_out, "kurva_tanpa_rendah": kurva_tr}


def hitung(med, meta, cfg, tma_json, titik, folder, gj_desa, sekarang=None, cetak=print, pl=None, leg=None):
    G = cfg["genangan"]
    sekarang = sekarang or dt.datetime.now(dt.timezone.utc)
    os.makedirs(folder, exist_ok=True)
    from medan import tancap_pos
    tancap = tancap_pos(titik, meta, med["alur90"], med["upa90"], G["radius_tancap_km"])
    dh, laporan = kenaikan_pos(tma_json, titik, tancap, sekarang, G["tma_maks_jam"])
    for r in laporan:
        r.update({k: tancap[str(r["uid"])][k] for k in ("upa_km2", "geser_km")})
    n_desa = len(gj_desa["features"])
    lat_tengah = (meta["utara"] + meta["selatan"]) / 2
    skenario = {"aktual": ("TMA terkini", None)}
    for s in G["skenario_m"]:
        skenario["s%03d" % round(s * 100)] = ("Simulasi: semua sungai naik %.1f m di atas normal" % s, s)
    keluar = {"generated": sekarang.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "bounds": [[meta["selatan"], meta["barat"]], [meta["utara"], meta["timur"]]],
              "metode": "HAND-FIM: FABDEM 30 m + arah aliran MERIT Hydro; Δh = TMA − batas normal pos (skema relatif)",
              "sumber": meta.get("sumber"), "pos": laporan, "kelas_dalam_m": KELAS_DALAM, "skenario": {},
              "lahan": ({"sumber": leg.get("sumber"), "catatan": cfg["ekonomi"]["_catatan"]} if pl is not None
                        else {"sumber": None, "catatan": "Peta penutupan lahan KLHK belum dipasang — kerugian ekonomi belum dihitung."})}
    for kunci, (label, seragam) in skenario.items():
        if seragam is None:
            if not dh:
                keluar["skenario"][kunci] = {"label": label, "tersedia": False,
                                             "alasan": "tidak ada pos dengan bacaan TMA segar (≤ %d jam)" % G["tma_maks_jam"]}
                continue
            stage = stage_alur(med["alur90"], tancap, dh, G["radius_alur_km"])
        else:
            stage = np.where(med["alur90"].ravel(), np.float32(seragam), np.nan)
        dalam = petakan(med, stage, G.get("air_tetap_pct", 50))
        png(dalam, os.path.join(folder, kunci + ".png"))
        hs, kelas, km2_px = statistik_desa(dalam, med["desa30"], n_desa, lat_tengah)
        desa = {}
        for i, f in enumerate(gj_desa["features"]):
            if hs["km2"][i] > 0 or hs["tak_tahu_km2"][i] > 0:
                desa[f["properties"]["kode"]] = {
                    "km2": round(float(hs["km2"][i]), 3),
                    "dalam_rata_m": round(float(hs["jumlah_dalam"][i] / max(hs["km2"][i] / km2_px, 1)), 2) if hs["km2"][i] > 0 else None,
                    "kelas_km2": [round(float(k[i]), 3) for k in kelas],
                    "tak_tahu_km2": round(float(hs["tak_tahu_km2"][i]), 3),
                    "air_tetap_km2": round(float(hs["air_tetap_km2"][i]), 3)}
        if pl is not None:
            eko_desa, eko_total = ekonomi(dalam, pl, leg, med["desa30"], n_desa, cfg["ekonomi"], km2_px)
            for i, f in enumerate(gj_desa["features"]):
                if eko_desa[i]:
                    desa.setdefault(f["properties"]["kode"], {"km2": 0.0})["usaha"] = eko_desa[i]
        tahu = ~np.isnan(dalam)
        basah = tahu & (dalam > 0)
        dalam_wil = med["desa30"] >= 0                     # di dalam Banjarbakula
        rendah = basah & dalam_wil & (med["hand_cm"] <= G.get("hand_rendah_cm", 10))
        keluar["skenario"][kunci] = {"label": label, "tersedia": True, "png": "api/genangan/%s.png" % kunci,
                                     "ekonomi": eko_total if pl is not None else None,
                                     "km2": round(float(np.sum(basah & dalam_wil) * km2_px), 2),
                                     "tak_tahu_km2": round(float(np.sum(~tahu & dalam_wil) * km2_px), 2),
                                     "air_tetap_km2": round(float(np.sum(tahu & (dalam < 0) & dalam_wil) * km2_px), 2),
                                     "hand_rendah_km2": round(float(np.sum(rendah) * km2_px), 2),
                                     "km2_bingkai": round(float(np.sum(basah) * km2_px), 2), "desa": desa}
        cetak("genangan %s: %.1f km² tergenang" % (kunci, keluar["skenario"][kunci]["km2"]))
    kab_nama = sorted({f["properties"].get("kab", "?") for f in gj_desa["features"]})
    kab_idx = np.array([kab_nama.index(f["properties"].get("kab", "?")) for f in gj_desa["features"]], dtype=np.int64)
    km2_px = (RES30 * 111.32) * (RES30 * 111.32 * np.cos(np.radians(lat_tengah)))
    u = uji_2021(med, km2_px, kab_idx, kab_nama, G, G.get("hand_rendah_cm", 10))
    if u is not None:
        keluar["uji_2021"] = u
        t, tr = u["terbaik"], u["terbaik_tanpa_rendah"]
        cetak("uji 2021: acuan %.1f km²; terbaik +%.1f m CSI %.3f (POD %.2f FAR %.2f); tanpa HAND rendah +%.1f m CSI %.3f"
              % (u["acuan_km2"], t["dh_m"], t["CSI"] or 0, t["POD"] or 0, t["FAR"] or 0, tr["dh_m"], tr["CSI"] or 0))
    return keluar
