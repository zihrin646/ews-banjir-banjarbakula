# -*- coding: utf-8 -*-
"""Uji backend tanpa Earth Engine: python tests/uji_backend.py"""
import csv
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
import ee_umum, tma, dinamis, zona, validasi, riwayat  # noqa: E402

lulus = gagal = 0


def cek(nama, nyata, harap):
    global lulus, gagal
    if nyata == harap:
        lulus += 1
    else:
        gagal += 1
        print("GAGAL:", nama, "\n  nyata:", nyata, "\n  harap:", harap)


cfg = ee_umum.muat_konfig()
WITA = tma.WITA

# ---------------- A. TMA
cek("A1 angka koma", tma.angka("3,20"), 3.2)
cek("A2 cm", tma.angka("35 cm"), 0.35)
cek("A3 kosong None", tma.angka(""), None)
cek("A4 nol sah", tma.angka("0"), 0.0)
cek("A5 jam saja", tma.waktu_baca("07:30", dt.date(2026, 12, 5))[0].isoformat(), "2026-12-05T07:30:00+08:00")
cek("A6 hari dulu", tma.waktu_baca("05/12/2026 06.00", None)[0].isoformat(), "2026-12-05T06:00:00+08:00")
cek("A7 tanpa jam", tma.waktu_baca("", dt.date(2026, 12, 5))[1], False)
titik = json.load(open(os.path.join(ROOT, "backend", "data", "awlr_titik.json"), encoding="utf-8"))
nyata = tma.rakit(os.path.join(ROOT, "data", "tma"), titik, sekarang=dt.datetime(2026, 12, 5, tzinfo=WITA))
cek("A8 berkas asli: semua pos bernilai terbaca", (len(nyata["pos"]), nyata["peringatan"]), (41, []))
cek("A9 Bendungan Tapin elevasi apa adanya", [p["tma"] for p in nyata["pos"] if p["uid"] == 10], [132.4])
with tempfile.TemporaryDirectory() as d:
    open(os.path.join(d, "input_TMA_2026-12-04.csv"), "w").write(
        "# Tanggal: 2026-12-04\nID,Nama Pos,TMA,Waktu\n28,S. Martapura,\"2,10\",07:00\n,S. Riam Kanan,150 cm,\n99,Pos Hantu,1,\n")
    open(os.path.join(d, "input_TMA_2026-12-05.csv"), "w").write(
        "ID;Nama Pos;TMA;Waktu\n28;S. Martapura;2,45;2026-12-05 06:00\n")
    open(os.path.join(d, "input_TMA_2026-08-01.csv"), "w").write("ID,Nama Pos,TMA,Waktu\n28,S. Martapura,9,\n")
    r = tma.rakit(d, titik, sekarang=dt.datetime(2026, 12, 5, 12, tzinfo=WITA))
    pm = {p["uid"]: p for p in r["pos"]}
    cek("A10 yang terbaru menang", (pm[28]["tma"], pm[28]["waktu"]), (2.45, "2026-12-05T06:00:00+08:00"))
    cek("A11 cocok lewat nama + cm", pm[37]["tma"], 1.5)
    cek("A12 jam tidak diketahui ditandai", pm[37]["jam_diketahui"], False)
    cek("A13 pos tak dikenal diperingatkan", len([p for p in r["peringatan"] if "Pos Hantu" in p]), 1)
    cek("A14 riwayat > 90 hari dibuang", len(r["riwayat"]["28"]), 2)

# ---------------- B. dinamis.rakit
kec = {"features": [
    {"properties": {"kab": "BANJAR", "kec": "MARTAPURA", "rain24_mm": 12.34, "rain72_mm": 80.0,
                    "rain_fcst72_mm": 150.0, "api_index": 40.0, "soil_moisture": 0.3456}},
    {"properties": {"kab": "BANJAR", "kec": "GAMBUT", "rain24_mm": None, "rain72_mm": 0.0}}]}
desa = {"features": [
    {"properties": {"kode": 6303011001, "s1_km2": 0.5, "s1_teramati_km2": 4.0, "luas_km2": 5.0}},
    {"properties": {"kode": "6303011002", "s1_km2": 0.0, "s1_teramati_km2": 1.0, "luas_km2": 5.0}},
    {"properties": {"kode": "6303011003", "s1_km2": 0.0, "s1_teramati_km2": 4.0, "luas_km2": 5.0}}]}
