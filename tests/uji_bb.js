// Uji regresi logika inti modul EWS Banjarbakula. Jalankan: node tests/uji_bb.js
const C = require('../web/frag/bb_core.js');
let lulus = 0, gagal = 0;
function cek(nama, nyata, harap) {
  const ok = JSON.stringify(nyata) === JSON.stringify(harap);
  ok ? lulus++ : gagal++;
  if (!ok) console.log('GAGAL:', nama, '\n  nyata:', JSON.stringify(nyata), '\n  harap:', JSON.stringify(harap));
}
const T = Date.parse('2026-12-03T00:00:00Z');

// A. bbNum & CSV
cek('A1 angka koma', C.bbNum('3,20'), 3.2);
cek('A2 kosong -> null, bukan 0', C.bbNum(''), null);
cek('A3 NaN -> null', C.bbNum('nan'), null);
cek('A4 nol tetap nol', C.bbNum('0'), 0);
let p = C.bbCsvParse('nama,lat,lon\n"Pos A, hulu",-3.3,114.6\nPos B,-3.4,114.7\n');
cek('A5 kutip berkoma', p.data[0].nama, 'Pos A, hulu');
cek('A6 jumlah baris', p.data.length, 2);
p = C.bbCsvParse('nama,tma\nPos A,3,20\n');
cek('A7 koma desimal terdeteksi', p.peringatan.length, 1);
p = C.bbCsvParse('nama;tma\nPos A;3,20\n');
cek('A8 pemisah titik koma', C.bbNum(p.data[0].tma), 3.2);
p = C.bbCsvParse('a,b\r\n1,2\r\n');
cek('A9 CRLF', p.data[0].b, '2');

// B. Pos AWLR
let r = C.bbBacaPos([
  { Nama: 'Sungai Martapura', Lat: -3.4, Lon: 114.85, Waspada: 2, Siaga: 2.5, Awas: 3, TMA: 2.6, waktu: '2026-12-02T20:00:00Z' },
  { nama: 'Tertukar', x: -3.3, y: 114.6, waspada: 1, siaga: 2, awas: 3, tma: 0.5 },
  { nama: 'Tanpa ambang', lat: -3.3, lon: 114.6, tma: 4 },
  { nama: 'Long Storage', lat: -3.0, lon: 114.6, waspada: 3, siaga: 2, awas: 4, tma: 5 },
  { nama: 'Tanpa TMA', lat: -3.3, lon: 114.6, waspada: 1, siaga: 2, awas: 3 }
]);
const [p1, p2, p3, p4, p5] = r.pos;
cek('B1 alias kapital', [p1.nama, p1.tma], ['Sungai Martapura', 2.6]);
cek('B2 level siaga', C.bbLevelPos(p1), 2);
cek('B3 x/y tertukar dibalik, info bukan bendera', [p2.lat, p2.lon, p2.bendera.length, p2.layak], [-3.3, 114.6, 0, true]);
cek('B3b info ringkas', r.info, '1 pos: koordinat X/Y tertukar, dikoreksi otomatis');
cek('B4 normal = 0', C.bbLevelPos(p2), 0);
cek('B5 tanpa ambang -> null (bukan 0)', C.bbLevelPos(p3), null);
cek('B6 non-monotonik ditolak', [p4.layak, C.bbLevelPos(p4)], [false, null]);
cek('B7 tanpa TMA -> null', C.bbLevelPos(p5), null);
cek('B8 catatan hanya masalah', r.catatan.length, 2);
cek('B9 rasio', Math.round(C.bbRasio(p1) * 100) / 100, 0.6);
cek('B10 tepat di ambang = level itu', C.bbLevelPos({ layak: true, tma: 3, waspada: 2, siaga: 2.5, awas: 3 }), 3);

// C. TMA kecamatan: pos terparah, kesegaran
const kec = { kec: 'MARTAPURA', kab: 'BANJAR', lat: -3.41, lon: 114.85 };
const posB = C.bbBacaPos([
  { nama: 'P1', lat: -3.40, lon: 114.86, waspada: 2, siaga: 3, awas: 4, tma: 2.5, waktu: '2026-12-02T23:00:00Z' },
  { nama: 'P2', lat: -3.42, lon: 114.84, waspada: 1, siaga: 1.5, awas: 2, tma: 1.8, waktu: '2026-11-29T00:00:00Z' },
  { nama: 'Jauh', lat: -2.0, lon: 114.0, waspada: 0, siaga: 0.1, awas: 0.2, tma: 9 }
]).pos;
let tk = C.bbTmaKecamatan(kec, posB, T);
cek('C1 pos terparah menurut rasio', [tk.pos.nama, tk.level], ['P2', 2]);
cek('C2 pos jauh tidak ikut', tk.kandidat, 2);
cek('C3 bacaan basi tetap dipakai, ditandai', tk.kesegaran, 'basi');
tk = C.bbTmaKecamatan({ kec: 'X', lat: 0, lon: 0 }, posB, T);
cek('C4 tanpa pos -> null', tk.level, null);
C.BB_CONFIG.posKecamatan = { MARTAPURA: ['Jauh'] };
tk = C.bbTmaKecamatan(kec, posB, T);
cek('C5 pemetaan manual mengalahkan radius', [tk.pos.nama, tk.level], ['Jauh', 3]);
C.BB_CONFIG.posKecamatan = {};
cek('C6 kesegaran segar', C.bbKesegaran(C.bbUmurJam('2026-12-02T23:00:00Z', T)), 'segar');
cek('C7 kesegaran lama', C.bbKesegaran(20), 'lama');
cek('C8 waktu kosong', C.bbKesegaran(C.bbUmurJam(null, T)), 'tak diketahui');

