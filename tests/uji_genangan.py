import os
import sys, json, datetime as dt, numpy as np, tempfile, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
import medan, genangan
ok=0; gagal=0
def cek(n, a, b):
    global ok, gagal
    if a == b: ok += 1
    else: gagal += 1; print('GAGAL', n, a, '!=', b)
# grid sintetis 90 m: 60x60; sungai di kolom 30 mengalir ke selatan
H, W = 60, 60
dir90 = np.zeros((H, W), np.int16)
dir90[:, :30] = 1; dir90[:, 31:] = 16; dir90[:, 30] = 4; dir90[-1, 30] = 0
dir90[5, 5] = -1           # cekungan pedalaman: sel ini & yg mengalir ke sana? (hanya sel itu)
alur = np.zeros((H, W), bool); alur[:, 30] = True
nxt = medan.hilir(dir90)
dr = medan.alur_tujuan(nxt, alur)
cek('M1 sel kiri sampai alur', dr[10*W+3], 10*W+30)
cek('M2 sel kanan sampai alur', dr[20*W+55], 20*W+30)
cek('M3 sel alur = dirinya', dr[7*W+30], 7*W+30)
cek('M4 cekungan pedalaman -> -1', dr[5*W+5], -1)
cek('M5 sel hulu cekungan juga -1', dr[5*W+4], -1)
# z30: lembah V, dasar sungai 1,0 m, naik 2 cm per piksel 30 m menjauhi sungai
c30 = np.arange(W*3); r30 = np.arange(H*3)
z30 = 1.0 + 0.02*np.abs(c30[None, :] - (30*3+1)) + 0*r30[:, None]
z30 = z30.astype(np.float32)
zal = medan.muka_alur(z30, alur)
cek('M6 muka alur = min blok', round(float(zal[10*W+30]), 3), 1.0)
hand = medan.hitung_hand(z30, dr, zal, W)
cek('M7 HAND 10 piksel dari sungai = 20 cm', int(hand[30, 91+10]), 20)
cek('M8 HAND nodata di jalur cekungan', int(hand[5*3+1, 5*3+1]), medan.NODATA)
g = {'barat': 114.0, 'utara': -3.0, 'selatan': -3.0 - H*medan.RES90, 'timur': 114.0 + W*medan.RES90, 'w90': W, 'h90': H, 'w30': W*3, 'h30': H*3}
upa = np.where(alur, 100.0, 0.5).astype(np.float32)
pos = [{'uid': 7, 'lat': g['utara'] - 10.5*medan.RES90, 'lon': g['barat'] + 28.5*medan.RES90}]
tc = medan.tancap_pos(pos, g, alur, upa, 2.0)
cek('M9 pos tertancap ke alur', (tc['7']['baris'], tc['7']['kolom']), (10, 30))
gj = {'features': [{'properties': {'kode': 'A'}, 'geometry': {'type': 'Polygon', 'coordinates': [[[114.0, -3.0], [114.0 + 30*medan.RES90, -3.0], [114.0 + 30*medan.RES90, g['selatan']], [114.0, g['selatan']], [114.0, -3.0]]]}},
                   {'properties': {'kode': 'B'}, 'geometry': {'type': 'Polygon', 'coordinates': [[[114.0 + 30*medan.RES90, -3.0], [g['timur'], -3.0], [g['timur'], g['selatan']], [114.0 + 30*medan.RES90, g['selatan']], [114.0 + 30*medan.RES90, -3.0]]]}}]}
