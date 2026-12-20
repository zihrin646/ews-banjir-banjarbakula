# -*- coding: utf-8 -*-
"""Utilitas bersama: inisialisasi Earth Engine (service account, sama dengan
IndeksKAR), muat konfigurasi dan batas wilayah, serta pengaman "nol bukan netral".
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def muat_konfig():
    with open(os.path.join(ROOT, "config", "ews.json"), encoding="utf-8") as f:
        return json.load(f)


def muat_geojson(nama):
    with open(os.path.join(HERE, "data", nama), encoding="utf-8") as f:
        return json.load(f)


def init_ee():
    """Service account dari env (GitHub secret EE_KEY_JSON -> EE_KEY_FILE)."""
    import ee
    sa = os.environ.get("EE_SERVICE_ACCOUNT")
    key = os.environ.get("EE_KEY_FILE")
    project = os.environ.get("EE_PROJECT", "indekskar")
    if sa and key and os.path.exists(key):
        ee.Initialize(ee.ServiceAccountCredentials(sa, key), project=project)
    else:
        ee.Initialize(project=project)
    return ee


def fc_dari_geojson(ee, gj, kolom):
    """FeatureCollection klien. Batas sudah disederhanakan (desa 40 m,
    kecamatan 80 m; tools/siapkan_wilayah.py) supaya muatan permintaan tetap kecil."""
    return ee.FeatureCollection([
        ee.Feature(ee.Geometry(f["geometry"]), {k: f["properties"][k] for k in kolom})
        for f in gj["features"]])


def per_kab(gj):
    """Pecah FeatureCollection GeoJSON per kabupaten. Statistik per desa se-Kalsel (±2.600
    desa) diminta per kabupaten supaya satu permintaan getInfo tidak melewati batas waktu
    Earth Engine; hasilnya digabung lagi di Python."""
    kel = {}
    for f in gj["features"]:
        kel.setdefault(f["properties"].get("kab", "?"), []).append(f)
    return [(k, {"type": "FeatureCollection", "features": v}) for k, v in sorted(kel.items())]


def gabung_info(daftar):
    """Gabungkan beberapa hasil getInfo FeatureCollection menjadi satu."""
    return {"type": "FeatureCollection", "features": [f for d in daftar for f in d.get("features", [])]}


def angka_atau_none(v, desimal=None):
    """Sisi Python: getInfo() bisa mengembalikan None; biarkan None."""
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if x != x:          # NaN
        return None
    return round(x, desimal) if desimal is not None else x