meta = {"imerg_last": "2026-12-05 03:30", "s1_scenes": 3, "s1_orbit_berpasangan": 2, "s1_last": "2026-12-03"}
b = dinamis.rakit(kec, desa, meta)
cek("B1 nilai & pembulatan", (b["kecamatan"][0]["rain24_mm"], b["kecamatan"][0]["soil_moisture"]), (12.3, 0.346))
cek("B2 null tetap null, 0 tetap 0", (b["kecamatan"][1]["rain24_mm"], b["kecamatan"][1]["rain72_mm"]), (None, 0.0))
cek("B3 komponen_hilang", b["kecamatan"][1]["komponen_hilang"], ["rain24_mm", "rain7d_mm", "rain_fcst72_mm", "api_index", "soil_moisture"])
cek("B4 desa tercakup", b["desa"]["6303011001"], {"s1_km2": 0.5, "s1_cakupan": 0.8})
cek("B5 cakupan < 50% -> tidak diketahui", b["desa"]["6303011002"]["s1_km2"], None)
cek("B6 nol teramati = 0 sah", b["desa"]["6303011003"]["s1_km2"], 0.0)
b0 = dinamis.rakit(kec, desa, {**meta, "s1_orbit_berpasangan": 0})
cek("B7 tanpa orbit berpasangan -> semua None", {v["s1_km2"] for v in b0["desa"].values()}, {None})

# ---------------- C. zona.rakit_csv
km2 = {"features": [{"properties": {"kode": 6303011001, "desa": "A", "kec": "K", "kab": "B", "dom": 4.0,
                                    "h1": 1.0, "h2": 2.0, "h3": 3.0, "g1": 0.5, "g2": 1.0, "g3": 2.0,
                                    "s1": 0.4, "s2": 0.9, "s3": 1.8}}]}
pop = {"features": [{"properties": {"kode": "6303011001", "pop_ghsl": 1000.0, "pop_h1": 300.0,
                                    "pop_h2": None}}]}
teks = zona.rakit_csv(km2, pop, [-1.2, -2.0, -3.1], "padanan_luas_HAND")
r = list(csv.DictReader(io.StringIO(teks)))[0]
cek("C1 kolom lengkap urut", list(r.keys()), zona.KOLOM)
cek("C2 kode string", r["kode"], "6303011001")
cek("C3 None -> sel kosong", (r["pop_h1"], r["pop_h2"]), ("300.0", ""))
cek("C4 ambang", (r["gfi_ambang"], r["gfi_status"]), ("-1.200;-2.000;-3.100", "padanan_luas_HAND"))
cek("C5 tanpa WorldPop -> kolom umur kosong (bukan 0)", [r[k] for k in zona.UMUR], [""] * 6)
umur = {"features": [{"properties": {"kode": 6303011001, "wp_total": 900.04, "wp_lk": 460.0, "wp_pr": 440.0,
                                     "wp_b04": 80.0, "wp_a514": 170.0, "wp_l65": 50.0}}]}
r2 = list(csv.DictReader(io.StringIO(zona.rakit_csv(km2, pop, [-1.2, -2.0, -3.1], "padanan_luas_HAND", umur))))[0]
cek("C6 WorldPop tergabung lewat kode", (r2["wp_total"], r2["wp_b04"], r2["wp_l65"]), ("900.0", "80.0", "50.0"))

# ---------------- D. validasi.rakit + baca_validasi
V = cfg["validasi"]
kabs = ["Banjar", "Baritokuala", "Tanahlaut", "Kota Banjarmasin", "Kota Banjarbaru", "Tapin",
        "Hulusungai Selatan", "Hulusungai Tengah", "Hulusungai Utara", "Balangan", "Tabalong",
        "Tanahbumbu", "Kota Baru"]


def pita_tunggal(k):
    p = {"ADM2_NAME": k, "acuan_km2": 5.0 if k in ("Tanahbumbu", "Kota Baru") else 40.0}
    for t in V["ambang_hand"]:
        h = 30.0 * min(t, 2) / 2 if k != "Tanahbumbu" else 0.0
        p.update({validasi.tag("hand", t) + "_hit": h, validasi.tag("hand", t) + "_miss": 40.0 - h,
                  validasi.tag("hand", t) + "_fa": 10.0 * t})
    for t in V["ambang_gfi"]:
        p.update({validasi.tag("gfi", t) + "_hit": 20.0, validasi.tag("gfi", t) + "_miss": 20.0,
                  validasi.tag("gfi", t) + "_fa": 30.0 - 2 * t})
    p[validasi.tag("gfi", 0) + "_miss"] = None          # pita seluruhnya termasker
    return p