// D. Pemicu
cek('D1 hujan 99,9 -> 0', C.bbKelasHujan(99.9), 0);
cek('D2 hujan 100 -> 1', C.bbKelasHujan(100), 1);
cek('D3 hujan 300 -> 3', C.bbKelasHujan(300), 3);
cek('D4 hujan null', C.bbKelasHujan(null), null);
cek('D5 maks TMA/hujan', C.bbPemicu(1, 250).kelas, 2);
cek('D6 keduanya null -> tidak diketahui', C.bbPemicu(null, null).status, 'tidak diketahui');
cek('D7 satu null tidak dianggap lengkap', C.bbPemicu(null, 50).lengkap, false);
cek('D8 sebab', C.bbPemicu(2, 250).sebab, ['tma', 'hujan']);
cek('D9 hujan 0 mm sah (bukan null)', C.bbPemicu(0, 0), { kelas: 0, status: 'Normal', sebab: [], lengkap: true });

// E. Dampak desa
const desa = { kode: '1', desa: 'SUNGAI TABUK', pend: 10000 };
const zona = { km2_h1: '0.8', km2_h2: '1.5', km2_h3: '2.0', km2_g2: '1.2', km2_s2: '0.9',
  pop_h1: '300', pop_h2: '600', pop_h3: '900', pop_g2: '500', pop_s2: '400', pop_ghsl: '1000' };
let d = C.bbDampakDesa(desa, zona, C.bbPemicu(2, 0), 'h');
cek('E1 Z2 HAND', [d.km2, d.jiwa, d.status], [1.5, 6000, 'Siaga']);
d = C.bbDampakDesa(desa, zona, C.bbPemicu(2, 0), 's');
cek('E2 sepakat', [d.km2, d.jiwa], [0.9, 4000]);
d = C.bbDampakDesa(desa, { ...zona, km2_h1: '0' }, C.bbPemicu(1, 0), 'h');
cek('E3 zona 0 km² ditandai, bukan diam', [d.level, d.bendera], [0, ['⚑ zona 0 km²']]);
d = C.bbDampakDesa(desa, undefined, C.bbPemicu(3, 0), 'h');
cek('E4 zona belum dimuat', [d.level, d.status], [3, 'terpicu, zona belum dimuat']);
d = C.bbDampakDesa(desa, zona, C.bbPemicu(null, null), 'h');
cek('E5 tidak diketahui', [d.level, d.status], [null, 'tidak diketahui']);
d = C.bbDampakDesa(desa, zona, C.bbPemicu(null, 20), 'h');
cek('E6 normal data sebagian', d.status, 'normal (data sebagian)');
d = C.bbDampakDesa(desa, { ...zona, pop_ghsl: '0' }, C.bbPemicu(1, 0), 'h');
cek('E7 pop_ghsl 0 -> jiwa null', d.jiwa, null);
d = C.bbDampakDesa(desa, { ...zona, km2_g3: '' }, C.bbPemicu(3, 0), 'g');
cek('E8 kolom kosong', d.status, 'terpicu, zona tak terbaca');

// F. Hujan Open-Meteo
const jam = n => Array(96).fill(n);
cek('F1 jumlah 72 jam', C.bbHujan72({ hourly: { precipitation: jam(1.5) } }), [108]);
cek('F2 larik lokasi', C.bbHujan72([{ hourly: { precipitation: jam(0) } }, { hourly: { precipitation: jam(2) } }]), [0, 144]);
const bolong = jam(1); bolong[10] = null;
cek('F3 jam null -> null bukan jumlah parsial', C.bbHujan72({ hourly: { precipitation: bolong } }), [null]);
cek('F4 respon kosong', C.bbHujan72({}), [null]);

