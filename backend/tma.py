# -*- coding: utf-8 -*-
"""
tma.py — TMA AWLR resmi dari CSV yang diunggah operator ke folder data/tma/.

Format sama dengan input_TMA_*.csv dashboard EWS utama:
    # Tanggal: 2026-10-11          (baris komentar; tanggal juga dibaca dari nama berkas)
    ID,Nama Pos,TMA,Waktu
    1,Bendung Karang Intan,-0.92,07:00
TMA dalam meter (koma desimal boleh, akhiran "cm" dikonversi). Waktu boleh
jam saja (tanggal dari berkas), tanggal+jam, atau kosong (jam tidak diketahui).
Pos dicocokkan lewat ID (= uid awlr_titik.json), lalu nama.

Tidak butuh Earth Engine — berjalan beberapa detik setiap kali operator
mengunggah berkas (push ke data/tma/).
"""
import csv
import datetime as dt
import glob
import io
import json
import os
import re

from ee_umum import HERE, ROOT

WITA = dt.timezone(dt.timedelta(hours=8))
SIMPAN_HARI = 90


def norm(s):
    s = re.sub(r"\(.*?\)", " ", str(s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def norm_alt(s):
    return re.sub(r"^(sungai|s|bendungan|bendung|embung|kanalbanjir|longstorage)", "", norm(s))


def angka(s):
    """'3,20' -> 3.2 · '35 cm' -> 0.35 · '' / '-' / 'NA' -> None (bukan 0)."""
    t = str(s if s is not None else "").strip().lower()
    if t in ("", "-", "na", "n/a", "nan"):
        return None
    cm = bool(re.search(r"cm\s*$", t))
    t = re.sub(r"\s*(cm|m)\s*$", "", t).replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return v / 100 if cm else v


def tanggal_berkas(nama, teks):
    m = re.search(r"Tanggal:\s*(\d{4}-\d{2}-\d{2})", teks) or re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(nama))
    return dt.date.fromisoformat(m.group(1)) if m else None


def waktu_baca(teks_waktu, tgl):
    """-> (datetime WITA, jam_diketahui)."""
    s = str(teks_waktu or "").strip()
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[ T]+(\d{1,2})[:.](\d{2}))?", s)
    if m:
        jam = m.group(4) is not None
        return dt.datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 0), int(m[5] or 0), tzinfo=WITA), jam
    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?:[ T]+(\d{1,2})[:.](\d{2}))?", s)
    if m:       # konvensi Indonesia: hari dulu
        d, b = int(m[1]), int(m[2])
        if d <= 12 < b:
            d, b = b, d
        jam = m.group(4) is not None
        return dt.datetime(int(m[3]), b, d, int(m[4] or 0), int(m[5] or 0), tzinfo=WITA), jam
    m = re.match(r"^(\d{1,2})[:.](\d{2})$", s)
    if m and tgl:
        return dt.datetime(tgl.year, tgl.month, tgl.day, int(m[1]), int(m[2]), tzinfo=WITA), True
    if tgl:
        return dt.datetime(tgl.year, tgl.month, tgl.day, tzinfo=WITA), False
    return None, False


def baca_berkas(path, titik):
    teks = open(path, encoding="utf-8-sig").read()
    tgl = tanggal_berkas(path, teks)
    baris = [l for l in teks.splitlines() if l.strip() and not re.match(r'^\s*"?#', l)]
    hasil, pesan = [], []
    if not baris:
        return hasil, ["%s: kosong" % os.path.basename(path)]
    sep = ";" if baris[0].count(";") > baris[0].count(",") else ","
    rd = csv.DictReader(io.StringIO("\n".join(baris)), delimiter=sep)
    kol = {k.lower().strip(): k for k in (rd.fieldnames or [])}
    k_id, k_nama = kol.get("id") or kol.get("uid"), kol.get("nama pos") or kol.get("nama")
    k_tma, k_wkt = kol.get("tma"), kol.get("waktu")
    if not k_tma:
        return hasil, ["%s: kolom TMA tidak ada" % os.path.basename(path)]
    per_uid = {str(p["uid"]): p for p in titik}
    per_nama = {}
    for p in titik:
        for k in {norm(p["nama"]), norm(p.get("namaAsli")), norm_alt(p["nama"])}:
            if k:
                per_nama.setdefault(k, p)
    for r in rd:
        v = angka(r.get(k_tma))
        if v is None:
            continue
        p = per_uid.get(str(r.get(k_id, "")).strip()) if k_id else None
        nama = (r.get(k_nama) or "").strip() if k_nama else ""
        if p is None and nama:
            p = per_nama.get(norm(nama)) or per_nama.get(norm_alt(nama))
        if p is None:
            pesan.append("%s: pos '%s' tidak dikenal" % (os.path.basename(path), nama or r.get(k_id)))
            continue
        w, jam = waktu_baca(r.get(k_wkt) if k_wkt else "", tgl)
        if w is None:
            pesan.append("%s: %s tanpa tanggal, dilewati" % (os.path.basename(path), p["nama"]))
            continue
        hasil.append({"uid": p["uid"], "nama": p["nama"], "tma": v, "waktu": w, "jam_diketahui": jam,
                      "berkas": os.path.basename(path)})
    return hasil, pesan


def rakit(folder=None, titik=None, sekarang=None):
    folder = folder or os.path.join(ROOT, "data", "tma")
    titik = titik or json.load(open(os.path.join(HERE, "data", "awlr_titik.json"), encoding="utf-8"))
    sekarang = sekarang or dt.datetime.now(WITA)
    semua, pesan, berkas = [], [], sorted(glob.glob(os.path.join(folder, "*.csv")))
    for p in berkas:
        h, m = baca_berkas(p, titik)
        semua += h
        pesan += m
    batas = sekarang - dt.timedelta(days=SIMPAN_HARI)
    riwayat = {}
    for b in sorted(semua, key=lambda x: x["waktu"]):
        if b["waktu"] < batas:
            continue
        riwayat.setdefault(str(b["uid"]), {})[b["waktu"].isoformat()] = b   # waktu sama: berkas terakhir menang
    pos = []
    for uid, d in riwayat.items():
        t = d[max(d)]
        pos.append({"uid": t["uid"], "nama": t["nama"], "tma": t["tma"], "waktu": t["waktu"].isoformat(),
                    "jam_diketahui": t["jam_diketahui"], "berkas": t["berkas"]})
    pos.sort(key=lambda x: x["uid"])
    return {"generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sumber": "CSV operator di data/tma/ (format input_TMA_*.csv)",
            "berkas": [os.path.basename(b) for b in berkas], "peringatan": pesan, "pos": pos,
            "riwayat": {u: [[w, d[w]["tma"]] for w in sorted(d)] for u, d in riwayat.items()}}
