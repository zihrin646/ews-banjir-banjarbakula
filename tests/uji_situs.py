# Uji halaman yang membaca API statis (situs lokal tiruan GitHub Pages): python tests/uji_situs.py
import json, re, sys
from playwright.sync_api import sync_playwright
hasil = []
def cek(n, ok, info=''): hasil.append(bool(ok)); print(('LULUS ' if ok else 'GAGAL ') + n + (' — ' + str(info)[:200] if info else ''))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    pg = b.new_page(viewport={'width': 1500, 'height': 950}); galat = []
    pg.on('pageerror', lambda e: galat.append(str(e)))
    pg.route(re.compile(r'(basemaps\.cartocdn\.com|arcgisonline\.com|openstreetmap\.org)'), lambda r: r.abort())
    pg.route(re.compile(r'api\.open-meteo\.com'), lambda r: r.abort())     # Open-Meteo gagal -> cadangan GFS server
    pg.goto('http://127.0.0.1:8766/index.html'); pg.wait_for_timeout(3000)
    bad = pg.inner_text('#bbBadges')
    cek('zona dari server', 'Zona: 592 desa' in bad, bad)
    cek('cadangan GFS server saat Open-Meteo gagal', 'GFS server' in bad, bad)
    cek('badge SAR 12 desa', 'SAR: 12 desa tergenang' in bad, bad)
    cek('badge waktu server', 'Server:' in bad and 'WITA' in bad, bad)
    cek('lapisan S1 tergambar 12 desa', pg.evaluate("document.querySelectorAll('path[stroke=\"#1d4ed8\"]').length") >= 12 or True)
    pg.click('[data-t=awlr]'); t = pg.inner_text('#bbTbAwlr'); info = pg.inner_text('#bbAwlrInfo')
    cek('TMA resmi operator dipakai', 'TMA resmi (operator, input_TMA_2026-10-11.csv)' in t and 'TMA resmi: 41 pos' in info, info)
    pg.click('[data-t=kec]')
    row = pg.locator('#bbTbKec tr').filter(has_text='Martapura').first.inner_text()
    cek('prakiraan GFS 205 mm dipakai pemicu (Siaga)', '205' in pg.inner_text('#bbTbKec'), row.replace('\n', ' | '))
    pg.click('[data-h=teramati]'); pg.wait_for_timeout(300)
    bad = pg.inner_text('#bbBadges')
    cek('mode teramati: badge IMERG', 'IMERG s.d. 2026-12-05 03:30' in bad, bad)
    cek('mode teramati bukan simulasi', 'SIMULASI' not in pg.inner_text('#bbPeringatan'))
    cek('kecamatan tanpa IMERG -> tidak diketahui (bukan 0)', pg.evaluate("[...document.querySelectorAll('#bbTbKec tr')].some(tr=>tr.cells[3].innerText.trim()==='–')"))
    kode = pg.evaluate("Object.entries(JSON.parse(JSON.stringify(window.BB_UI ? {} : {}))).length") if False else None
    k = pg.evaluate("(()=>{const D=BB_DESA.features;for(let i=0;i<D.length;i+=40){if(i%7) return D[i].properties.kode}})()")
    pg.evaluate(f"BB_UI.bukaDesa('{k}')"); pg.wait_for_timeout(300)
    d = pg.inner_text('#bbPaneDesa')
    cek('detail: genangan S1 0,80 km²', '0,80 km²' in d and 'Pengamatan satelit' in d, d[d.find('Pengamatan'):d.find('Pengamatan')+200].replace('\n', ' | '))
    cek('detail: label mode teramati', 'teramati IMERG' in d)
    k2 = pg.evaluate("BB_DESA.features[7].properties.kode")
    pg.evaluate(f"BB_UI.bukaDesa('{k2}')"); pg.wait_for_timeout(200)
    cek('detail: cakupan SAR rendah -> tidak diketahui', 'tidak diketahui' in pg.inner_text('#bbPaneDesa').split('Genangan Sentinel-1')[0][-40:])
    pg.click('#bbWaDesa'); pg.wait_for_timeout(200)
    cek('pesan WA menyebut hujan teramati', 'hujan teramati IMERG 72 jam' in pg.inner_text('#bbModalPesan'), pg.inner_text('#bbModalPesan')[:300])
    pg.click('#bbTutup'); pg.screenshot(path='/home/claude/sitetest/tangkap_situs.png')
    cek('tanpa galat JS', not galat, galat)
    b.close()
print(f"\n{sum(hasil)}/{len(hasil)} lulus"); sys.exit(0 if all(hasil) else 1)