// G. WA
cek('G1 nomor 08', C.bbNomorWa('0812-3456-7890'), '6281234567890');
cek('G2 nomor +62', C.bbNomorWa('+62 812 3456 7890'), '6281234567890');
cek('G3 nomor tak sah', C.bbNomorWa('12345'), null);
cek('G4 tautan', C.bbTautanWa('628123', 'a b&c'), 'https://wa.me/628123?text=a%20b%26c');
cek('G5 tanpa nomor', C.bbTautanWa(null, 'x'), 'https://wa.me/?text=x');
cek('G6 pertama kali siaga', C.bbPerluKirim({}, 'K', 2, T).kirim, true);
cek('G7 pertama kali normal', C.bbPerluKirim({}, 'K', 0, T).kirim, false);
const riw = { K: { level: 2, waktu: T - 2 * 3.6e6 } };
cek('G8 level sama < cooldown ditahan', C.bbPerluKirim(riw, 'K', 2, T).kirim, false);
cek('G9 naik', C.bbPerluKirim(riw, 'K', 3, T).alasan, 'level naik');
cek('G10 turun', C.bbPerluKirim(riw, 'K', 1, T).kirim, true);
cek('G11 sama setelah cooldown', C.bbPerluKirim({ K: { level: 2, waktu: T - 7 * 3.6e6 } }, 'K', 2, T).kirim, true);
cek('G12 null tak dikirim', C.bbPerluKirim({}, 'K', null, T).kirim, false);

// H. Pesan
const hasil = [
  { desa: { desa: 'SUNGAI TABUK' }, dampak: { level: 2, km2: 1.5, jiwa: 6000, bendera: [] } },
  { desa: { desa: 'LOK BAINTAN' }, dampak: { level: 0, km2: null, jiwa: null, bendera: ['⚑ zona 0 km²'] } }
];
const ctx = { waktu: '03/12/2026 07.00', metode: 'h', hujan72: 210, modeHujan: 'prakiraan',
  pemicu: C.bbPemicu(2, 210), tma: { pos: p1, kesegaran: 'lama' } };
const ps = C.bbPesanKecamatan({ kec: 'SUNGAI TABUK', kab: 'BANJAR' }, hasil, ctx);
cek('H1 level pesan', ps.level, 2);
cek('H2 judul', ps.teks.split('\n')[0], '🟠 *PERINGATAN DINI BANJIR — SIAGA*');
cek('H3 desa tercantum', ps.teks.includes('• Sungai Tabuk — 1,50 km², ±6.000 jiwa'), true);
cek('H4 bendera zona 0 disebut', ps.teks.includes('⚑ 1 desa terpicu'), true);
cek('H5 TMA lama ditandai', ps.teks.includes('⚠ bacaan lama'), true);
cek('H6 judul data tak lengkap', C.bbPesanKecamatan({ kec: 'A', kab: 'B' }, [], { ...ctx, hujan72: null,
  pemicu: C.bbPemicu(null, null), tma: { pos: null } }).teks.split('\n')[0], '⚪ *PERINGATAN DINI BANJIR — DATA TIDAK LENGKAP*');
cek('H7 title case', C.titleCase('KOTA BANJARMASIN'), 'Kota Banjarmasin');

// I. Detail desa
const pd = { desa: 'SUNGAI TABUK', kec: 'SUNGAI TABUK', kab: 'BANJAR', pend: 1000, kk: 250, lk: 510, pr: 490, luas: 4,
  b04: 80, a514: 170, l65: 60, pdd: [200, 400, 150, 200, 50], kerja: [300, 250, 50, 100, 200, 20, 10, 70] };
const zz = { km2_lahan: '4', km2_h1: '1', km2_h2: '2', km2_h3: '3', km2_g1: '0.5', km2_g2: '1.5', km2_g3: '',
  km2_s1: '0.4', km2_s2: '1.2', km2_s3: '1.4', pop_ghsl: '500', pop_h1: '100', pop_h2: '250', pop_h3: '400',
  pop_g1: '50', pop_g2: '200', pop_g3: '', pop_s1: '40', pop_s2: '150', pop_s3: '180' };
const rk = C.bbRingkasDesa(pd, zz, C.bbPemicu(2, 0));
cek('I1 tiga metode sekaligus', [rk.h.km2, rk.g.km2, rk.s.km2], [2, 1.5, 1.2]);
cek('I2 jiwa per metode', [rk.h.jiwa, rk.g.jiwa, rk.s.jiwa], [500, 400, 300]);
const tz = C.bbTabelZona(pd, zz);
cek('I3 tabel 3 jenjang', tz.length, 3);
cek('I4 % lahan Z1 HAND', tz[0].h.pct, 0.25);
cek('I5 sel kosong -> null', [tz[2].g.km2, tz[2].g.jiwa, tz[2].g.pct], [null, null, null]);
cek('I6 tanpa zona -> null', C.bbTabelZona(pd, undefined), null);
const pf = C.bbProfilDesa(pd);
cek('I7 kepadatan & anggota KK', [pf.kepadatan, pf.anggotaKk], [250, 4]);
cek('I8 rentan', [pf.rentan, Math.round(pf.pRentan * 1000) / 1000], [140, 0.14]);
cek('I9 petani+nelayan', pf.pPetaniNelayan, 0.3);
cek('I10 pendidikan persen', pf.pdd[1].p, 0.4);
cek('I11 rasio JK', Math.round(pf.rasioJk * 10) / 10, 104.1);
cek('I12 luas 0 -> kepadatan null', C.bbProfilDesa({ ...pd, luas: 0 }).kepadatan, null);
cek('I13 tanpa larik pekerjaan', C.bbProfilDesa({ ...pd, kerja: undefined }).kerja, null);
const pdesa = C.bbPesanDesa(pd, rk, { metode: 'g', waktu: 'x', tma: { pos: null }, hujan72: 210, modeHujan: 'prakiraan', uji: true });
cek('I14 pesan desa memakai metode terpilih', pdesa.teks.includes('±1,50 km², ±400 jiwa'), true);
cek('I15 pesan desa berlabel uji', pdesa.teks.startsWith('*[UJI'), true);
cek('I16 pesan menyebut kelompok rentan', pdesa.teks.includes('balita+lansia ±140 jiwa'), true);

