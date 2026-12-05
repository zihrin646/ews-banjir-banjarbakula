/****************************************************************************
 * ZONA RAWAN GENANGAN HAND + GFI PER DESA/KELURAHAN — UJI BANJARBAKULA
 * Google Earth Engine (Code Editor, JavaScript)
 *
 * Keluaran: data/zona_desa_banjarbakula.csv (Google Drive), satu baris per
 * desa (592 desa/kelurahan, 47 kecamatan, Permen ATR/BPN 7/2025 Pasal 3),
 * dibaca modul EWS Banjarbakula (ews_banjarbakula_uji.html).
 *
 * Zona BERJENJANG (kumulatif), mengikuti aturan pemicu modul Prediksi:
 *   Z1  HAND < 2 m  atau air musiman JRC        aktif bila TMA >= Waspada | hujan72 >= 100 mm
 *   Z2  HAND < 5 m                               aktif bila TMA >= Siaga   | hujan72 >= 200 mm
 *   Z3  HAND < 10 m                              aktif bila TMA >= Awas    | hujan72 >= 300 mm
 *   Semua zona dibatasi lereng < 5° dan bukan air permanen.
 *
 * GFI (Geomorphic Flood Index): GFI = ln(hr / H)
 *   H  = beda tinggi ke alur terdekat (HAND MERIT, m)
 *   hr = a · A^n, A = luas tangkapan alur terdekat, didekati focal_max 'upa'
 *        MERIT radius 2 km (GEE tidak punya penelusuran arah aliran).
 *   a = 0,01 · n = 0,30 — SAMAKAN dengan gee_validasi_banjir2021.js
 *   (termasuk satuan A: km² atau m², lihat SATUAN_A).
 *   PENDEKATAN, bukan GFI baku. Versi rigoros: WhiteboxTools/TauDEM.
 *
 * Ambang GFI BELUM TERKALIBRASI (validasi 2021: optimum di tepi sapuan,
 * harus dijalankan ulang dengan rentang [-9…2]). Sementara itu ambang GFI
 * per jenjang DIPADANKAN LUASNYA dengan zona HAND se-Banjarbakula
 * (persentil), sehingga perbandingan HAND vs GFI adalah perbandingan
 * POLA pada luas yang sama — bukan klaim GFI lebih/kurang akurat.
 * Bila ambang terkalibrasi sudah ada, isi GFI_AMBANG_MANUAL.
 *
 * Katalog diperiksa: 2026-12-03 (MERIT/Hydro/v1_0_1, JRC/GSW1_4,
 * JRC/GHSL/P2023A/GHS_POP).
 ****************************************************************************/

// ---------------- PARAMETER ----------------
var ASSET_DESA = 'projects/GANTI-PROJECT/assets/banjarbakula_desa';   // <-- GANTI
var HAND_KELAS = [2, 5, 10];        // m, batas atas Z1, Z2, Z3
var LERENG_MAKS = 5;                // derajat
var GSW_PERMANEN = 50;              // % occurrence -> air permanen (dikeluarkan)
var GSW_MUSIMAN = 1;                // bulan seasonality >= ini -> air musiman (masuk Z1)
var GFI_A = 0.01, GFI_N = 0.30;
var SATUAN_A = 'km2';               // 'km2' (upa MERIT apa adanya) atau 'm2'
var RADIUS_ALUR_M = 2000;
var GFI_AMBANG_MANUAL = null;       // mis. [-0.5, -1.5, -2.5] setelah kalibrasi
var SKALA = 90;                     // m, resolusi HAND MERIT (komponen paling kasar)
// -------------------------------------------

var desa = ee.FeatureCollection(ASSET_DESA);
var aoi = desa.geometry().bounds().buffer(5000);
Map.centerObject(desa, 9);

var merit = ee.Image('MERIT/Hydro/v1_0_1');
var hand = merit.select('hnd');
var upa = merit.select('upa');                            // km²
var lereng = ee.Terrain.slope(merit.select('elv'));
var gsw = ee.Image('JRC/GSW1_4/GlobalSurfaceWater');
var permanen = gsw.select('occurrence').unmask(0).gte(GSW_PERMANEN);
var musiman = gsw.select('seasonality').unmask(0).gte(GSW_MUSIMAN).and(permanen.not());
var pop = ee.Image('JRC/GHSL/P2023A/GHS_POP/2020').select('population_count');

// Domain penilaian: lahan landai bukan air permanen.
var domain = permanen.not().and(lereng.lt(LERENG_MAKS));

// ---- HAND kumulatif
var zH1 = hand.lt(HAND_KELAS[0]).or(musiman).and(domain);
var zH2 = hand.lt(HAND_KELAS[1]).or(zH1).and(domain);
var zH3 = hand.lt(HAND_KELAS[2]).or(zH2).and(domain);

// ---- GFI
var A = upa.focalMax({radius: RADIUS_ALUR_M, units: 'meters'});
if (SATUAN_A === 'm2') { A = A.multiply(1e6); }
var hr = A.pow(GFI_N).multiply(GFI_A);
var H = hand.max(0.05);                                   // sama dengan gee_validasi_banjir2021.js
var gfi = hr.divide(H).log().rename('gfi');

