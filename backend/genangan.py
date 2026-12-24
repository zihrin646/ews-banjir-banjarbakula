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
  · Pos yang ambangnya "dalam verifikasi — cek lapangan" (verifikasi.py: level menurut ambang
    >= 2 tingkat di atas riwayat genangan satelit) tidak dipakai untuk peta TMA terkini.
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
def kenaikan_pos(tma_json, titik, tancap, sekarang, maks_jam, verifikasi=None):
    """Δh tiap pos yang tertancap. Kembalikan (dipakai{uid: Δh}, laporan[list]).
    verifikasi: {uid: {...}} pos yang ambangnya dalam verifikasi (verifikasi.py) — tidak dipakai."""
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
        elif verifikasi and uid in verifikasi:
            r["status"] = "ambang dalam verifikasi — cek lapangan (tidak dipakai)"
            r["verifikasi"] = verifikasi[uid]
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
    """Kedalaman genangan 30 m (m). NaN = tidak diketahui; 0 = tidak tergenang; -1 = air tetap.
    Diproses per potongan baris supaya muat di memori untuk se-Kalsel (±100 juta piksel)."""
    from medan import tujuan_blok, baris_blok
    hand = med["hand_cm"]; drain = med["drain90"]
    H30, W30 = hand.shape; w90 = med["alur90"].shape[1]
    st90 = np.asarray(stage90, dtype=np.float32)
    keluar = np.empty((H30, W30), dtype=np.float32)
    for r0, r1 in baris_blok(H30):
        tujuan = tujuan_blok(drain, w90, r0, r1, W30)
        st = np.where(tujuan >= 0, st90[np.clip(tujuan, 0, None)], np.float32(np.nan))
        hb = hand[r0:r1]
        h = np.where(hb == NODATA, np.float32(np.nan), hb.astype(np.float32) / np.float32(100.0))
        dalam = np.where(np.isnan(st) | np.isnan(h), np.float32(np.nan), np.maximum(st - h, np.float32(0)))
        if "air30" in med:
            dalam[med["air30"][r0:r1] >= air_tetap_pct] = AIR_TETAP
        keluar[r0:r1] = dalam
    return keluar


# ============================================================ keluaran
def statistik_desa(dalam, desa30, n_desa, lat_tengah, hand=None, rendah_cm=10):
    """Per desa: km² tergenang, km² per kelas kedalaman, kedalaman rata-rata, km² tak diketahui,
    km² air tetap, dan (bila hand diberikan) km² tergenang di lahan HAND <= rendah_cm.
    Juga 'bingkai_px': piksel tergenang di seluruh bingkai peta (termasuk di luar wilayah)."""
    from medan import baris_blok
    km2_px = (RES30 * 111.32) * (RES30 * 111.32 * np.cos(np.radians(lat_tengah)))
    batas = [0.0] + KELAS_DALAM + [1e9]
    nol = lambda: np.zeros(n_desa)
    acc = {"km2": nol(), "air_tetap_km2": nol(), "tak_tahu_km2": nol(), "jumlah_dalam": nol(), "rendah_km2": nol()}
    kelas = [nol() for _ in range(len(batas) - 1)]
    bingkai = 0
    for r0, r1 in baris_blok(dalam.shape[0]):
        v_all = dalam[r0:r1].ravel()
        bingkai += int(np.count_nonzero(v_all > 0))
        d = desa30[r0:r1].ravel()
        ok = d >= 0
        d, v = d[ok].astype(np.int64), v_all[ok]
        tahu = ~np.isnan(v)
        basah = tahu & (v > 0)
        acc["km2"] += np.bincount(d[basah], minlength=n_desa)
        acc["air_tetap_km2"] += np.bincount(d[tahu & (v < 0)], minlength=n_desa)
        acc["tak_tahu_km2"] += np.bincount(d[~tahu], minlength=n_desa)
        acc["jumlah_dalam"] += np.bincount(d[basah], weights=v[basah], minlength=n_desa)
        if hand is not None:
            hb = hand[r0:r1].ravel()[ok]
            acc["rendah_km2"] += np.bincount(d[basah & (hb <= rendah_cm)], minlength=n_desa)
        for j, (a_, b_) in enumerate(zip(batas[:-1], batas[1:])):
            m = basah & (v > a_) & (v <= b_) if a_ > 0 else basah & (v <= b_)
            kelas[j] += np.bincount(d[m], minlength=n_desa)
    hasil = {k: (x if k == "jumlah_dalam" else x * km2_px) for k, x in acc.items()}
    hasil["bingkai_px"] = bingkai
    return hasil, [k * km2_px for k in kelas], km2_px