// J. Data proyek nyata & simulasi
cek('J1 satuan cm', C.bbNum('35 cm'), 0.35);
cek('J2 satuan m', C.bbNum('1,2 m'), 1.2);
let pj = C.bbCsvParse('# Template\n"# Isi kolom TMA"\nID,Nama Pos,TMA,Waktu\n1,Bendung Karang Intan,-0.92,\n');
cek('J3 baris komentar dibuang', [pj.kolom, pj.data.length], [['ID', 'Nama Pos', 'TMA', 'Waktu'], 1]);
const awl = C.bbBacaPos([{ uid: 12, nama: 'Sungai Martapura', lat: -3.41, lon: 114.85, tmaW: 2, tmaS: 2.5, tmaA: 3 }]).pos[0];
cek('J4 format awlr_titik.json', [awl.uid, awl.waspada, awl.siaga, awl.awas, awl.layak], ['12', 2, 2.5, 3, true]);
cek('J5 hujan naik', C.bbHujanSkenario(80, 1.5, 20), 140);
cek('J6 prakiraan null tetap null', C.bbHujanSkenario(null, 2, 50), null);
cek('J7 margin ke Waspada', C.bbMarginHujan(C.bbPemicu(0, 60), 60), { ke: 1, mm: 40 });
cek('J8 margin saat TMA sudah Siaga', C.bbMarginHujan(C.bbPemicu(2, 60), 60), { ke: 3, mm: 240 });
cek('J9 sudah Awas', C.bbMarginHujan(C.bbPemicu(3, 0), 0), { ke: null, mm: 0 });
cek('J10 hujan null', C.bbMarginHujan(C.bbPemicu(1, null), null), null);
const dg = C.bbDampakDesa({ pend: 100 }, { gfi_status: 'belum_dihitung', km2_h1: '1' }, C.bbPemicu(1, 0), 'g');
cek('J11 GFI belum dihitung ditandai', [dg.status, dg.bendera], ['terpicu, GFI belum dihitung', ['GFI belum dihitung']]);
cek('J12 HAND tetap jalan', C.bbDampakDesa({ pend: 100 }, { gfi_status: 'belum_dihitung', km2_h1: '1', pop_h1: '1', pop_ghsl: '4' }, C.bbPemicu(1, 0), 'h').jiwa, 25);


// R. Riwayat banjir vs hujan 7 hari
const RK = { n_lintasan: 120, n_banjir: 6, hujan7_p25: 140, hujan7_min: 95, hujan7_median: 180, sumber: 'kecamatan',
  tabel: [[50, 60, 2], [75, 30, 3], [100, 12, 4], [150, 5, 3], [200, 2, 2]] };
let rb = C.bbRiwayatBanding(RK, 160);
cek('R1 hujan di atas ambang riwayat', [rb.lewat, rb.ambang, rb.sumber, rb.hujan7], [true, 140, 'kecamatan', 160]);
cek('R2 peluang dari baris >=150 (5 pemotretan)', [rb.mmSerupa, rb.nSerupa, rb.mSerupa, rb.peluang], [150, 5, 3, 0.6]);
rb = C.bbRiwayatBanding(RK, 210);
cek('R3 baris >=200 hanya 2 pemotretan -> pakai >=150', rb.mmSerupa, 150);
rb = C.bbRiwayatBanding(RK, 20);
cek('R4 hujan kecil: di bawah ambang, tanpa peluang', [rb.lewat, rb.peluang], [false, null]);
rb = C.bbRiwayatBanding(RK, null);
cek('R5 hujan tak diketahui -> lewat null (bukan false)', [rb.lewat, rb.peluang], [null, null]);
cek('R6 tanpa data riwayat -> null', C.bbRiwayatBanding(undefined, 100), null);
const RS = { n_lintasan: 80, n_banjir: 1, hujan7_p25: null, hujan7_min: 150, hujan7_median: 150, sumber: 'sekitar', tabel: [],
  sekitar: { kecamatan: ['MARTAPURA', 'ASTAMBUL'], n_lintasan: 300, n_banjir: 9, hujan7_p25: 120, hujan7_min: 80, hujan7_median: 170, tabel: [[100, 20, 6]] } };
