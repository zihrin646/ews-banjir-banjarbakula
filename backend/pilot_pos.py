# -*- coding: utf-8 -*-
"""
pilot_pos.py — UJI COBA: zona pengaruh hidrologis tiap pos AWLR dan kalibrasi ambang BWS
terhadap genangan historis (Sentinel-1 13–26 Jan 2021). Tanpa Earth Engine: hanya cache medan.

Untuk tiap pos di cfg["pilot"]["pos"]:
  1. Ruas pengaruh: dari sel alur tempat pos ditancapkan, telusuri ke HILIR mengikuti sel alur
     tetangga dengan luas tangkapan (upa) terkecil yang masih lebih besar (= sel hilir di D8),
     sampai hilir_km, sampai menyentuh pos lain, atau sampai masuk sungai yang jauh lebih besar
     (lonjakan upa > lompat_upa x: muka air di sana dikendalikan sungai besar itu). Ke HULU
     mengikuti tetangga dengan upa terbesar yang lebih kecil (batang utama) sampai hulu_km.
  2. Zona pengaruh: piksel 30 m yang mengalir ke ruas itu (drain90), HAND <= hand_maks_m,
     bukan air tetap. Batas desa hanya dipakai untuk statistik.
  3. Kurva muka air–luas: kenaikan s (m) di atas muka alur -> luas HAND < s di zona.
  4. Genangan historis Jan 2021 di zona: luas, dan s* = kenaikan yang paling cocok (CSI maks)
     serta s_luas = kenaikan yang luasnya sama dengan luas 2021 -> "tinggi genangan historis".
  5. Tangga ambang BWS diterjemahkan ke luas genangan dengan dua jangkar:
       (a) sistem sekarang: nol kenaikan = batas atas Normal pos;
       (b) jangkar 2021: bila Jan 2021 tercatat Awas di pos ini, TMA Awas ~ kenaikan s_luas.
     Bacaan TMA terkini juga diterjemahkan dengan kedua jangkar.

Keterbatasan (ditulis juga ke keluaran): Sentinel-1 bisa melewatkan puncak; FABDEM ±1–2 m di
dataran datar; HAND nol = muka air saat DEM direkam (bukan nol papan duga); daerah pasang surut
dikendalikan pasang. Hasil ini bahan diskusi, bukan ambang resmi.
"""
import datetime as dt
import math

import numpy as np

from medan import NODATA, RES30, RES90, tancap_pos, tujuan_blok

TETANGGA = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _km_sel(lat):
    """Panjang sisi sel 90 m (km) arah utara–selatan dan barat–timur."""
    return RES90 * 111.32, RES90 * 111.32 * math.cos(math.radians(lat))


def telusur(alur90, upa90, r, c, arah, batas_km, henti=frozenset(), lompat=3.0, lat=-3.0):
    """Daftar sel (baris, kolom) dari (r,c) ke hilir ('hilir') atau hulu ('hulu').
    Kembalikan (sel, alasan_berhenti, panjang_km)."""
    H, W = alur90.shape
    ky, kx = _km_sel(lat)
    jalur, dilalui, km = [(r, c)], {(r, c)}, 0.0
    alasan = "batas panjang"
    while km < batas_km:
        u0 = upa90[r, c]
        calon = []
        for dr, dc in TETANGGA:
            rr, cc = r + dr, c + dc
            if 0 <= rr < H and 0 <= cc < W and alur90[rr, cc] and (rr, cc) not in dilalui:
                u = upa90[rr, cc]
                if (arah == "hilir" and u > u0) or (arah == "hulu" and u < u0):
                    calon.append((u, rr, cc, dr, dc))
        if not calon:
            alasan = "ujung alur" if arah == "hilir" else "hulu alur"
            break
        u, rr, cc, dr, dc = min(calon) if arah == "hilir" else max(calon)
        if arah == "hilir" and u0 > 0 and u > lompat * u0:
            alasan = "masuk sungai lebih besar (tangkapan %.0f -> %.0f km²)" % (u0, u)
            break
        if (rr, cc) in henti:
            alasan = "bertemu pos lain"
            break
        km += math.hypot(dr * ky, dc * kx)
        r, c = rr, cc
        jalur.append((r, c)); dilalui.add((r, c))
    return jalur, alasan, round(km, 1)


def _ke_latlon(meta, r, c, res):
    return round(meta["utara"] - (r + 0.5) * res, 5), round(meta["barat"] + (c + 0.5) * res, 5)


def _metrik(hit, miss, fa):
    tot = hit + miss + fa
    return {"POD": round(hit / (hit + miss), 3) if hit + miss else None,
            "FAR": round(fa / (hit + fa), 3) if hit + fa else None,
            "CSI": round(hit / tot, 3) if tot else None}