def _lebarkan(m, n, sumbu):
    """Dilatasi 1-D: True bila ada True dalam jarak <= n sel sepanjang sumbu (jendela geser lewat cumsum)."""
    c = np.cumsum(m, axis=sumbu, dtype=np.int32)
    L = m.shape[sumbu]
    idx = np.arange(L)
    hi = np.take(c, np.minimum(idx + n, L - 1), axis=sumbu)
    lo_i = idx - n - 1
    lo = np.take(c, np.maximum(lo_i, 0), axis=sumbu)
    lo = np.where((lo_i >= 0).reshape([-1 if a == sumbu else 1 for a in range(m.ndim)]), lo, 0)
    return (hi - lo) > 0


def topeng_tampil(desa30, faktor, sabuk_km, lat_tengah):
    """Topeng TAMPILAN peta genangan (resolusi PNG): wilayah EWS (ada desa) + sabuk sabuk_km.
    Perhitungan genangan tetap memakai seluruh bingkai (DAS hulu di luar provinsi ikut);
    hanya pewarnaan di luar sabuk yang dibuang supaya peta tidak menyesatkan dan lebih ringan.
    Sabuk berbentuk bujur sangkar (dilatasi terpisah per sumbu): ±sabuk_km, sudut sampai ×1,4."""
    H, W = desa30.shape
    H2, W2 = H // faktor, W // faktor
    wil = (desa30[:H2 * faktor, :W2 * faktor].reshape(H2, faktor, W2, faktor) >= 0).any(axis=(1, 3))
    m_px = RES30 * faktor * 111320.0
    ny = int(np.ceil(sabuk_km * 1000 / m_px))
    nx = int(np.ceil(sabuk_km * 1000 / (m_px * np.cos(np.radians(lat_tengah)))))
    return _lebarkan(_lebarkan(wil, ny, 0), nx, 1)