rb = C.bbRiwayatBanding(RS, 130);
cek('R7 memakai kecamatan sekitar', [rb.sumber, rb.ambang, rb.nBanjir, rb.lewat, rb.sekitar], ['sekitar', 120, 9, true, ['MARTAPURA', 'ASTAMBUL']]);
cek('R8 kalimat sekitar', /kecamatan ini dan sekitarnya/.test(C.bbRiwayatKalimat(rb)), true);
const R0 = { n_lintasan: 150, n_banjir: 0, hujan7_p25: null, hujan7_min: null, hujan7_median: null, sumber: 'kecamatan', tabel: [[50, 50, 0]] };
rb = C.bbRiwayatBanding(R0, 300);
cek('R9 belum pernah tergenang: ambang null, lewat null', [rb.ambang, rb.lewat], [null, null]);
cek('R10 kalimat menyebut bukan jaminan aman', /bukan jaminan aman/.test(C.bbRiwayatKalimat(rb)), true);
const wa = C.bbPesanKecamatan({ kec: 'MARTAPURA', kab: 'BANJAR' }, [], { waktu: 'x', metode: 'h', hujan72: 100, modeHujan: 'prakiraan',
  pemicu: { kelas: 1 }, tma: { pos: null }, riwayat: C.bbRiwayatBanding(RK, 160) });
cek('R11 pesan WA memuat riwayat + peluang', /hujan 7 hari ≥ 140 mm — hujan 7 hari kini ±160 mm; dulu 60 % hujan setinggi ini disertai genangan ⚠/.test(wa.teks), true);
cek('R15 ⚠ dari peluang >= 50 %, bukan persentil 25', [C.bbRiwayatBanding(RK, 160).waspada, C.bbRiwayatBanding(RK, 110).waspada, C.bbRiwayatBanding(RK, 110).lewat], [true, false, false]);
cek('R16 di atas persentil 25 tapi peluang < 50 % -> tanpa ⚠', [C.bbRiwayatBanding(RK, 145).lewat, C.bbRiwayatBanding(RK, 145).peluang, C.bbRiwayatBanding(RK, 145).waspada], [true, 1/3, false]);
cek('R17 hujan tak diketahui -> waspada null', C.bbRiwayatBanding(RK, null).waspada, null);
cek('R18 hujan di bawah baris terkecil -> waspada false', C.bbRiwayatBanding(RK, 20).waspada, false);
cek('R12 hujan 7 hari = teramati 72 j + prakiraan 72 j', C.bbHujan7(200, 60.2, 99.9, 'prakiraan'), 160.1);
cek('R13 mode teramati memakai IMERG 7 hari', C.bbHujan7(200, 60, 99, 'teramati'), 200);
cek('R14 IMERG kosong -> null, bukan prakiraan saja', [C.bbHujan7(null, null, 99, 'seragam'), C.bbHujan7(null, 10, null, 'prakiraan')], [null, null]);

/* ---------- Se-Kalsel: desa tanpa data penduduk rinci memakai GHSL; pilihan wilayah */
const zK = { kode: '2', km2_lahan: 4, km2_h1: 1, km2_h2: 2, km2_h3: 3, pop_ghsl: 800, pop_h1: 100.4, pop_h2: 200, pop_h3: 300, gfi_status: 'padanan_luas_HAND' };
const pemK = C.bbPemicu(1, null);
const dK = C.bbDampakDesa({ kode: '2', desa: 'X', pend: null }, zK, pemK, 'h');
cek('K1 tanpa pend -> jiwa GHSL zona', dK.jiwa, 100);
cek('K2 dengan pend -> Dukcapil × sebaran', C.bbJiwa({ pend: 1600 }, 100, 800), 200);
cek('K3 zona tak terbaca -> null (bukan 0)', C.bbJiwa({ pend: null }, null, 800), null);
cek('K4 wilayah Banjarbakula = 47 kecamatan uji', [C.bbDalamWilayah('TAPIN', 'BANJARBAKULA', 'BINUANG'), C.bbDalamWilayah('BANJAR', 'BANJARBAKULA', 'MARTAPURA'), C.bbDalamWilayah('BANJAR', 'BANJARBAKULA', 'PENGARON')], [false, true, false]);
cek('K5 wilayah kabupaten & seluruh Kalsel', [C.bbDalamWilayah('TAPIN', 'TAPIN'), C.bbDalamWilayah('TAPIN', 'BANJAR'), C.bbDalamWilayah('TAPIN', 'KALSEL')], [true, false, true]);
const pdK = C.bbPesanDesa({ desa: 'X', kec: 'Y', kab: 'TAPIN', pend: null }, C.bbRingkasDesa({ pend: null }, zK, pemK),
  { metode: 'h', waktu: 'w', tma: null, hujan72: null, modeHujan: 'p', uji: false });