// Ambang GFI: manual (terkalibrasi) atau padanan luas dengan HAND.
var luasHAND = ee.Image.cat(zH1, zH2, zH3, domain).rename(['z1', 'z2', 'z3', 'dom'])
  .multiply(ee.Image.pixelArea())
  .reduceRegion({reducer: ee.Reducer.sum(), geometry: desa.geometry(), scale: SKALA,
                 maxPixels: 1e10, tileScale: 4});
function persentilGfi(fraksi) {
  // ambang g sehingga luas {GFI >= g} di domain = fraksi luas domain
  var p = ee.Number(100).subtract(ee.Number(fraksi).multiply(100)).max(0).min(100);
  return ee.Number(gfi.updateMask(domain).reduceRegion({
    reducer: ee.Reducer.percentile([p]).setOutputs(['g']),
    geometry: desa.geometry(), scale: SKALA, maxPixels: 1e10, tileScale: 4
  }).get('g'));
}
var dom = ee.Number(luasHAND.get('dom'));
var gAmbang = GFI_AMBANG_MANUAL ? ee.List(GFI_AMBANG_MANUAL) : ee.List([
  persentilGfi(ee.Number(luasHAND.get('z1')).divide(dom)),
  persentilGfi(ee.Number(luasHAND.get('z2')).divide(dom)),
  persentilGfi(ee.Number(luasHAND.get('z3')).divide(dom))
]);
print('Ambang GFI dipakai (Z1, Z2, Z3):', gAmbang,
      GFI_AMBANG_MANUAL ? '(manual/terkalibrasi)' : '(padanan luas HAND — BELUM terkalibrasi)');

var zG1 = gfi.gte(ee.Number(gAmbang.get(0))).and(domain);
var zG2 = gfi.gte(ee.Number(gAmbang.get(1))).or(zG1).and(domain);
var zG3 = gfi.gte(ee.Number(gAmbang.get(2))).or(zG2).and(domain);

// ---- Kesepakatan (kedua metode menandai)
var zS1 = zH1.and(zG1), zS2 = zH2.and(zG2), zS3 = zH3.and(zG3);

var nama = ['h1', 'h2', 'h3', 'g1', 'g2', 'g3', 's1', 's2', 's3'];
var zona = ee.Image.cat(zH1, zH2, zH3, zG1, zG2, zG3, zS1, zS2, zS3).rename(nama).unmask(0);

// ---- Luas (km²) per desa
var luas = zona.addBands(domain.rename('dom').unmask(0))
  .multiply(ee.Image.pixelArea()).divide(1e6)
  .reduceRegions({collection: desa, reducer: ee.Reducer.sum(), scale: SKALA, tileScale: 8});

// ---- Penduduk GHSL di tiap zona (grid 100 m) — untuk taksiran terdampak
var zonaFrac = zona.reproject({crs: 'EPSG:32750', scale: SKALA})
  .reduceResolution({reducer: ee.Reducer.mean(), maxPixels: 1024})
  .reproject(pop.projection());
var popZona = zonaFrac.multiply(pop)
  .rename(nama.map(function (n) { return 'pop_' + n; }))
  .addBands(pop.rename('pop_ghsl'));
var hasil = popZona.reduceRegions({collection: luas, reducer: ee.Reducer.sum(),
  crs: pop.projection().crs(), scale: 100, tileScale: 8});

var keluar = hasil.map(function (f) {
  return f.set({
    km2_lahan: f.get('dom'),
    km2_h1: f.get('h1'), km2_h2: f.get('h2'), km2_h3: f.get('h3'),
    km2_g1: f.get('g1'), km2_g2: f.get('g2'), km2_g3: f.get('g3'),
    km2_s1: f.get('s1'), km2_s2: f.get('s2'), km2_s3: f.get('s3'),
    gfi_ambang: gAmbang.join(';'),
    gfi_status: GFI_AMBANG_MANUAL ? 'terkalibrasi' : 'padanan_luas_HAND',
    dibuat_utc: ee.Date(Date.now()).format('YYYY-MM-dd HH:mm')
  }).setGeometry(null);
});

// ---- Pratinjau
Map.addLayer(zH3.selfMask(), {palette: ['#c6dbef']}, 'HAND Z3 (<10 m)', false);
Map.addLayer(zH2.selfMask(), {palette: ['#6baed6']}, 'HAND Z2 (<5 m)', false);
Map.addLayer(zH1.selfMask(), {palette: ['#08519c']}, 'HAND Z1 (<2 m)');
Map.addLayer(zG1.selfMask(), {palette: ['#d94801']}, 'GFI Z1', false);
Map.addLayer(zS1.selfMask(), {palette: ['#54278f']}, 'Sepakat Z1', false);
Map.addLayer(desa.style({color: '444444', fillColor: '00000000', width: 0.5}), {}, 'Desa');
print('Contoh', keluar.limit(3));

var kolom = ['kode', 'desa', 'kec', 'kab', 'km2_lahan',
  'km2_h1', 'km2_h2', 'km2_h3', 'km2_g1', 'km2_g2', 'km2_g3', 'km2_s1', 'km2_s2', 'km2_s3',
  'pop_ghsl', 'pop_h1', 'pop_h2', 'pop_h3', 'pop_g1', 'pop_g2', 'pop_g3', 'pop_s1', 'pop_s2', 'pop_s3',
  'gfi_ambang', 'gfi_status', 'dibuat_utc'];
Export.table.toDrive({collection: keluar, description: 'zona_desa_banjarbakula',
  fileFormat: 'CSV', selectors: kolom});