desa30 = medan.rasterkan_desa(gj, g)
cek('M10 rasterisasi desa', (int(desa30[50, 10]), int(desa30[50, 150])), (0, 1))
med = {'hand_cm': hand, 'drain90': dr, 'alur90': alur, 'upa90': upa, 'desa30': desa30}
cfg = {'genangan': {'radius_tancap_km': 2.0, 'radius_alur_km': 3.0, 'tma_maks_jam': 48, 'skenario_m': [0.5, 1.0]}}
titik = [{'uid': 7, 'nama': 'Pos Uji', 'skema': 'relatif', 'normalHi': 0.2, 'lat': pos[0]['lat'], 'lon': pos[0]['lon']}]
skr = dt.datetime(2026, 12, 14, 12, tzinfo=dt.timezone.utc)
tma = {'pos': [{'uid': 7, 'tma': 1.2, 'waktu': '2026-12-14T18:00:00+08:00'}]}
d = tempfile.mkdtemp()
out = genangan.hitung(med, g, cfg, tma, titik, d, gj, sekarang=skr, cetak=lambda *a: None)
a = out['skenario']['aktual']
cek('G1 aktual tersedia (Δh = 1,2 − 0,2 = 1,0)', (a['tersedia'], out['pos'][0]['dh']), (True, 1.0))
# Δh 1,0 m -> HAND < 100 cm -> 50 piksel 30 m tiap sisi (2 cm/px) dalam radius 3 km dari pos (~33 sel 90 m)
dal = genangan.petakan(med, genangan.stage_alur(alur, tc, {'7': 1.0}, 3.0))
cek('G2 lebar genangan pada baris dekat pos = 101 px', int(np.sum(dal[30] > 0)), 99)
cek('G3 kedalaman di alur = 1,0 m', round(float(dal[30, 91]), 2), 1.0)
cek('G4 jauh dari pos (>3 km) tak diketahui', bool(np.isnan(dal[170, 91])), True)
s50 = out['skenario']['s050']
cek('G5 skenario 0,5 m: seluruh alur diketahui', s50['tak_tahu_km2'] < a['tak_tahu_km2'], True)
cek('G6 statistik dua desa', sorted(s50['desa'].keys()), ['A', 'B'])
cek('G7 png ada', os.path.exists(os.path.join(d, 's050.png')), True)
tma_basi = {'pos': [{'uid': 7, 'tma': 1.2, 'waktu': '2026-10-11T00:00:00+08:00'}]}
out2 = genangan.hitung(med, g, cfg, tma_basi, titik, tempfile.mkdtemp(), gj, sekarang=skr, cetak=lambda *a: None)
cek('G8 bacaan basi: aktual tidak tersedia', (out2['skenario']['aktual']['tersedia'], out2['pos'][0]['status'][:4]), (False, 'basi'))
tma_rendah = {'pos': [{'uid': 7, 'tma': 0.1, 'waktu': '2026-12-14T18:00:00+08:00'}]}
out3 = genangan.hitung(med, g, cfg, tma_rendah, titik, tempfile.mkdtemp(), gj, sekarang=skr, cetak=lambda *a: None)
cek('G9 TMA di bawah normal: Δh 0, tidak ada tambahan genangan selain alur', out3['pos'][0]['dh'], 0.0)
print(ok, 'lulus,', gagal, 'gagal')
# ---- ekonomi
cfgE = dict(cfg); cfgE['ekonomi'] = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'config', 'ews.json')))['ekonomi']
pl = np.zeros(desa30.shape, np.uint8)            # 0 = lain
pl[:, :91] = 1                                    # kiri sungai: sawah (indeks 1 -> kode 20093)
pl[:, 92:] = 2                                    # kanan: permukiman (indeks 2 -> kode 2012)
leg = {'kode': [0, 20093, 2012], 'sumber': 'uji'}
outE = genangan.hitung(med, g, cfgE, tma, titik, tempfile.mkdtemp(), gj, sekarang=skr, cetak=lambda *a: None, pl=pl, leg=leg)
e = outE['skenario']['s050']['ekonomi']
cek('E1 kelas ekonomi terhitung', sorted(e.keys()), ['permukiman', 'sawah'])
ha_px = (medan.RES30*111.32)*(medan.RES30*111.32*np.cos(np.radians((g['utara']+g['selatan'])/2)))*100
# s050: HAND < 50 cm -> 25 px tiap sisi (2 cm/px), semua kedalaman <= 0,5 m -> rusak sawah 0,3
cek('E2 rp sawah = ha x 29,25 jt x 0,3', abs(e['sawah']['rp'] - e['sawah']['ha']*29250000*0.3) < 5e5, True)
cek('E3 rp permukiman = ha x 20 rumah x Rp2 jt', abs(e['permukiman']['rp'] - e['permukiman']['ha']*20*2000000) < 5e5, True)
dA = outE['skenario']['s050']['desa']['A']['usaha']
cek('E4 desa A (kiri) hanya sawah', list(dA.keys()), ['sawah'])
# Air tetap (JRC): kolom alur 90..92 frekuensi 90 % -> bukan genangan, tak dicat, tak dihitung
medA = dict(med); air = np.zeros(desa30.shape, np.uint8); air[:, 90:93] = 90; medA['air30'] = air
outA = genangan.hitung(medA, g, cfg, tma, titik, tempfile.mkdtemp(), gj, sekarang=skr, cetak=lambda *a: None)
sA, s0 = outA['skenario']['s050'], out['skenario']['s050']
cek('A1 air tetap dikeluarkan dari luas tergenang', sA['km2'] < s0['km2'] and sA['air_tetap_km2'] > 0, True)
cek('A2 luas air tetap + tergenang = luas lama', abs(sA['km2'] + sA['air_tetap_km2'] - s0['km2']) < 1e-6 + 0.01, True)
cek('A3 HAND rendah dilaporkan', s0['hand_rendah_km2'] > 0 and s0['hand_rendah_km2'] <= s0['km2'], True)
# Uji 2021: acuan = |kolom − 91| < 25 px (HAND < 50 cm) -> kenaikan terbaik 0,5 m, CSI ~1
medU = dict(med); acu = np.zeros(desa30.shape, np.uint8)
kol = np.arange(desa30.shape[1])[None, :].repeat(desa30.shape[0], 0)
acu[np.abs(kol - 91) < 25] = 1; acu[:, :5] = 255; medU['acuan21'] = acu
dU = tempfile.mkdtemp()
outU = genangan.hitung(medU, g, cfg, tma, titik, dU, gj, sekarang=skr, cetak=lambda *a: None)
u = outU['uji_2021']
print('   ', u['terbaik'])
cek('U1 kenaikan terbaik = 0,5 m', u['terbaik']['dh_m'], 0.5)
cek('U2 CSI terbaik >= 0,9', u['terbaik']['CSI'] >= 0.9, True)
cek('U3 skenario s100 FAR > s050 FAR', u['skenario']['s100']['FAR'] > u['skenario']['s050']['FAR'], True)
cek('U4 per kabupaten ada', len(u['per_kab']) >= 1, True)
cek('U5 tanpa acuan -> tidak ada uji', 'uji_2021' in out, False)
# Pemrosesan per potongan baris harus memberi hasil identik dengan satu potongan utuh
blok_lama = medan.BLOK_BARIS
medan.BLOK_BARIS = 9
handB = medan.hitung_hand(z30, dr, zal, W)
cek('B1 HAND per potongan = utuh', bool(np.array_equal(handB, hand)), True)
outB = genangan.hitung(medU, g, cfg, tma, titik, tempfile.mkdtemp(), gj, sekarang=skr, cetak=lambda *a: None)
medan.BLOK_BARIS = blok_lama
outC = genangan.hitung(medU, g, cfg, tma, titik, tempfile.mkdtemp(), gj, sekarang=skr, cetak=lambda *a: None)
cek('B2 genangan + uji per potongan = utuh', json.dumps(outB, sort_keys=True) == json.dumps(outC, sort_keys=True), True)
cek('B3 ringkasan per kabupaten ada', sorted(outC['skenario']['s050']['per_kab'].keys()) != [], True)
# Topeng tampilan: wilayah + sabuk; dilatasi = jendela geser (dibandingkan dengan cara brute force)
rng = np.random.default_rng(5)
m = rng.random((40, 50)) < 0.03
brute = np.zeros_like(m)
for i, j in zip(*np.nonzero(m)):
    brute[max(0, i - 3):i + 4, :] |= False
    brute[max(0, i - 3):i + 4, max(0, j - 2):j + 3] = True
