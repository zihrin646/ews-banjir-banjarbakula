#!/usr/bin/env python3
"""Rakit halaman EWS Banjir Kalimantan Selatan dari fragmen di frag/ + data/ (pola sama dengan
tools/build_terpadu.py: jangan sunting HTML hasil rakitan, sunting fragmennya).

  python build_bb.py            -> ews_banjarbakula_uji.html (CRLF, siap di-diff di Windows)
  python build_bb.py --leaflet-lokal leaflet/   -> pakai salinan Leaflet lokal (uji/offline)
"""
import argparse
import json
from pathlib import Path

AKAR = Path(__file__).resolve().parent
F = AKAR / "frag"


def baca(p):
    return (AKAR / p).read_text(encoding="utf-8")


TANPA_TANAM = False


def opsional(p, teks=False):
    """Tanam berkas data bila ada (agar jalan di file://); null bila tidak ada."""
    f = AKAR / p
    if TANPA_TANAM or not f.exists():
        return "null"
    isi = f.read_text(encoding="utf-8")
    return json.dumps(isi) if teks else isi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keluar", default="ews_banjarbakula_uji.html")
    ap.add_argument("--leaflet-lokal", default=None)
    ap.add_argument("--tanpa-tanam", action="store_true", help="jangan tanam data (uji dengan data dari server)")
    ap.add_argument("--api-base", default="", help="alamat situs statis (GitHub Pages) berisi api/…")
    a = ap.parse_args()
    global TANPA_TANAM
    TANPA_TANAM = a.tanpa_tanam

    if a.leaflet_lokal:
        css = f'<link rel="stylesheet" href="{a.leaflet_lokal}leaflet.css">'
        js = f'<script src="{a.leaflet_lokal}leaflet.js"></script>'
    else:
        css = '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">'
        js = '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>'

    data = (
        "/* === BB-DATA:BEGIN === dibangkitkan build_bb.py dari data/ */\n"
        f"const BB_DESA={baca('data/desa_kalsel.min.geojson')};\n"
        f"const BB_KEC={baca('data/kecamatan_kalsel.json')};\n"
        f"const BB_KEC_GARIS={baca('data/kecamatan_garis.min.geojson')};\n"
        f"const BB_AWLR_TERTANAM={opsional('data/awlr_titik.json')};\n"
        f"const BB_ZONA_TERTANAM={opsional('data/zona_desa_banjarbakula.csv', teks=True)};\n"
        f"const BB_RISIKO_TERTANAM={opsional('data/risiko_banjir_banjarbakula.csv', teks=True)};\n"
        "/* === BB-DATA:END === */"
    )
    html = f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EWS Banjir — Kalimantan Selatan</title>
{css}
<style>
html,body{{margin:0;height:100%}}
{(F / 'bb.css').read_text(encoding='utf-8')}
</style></head><body>
{(F / 'bb_panel.html').read_text(encoding='utf-8')}
{js}
<script>window.EWS_API = {json.dumps(a.api_base)};</script>
<script>
{data}
{(F / 'bb_core.js').read_text(encoding='utf-8')}
{(F / 'bb_ui.js').read_text(encoding='utf-8')}
</script></body></html>
"""
    out = AKAR / a.keluar
    out.write_bytes(html.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    print(f"{out.name}: {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