def pita_gab(k):
    p = {"ADM2_NAME": k}
    for op in ("irisan", "gabungan"):
        for h in V["gab_hand"]:
            for g in V["gab_gfi"]:
                t = validasi.tag_gab(op, h, g)
                p.update({t + "_hit": 25.0, t + "_miss": 15.0, t + "_fa": 20.0 + abs(h - 2) * 5 + abs(g + 5) * 3})
    return p


ti = {"features": [{"properties": pita_tunggal(k)} for k in kabs]}
gi = {"features": [{"properties": pita_gab(k)} for k in kabs]}
berkas, wil = validasi.rakit(ti, gi, cfg)
cek("D1 enam berkas + per kab", sorted(berkas), sorted([
    "validasi2021_genangan_per_kabupaten.csv", "validasi2021_sapuan_ambang.csv", "validasi2021_sapuan_gabungan.csv",
    "validasi2021_sapuan_ambang_banjarbakula.csv", "validasi2021_sapuan_gabungan_banjarbakula.csv"]))
cek("D2 wilayah banjarbakula = 5 kab GAUL", len(wil["banjarbakula"]), 5)
s = {(r["indeks"], float(r["ambang"])): r for r in csv.DictReader(io.StringIO(berkas["validasi2021_sapuan_ambang.csv"]))}
r2 = s[("hand", 2.0)]
cek("D3 jumlah 13 kab (hit HAND 2 m: 12 kab x 30)", float(r2["hit_km2"]), 360.0)
cek("D4 CSI = hit/(hit+miss+fa)", round(float(r2["CSI"]), 6),
    round(360.0 / (360.0 + 13 * 40 - 360 + 13 * 20.0), 6))
cek("D5 pita termasker = 0", float(s[("gfi", 0.0)]["miss_km2"]), 0.0)
sb = {(r["indeks"], float(r["ambang"])): r for r in csv.DictReader(io.StringIO(berkas["validasi2021_sapuan_ambang_banjarbakula.csv"]))}
cek("D6 banjarbakula hanya 5 kab", float(sb[("hand", 2.0)]["hit_km2"]), 150.0)
with tempfile.TemporaryDirectory() as d:
    for n, isi in berkas.items():
        open(os.path.join(d, n), "w").write(isi)
    kode, teks = validasi.putusan(d, "")
    cek("D7 baca_validasi menerima CSV (uji-silang lulus)", (kode, "LULUS" in teks), (0, True))
    cek("D8 putusan gabungan muncul", "SAPUAN GABUNGAN HAND + GFI" in teks and "Kombinasi terbaik" in teks, True)
    kode_b, teks_b = validasi.putusan(d, "_banjarbakula")
    cek("D9 putusan banjarbakula", kode_b, 0)
    pk = list(csv.DictReader(io.StringIO(berkas["validasi2021_genangan_per_kabupaten.csv"])))
    cek("D10 kontrol negatif berlabel 'tidak'", sorted(r["kab"] for r in pk if r["dilaporkan"] == "tidak"),
        ["Kota Baru", "Tanahbumbu"])

# ---------------- E. graf EE dibangun tanpa galat nama (ee palsu)
for nama, fn in (("dinamis", lambda e: dinamis.bangun(e, cfg, now_ms=0)), ("zona", lambda e: zona.bangun(e, cfg)),
                 ("validasi", lambda e: validasi.bangun(e, cfg)),
                 ("riwayat", lambda e: riwayat.bangun_bulan(e, riwayat._siapkan(e, cfg), [1, 2], e.Dictionary({}), "2021-01-01", "2021-02-01"))):
    try:
        fn(mock.MagicMock())
        cek("E " + nama + " graf tersusun", True, True)
    except Exception as e:  # noqa: BLE001
        cek("E " + nama + " graf tersusun", repr(e), True)

# ---------------- F. build_static mode tma (tanpa EE)
with tempfile.TemporaryDirectory() as d:
    p = subprocess.run([sys.executable, os.path.join(ROOT, "backend", "build_static.py"), "tma"],
                       env={**os.environ, "OUT_DIR": d}, capture_output=True, text=True)
    cek("F1 keluar 0", p.returncode, 0)
    cek("F2 berkas", sorted(os.listdir(d)), ["api", "health", "status.json"])
    t = json.load(open(os.path.join(d, "api", "tma.json")))
    cek("F3 tma.json berisi 41 pos", len(t["pos"]), 41)
    st = json.load(open(os.path.join(d, "status.json")))
    cek("F4 status tanpa gagal", st["gagal"], 0)