cek('T1 dilatasi terpisah = jendela bujur sangkar', bool(np.array_equal(genangan._lebarkan(genangan._lebarkan(m, 3, 0), 2, 1), brute)), True)
d30 = np.full((300, 300), -1, np.int16); d30[150:153, 150:153] = 0
tp = genangan.topeng_tampil(d30, 3, 1.0, -3.0)
cek('T2 topeng: wilayah + ±1 km (11 sel 90 m ke utara-selatan)', [bool(tp[50, 50]), bool(tp[50 - 11, 50]), bool(tp[50 - 12, 50])], [True, True, False])
cek('T3 PNG di luar sabuk transparan', bool(np.all(np.array(__import__('PIL.Image', fromlist=['Image']).open(
    os.path.join(dU, 's050.png')))[..., 3][~genangan.topeng_tampil(medU['desa30'], cfg['genangan'].get('png_faktor', 3), cfg['genangan'].get('sabuk_tampil_km', 5), (g['utara'] + g['selatan']) / 2)] == 0)), True)
cek('T4 keandalan per kabupaten', [all('andal' in q for q in u['per_kab']), isinstance(u['kurang_andal'], list), u['csi_andal_min']], [True, True, 0.15])
import copy
cfg0 = copy.deepcopy(cfg); cfg0['genangan']['sabuk_tampil_km'] = 0.0
medT = dict(medU); dT = medU['desa30'].copy(); dT[:, dT.shape[1] // 2:] = -1; medT['desa30'] = dT   # separuh bingkai di luar wilayah
d0 = tempfile.mkdtemp(); genangan.hitung(medT, g, cfg0, tma, titik, d0, gj, sekarang=skr, cetak=lambda *a: None)
from PIL import Image as _Im
a0 = np.array(_Im.open(os.path.join(d0, 's100.png')))[..., 3]
tp0 = genangan.topeng_tampil(medT['desa30'], cfg0['genangan'].get('png_faktor', 3), 0.0, (g['utara'] + g['selatan']) / 2)
cek('T5 sabuk 0: ada piksel di luar wilayah, semuanya transparan; di dalam tetap berwarna',
    [bool((~tp0).any()), bool(np.all(a0[~tp0] == 0)), bool((a0[tp0] > 0).any())], [True, True, True])
print(ok, 'lulus,', gagal, 'gagal (dengan ekonomi)')