cek('K6 pesan desa tanpa pend menyebut GHSL, bukan "– jiwa"', [pdK.teks.includes('GHSL'), pdK.teks.includes('Penduduk – jiwa')], [true, false]);

/* ---------- Perkiraan umur WorldPop untuk desa tanpa Dukcapil */
const zU = Object.assign({}, zK, { pop_ghsl: 1000, wp_total: 800, wp_lk: 408, wp_pr: 392, wp_b04: 80, wp_a514: 160, wp_l65: 40 });
const uP = C.bbProfilPerkiraan(zU);
cek('U1 proporsi WorldPop × jiwa GHSL', [uP.jiwa, uP.b04, uP.a514, uP.l65, uP.lk, uP.rentan], [1000, 100, 200, 50, 510, 150]);
cek('U2 tanpa kolom WorldPop -> null (bukan 0)', [C.bbProfilPerkiraan(zK), C.bbProfilPerkiraan(undefined)], [null, null]);
cek('U3 GHSL kosong -> jumlah WorldPop', C.bbProfilPerkiraan(Object.assign({}, zU, { pop_ghsl: '' })).jiwa, 800);
const pdU = C.bbPesanDesa({ desa: 'X', kec: 'Y', kab: 'TAPIN', pend: null }, C.bbRingkasDesa({ pend: null }, zU, pemK),
  { metode: 'h', waktu: 'w', tma: null, hujan72: null, modeHujan: 'p', uji: false, umur: uP });
cek('U4 pesan WA memuat balita+lansia perkiraan', pdU.teks.includes('balita+lansia ±150 jiwa'), true);


// U. Waktu bacaan TMA (format Excel/dashboard)
cek('U1 M/D/YYYY dari Excel (bulan > 12 -> ditukar)', C.bbWaktuIso('12/23/2026 9:00'), '2026-12-23T09:00');
cek('U2 D/M/YYYY konvensi Indonesia', C.bbWaktuIso('05/11/2026 07:30'), '2026-11-05T07:30');
cek('U3 ISO dan jam saja + tanggal berkas', [C.bbWaktuIso('2026-12-23 09:00'), C.bbWaktuIso('07:00', '2026-10-11'), C.bbWaktuIso('', '2026-10-11')], ['2026-12-23T09:00', '2026-10-11T07:00', '2026-10-11T00:00']);
cek('U4 tak terbaca -> null', [C.bbWaktuIso('kemarin'), C.bbWaktuIso('07:00'), C.bbWaktuIso('31/31/2026')], [null, null, null]);
cek('U5 umur jam dibaca WITA', C.bbUmurJam('12/23/2026 9:00', Date.parse('2026-12-23T07:05:00Z')), 6.083333333333333);
cek('U6 kesegaran bacaan Excel = segar', C.bbKesegaran(C.bbUmurJam('12/23/2026 9:00', Date.parse('2026-12-23T07:05:00Z'))), 'segar');
cek('U7 waktu ISO dengan zona tetap dihormati', C.bbWaktuMs('2026-12-23T01:00:00Z'), Date.parse('2026-12-23T01:00:00Z'));