# ---------------- G. riwayat (murni Python)
R = cfg["riwayat"]
cek("G1 daftar bulan", riwayat.daftar_bulan("2025-11", dt.datetime(2026, 2, 3))[::1], ["2025-11", "2025-12", "2026-01", "2026-02"])
cek("G2 bulan perlu: belum + 2 terakhir", riwayat.bulan_perlu(["2025-11", "2025-12", "2026-01", "2026-02"], {"2025-11", "2025-12", "2026-01", "2026-02"}),
    ["2026-01", "2026-02"])
cek("G3 bulan perlu: yang hilang", riwayat.bulan_perlu(["2025-11", "2025-12", "2026-01", "2026-02"], {"2025-12", "2026-01", "2026-02"}),
    ["2025-11", "2026-01", "2026-02"])
info = {"features": [{"properties": {"k": "BANJAR|MARTAPURA", "t": "2021-01-15", "o": 98.0, "b": 3.21234, "a": 40.0,
                                     "r72v": 4000.0, "l72": 40.0, "r7v": 0, "l7": 0}}]}
b0 = riwayat.baris_dari_info(info)[0]
cek("G4 rata-rata hujan berbobot luas", (b0["r72"], b0["r7d"], b0["o"], b0["b_km2"]), (100.0, None, 98, 3.212))
cek("G5 CSV pulang-pergi (null tetap null)", riwayat.baca_csv(riwayat.tulis_csv([b0]))[0], b0)

def rb(k, t, b, a, r7, r72=None):
    return {"k": k, "t": t, "o": 1, "b_km2": b, "a_km2": a, "r72": r72, "r7d": r7}
gj = {"features": [
    {"properties": {"kab": "A", "kec": "SATU"}, "geometry": {"type": "Polygon", "coordinates": [[[114.80, -3.40], [114.82, -3.40], [114.82, -3.42], [114.80, -3.40]]]}},
    {"properties": {"kab": "A", "kec": "DUA"}, "geometry": {"type": "Polygon", "coordinates": [[[114.85, -3.40], [114.87, -3.40], [114.87, -3.42], [114.85, -3.40]]]}},
    {"properties": {"kab": "A", "kec": "JAUH"}, "geometry": {"type": "Polygon", "coordinates": [[[116.00, -2.00], [116.02, -2.00], [116.02, -2.02], [116.00, -2.00]]]}}]}
lahan = {"A|SATU": 100.0, "A|DUA": 100.0, "A|JAUH": 100.0}
# Januari: sawah/rawa biasa tergenang 10 % (bukan banjir). Banjir = jauh di atas 10 %.
baris = [rb("A|SATU", "%d-01-10" % y, 10.0, 100, 40) for y in (2018, 2019, 2020, 2022)] + [
    rb("A|SATU", "2021-01-20", 30.0, 100, 165, 17),  # banjir: +20 poin, hujan 7 hari 165 (72 j hanya 17)
    rb("A|SATU", "2021-01-08", 18.0, 100, 90),       # banjir: +8 poin
    rb("A|SATU", "2017-01-10", 13.0, 100, 120),      # +3 poin < 5 -> biasa
    rb("A|SATU", "2019-09-28", 30.0, 100, 2),        # kemarau tanpa hujan -> anomali kering, bukan banjir
    rb("A|SATU", "2019-09-16", 1.0, 100, 0), rb("A|SATU", "2019-09-04", 1.0, 100, 0), rb("A|SATU", "2020-09-04", 1.0, 100, 0),
    rb("A|SATU", "2018-03-13", 99.0, 100, 160),      # fraksi > 0,98 -> artefak, dibuang
    rb("A|SATU", "2021-02-01", 40.0, 30, 300),       # cakupan 30 % -> dibuang
    rb("A|SATU", "2024-12-20", 25.0, 100, 140),      # Desember: hanya 1 sampel -> pembanding median semua (10 %) -> banjir
    rb("A|DUA", "2021-01-20", 20.0, 100, 150),       # bulan dgn 1 sampel -> median semua; banjir 1 kali -> pakai sekitar
    rb("A|DUA", "2021-08-10", 0.0, 100, 10),
    rb("A|JAUH", "2021-01-20", 0.0, 100, 200),
]
hs = riwayat.ringkas(baris, lahan, gj, R, sekarang=dt.datetime(2026, 12, 6))
s1 = hs["kecamatan"]["A|SATU"]
cek("G6 artefak & cakupan rendah dibuang", s1["n_lintasan"], 12)
cek("G7 banjir = di atas kebiasaan bulan + ada hujan", s1["n_banjir"], 3)
cek("G8 kemarau tanpa hujan dicatat terpisah", s1["n_anomali_kering"], 1)
cek("G9 hujan 7 hari saat mulai (p25/min/median)", (s1["hujan7_p25"], s1["hujan7_min"], s1["hujan7_median"]), (115.0, 90, 140))
cek("G10 kejadian terbaru dulu + anomali", [(e[0], e[3]) for e in s1["kejadian"]], [("2024-12-20", 0.15), ("2021-01-20", 0.2), ("2021-01-08", 0.08)])
cek("G11 tabel peluang >=150 mm", [r for r in s1["tabel"] if r[0] == 150][0], [150, 1, 1])
d2 = hs["kecamatan"]["A|DUA"]
cek("G12 sedikit kejadian -> gabung tetangga", (d2["sumber"], d2["sekitar"]["kecamatan"], d2["sekitar"]["n_banjir"]), ("sekitar", ["SATU"], 4))
cek("G13 kecamatan jauh tidak digabung; ambang None bukan 0",
    (hs["kecamatan"]["A|JAUH"]["sumber"], hs["kecamatan"]["A|JAUH"]["n_banjir"], hs["kecamatan"]["A|JAUH"]["hujan7_p25"]), ("kecamatan", 0, None))

