# -*- coding: utf-8 -*-
"""
verifikasi.py — pos AWLR yang ambangnya "dalam verifikasi — cek lapangan" (24 Des 2026).

Cermin dari web/frag/bb_core.js (bbLevelPos, bbPosKecamatan radius, bbTmaKecamatan, bbHujan7 mode
prakiraan, bbRiwayatBanding, bbLevelRiwayat, bbPosDiragukan) supaya peta genangan di server dan
tabel di halaman memakai aturan yang sama:

  tingkat riwayat = peluang historis hujan 7 hari setinggi ini disertai genangan luar biasa
                    (< 25 % Normal · 25–50 % Waspada · 50–75 % Siaga · >= 75 % Awas)
  pos diragukan   = di kecamatan mana pun yang dikendalikannya, level menurut ambang pos
                    >= 2 tingkat di atas tingkat riwayat.

Pos yang diragukan TIDAK dipakai untuk peta "TMA terkini": alur yang hanya terjangkau pos itu
menjadi "tidak diketahui" (bukan kering dan bukan tergenang). Hujan ke depan di server memakai
GFS (dinamis.json); halaman memakai Open-Meteo bila tersedia, jadi daftar bisa sedikit berbeda —
halaman menggabungkan kedua daftar.
"""
import math

VERIF = "ambang dalam verifikasi — cek lapangan"
JENJANG = (0.25, 0.5, 0.75)


def _jarak_km(a, b, c, d):
    r = math.pi / 180
    x = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(x))


def level_pos(t, tma):
    w, s, a = t.get("tmaW"), t.get("tmaS"), t.get("tmaA")
    if tma is None or None in (w, s, a) or not (w <= s <= a) or t.get("luarKalsel"):
        return None
    return 3 if tma >= a else 2 if tma >= s else 1 if tma >= w else 0


def hujan7(d):
    if not d or d.get("rain72_mm") is None or d.get("rain_fcst72_mm") is None:
        return None
    return round(d["rain72_mm"] + d["rain_fcst72_mm"], 1)


def level_riwayat(r, h7):
    if not r:
        return None
    st = r["sekitar"] if r.get("sumber") == "sekitar" and r.get("sekitar") else r
    tabel = st.get("tabel") or []
    if h7 is None:
        return None
    baris = [t for t in tabel if t[0] <= h7 and t[1] >= 3]
    if baris:
        p = baris[-1][2] / baris[-1][1]
        return sum(1 for j in JENJANG if p >= j)
    if st.get("n_banjir") == 0 or (tabel and h7 < tabel[0][0]):
        return 0
    return None


def pos_diragukan(titik, tma_json, riwayat_json, dinamis_json, kecamatan, radius_km=12):
    """{uid(str): {nama, level_tma, kecamatan: [[kab, kec, level_riwayat], ...]}}"""
    bacaan = {str(p["uid"]): p.get("tma") for p in (tma_json or {}).get("pos", [])}
    pos = []
    for t in titik:
        lv = level_pos(t, bacaan.get(str(t["uid"])))
        if lv is not None and t.get("lat") is not None and t.get("lon") is not None:
            w, a = t["tmaW"], t["tmaA"]
            rasio = (bacaan[str(t["uid"])] - w) / (a - w) if a != w else 0
            pos.append((t, lv, rasio))
    riw = (riwayat_json or {}).get("kecamatan", {})
    din = {d["kab"] + "|" + d["kec"]: d for d in (dinamis_json or {}).get("kecamatan", [])}
    keluar = {}
    for k in kecamatan:
        kunci = k["kab"] + "|" + k["kec"]
        cal = [p for p in pos if _jarak_km(k["lat"], k["lon"], p[0]["lat"], p[0]["lon"]) <= radius_km]
        if not cal:
            continue
        t, lv, _ = max(cal, key=lambda p: p[2])          # pos terparah, sama dengan bbTmaKecamatan
        lr = level_riwayat(riw.get(kunci), hujan7(din.get(kunci)))
        if lr is not None and lv - lr >= 2:
            e = keluar.setdefault(str(t["uid"]), {"nama": t.get("nama"), "level_tma": lv, "kecamatan": []})
            e["kecamatan"].append([k["kab"], k["kec"], lr])
    return keluar