def png(dalam, jalur, faktor=2, topeng=None):
    """PNG RGBA (faktor 2 -> 60 m) untuk overlay Leaflet; kedalaman maksimum per blok.
    topeng (bool, resolusi PNG): di luar topeng dibuat transparan."""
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
    if topeng is not None:
        rgba[~topeng] = 0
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
    from medan import baris_blok
    kode_ke_idx = {int(c): i for i, c in enumerate(leg["kode"])}
    kelas_ok = {nama: [kode_ke_idx[c] for c in K["kode_pl"] if c in kode_ke_idx] for nama, K in E["kelas"].items()}
    kelas_ok = {n: i for n, i in kelas_ok.items() if i}
    px = {n: np.zeros((4, n_desa)) for n in kelas_ok}
    for r0, r1 in baris_blok(dalam.shape[0]):
        v = dalam[r0:r1].ravel(); d = desa30[r0:r1].ravel(); p = pl[r0:r1].ravel()
        basah = ~np.isnan(v) & (v > 0) & (d >= 0)
        if not basah.any():
            continue
        v, d, p = v[basah], d[basah].astype(np.int64), p[basah]
        k = np.digitize(v, KELAS_DALAM)                                  # 0..3
        for nama, idx in kelas_ok.items():
            m = np.isin(p, idx)
            for j in range(4):
                px[nama][j] += np.bincount(d[m & (k == j)], minlength=n_desa)
    per_desa = [dict() for _ in range(n_desa)]
    total = {}
    for nama, idx in kelas_ok.items():
        K = E["kelas"][nama]
        ha = px[nama] * km2_px * 100                                    # [4, n_desa]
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
    Ranah uji = di dalam wilayah EWS (ada desa), lereng < slope_max, bukan air tetap (sama dengan
    validasi.py). Prediksi kenaikan seragam s: piksel diketahui (punya alur tujuan) dengan
    HAND < s. Karena itu seluruh kurva s = 0..maks cukup dihitung dari histogram HAND (cm) —
    tanpa memetakan ulang. Diproses per potongan baris (hemat memori)."""
    if "acuan21" not in med:
        return None
    from medan import tujuan_blok, baris_blok
    ac_all = med["acuan21"]; hand_all = med["hand_cm"]; desa_all = med["desa30"]
    H30, W30 = hand_all.shape; w90 = med["alur90"].shape[1]
    maks = int(round(G.get("uji_maks_m", 5.0) * 100))
    nk = len(kab_nama)
    nb = np.zeros(maks + 2); nk_ = np.zeros(maks + 2); nb_tr = np.zeros(maks + 2); nk_tr = np.zeros(maks + 2)
    total_banjir = ranah_px = tak_tahu_banjir = 0
    ac_k = np.zeros(nk)

    def potong(r0, r1):
        hand = hand_all[r0:r1]; desa = desa_all[r0:r1]; ac = ac_all[r0:r1]
        tahu = (tujuan_blok(med["drain90"], w90, r0, r1, W30) >= 0) & (hand != NODATA)
        ranah = (desa >= 0) & (ac != 255)
        if "air30" in med:
            ranah &= med["air30"][r0:r1] < G.get("air_tetap_pct", 50)
        return hand, desa, tahu, ranah, ranah & (ac == 1)

    for r0, r1 in baris_blok(H30):
        hand, desa, tahu, ranah, banjir = potong(r0, r1)
        hc = np.clip(hand, 0, maks + 1).astype(np.int32)
        m = ranah & tahu
        nb += np.bincount(hc[m & banjir], minlength=maks + 2)
        nk_ += np.bincount(hc[m & ~banjir], minlength=maks + 2)
        m2 = m & (hand > rendah_cm)
        nb_tr += np.bincount(hc[m2 & banjir], minlength=maks + 2)
        nk_tr += np.bincount(hc[m2 & ~banjir], minlength=maks + 2)
        total_banjir += int(np.count_nonzero(banjir)); ranah_px += int(np.count_nonzero(ranah))
        tak_tahu_banjir += int(np.count_nonzero(banjir & ~tahu))
        ac_k += np.bincount(kab_idx[desa[banjir].astype(np.int64)], minlength=nk)
    semua = (np.cumsum(nb), np.cumsum(nk_))          # [k] = piksel dengan HAND <= k cm
    tanpa_rendah = (np.cumsum(nb_tr), np.cumsum(nk_tr))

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
    # per kabupaten: luas acuan vs prediksi pada kenaikan terbaik (lintasan kedua)
    batas_cm = int(round(terbaik["dh_m"] * 100))
    hit_k = np.zeros(nk); pr_k = np.zeros(nk)
    for r0, r1 in baris_blok(H30):
        hand, desa, tahu, ranah, banjir = potong(r0, r1)
        pred = ranah & tahu & (hand < batas_cm)
        hit_k += np.bincount(kab_idx[desa[pred & banjir].astype(np.int64)], minlength=nk)
        pr_k += np.bincount(kab_idx[desa[pred].astype(np.int64)], minlength=nk)
    ac_k, hit_k, pr_k = ac_k * km2_px, hit_k * km2_px, pr_k * km2_px
    per_kab = [{"kab": kab_nama[i], "acuan_km2": round(float(ac_k[i]), 1), "prediksi_km2": round(float(pr_k[i]), 1),
                **_metrik(hit_k[i], ac_k[i] - hit_k[i], pr_k[i] - hit_k[i])} for i in range(nk)]
    # Keandalan skenario kenaikan SERAGAM per kabupaten. CSI rendah = di sana sungai tidak naik
    # bersamaan (atau tak terdampak, mis. Kotabaru & Tanah Bumbu 2021): simulasi seragam lebih
    # banyak menebar peringatan palsu. Tetap dihitung & ditampilkan, dengan peringatan.
    csi_min = G.get("csi_andal_min", 0.15)
    for q in per_kab:
        q["andal"] = q["CSI"] is not None and q["CSI"] >= csi_min
    return {"periode": "13–26 Jan 2021", "acuan_km2": round(total_banjir * km2_px, 1),
            "ranah_km2": round(ranah_px * km2_px, 1),
            "tak_tahu_dalam_banjir_km2": round(tak_tahu_banjir * km2_px, 1),
            "skenario": skenario, "terbaik": terbaik, "terbaik_tanpa_rendah": terbaik_tr,
            "per_kab": per_kab, "csi_andal_min": csi_min,
            "kurang_andal": [q["kab"] for q in per_kab if not q["andal"]],
            "kurva": kurva_out, "kurva_tanpa_rendah": kurva_tr}


def hitung(med, meta, cfg, tma_json, titik, folder, gj_desa, sekarang=None, cetak=print, pl=None, leg=None, verifikasi=None):
    G = cfg["genangan"]
    sekarang = sekarang or dt.datetime.now(dt.timezone.utc)
    os.makedirs(folder, exist_ok=True)
    from medan import tancap_pos
    tancap = tancap_pos(titik, meta, med["alur90"], med["upa90"], G["radius_tancap_km"])
    dh, laporan = kenaikan_pos(tma_json, titik, tancap, sekarang, G["tma_maks_jam"], verifikasi)
    for r in laporan:
        r.update({k: tancap[str(r["uid"])][k] for k in ("upa_km2", "geser_km")})
    n_desa = len(gj_desa["features"])
    lat_tengah = (meta["utara"] + meta["selatan"]) / 2
    sabuk = G.get("sabuk_tampil_km", 5)
    topeng = topeng_tampil(med["desa30"], G.get("png_faktor", 3), sabuk, lat_tengah) if sabuk is not None else None
    skenario = {"aktual": ("TMA terkini", None)}
    for s in G["skenario_m"]:
        skenario["s%03d" % round(s * 100)] = ("Simulasi: semua sungai naik %.1f m di atas normal" % s, s)
    keluar = {"generated": sekarang.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "bounds": [[meta["selatan"], meta["barat"]], [meta["utara"], meta["timur"]]],
              "metode": "HAND-FIM: FABDEM 30 m + arah aliran MERIT Hydro; Δh = TMA − batas normal pos (skema relatif)",
              "sumber": meta.get("sumber"), "pos": laporan, "kelas_dalam_m": KELAS_DALAM, "skenario": {},
              "verifikasi": verifikasi or {},
              "tampil": {"sabuk_km": sabuk, "catatan": "Peta hanya diwarnai sampai %s km di luar batas wilayah; "
                         "perhitungan memakai seluruh DAS." % sabuk},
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
        png(dalam, os.path.join(folder, kunci + ".png"), faktor=G.get("png_faktor", 3), topeng=topeng)
        hs, kelas, km2_px = statistik_desa(dalam, med["desa30"], n_desa, lat_tengah,
                                           hand=med["hand_cm"], rendah_cm=G.get("hand_rendah_cm", 10))
        desa = {}
        for i, f in enumerate(gj_desa["features"]):
            if hs["km2"][i] > 0 or hs["tak_tahu_km2"][i] > 0:
                desa[f["properties"]["kode"]] = {
                    "km2": round(float(hs["km2"][i]), 3),
                    "dalam_rata_m": round(float(hs["jumlah_dalam"][i] / max(hs["km2"][i] / km2_px, 1)), 2) if hs["km2"][i] > 0 else None,
                    "kelas_km2": [round(float(k[i]), 3) for k in kelas],
                    "tak_tahu_km2": round(float(hs["tak_tahu_km2"][i]), 3),
                    "air_tetap_km2": round(float(hs["air_tetap_km2"][i]), 3)}
        eko_total = None
        if pl is not None:
            eko_desa, eko_total = ekonomi(dalam, pl, leg, med["desa30"], n_desa, cfg["ekonomi"], km2_px)
            for i, f in enumerate(gj_desa["features"]):
                if eko_desa[i]:
                    desa.setdefault(f["properties"]["kode"], {"km2": 0.0})["usaha"] = eko_desa[i]
        # Ringkasan per kabupaten (pemilih wilayah di halaman memakai ini)
        per_kab = {}
        for i, f in enumerate(gj_desa["features"]):
            q = per_kab.setdefault(f["properties"].get("kab", "?"), {"km2": 0.0, "tak_tahu_km2": 0.0,
                                                                   "air_tetap_km2": 0.0, "hand_rendah_km2": 0.0})
            q["km2"] += hs["km2"][i]; q["tak_tahu_km2"] += hs["tak_tahu_km2"][i]
            q["air_tetap_km2"] += hs["air_tetap_km2"][i]; q["hand_rendah_km2"] += hs["rendah_km2"][i]
        per_kab = {k: {a: round(float(b), 2) for a, b in v.items()} for k, v in sorted(per_kab.items())}
        if eko_total is not None:
            for kab in per_kab:
                per_kab[kab]["rp"] = int(sum(u["rp"] for i, f in enumerate(gj_desa["features"])
                                             if f["properties"].get("kab") == kab for u in eko_desa[i].values()))
        del dalam
        keluar["skenario"][kunci] = {"label": label, "tersedia": True, "png": "api/genangan/%s.png" % kunci,
                                     "ekonomi": eko_total,
                                     "km2": round(float(hs["km2"].sum()), 2),                # di dalam wilayah EWS
                                     "tak_tahu_km2": round(float(hs["tak_tahu_km2"].sum()), 2),
                                     "air_tetap_km2": round(float(hs["air_tetap_km2"].sum()), 2),
                                     "hand_rendah_km2": round(float(hs["rendah_km2"].sum()), 2),
                                     "km2_bingkai": round(hs["bingkai_px"] * km2_px, 2),
                                     "per_kab": per_kab, "desa": desa}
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