// V. Proyeksi eskalasi (kapan naik level bila hujan berlanjut)
const rKec = { sumber: 'kecamatan', tabel: [[50, 10, 1], [100, 6, 2], [150, 4, 2], [200, 2, 2]] };
cek('V1 target riwayat = peluang >= 50 % dengan >= 3 pemotretan', C.bbTargetRiwayat(rKec), { mm: 150, n: 4, m: 2, sumber: 'kecamatan' });
cek('V2 tanpa baris memenuhi -> null', C.bbTargetRiwayat({ tabel: [[50, 10, 1], [200, 2, 2]] }), null);
cek('V3 target pakai kec. sekitar', C.bbTargetRiwayat({ sumber: 'sekitar', tabel: [], sekitar: { tabel: [[100, 3, 2]] } }).sumber, 'sekitar');
let e = C.bbEskalasi({ kelas: 1, levelTma: null, tmaPos: null, hujan72: 120, prak72: 120, teramati72: 60, riwKec: rKec });
cek('V4 laju = prakiraan 72 j / 3', e.laju, 40);
cek('V5 tangga hujan dari level berikutnya', e.hujan.map(x => [x.ke, x.mm72, x.perHari, x.kurang, x.kaliPrak]), [[2, 200, 66.7, 80, 1.7], [3, 300, 100, 180, 2.5]]);
cek('V6 riwayat: (150-60)/40 = 2,3 hari -> dalam prakiraan', [e.riwayat.hari, e.riwayat.status], [2.3, 'prakiraan']);
cek('V7 kalimat memuat hari', C.bbKalimatEskalasi(e).some(t => t.includes('dalam ±3 hari')), true);
e = C.bbEskalasi({ kelas: 0, hujan72: 30, prak72: 30, teramati72: 100, riwKec: rKec });
cek('V8 hari ke-4 = di luar jangkauan prakiraan', [e.riwayat.hari, e.riwayat.status], [5, 'tidak_7hari']);
e = C.bbEskalasi({ kelas: 0, hujan72: 36, prak72: 36, teramati72: 105, riwKec: rKec });
cek('V9 (150-105)/12 = 3,75 hari -> lanjut', e.riwayat.status, 'lanjut');
e = C.bbEskalasi({ kelas: 0, hujan72: 0, prak72: 0, teramati72: 10, riwKec: rKec });
cek('V10 prakiraan kering -> tidak + perlu mm/hari', [e.riwayat.status, e.riwayat.perluHarian], ['tidak', 35]);
e = C.bbEskalasi({ kelas: 1, hujan72: null, prak72: null, teramati72: null, riwKec: rKec });
cek('V11 data hilang -> tidak diketahui, bukan 0', [e.laju, e.hujan[0].kurang, e.hujan[0].kaliPrak, e.riwayat.status], [null, null, null, 'tak_diketahui']);
e = C.bbEskalasi({ kelas: 2, hujan72: 50, prak72: 50, teramati72: 200, riwKec: rKec });
cek('V12 akumulasi sudah lewat target', e.riwayat.status, 'sudah');
e = C.bbEskalasi({ kelas: 1, levelTma: 1, tmaPos: { nama: 'Pos A', tma: 2.6, waspada: 2, siaga: 2.8, awas: 3.2 }, tmaKesegaran: 'segar', hujan72: 10, prak72: 10, teramati72: 0, riwKec: null });
cek('V13 TMA: kurang ke ambang berikutnya (m)', [e.tma.ke, e.tma.kurang_m], [2, 0.2]);
cek('V14 level tak diketahui -> tanpa proyeksi', C.bbKalimatEskalasi(C.bbEskalasi({ kelas: null })).length, 1);
cek('V15 Awas -> tidak ada tangga hujan', C.bbEskalasi({ kelas: 3, hujan72: 400, prak72: 400 }).hujan.length, 0);
const pdE = C.bbPesanDesa({ desa: 'X', kec: 'Y', kab: 'TAPIN', pend: null }, C.bbRingkasDesa({ pend: null }, zU, pemK),
  { metode: 'h', waktu: 'w', tma: null, hujan72: 120, modeHujan: 'p', uji: false, umur: uP,
    eskalasi: C.bbEskalasi({ kelas: 1, hujan72: 120, prak72: 120, teramati72: 60, riwKec: rKec }) });
cek('V16 pesan WA desa memuat "Ke depan"', pdE.teks.includes('Ke depan:') && pdE.teks.includes('Naik ke Siaga'), true);

e = C.bbEskalasi({ kelas: 0, hujan72: 10, prak72: 10, teramati72: 10, riwKec: { sumber: 'kecamatan', tabel: [[50, 40, 2], [100, 10, 1], [150, 2, 2]] } });
cek('V17 tanpa ambang >= 50 % -> jarang + peluang tertinggi', [e.riwayat.status, e.riwayat.target, e.riwayat.m, e.riwayat.n], ['jarang', 100, 1, 10]);
cek('V18 kalimat jarang menyebut TMA', C.bbKalimatEskalasi(e).some(t => t.includes('pantau TMA')), true);

// W. Simulasi genangan berbasis riwayat banjir
const rKv = { sumber: 'kecamatan', kurva: [[50, 20, 0.1, 0.2, 0, 0.05], [100, 8, 0.2, 0.4, 0.05, 0.2], [150, 2, 0.5, 0.6, 0.3, 0.4]] };
cek('W1 baris kurva: x terbesar <= hujan 7 hari dengan >= 3 pemotretan', C.bbKurvaRiwayat(rKv, 170), { mm: 100, n: 8, f50: 0.2, f90: 0.4, a50: 0.05, a90: 0.2, sumber: 'kecamatan' });
cek('W2 hujan di bawah baris terkecil / tanpa kurva -> null', [C.bbKurvaRiwayat(rKv, 30), C.bbKurvaRiwayat({}, 100), C.bbKurvaRiwayat(rKv, null)], [null, null, null]);
const titik = [[0.5, 10], [1, 20], [1.5, 25], [2, 30]];
cek('W3 setara dh interpolasi', [C.bbSetaraDh(5, titik), C.bbSetaraDh(15, titik), C.bbSetaraDh(0, titik)], [{ dh: 0.25, lewat: false }, { dh: 0.75, lewat: false }, { dh: 0, lewat: false }]);
cek('W4 melebihi simulasi terbesar -> lewat', C.bbSetaraDh(40, titik), { dh: 2, lewat: true });
cek('W5 km2 null -> null (bukan 0)', C.bbSetaraDh(null, titik), null);
cek('W6 desa pada dh', [C.bbDesaPadaDh([[0.5, 1], [1, 3], [1.5, 4], [2, 4]], 0.75), C.bbDesaPadaDh([[0.5, 1], [1, 3]], 5), C.bbDesaPadaDh([[0.5, 1]], null)], [2, 3, null]);
const sr = C.bbSimRiwayat(rKv, 120, 100, titik);
cek('W7 simulasi riwayat: km2 = fraksi x lahan, lalu setara dh', [sr.km50, sr.km90, sr.s50.dh, sr.s90.dh, sr.s90.lewat], [20, 40, 1, 2, true]);
cek('W8 lahan tak diketahui -> km2 null', C.bbSimRiwayat(rKv, 120, null, titik).km50, null);