kv = {r[0]: r for r in s1["kurva"]}
cek("G14 kurva riwayat: hujan 7 hari >= 100 mm (3 pemotretan)", kv[100], [100, 3, 0.25, 0.29, 0.15, 0.19])
cek("G15 kurva: baris tanpa pemotretan -> None, bukan 0", kv[300], [300, 0, None, None, None, None])
cek("G16 kurva ikut dihitung untuk gabungan sekitar", "kurva" in d2["sekitar"], True)

# ---- verifikasi.py: pos "ambang dalam verifikasi — cek lapangan" (cermin bb_core.js, 24 Des 2026)
import verifikasi as VF  # noqa: E402
rw1 = {"sumber": "kecamatan", "n_banjir": 3, "tabel": [[50, 10, 1], [100, 6, 3], [150, 2, 2]]}
cek("V1 tingkat riwayat dari peluang (baris >= 3 pemotretan)", [VF.level_riwayat(rw1, 60), VF.level_riwayat(rw1, 120), VF.level_riwayat(rw1, 200)], [0, 2, 2])
cek("V2 di bawah baris terkecil -> 0; tanpa hujan -> None", [VF.level_riwayat(rw1, 20), VF.level_riwayat(rw1, None), VF.level_riwayat(None, 50)], [0, None, None])
tt = [{"uid": 37, "nama": "S. Riam Kanan", "lat": -3.41, "lon": 114.92, "tmaW": 5.0, "tmaS": 5.5, "tmaA": 5.75},
      {"uid": 28, "nama": "S. Martapura", "lat": -3.30, "lon": 114.77, "tmaW": 9.0, "tmaS": 9.3, "tmaA": 9.5}]
kk = [{"kab": "BANJAR", "kec": "KARANG INTAN", "lat": -3.43, "lon": 114.95}, {"kab": "BANJAR", "kec": "JAUH", "lat": -2.0, "lon": 116.0}]
rr = {"kecamatan": {"BANJAR|KARANG INTAN": rw1}}
dd = {"kecamatan": [{"kab": "BANJAR", "kec": "KARANG INTAN", "rain72_mm": 20.0, "rain_fcst72_mm": 40.0}]}
v = VF.pos_diragukan(tt, {"pos": [{"uid": 37, "tma": 6.1}, {"uid": 28, "tma": 2.6}]}, rr, dd, kk)
cek("V3 Awas menurut ambang vs riwayat Normal -> diragukan", (list(v), v["37"]["level_tma"], v["37"]["kecamatan"]), (["37"], 3, [["BANJAR", "KARANG INTAN", 0]]))
v2 = VF.pos_diragukan(tt, {"pos": [{"uid": 37, "tma": 5.1}]}, rr, dd, kk)
cek("V4 selisih satu tingkat -> tidak diragukan", v2, {})
cek("V5 tanpa riwayat/hujan -> tidak diragukan (tidak diketahui bukan bukti)", VF.pos_diragukan(tt, {"pos": [{"uid": 37, "tma": 6.1}]}, None, None, kk), {})

print("\n%d lulus, %d gagal" % (lulus, gagal))
sys.exit(1 if gagal else 0)