def analisis_pos(med, meta, P, titik_pos, tancap_semua, uid, tma_pos, gj_desa, lat_tengah, maks_m=5.0):
    alur, upa = med["alur90"], med["upa90"]
    H90, W90 = alur.shape
    tc = tancap_semua[uid]
    henti = frozenset((t["baris"], t["kolom"]) for k, t in tancap_semua.items() if k != uid)
    hilir, why_h, km_h = telusur(alur, upa, tc["baris"], tc["kolom"], "hilir", P["hilir_km"], henti, P["lompat_upa"], lat_tengah)
    hulu, why_u, km_u = telusur(alur, upa, tc["baris"], tc["kolom"], "hulu", P["hulu_km"], henti, P["lompat_upa"], lat_tengah)
    ruas = hulu[::-1] + hilir[1:]
    ruas_idx = np.array(sorted({r * W90 + c for r, c in ruas}), dtype=np.int64)

    # Jendela 30 m di sekitar ruas (+ margin) — zona hanya bisa berada di sekitar alurnya
    rs = [r for r, _ in ruas]; cs = [c for _, c in ruas]
    marg = int(math.ceil(P["margin_km"] / (RES90 * 111.32)))
    a90, b90 = max(0, min(rs) - marg), min(H90, max(rs) + marg + 1)
    c90a, c90b = max(0, min(cs) - marg), min(W90, max(cs) + marg + 1)
    r0, r1, c0, c1 = a90 * 3, b90 * 3, c90a * 3, c90b * 3
    tujuan = tujuan_blok(med["drain90"], W90, r0, r1, med["hand_cm"].shape[1])[:, c0:c1]
    hand = med["hand_cm"][r0:r1, c0:c1]
    air = med["air30"][r0:r1, c0:c1] if "air30" in med else np.zeros_like(hand, dtype=np.uint8)
    ke_ruas = np.isin(tujuan, ruas_idx)
    sah = ke_ruas & (hand != NODATA) & (air < P.get("air_tetap_pct", 50))
    zona = sah & (hand <= int(P["hand_maks_m"] * 100))
    km2_px = (RES30 * 111.32) * (RES30 * 111.32 * math.cos(math.radians(lat_tengah)))

    # Desa di zona
    desa = med["desa30"][r0:r1, c0:c1]
    dz = desa[zona & (desa >= 0)].astype(np.int64)
    n_desa = len(gj_desa["features"])
    hitung = np.bincount(dz, minlength=n_desa) * km2_px
    urut = np.argsort(-hitung)
    desa_zona = []
    for i in urut:
        if hitung[i] < P.get("desa_min_km2", 0.05):
            break
        pr = gj_desa["features"][i]["properties"]
        desa_zona.append({"kode": pr.get("kode"), "desa": pr.get("desa"), "kec": pr.get("kec"), "kab": pr.get("kab"),
                          "km2": round(float(hitung[i]), 2)})
    kec = {}
    for d in desa_zona:
        k = (d["kab"], d["kec"]); kec[k] = kec.get(k, 0.0) + d["km2"]
    kec_zona = [{"kab": k[0], "kec": k[1], "km2": round(v, 2)} for k, v in sorted(kec.items(), key=lambda x: -x[1])]

    # Kurva kenaikan -> luas, dan uji terhadap Jan 2021
    hc = np.clip(hand[zona], 0, int(maks_m * 100) + 1).astype(np.int64)
    kum = np.cumsum(np.bincount(hc, minlength=int(maks_m * 100) + 2))          # [k] = piksel HAND <= k cm
    luas_pada = lambda s: float(kum[max(0, min(len(kum) - 1, int(round(s * 100)) - 1))] * km2_px) if s > 0 else 0.0
    langkah = [round(x, 2) for x in np.arange(0.1, maks_m + 1e-9, 0.1)]
    kurva = [[s, round(luas_pada(s), 2)] for s in langkah]
    h21 = None
    if "acuan21" in med:
        ac = med["acuan21"][r0:r1, c0:c1]
        ranah = zona & (ac != 255)
        banjir = ranah & (ac == 1)
        nb = np.cumsum(np.bincount(np.clip(hand[banjir], 0, int(maks_m * 100) + 1).astype(np.int64), minlength=int(maks_m * 100) + 2))
        nk = np.cumsum(np.bincount(np.clip(hand[ranah & ~banjir], 0, int(maks_m * 100) + 1).astype(np.int64), minlength=int(maks_m * 100) + 2))
        tot_b = int(np.count_nonzero(banjir))
        uji = []
        for s in langkah:
            k = int(round(s * 100)) - 1
            hit, fa = int(nb[k]), int(nk[k])
            uji.append(dict(dh_m=s, prediksi_km2=round((hit + fa) * km2_px, 2), **_metrik(hit, tot_b - hit, fa)))
        terbaik = max(uji, key=lambda x: x["CSI"] or 0) if tot_b else None
        luas21 = tot_b * km2_px
        s_luas = next((u["dh_m"] for u in uji if u["prediksi_km2"] >= luas21), None) if tot_b else None
        hb = hand[banjir].astype(np.float32) / 100.0
        h21 = {"periode": "13–26 Jan 2021 (Sentinel-1)", "ranah_km2": round(int(np.count_nonzero(ranah)) * km2_px, 2),
               "banjir_km2": round(luas21, 2),
               "banjir_pct_zona": round(100 * luas21 / max(int(np.count_nonzero(zona)) * km2_px, 1e-9), 1),
               "hand_banjir_p50_m": round(float(np.percentile(hb, 50)), 2) if hb.size else None,
               "hand_banjir_p90_m": round(float(np.percentile(hb, 90)), 2) if hb.size else None,
               "s_terbaik": terbaik, "s_luas_m": s_luas, "uji": uji}

    # Tangga ambang BWS -> luas, dengan dua jangkar
    t = titik_pos
    tangga = {"Waspada": t.get("tmaW"), "Siaga": t.get("tmaS"), "Awas": t.get("tmaA")}
    normal_hi = t.get("normalHi")
    kini = tma_pos.get("tma") if tma_pos else None

    def terjemah(nol):
        if nol is None:
            return None
        rows = {}
        for nm, v in list(tangga.items()) + [("Bacaan terkini", kini)]:
            if v is None:
                rows[nm] = None; continue
            dh = round(v - nol, 2)
            km2 = round(luas_pada(dh), 2) if dh > 0 else 0.0
            rows[nm] = {"tma": v, "kenaikan_m": dh, "luas_km2": km2,
                        "pct_2021": round(100 * km2 / h21["banjir_km2"], 0) if h21 and h21["banjir_km2"] else None,
                        "lewat_kurva": dh > maks_m}
        return {"nol_tma": round(nol, 2), "tangga": rows}

    jangkar_a = terjemah(normal_hi)
    jangkar_b = None
    if h21 and h21["s_luas_m"] is not None and tangga["Awas"] is not None:
        jangkar_b = terjemah(tangga["Awas"] - h21["s_luas_m"])
    catatan = []
    if normal_hi is not None and tangga["Waspada"] is not None and tangga["Waspada"] - normal_hi > 1.5:
        catatan.append("Lompatan besar batas atas Normal (%.2f m) -> Waspada (%.2f m)." % (normal_hi, tangga["Waspada"]))
    if jangkar_a and h21 and h21["s_luas_m"] is not None:
        awas_a = jangkar_a["tangga"].get("Awas")
        if awas_a and awas_a["kenaikan_m"] > h21["s_luas_m"] + 1.0:
            catatan.append("Dengan jangkar sistem sekarang, ambang Awas setara kenaikan %.1f m — jauh di atas "
                           "genangan Jan 2021 di zona ini (setara %.1f m). Datum/ambang perlu dicek dengan BWS."
                           % (awas_a["kenaikan_m"], h21["s_luas_m"]))
    lat, lon = _ke_latlon(meta, tc["baris"], tc["kolom"], RES90)
    langkah_titik = max(1, len(ruas) // 150)
    return {"uid": int(uid), "nama": t.get("nama"), "tancap": {"lat": lat, "lon": lon, "upa_km2": tc["upa_km2"], "geser_km": tc["geser_km"]},
            "ruas": {"hilir_km": km_h, "hilir_berhenti": why_h, "hulu_km": km_u, "hulu_berhenti": why_u,
                     "garis": [list(_ke_latlon(meta, r, c, RES90)) for r, c in ruas[::langkah_titik]] + [list(_ke_latlon(meta, *ruas[-1], RES90))]},
            "zona_km2": round(int(np.count_nonzero(zona)) * km2_px, 2), "hand_maks_m": P["hand_maks_m"],
            "kec_zona": kec_zona, "desa_zona": desa_zona[:60], "n_desa_zona": len(desa_zona),
            "kurva_kenaikan_luas": kurva, "historis_2021": h21,
            "ambang_bws": {"normalHi": normal_hi, **tangga, "rawAmbang": t.get("rawAmbang")},
            "bacaan_terkini": tma_pos,
            "jangkar_sistem_sekarang": jangkar_a, "jangkar_2021_awas": jangkar_b, "catatan": catatan,
            "_jendela": (r0, r1, c0, c1), "_zona": zona, "_banjir21": (banjir if h21 else None)}


def bersih(o):
    """numpy -> tipe Python biasa (supaya bisa di-JSON-kan)."""
    if isinstance(o, dict):
        return {k: bersih(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [bersih(v) for v in o]
    if isinstance(o, np.generic):
        return o.item()
    return o


def png_zona(hasil, jalur, faktor=2):
    """PNG kecil: zona pengaruh (abu kebiruan) + banjir Jan 2021 di zona (biru tua)."""
    from PIL import Image
    z = hasil["_zona"]; b = hasil["_banjir21"]
    H, W = z.shape
    H2, W2 = H // faktor, W // faktor
    zz = z[:H2 * faktor, :W2 * faktor].reshape(H2, faktor, W2, faktor).any(axis=(1, 3))
    rgba = np.zeros((H2, W2, 4), dtype=np.uint8)
    rgba[zz] = (150, 190, 215, 150)
    if b is not None:
        bb = b[:H2 * faktor, :W2 * faktor].reshape(H2, faktor, W2, faktor).any(axis=(1, 3))
        rgba[bb] = (8, 69, 148, 220)
    Image.fromarray(rgba, "RGBA").save(jalur)


def hitung(med, meta, cfg, titik, tma_json, gj_desa, folder, cetak=print):
    import os
    P = dict({"pos": [37, 28, 35], "hilir_km": 30, "hulu_km": 5, "lompat_upa": 3.0, "hand_maks_m": 5,
              "margin_km": 8, "air_tetap_pct": cfg.get("genangan", {}).get("air_tetap_pct", 50)}, **cfg.get("pilot", {}))
    os.makedirs(folder, exist_ok=True)
    lat_tengah = (meta["utara"] + meta["selatan"]) / 2
    relatif = [t for t in titik if t.get("skema") == "relatif"]
    tancap = tancap_pos(relatif, meta, med["alur90"], med["upa90"], cfg["genangan"]["radius_tancap_km"])
    meta_t = {str(t["uid"]): t for t in titik}
    bacaan = {str(p["uid"]): p for p in (tma_json or {}).get("pos", [])}
    keluar = {"generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "parameter": P,
              "metode": "Ruas: penelusuran alur MERIT (upa) dari titik tancap pos. Zona: piksel 30 m yang mengalir ke ruas "
                        "(drain90) dengan HAND <= hand_maks_m, bukan air tetap JRC. Historis: Sentinel-1 13–26 Jan 2021.",
              "keterbatasan": ["Sentinel-1 lewat tiap 6–12 hari: puncak banjir bisa terlewat.",
                               "FABDEM ±1–2 m di dataran datar: kenaikan setara bersifat kasar dan relatif.",
                               "HAND nol = muka air saat DEM direkam, bukan nol papan duga pos.",
                               "Daerah pasang surut (Banjarmasin, Barito Kuala) dikendalikan pasang, bukan hanya hujan/TMA."],
              "pos": []}
    for uid in [str(u) for u in P["pos"]]:
        if uid not in tancap:
            keluar["pos"].append({"uid": int(uid), "nama": meta_t.get(uid, {}).get("nama"), "galat": "pos tidak tertancap ke alur (radius %s km)" % cfg["genangan"]["radius_tancap_km"]})
            continue
        h = analisis_pos(med, meta, P, meta_t[uid], tancap, uid, bacaan.get(uid), gj_desa, lat_tengah)
        r0, r1, c0, c1 = h.pop("_jendela")
        png_zona(h, os.path.join(folder, "pos_%s.png" % uid))
        h.pop("_zona"); h.pop("_banjir21")
        h["png"] = "api/pilot/pos_%s.png" % uid
        h["png_bounds"] = [[round(meta["utara"] - r1 * RES30, 5), round(meta["barat"] + c0 * RES30, 5)],
                           [round(meta["utara"] - r0 * RES30, 5), round(meta["barat"] + c1 * RES30, 5)]]
        keluar["pos"].append(h)
        h21 = h["historis_2021"] or {}
        cetak("pilot pos %s %s: ruas %s km hilir (%s), zona %.1f km², banjir 2021 %.1f km², s_luas %s m"
              % (uid, h["nama"], h["ruas"]["hilir_km"], h["ruas"]["hilir_berhenti"], h["zona_km2"],
                 h21.get("banjir_km2") or 0, h21.get("s_luas_m")))
    return bersih(keluar)