// ---- V: level berpatokan riwayat genangan + "ambang dalam verifikasi — cek lapangan" (24 Des 2026)
cek('V1 tingkat riwayat dari peluang', [0, 0.24, 0.25, 0.49, 0.5, 0.74, 0.75, 1].map(p => C.bbLevelRiwayat({ peluang: p })), [0, 0, 1, 1, 2, 2, 3, 3]);
cek('V2 tanpa peluang: jelas tidak -> 0, tak diketahui -> null', [C.bbLevelRiwayat({ peluang: null, waspada: false }), C.bbLevelRiwayat({ peluang: null, waspada: null }), C.bbLevelRiwayat(null)], [0, null, null]);
cek('V3 TMA satu tingkat di atas riwayat: TMA dipakai', C.bbPaduTma(2, 1), { level: 2, verifikasi: false, sumber: 'tma', levelTma: 2, levelRiw: 1 });
cek('V4 TMA >= 2 tingkat di atas riwayat: ikut riwayat + verifikasi (kasus S. Riam Kanan)', C.bbPaduTma(3, 0), { level: 0, verifikasi: true, sumber: 'riwayat', levelTma: 3, levelRiw: 0 });
cek('V5 riwayat lebih tinggi: riwayat dipakai', C.bbPaduTma(0, 2).level, 2);
cek('V6 tanpa riwayat: TMA apa adanya; tanpa TMA: riwayat; keduanya null', [C.bbPaduTma(3, null).level, C.bbPaduTma(null, 1).level, C.bbPaduTma(null, null).level], [3, 1, null]);
cek('V7 pos diragukan tak boleh menaikkan level di kecamatan lain', C.bbPaduTma(3, 2, true), { level: 2, verifikasi: true, sumber: 'riwayat', levelTma: 3, levelRiw: 2 });
cek('V8 pos diragukan, TMA tidak di atas riwayat: tanpa tanda', C.bbPaduTma(1, 2, true).verifikasi, false);
const ragu = C.bbPosDiragukan([{ pos: { uid: '37', nama: 'S. Riam Kanan' }, levelTma: 3, levelRiw: 0 },
  { pos: { uid: '28', nama: 'S. Martapura' }, levelTma: 1, levelRiw: 0 }, { pos: { uid: null, nama: 'Pos X' }, levelTma: 2, levelRiw: 0 },
  { pos: null, levelTma: null, levelRiw: 2 }]);
cek('V9 daftar pos diragukan', [...ragu].sort(), ['37', 'nama:Pos X']);
const pp = C.bbPemicuPadu(C.bbPaduTma(3, 1), 120);
cek('V10 pemicu paduan: kelas & sebab & tanda', [pp.kelas, pp.sebab, pp.verifikasi], [1, ['riwayat', 'hujan'], true]);
cek('V11 pemicu paduan dari TMA', C.bbPemicuPadu(C.bbPaduTma(2, 2), 0).sebab, ['tma', 'riwayat']);
const pv = C.bbPesanKecamatan({ kec: 'KARANG INTAN', kab: 'BANJAR' }, [], { waktu: 'x', metode: 'h', hujan72: 20, modeHujan: 'prakiraan',
  pemicu: C.bbPemicuPadu(C.bbPaduTma(3, 0), 20), tma: { pos: { nama: 'S. Riam Kanan', tma: 6.1, waspada: 5, siaga: 5.5, awas: 5.75 }, kesegaran: 'segar' },
  riwayat: null, eskalasi: null, padu: C.bbPaduTma(3, 0) });
cek('V12 pesan WA memuat tanda verifikasi dan level riwayat', [/Ambang dalam verifikasi — cek lapangan/.test(pv.teks), /setara Awas/.test(pv.teks), pv.level], [true, true, 0]);

console.log(`\n${lulus} lulus, ${gagal} gagal`);
process.exit(gagal ? 1 : 0);

