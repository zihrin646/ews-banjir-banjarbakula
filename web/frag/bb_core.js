/* === BB-CORE:BEGIN === EWS Banjir Kalimantan Selatan — logika murni (tanpa DOM)
 * Diuji oleh tests/uji_bb.js. Prinsip proyek yang ditanam:
 *  - nol bukan netral: data hilang = null = "tidak diketahui", BUKAN aman;
 *  - TMA basi TIDAK digugurkan (menggugurkannya menurunkan level saat air tinggi),
 *    hanya ditandai;
 *  - kelas terpicu yang zonanya 0 km² ditandai ⚑, bukan diam-diam dianggap aman.
 */
const BB_CONFIG = {
  hujanKelas: [100, 200, 300],        // mm/72 jam -> pemicu Z1, Z2, Z3 (modul Prediksi)
  radiusPosKm: 12,                    // cadangan bila posKecamatan kosong — isi pemetaan hidrologis!
  awlrSegarJam: 12, awlrBasiJam: 48,  // irama AWLR (modul Kesegaran)
  waCooldownJam: 6,                   // pesan ulang level sama ditahan selama ini
  posKecamatan: {},                   // pemetaan hidrologis manual {KEC: ['nama pos', ...]}
  waApi: { aktif: false, endpoint: 'wa_kirim.php' }
};
const BB_LEVEL = ['Normal', 'Waspada', 'Siaga', 'Awas'];
const BB_RIW_PELUANG = 0.5;   // ⚠ riwayat bila >= 50 % pemotretan dengan hujan 7 hari setinggi ini disertai genangan luar biasa
const BB_METODE = { h: 'HAND', g: 'GFI', s: 'HAND ∩ GFI' };
/* Pilihan wilayah: seluruh Kalsel, kawasan Banjarbakula (47 kecamatan wilayah uji awal — bukan
   lima kabupaten/kota utuh), atau satu kabupaten/kota. Kunci = 'KAB|KEC'. */
const BB_BANJARBAKULA = new Set(["BANJAR|ALUH ALUH", "BANJAR|ARANIO", "BANJAR|ASTAMBUL", "BANJAR|BERUNTUNG BARU", "BANJAR|GAMBUT", "BANJAR|KARANG INTAN", "BANJAR|KERTAK HANYAR", "BANJAR|MARTAPURA", "BANJAR|MARTAPURA BARAT", "BANJAR|MARTAPURA TIMUR", "BANJAR|MATARAMAN", "BANJAR|SUNGAI TABUK", "BANJAR|TATAH MAKMUR", "BARITO KUALA|ALALAK", "BARITO KUALA|ANJIR MUARA", "BARITO KUALA|ANJIR PASAR", "BARITO KUALA|BARAMBAI", "BARITO KUALA|BELAWANG", "BARITO KUALA|CERBON", "BARITO KUALA|JEJANGKIT", "BARITO KUALA|MANDASTANA", "BARITO KUALA|MARABAHAN", "BARITO KUALA|MEKARSARI", "BARITO KUALA|RANTAU BADAUH", "BARITO KUALA|TABUNGANEN", "BARITO KUALA|TAMBAN", "KOTA BANJARBARU|BANJARBARU SELATAN", "KOTA BANJARBARU|BANJARBARU UTARA", "KOTA BANJARBARU|CEMPAKA", "KOTA BANJARBARU|LANDASAN ULIN", "KOTA BANJARBARU|LIANG ANGGANG", "KOTA BANJARMASIN|BANJARMASIN BARAT", "KOTA BANJARMASIN|BANJARMASIN SELATAN", "KOTA BANJARMASIN|BANJARMASIN TENGAH", "KOTA BANJARMASIN|BANJARMASIN TIMUR", "KOTA BANJARMASIN|BANJARMASIN UTARA", "TANAH LAUT|BAJUIN", "TANAH LAUT|BATI BATI", "TANAH LAUT|BATU AMPAR", "TANAH LAUT|BUMI MAKMUR", "TANAH LAUT|JORONG", "TANAH LAUT|KINTAP", "TANAH LAUT|KURAU", "TANAH LAUT|PANYIPATAN", "TANAH LAUT|PELAIHARI", "TANAH LAUT|TAKISUNG", "TANAH LAUT|TAMBANG ULANG"]);
function bbDalamWilayah(kab, wil, kec) {
  if (!wil || wil === 'KALSEL') return true;
  if (wil === 'BANJARBAKULA') return kec === undefined ? false : BB_BANJARBAKULA.has(kab + '|' + kec);
  return kab === wil;
}

function bbNorm(s) { return String(s == null ? '' : s).toUpperCase().replace(/[^A-Z0-9]/g, ''); }
function bbNum(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  const t = String(v).trim();
  if (t === '' || /^(na|nan|null|-|—)$/i.test(t)) return null;
  const cm = /cm\s*$/i.test(t);
  const n = Number(t.replace(/\s*(cm|m)\s*$/i, '').replace(',', '.'));
  return Number.isFinite(n) ? (cm ? n / 100 : n) : null;
}

/* ---------- CSV (menghormati tanda kutip; deteksi koma desimal yang memecah kolom) */
function bbCsvParse(teks) {
  teks = String(teks).replace(/^\uFEFF/, '').split(/\r?\n/).filter(l => !/^\s*"?#/.test(l)).join('\n');
  const baris = [], peringatan = [];
  let sep = ',';
  const kepala = teks.split(/\r?\n/)[0] || '';
  if ((kepala.match(/;/g) || []).length > (kepala.match(/,/g) || []).length) sep = ';';
  let cur = [], fld = '', q = false;
  for (let i = 0; i < teks.length; i++) {
    const c = teks[i];
    if (q) {
      if (c === '"') { if (teks[i + 1] === '"') { fld += '"'; i++; } else q = false; }
      else fld += c;
    } else if (c === '"') q = true;
    else if (c === sep) { cur.push(fld); fld = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && teks[i + 1] === '\n') i++;
      cur.push(fld); fld = '';
      if (cur.some(x => x.trim() !== '')) baris.push(cur);
      cur = [];
    } else fld += c;
  }
  if (fld !== '' || cur.length) { cur.push(fld); if (cur.some(x => x.trim() !== '')) baris.push(cur); }
  if (!baris.length) return { kolom: [], data: [], peringatan };
  const kolom = baris[0].map(s => s.trim());
  const data = [];
  baris.slice(1).forEach((r, i) => {
    if (r.length !== kolom.length)
      peringatan.push(`Baris ${i + 2}: ${r.length} kolom, diharapkan ${kolom.length}` +
        (sep === ',' && r.length > kolom.length ? ' — kemungkinan koma desimal (3,20) memecah kolom; pakai titik atau pemisah ;' : ''));
    const o = {}; kolom.forEach((k, j) => o[k] = r[j] !== undefined ? r[j].trim() : '');
    data.push(o);
  });
  return { kolom, data, peringatan };
}

/* ---------- Pos AWLR: baca format bebas (CSV/JSON dashboard), cocokkan alias kolom */
const BB_ALIAS = {
  nama: ['nama', 'nama_pos', 'pos', 'name', 'stasiun', 'lokasi'],
  lat: ['lat', 'lintang', 'latitude', 'y'],
  lon: ['lon', 'lng', 'bujur', 'longitude', 'x'],
  waspada: ['waspada', 'tmaw', 'siaga3', 'ambang_waspada', 'tma_waspada'],
  siaga: ['siaga', 'tmas', 'siaga2', 'ambang_siaga', 'tma_siaga'],
  awas: ['awas', 'tmaa', 'bahaya', 'siaga1', 'ambang_awas', 'tma_awas', 'tma_bahaya'],
  uid: ['uid', 'id'],
  tma: ['tma', 'tma_m', 'muka_air', 'water_level', 'tinggi_muka_air'],
  waktu: ['waktu', 'waktu_bacaan', 'tanggal', 'timestamp', 'time', 'waktu_utc']
};
function bbAmbil(o, kunci) {
  const peta = {}; Object.keys(o).forEach(k => peta[k.toLowerCase().trim()] = o[k]);
  for (const a of BB_ALIAS[kunci]) if (peta[a] !== undefined && peta[a] !== '') return peta[a];
  return undefined;
}
function bbBacaPos(rekaman) {
  const pos = [], catatan = [];
  rekaman.forEach((o, i) => {
    const nama = bbAmbil(o, 'nama');
    let lat = bbNum(bbAmbil(o, 'lat')), lon = bbNum(bbAmbil(o, 'lon'));
    const p = { id: i, uid: bbAmbil(o, 'uid') !== undefined ? String(bbAmbil(o, 'uid')) : null, nama: nama ? String(nama).trim() : `Pos ${i + 1}`, lat, lon,
      waspada: bbNum(bbAmbil(o, 'waspada')), siaga: bbNum(bbAmbil(o, 'siaga')), awas: bbNum(bbAmbil(o, 'awas')),
      tma: bbNum(bbAmbil(o, 'tma')), waktu: bbAmbil(o, 'waktu') || null, bendera: [], info: [] };
    // Header X/Y tertukar di CSV sumber (X = lintang): tukar bila jelas terbalik untuk Kalsel.
    if (lat !== null && lon !== null && Math.abs(lat) > 90 && Math.abs(lon) <= 10) {
      p.lat = lon; p.lon = lat; p.info.push('koordinat X/Y tertukar, dikoreksi');
    }
    if (p.lat === null || p.lon === null) p.bendera.push('tanpa koordinat');
    const a = [p.waspada, p.siaga, p.awas];
    if (a.some(x => x === null)) p.bendera.push('ambang tidak lengkap');
    else if (!(p.waspada < p.siaga && p.siaga < p.awas)) p.bendera.push('ambang tidak monotonik');
    p.layak = !p.bendera.some(b => b === 'tanpa koordinat' || b.startsWith('ambang'));
    pos.push(p);
    if (p.bendera.length) catatan.push(`⚑ ${p.nama}: ${p.bendera.join(', ')}`);
  });
  const nTukar = pos.filter(p => p.info.length).length;
  return { pos, catatan, info: nTukar ? `${nTukar} pos: koordinat X/Y tertukar, dikoreksi otomatis` : '' };
}

function bbJarakKm(a, b, c, d) {
  const R = 6371, r = Math.PI / 180;
  const x = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(x));
}

/* Level TMA satu pos: null bila tak ada bacaan atau ambang tak layak. */
function bbLevelPos(p) {
  if (!p || !p.layak || p.tma === null || p.tma === undefined) return null;
  if (p.tma >= p.awas) return 3;
  if (p.tma >= p.siaga) return 2;
  if (p.tma >= p.waspada) return 1;
  return 0;
}
/* Rasio keparahan (sama dengan dashboard: pos terparah). */
function bbRasio(p) {
  if (bbLevelPos(p) === null) return null;
  return (p.tma - p.waspada) / (p.awas - p.waspada);
}
/* Waktu bacaan -> "YYYY-MM-DDTHH:MM" (jam WITA) atau null. Sama dengan backend/tma.py waktu_baca():
   ISO (2026-12-23 09:00), D/M/YYYY konvensi Indonesia (ditukar bila bulan > 12, mis. 12/23/2026 9:00
   dari Excel), atau jam saja (HH:MM) dengan tanggal dari berkas. Tanpa jam -> 00:00. */
function bbWaktuIso(teks, tglIso) {
  const s = String(teks === null || teks === undefined ? '' : teks).trim(), z = n => String(n).padStart(2, '0');
  const iso = (y, b, d, h, m) => (b >= 1 && b <= 12 && d >= 1 && d <= 31 && h <= 23 && m <= 59) ? `${y}-${z(b)}-${z(d)}T${z(h)}:${z(m)}` : null;
  let m = s.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[ T]+(\d{1,2})[:.](\d{2}))?/);
  if (m) return iso(+m[1], +m[2], +m[3], +(m[4] || 0), +(m[5] || 0));
  m = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?:[ T]+(\d{1,2})[:.](\d{2}))?/);
  if (m) { let d = +m[1], b = +m[2]; if (d <= 12 && b > 12) [d, b] = [b, d]; return iso(+m[3], b, d, +(m[4] || 0), +(m[5] || 0)); }
  m = s.match(/^(\d{1,2})[:.](\d{2})$/);
  const t = String(tglIso || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m && t) return iso(+t[1], +t[2], +t[3], +m[1], +m[2]);
  if (!s && t) return iso(+t[1], +t[2], +t[3], 0, 0);
  return null;
}
/* ms sejak epoch, jam dibaca sebagai WITA (UTC+8) — tidak bergantung zona waktu peramban. */
function bbWaktuMs(waktu) {
  if (!waktu) return null;
  const s = String(waktu);
  if (/[zZ]|[+-]\d{2}:?\d{2}$/.test(s)) { const t = Date.parse(s); return Number.isFinite(t) ? t : null; }
  const w = bbWaktuIso(s);
  if (!w) return null;
  const t = Date.parse(w + ':00+08:00');
  return Number.isFinite(t) ? t : null;
}
function bbUmurJam(waktu, sekarang) {
  const t = bbWaktuMs(waktu);
  return t === null ? null : (sekarang - t) / 3.6e6;
}
function bbKesegaran(umurJam) {
  if (umurJam === null) return 'tak diketahui';
  if (umurJam <= BB_CONFIG.awlrSegarJam) return 'segar';
  if (umurJam <= BB_CONFIG.awlrBasiJam) return 'lama';
  return 'basi';
}

/* Pos yang mewakili kecamatan: pemetaan manual bila ada, kalau tidak radius terdekat. */
function bbPosKecamatan(kec, pos) {
  const manual = BB_CONFIG.posKecamatan[kec.kec];
  if (manual && manual.length) {
    const n = manual.map(bbNorm);
    return pos.filter(p => n.includes(bbNorm(p.nama)));
  }
  return pos.filter(p => p.lat !== null && p.lon !== null &&
    bbJarakKm(kec.lat, kec.lon, p.lat, p.lon) <= BB_CONFIG.radiusPosKm);
}
/* TMA kecamatan = pos terparah (rasio tertinggi). */
function bbTmaKecamatan(kec, pos, sekarang) {
  const kandidat = bbPosKecamatan(kec, pos);
  const terbaca = kandidat.filter(p => bbLevelPos(p) !== null);
  if (!terbaca.length) return { level: null, pos: null, kandidat: kandidat.length };
  terbaca.sort((a, b) => bbRasio(b) - bbRasio(a));
  const p = terbaca[0];
  return { level: bbLevelPos(p), pos: p, kandidat: kandidat.length,
    kesegaran: bbKesegaran(bbUmurJam(p.waktu, sekarang)) };
}

function bbKelasHujan(mm) {
  if (mm === null || mm === undefined) return null;
  const k = BB_CONFIG.hujanKelas;
  return mm >= k[2] ? 3 : mm >= k[1] ? 2 : mm >= k[0] ? 1 : 0;
}

/* Jenjang zona terpicu untuk satu kecamatan. */
function bbPemicu(levelTma, hujan72) {
  const kh = bbKelasHujan(hujan72);
  if (levelTma === null && kh === null)
    return { kelas: null, status: 'tidak diketahui', sebab: [], lengkap: false };
  const kelas = Math.max(levelTma === null ? 0 : levelTma, kh === null ? 0 : kh);
  const sebab = [];
  if (levelTma) sebab.push('tma');
  if (kh) sebab.push('hujan');
  return { kelas, status: BB_LEVEL[kelas], sebab, lengkap: levelTma !== null && kh !== null };
}

/* ---------- Level berpatokan riwayat genangan + verifikasi ambang AWLR (24 Des 2026)
 * Tingkat riwayat = peluang historis bahwa hujan 7 hari setinggi ini disertai genangan luar biasa
 * (Sentinel-1 vs IMERG, bbRiwayatBanding): < 25 % Normal · 25–50 % Waspada · 50–75 % Siaga · >= 75 % Awas.
 * Level TMA (tangga ambang BWS) dipadukan dengan tingkat riwayat:
 *  - TMA paling banyak satu tingkat di atas riwayat: pakai yang lebih tinggi;
 *  - TMA dua tingkat atau lebih di atas riwayat: ambang pos diragukan (contoh 24 Des: S. Riam Kanan
 *    6,10 m "Awas" padahal lapangan kering) -> pakai tingkat riwayat dan tandai BB_VERIF. TMA tetap
 *    ditampilkan apa adanya, tidak dibuang diam-diam;
 *  - tanpa riwayat: level TMA apa adanya; tanpa TMA: tingkat riwayat. Keduanya null -> null. */
const BB_RIW_JENJANG = [0.25, 0.5, 0.75];
const BB_VERIF = 'ambang dalam verifikasi — cek lapangan';
function bbLevelRiwayat(b) {
  if (!b) return null;
  if (b.peluang === null || b.peluang === undefined) return b.waspada === false ? 0 : null;
  return BB_RIW_JENJANG.filter(j => b.peluang >= j).length;
}
function bbPaduTma(levelTma, levelRiw, posDiragukan) {
  const t = levelTma === undefined ? null : levelTma, r = levelRiw === undefined ? null : levelRiw;
  if (t === null) return { level: r, verifikasi: false, sumber: r === null ? null : 'riwayat', levelTma: t, levelRiw: r };
  if (r === null) return { level: t, verifikasi: !!posDiragukan && t > 0, sumber: 'tma', levelTma: t, levelRiw: r };
  if (t - r >= 2 || (posDiragukan && t > r)) return { level: r, verifikasi: true, sumber: 'riwayat', levelTma: t, levelRiw: r };
  return { level: Math.max(t, r), verifikasi: false, sumber: t > r ? 'tma' : t < r ? 'riwayat' : 'tma+riwayat', levelTma: t, levelRiw: r };
}
/* Pos yang ambangnya diragukan: di kecamatan mana pun yang dikendalikannya, levelnya >= 2 tingkat di
   atas tingkat riwayat. Ambang yang diragukan tidak boleh menaikkan level di kecamatan lain juga
   (24 Des: S. Riam Kanan "Awas" ikut mengangkat Martapura Timur). baris = [{pos, levelTma, levelRiw}]. */
function bbKunciPos(p) { return p.uid !== null && p.uid !== undefined ? String(p.uid) : 'nama:' + p.nama; }
function bbPosDiragukan(baris) {
  const s = new Set();
  (baris || []).forEach(b => { if (b && b.pos && b.levelTma !== null && b.levelTma !== undefined &&
    b.levelRiw !== null && b.levelRiw !== undefined && b.levelTma - b.levelRiw >= 2) s.add(bbKunciPos(b.pos)); });
  return s;
}
/* bbPemicu dengan level paduan: sebab menyebut sumbernya (tma / riwayat), plus tanda verifikasi. */
function bbPemicuPadu(padu, hujan72) {
  const p = bbPemicu(padu ? padu.level : null, hujan72);
  if (padu && padu.level) p.sebab = p.sebab.filter(s => s !== 'tma').concat(padu.sumber === 'tma+riwayat' ? ['tma', 'riwayat'] : [padu.sumber]).sort((a, b) => a === 'hujan' ? 1 : b === 'hujan' ? -1 : 0);
  p.verifikasi = !!(padu && padu.verifikasi);
  return p;
}

/* Taksiran jiwa di zona: penduduk Dukcapil × sebaran GHSL bila data desa ada (Banjarbakula);
   selain itu langsung jumlah jiwa GHSL di zona. null bila tak terbaca (bukan 0). */
function bbJiwa(desa, popZ, popT) {
  if (popZ === null || popZ === undefined) return null;
  if (desa && desa.pend !== null && desa.pend !== undefined) return popT ? Math.round(desa.pend * popZ / popT) : null;
  return Math.round(popZ);
}
/* Dampak satu desa pada metode m ('h','g','s'). zona = baris CSV GEE atau undefined. */
function bbDampakDesa(desa, zona, pemicu, m) {
  const out = { level: pemicu.kelas, km2: null, jiwa: null, bendera: [] };
  if (pemicu.kelas === null) { out.status = 'tidak diketahui'; return out; }
  if (!zona) { out.status = pemicu.kelas ? 'terpicu, zona belum dimuat' : 'normal';
    if (pemicu.kelas) out.bendera.push('zona belum dimuat'); return out; }
  if (pemicu.kelas === 0) {
    out.status = pemicu.lengkap ? 'normal' : 'normal (data sebagian)';
    if (!pemicu.lengkap) out.bendera.push('pemicu tidak lengkap');
    out.km2 = 0; out.jiwa = 0; return out;
  }
  if (m !== 'h' && zona.gfi_status === 'belum_dihitung') {
    out.status = 'terpicu, GFI belum dihitung'; out.bendera.push('GFI belum dihitung'); return out;
  }
  const km2 = bbNum(zona['km2_' + m + pemicu.kelas]);
  const popZ = bbNum(zona['pop_' + m + pemicu.kelas]);
  const popT = bbNum(zona.pop_ghsl);
  out.km2 = km2;
  out.jiwa = bbJiwa(desa, popZ, popT);
  if (km2 === null) { out.status = 'terpicu, zona tak terbaca'; out.bendera.push('kolom zona kosong'); }
  else if (km2 <= 0) { out.status = 'terpicu, zona tak terpetakan'; out.bendera.push('⚑ zona 0 km²'); out.level = 0; }
  else out.status = BB_LEVEL[pemicu.kelas];
  return out;
}

/* Hujan 72 jam per lokasi dari respons Open-Meteo (objek tunggal atau larik). */
function bbHujan72(respon, jam) {
  const arr = Array.isArray(respon) ? respon : [respon];
  return arr.map(r => {
    const v = r && r.hourly && r.hourly.precipitation;
    if (!v || !v.length) return null;
    const ambil = v.slice(0, jam || 72);
    if (ambil.some(x => x === null)) return null;      // jam tanpa data -> tidak diketahui, bukan 0
    return Math.round(ambil.reduce((a, b) => a + b, 0) * 10) / 10;
  });
}

/* ---------- Simulasi hujan naik */
/* Hujan skenario: prakiraan x faktor + tambahan. Prakiraan null tetap null (tidak dikarang). */
function bbHujanSkenario(prak, faktor, tambah) {
  if (prak === null || prak === undefined) return null;
  return Math.round((prak * (faktor || 1) + (tambah || 0)) * 10) / 10;
}
/* Berapa mm hujan 72 jam lagi sampai kecamatan naik ke level berikutnya. */
function bbMarginHujan(pemicu, hujan) {
  if (hujan === null || hujan === undefined || pemicu.kelas === null) return null;
  if (pemicu.kelas >= 3) return { ke: null, mm: 0 };
  const ke = pemicu.kelas + 1;
  return { ke, mm: Math.max(0, Math.round((BB_CONFIG.hujanKelas[ke - 1] - hujan) * 10) / 10) };
}

/* ---------- Riwayat banjir (genangan Sentinel-1 2017–kini vs hujan IMERG 7 hari, per kecamatan)
 * r = api/riwayat.json -> kecamatan[k]. "Genangan luar biasa" = lebih luas dari kebiasaan bulan
 * kalender yang sama dan didahului hujan. Hujan 7 hari dipakai karena satelit sering memotret
 * beberapa hari setelah puncak hujan. Kecamatan dengan < 3 kejadian memakai gabungan sekitar.
 * Nol bukan netral: tanpa kejadian -> ambang null ("belum pernah terlihat"), bukan "aman". */
function bbHujan7(teramati7, teramati72, hujan72, mode) {
  if (mode === 'teramati') return teramati7 === null || teramati7 === undefined ? null : teramati7;
  if (teramati72 === null || teramati72 === undefined || hujan72 === null || hujan72 === undefined) return null;
  return Math.round((teramati72 + hujan72) * 10) / 10;      // ±3 hari lalu (IMERG) + 3 hari ke depan
}
function bbRiwayatBanding(r, hujan7) {
  if (!r) return null;
  const sekitar = r.sumber === 'sekitar' && r.sekitar;
  const st = sekitar ? r.sekitar : r;
  const out = { sumber: sekitar ? 'sekitar' : 'kecamatan', sekitar: sekitar ? r.sekitar.kecamatan : [],
    nLintasan: st.n_lintasan, nBanjir: st.n_banjir, ambang: st.hujan7_p25, min: st.hujan7_min, median: st.hujan7_median,
    hujan7: hujan7 === undefined ? null : hujan7, lewat: null, waspada: null, peluang: null, nSerupa: null, mSerupa: null, mmSerupa: null };
  const ada = hujan7 !== null && hujan7 !== undefined;
  if (ada && out.ambang !== null && out.ambang !== undefined) out.lewat = hujan7 >= out.ambang;
  if (ada && st.tabel) {
    const b = st.tabel.filter(t => t[0] <= hujan7 && t[1] >= 3).pop();     // < 3 pemotretan: terlalu sedikit untuk peluang
    if (b) { out.mmSerupa = b[0]; out.nSerupa = b[1]; out.mSerupa = b[2]; out.peluang = b[2] / b[1]; }
    // ⚠ memakai PELUANG historis, bukan persentil 25: hujan setinggi ambang mulai sering terjadi tanpa genangan.
    out.waspada = out.peluang !== null ? out.peluang >= BB_RIW_PELUANG
      : (out.nBanjir === 0 || (st.tabel.length && hujan7 < st.tabel[0][0])) ? false : null;   // hujan di bawah baris terkecil: jelas tidak
  }
  return out;
}
/* Kalimat untuk publik. */
function bbRiwayatKalimat(b) {
  if (!b) return 'Riwayat banjir belum tersedia.';
  const wil = b.sumber === 'sekitar' ? 'kecamatan ini dan sekitarnya' : 'kecamatan ini';
  if (!b.nBanjir) return `Sejak 2017 satelit belum pernah melihat genangan luar biasa di ${wil} (${bbFmt(b.nLintasan)} kali pemotretan). Ini bukan jaminan aman.`;
  if (b.ambang === null || b.ambang === undefined) return `Satelit melihat genangan luar biasa ${bbFmt(b.nBanjir)} kali di ${wil}, tetapi data hujannya tidak tersedia.`;
  return `Di ${wil}, genangan luar biasa mulai terlihat satelit setelah hujan 7 hari sekitar ${bbFmt(b.ambang)} mm atau lebih ` +
    `(${bbFmt(b.nBanjir)} kejadian sejak 2017; umumnya ${bbFmt(b.median)} mm).`;
}
/* ---------- Proyeksi eskalasi: "kapan naik level bila hujan berlanjut"
 * Tiga jalur, masing-masing jujur tentang batasnya:
 *  (1) hujan 72 jam: level berikutnya butuh hujan 72 jam >= ambang kelas -> berapa mm/hari dan
 *      berapa kali prakiraan. Pada laju tetap, jumlah 72 jam tidak bertambah dengan waktu, jadi
 *      jalur ini dinyatakan sebagai INTENSITAS, bukan hari.
 *  (2) TMA pos pengendali: berapa meter lagi sampai ambang berikutnya. Laju TMA tidak dihitung
 *      selama bacaan hanya harian (tanpa laju tidak ada ETA — tidak dikarang).
 *  (3) riwayat satelit: akumulasi hujan sejak 3 hari lalu (IMERG) + hujan ke depan pada laju
 *      prakiraan, sampai mencapai hujan 7 hari yang DULU >= 50 % disertai genangan luar biasa.
 *      Hari 1–3 = dalam jangkauan prakiraan; hari ke-4 = bila hujan berlanjut setelah prakiraan
 *      berakhir; lebih dari itu keluar dari jendela 7 hari -> ditulis butuh berapa mm/hari.
 * Nol bukan netral: data hilang -> null/"tidak diketahui". */
function bbTargetRiwayat(r) {
  if (!r) return null;
  const st = r.sumber === 'sekitar' && r.sekitar ? r.sekitar : r;
  const t = (st.tabel || []).find(x => x[1] >= 3 && x[2] / x[1] >= BB_RIW_PELUANG);
  return t ? { mm: t[0], n: t[1], m: t[2], sumber: st === r ? 'kecamatan' : 'sekitar' } : null;
}
function bbEskalasi(o) {
  const r1 = x => Math.round(x * 10) / 10;
  const prak = o.prak72 === null || o.prak72 === undefined ? null : o.prak72;
  const out = { kelas: o.kelas, laju: prak === null ? null : r1(prak / 3), sumberLaju: o.sumberLaju || 'prakiraan', hujan: [], tma: null, riwayat: null };
  if (o.kelas === null || o.kelas === undefined) return out;
  for (let k = o.kelas + 1; k <= 3; k++) {
    const mm = BB_CONFIG.hujanKelas[k - 1];
    out.hujan.push({ ke: k, mm72: mm, perHari: r1(mm / 3),
      kurang: o.hujan72 === null || o.hujan72 === undefined ? null : r1(Math.max(0, mm - o.hujan72)),
      kaliPrak: prak && prak > 0 ? r1(mm / prak) : null });
  }
  const pos = o.tmaPos;
  if (pos && o.levelTma !== null && o.levelTma !== undefined && o.levelTma < 3) {
    const amb = [pos.waspada, pos.siaga, pos.awas][o.levelTma];
    if (amb !== null && amb !== undefined && pos.tma !== null && pos.tma !== undefined)
      out.tma = { ke: o.levelTma + 1, ambang: amb, kurang_m: Math.round((amb - pos.tma) * 100) / 100, pos: pos.nama, kesegaran: o.tmaKesegaran || null };
  }
  const tg = bbTargetRiwayat(o.riwKec);
  if (tg) {
    const akum = o.teramati72 === null || o.teramati72 === undefined ? null : o.teramati72;
    const R = { target: tg.mm, n: tg.n, m: tg.m, sumber: tg.sumber, akum, hari: null, status: null, perluHarian: null };
    if (akum === null) R.status = 'tak_diketahui';
    else if (akum >= tg.mm) R.status = 'sudah';
    else if (out.laju === null) R.status = 'laju_tak_diketahui';
    else {
      R.perluHarian = r1((tg.mm - akum) / 4);
      if (out.laju < 0.5) R.status = 'tidak';
      else {
        R.hari = r1((tg.mm - akum) / out.laju);
        R.status = R.hari <= 3 ? 'prakiraan' : R.hari <= 4 ? 'lanjut' : 'tidak_7hari';
      }
    }
    out.riwayat = R;
  } else if (o.riwKec) {
    // Tidak ada hujan 7 hari yang dulu >= 50 % disertai genangan luar biasa: sebutkan peluang tertinggi.
    const st = o.riwKec.sumber === 'sekitar' && o.riwKec.sekitar ? o.riwKec.sekitar : o.riwKec;
    const t = (st.tabel || []).filter(x => x[1] >= 3).sort((a, b) => b[2] / b[1] - a[2] / a[1] || b[0] - a[0])[0];
    if (t) out.riwayat = { status: 'jarang', target: t[0], n: t[1], m: t[2], sumber: st === o.riwKec ? 'kecamatan' : 'sekitar' };
  }
  return out;
}
/* Kalimat publik (teks polos; UI dan pesan WA memakai yang sama). */
function bbKalimatEskalasi(e) {
  const L = [];
  if (!e || e.kelas === null || e.kelas === undefined) return ['Proyeksi tidak tersedia: level saat ini tidak diketahui.'];
  const lj = e.laju === null ? null : bbFmt(e.laju, 1), W = e.sumberLaju === 'skenario' ? 'hujan skenario' : 'prakiraan';
  if (e.kelas >= 3) L.push('Sudah di level tertinggi (Awas): siapkan/teruskan evakuasi, pantau TMA dan informasi BPBD.');
  else if (e.hujan.length) {
    const h = e.hujan[0];
    L.push(`Naik ke ${BB_LEVEL[h.ke]} bila hujan 72 jam mencapai ≥ ${bbFmt(h.mm72)} mm (rata-rata ≥ ${bbFmt(h.perHari)} mm/hari` +
      (h.kaliPrak !== null ? `, ±${bbFmt(h.kaliPrak, 1)}× ${W}` : '') + ')' +
      (h.kurang !== null ? `; kurang ${bbFmt(h.kurang)} mm dari hujan 72 jam saat ini.` : '.') +
      (lj === null ? '' : ` ${W === 'prakiraan' ? 'Prakiraan kini' : 'Hujan skenario'} ±${lj} mm/hari` + (h.kaliPrak !== null && h.kaliPrak <= 1 ? ' — sudah cukup untuk naik level.' : ` — belum cukup bila hujan tetap seperti ${W}.`)));
    if (e.hujan[1]) L.push(`Naik ke ${BB_LEVEL[e.hujan[1].ke]} bila hujan 72 jam ≥ ${bbFmt(e.hujan[1].mm72)} mm (≥ ${bbFmt(e.hujan[1].perHari)} mm/hari).`);
  }
  if (e.tma) L.push(`TMA ${e.tma.pos}: naik ke ${BB_LEVEL[e.tma.ke]} bila muka air naik ${e.tma.kurang_m <= 0 ? '0' : bbFmt(e.tma.kurang_m, 2)} m lagi (ambang ${bbFmt(e.tma.ambang, 2)} m)` +
    (e.tma.kesegaran && e.tma.kesegaran !== 'segar' ? ` — ⚠ bacaan ${e.tma.kesegaran}, laju naik tidak diketahui.` : ' — laju naik belum bisa dihitung dari bacaan harian.'));
  const R = e.riwayat;
  if (R) {
    const dasar = `riwayat satelit${R.sumber === 'sekitar' ? ' (kec. sekitar)' : ''}: dulu ${bbFmt(R.m)} dari ${bbFmt(R.n)} kali hujan 7 hari ≥ ${bbFmt(R.target)} mm disertai genangan luar biasa`;
    const tx = {
      sudah: `Hujan 3 hari terakhir (±${bbFmt(R.akum)} mm) sudah melewati ${bbFmt(R.target)} mm — ${dasar}. Genangan luar biasa mungkin sedang terjadi.`,
      prakiraan: `Bila hujan berlanjut seperti ${W}, akumulasi mencapai ${bbFmt(R.target)} mm dalam ±${bbFmt(Math.max(1, Math.ceil(R.hari)))} hari (${dasar}).`,
      lanjut: `Bila hujan terus seperti ${W} sampai hari ke-4 (melewati jangkauan 3 hari), akumulasi mencapai ${bbFmt(R.target)} mm (${dasar}).`,
      tidak_7hari: `Pada laju ${W}, akumulasi belum mencapai ${bbFmt(R.target)} mm dalam seminggu; perlu ±${bbFmt(R.perluHarian, 0)} mm/hari selama 4 hari ke depan (${dasar}).`,
      tidak: `${W === 'prakiraan' ? 'Prakiraan' : 'Skenario'} hampir tanpa hujan; ambang riwayat ${bbFmt(R.target)} mm baru tercapai bila hujan ±${bbFmt(R.perluHarian, 0)} mm/hari selama 4 hari (${dasar}).`,
      laju_tak_diketahui: `Prakiraan tidak tersedia, jadi waktu mencapai ${bbFmt(R.target)} mm tidak bisa dihitung (${dasar}).`,
      tak_diketahui: `Hujan 3 hari terakhir tidak diketahui (IMERG), jadi waktu mencapai ${bbFmt(R.target)} mm tidak bisa dihitung.`,
      jarang: `Riwayat satelit${R.sumber === 'sekitar' ? ' (kec. sekitar)' : ''}: hujan lokal jarang memicu genangan luar biasa di sini — paling sering ${bbFmt(R.m)} dari ${bbFmt(R.n)} kali (${bbFmt(100 * R.m / R.n)} %) pada hujan 7 hari ≥ ${bbFmt(R.target)} mm. Banjir di sini lebih ditentukan muka air sungai/kiriman hulu: pantau TMA.`
    };
    L.push(tx[R.status]);
  }
  return L;
}

/* ---------- Simulasi genangan berbasis riwayat banjir (Sentinel-1 2017–kini)
 * r.kurva / r.sekitar.kurva = [hujan7_min, n, fraksi_basah_p50, p90, kelebihan_p50, p90]:
 * di antara pemotretan dengan hujan 7 hari >= x mm, berapa bagian lahan landai kecamatan yang
 * basah (dan berapa di atas kebiasaan bulan itu). Baris yang dipakai = x terbesar <= hujan 7 hari
 * skenario dengan >= 3 pemotretan. Luas km² = fraksi x lahan landai. Lalu dicari kenaikan muka
 * air seragam (simulasi FABDEM) yang menghasilkan luas setara di kecamatan itu -> sebaran
 * spasialnya mengikuti medan. null = tidak ada dasar (bukan 0). */
function bbKurvaRiwayat(r, hujan7) {
  if (!r || hujan7 === null || hujan7 === undefined) return null;
  const st = r.sumber === 'sekitar' && r.sekitar ? r.sekitar : r;
  const b = (st.kurva || []).filter(t => t[0] <= hujan7 && t[1] >= 3).pop();
  if (!b) return null;
  return { mm: b[0], n: b[1], f50: b[2], f90: b[3], a50: b[4], a90: b[5], sumber: st === r ? 'kecamatan' : 'sekitar' };
}
/* titik = [[dh_m, km2], ...] naik menurut dh (tanpa [0,0]; ditambahkan di sini). */
function bbSetaraDh(km2, titik) {
  if (km2 === null || km2 === undefined || !titik || !titik.length) return null;
  const t = [[0, 0]].concat(titik.filter(x => x[1] !== null && x[1] !== undefined));
  if (km2 <= 0) return { dh: 0, lewat: false };
  for (let i = 1; i < t.length; i++) {
    if (t[i][1] >= km2) {
      const [x0, y0] = t[i - 1], [x1, y1] = t[i];
      return { dh: Math.round((y1 === y0 ? x1 : x0 + (km2 - y0) * (x1 - x0) / (y1 - y0)) * 100) / 100, lewat: false };
    }
  }
  return { dh: t[t.length - 1][0], lewat: true };
}
/* Luas tergenang satu desa pada kenaikan dh (interpolasi linear skenario FABDEM desa itu). */
function bbDesaPadaDh(titik, dh) {
  if (dh === null || dh === undefined || !titik || !titik.length) return null;
  const t = [[0, 0]].concat(titik.map(x => [x[0], x[1] === null || x[1] === undefined ? 0 : x[1]]));
  if (dh >= t[t.length - 1][0]) return t[t.length - 1][1];
  for (let i = 1; i < t.length; i++) if (t[i][0] >= dh) {
    const [x0, y0] = t[i - 1], [x1, y1] = t[i];
    return Math.round((y0 + (dh - x0) * (y1 - y0) / (x1 - x0)) * 1000) / 1000;
  }
  return null;
}
function bbSimRiwayat(r, hujan7, lahanKm2, titikKec) {
  const k = bbKurvaRiwayat(r, hujan7);
  if (!k) return null;
  const lahan = lahanKm2 === null || lahanKm2 === undefined ? null : lahanKm2;
  const km50 = lahan === null || k.f50 === null ? null : Math.round(k.f50 * lahan * 100) / 100;
  const km90 = lahan === null || k.f90 === null ? null : Math.round(k.f90 * lahan * 100) / 100;
  return Object.assign(k, { hujan7, lahan, km50, km90, s50: bbSetaraDh(km50, titikKec), s90: bbSetaraDh(km90, titikKec) });
}

/* ---------- Pesan WhatsApp */
function bbFmt(x, d) {
  if (x === null || x === undefined || !Number.isFinite(x)) return '–';
  return x.toLocaleString('id-ID', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 });
}
function bbEmoji(level) { return ['🟢', '🟡', '🟠', '🔴'][level] || '⚪'; }
function bbPesanKecamatan(kec, hasil, ctx) {
  const terpicu = hasil.filter(h => h.dampak.level > 0).sort((a, b) =>
    b.dampak.level - a.dampak.level || (b.dampak.jiwa || 0) - (a.dampak.jiwa || 0));
  const lv = terpicu.length ? terpicu[0].dampak.level : (ctx.pemicu.kelas === null ? null : 0);
  const L = [];
  L.push(`${bbEmoji(lv)} *PERINGATAN DINI BANJIR — ${lv === null ? 'DATA TIDAK LENGKAP' : BB_LEVEL[lv].toUpperCase()}*`);
  L.push(`Kec. ${titleCase(kec.kec)}, ${titleCase(kec.kab)}`);
  L.push(`Waktu: ${ctx.waktu} WITA`);
  const s = [];
  if (ctx.tma.pos) s.push(`TMA ${ctx.tma.pos.nama} ${bbFmt(ctx.tma.pos.tma, 2)} m (Waspada ${bbFmt(ctx.tma.pos.waspada, 2)} · Siaga ${bbFmt(ctx.tma.pos.siaga, 2)} · Awas ${bbFmt(ctx.tma.pos.awas, 2)} m)` +
    (ctx.tma.kesegaran && ctx.tma.kesegaran !== 'segar' ? ` ⚠ bacaan ${ctx.tma.kesegaran}` : ''));
  else s.push('TMA: tidak ada pos AWLR terbaca');
  s.push(ctx.hujan72 === null ? 'Hujan 72 jam: tidak tersedia' : `Hujan ${ctx.modeHujan} 72 jam: ${bbFmt(ctx.hujan72, 0)} mm`);
  L.push('Pemicu: ' + s.join(' | '));
  if (ctx.padu && ctx.padu.verifikasi && ctx.tma.pos)
    L.push(`⚠ ${BB_VERIF.charAt(0).toUpperCase() + BB_VERIF.slice(1)}: menurut ambang pos ${ctx.tma.pos.nama} TMA setara ${BB_LEVEL[ctx.padu.levelTma]}, ` +
      `tetapi riwayat genangan di sini hanya mendukung ${ctx.padu.levelRiw === null ? 'tingkat yang belum diketahui' : BB_LEVEL[ctx.padu.levelRiw]}. Level di atas mengikuti riwayat; mohon dicek di lapangan.`);
  if (ctx.riwayat && ctx.riwayat.nBanjir && ctx.riwayat.ambang !== null)
    L.push(`Riwayat satelit: genangan luar biasa biasanya mulai setelah hujan 7 hari ≥ ${bbFmt(ctx.riwayat.ambang)} mm` +
      `${ctx.riwayat.sumber === 'sekitar' ? ' (kec. sekitar)' : ''}` +
      (ctx.riwayat.hujan7 !== null ? ` — hujan 7 hari kini ±${bbFmt(ctx.riwayat.hujan7)} mm` +
        (ctx.riwayat.peluang !== null ? `; dulu ${bbFmt(100 * ctx.riwayat.peluang)} % hujan setinggi ini disertai genangan${ctx.riwayat.waspada ? ' ⚠' : ''}` : '') : ''));
  if (terpicu.length) {
    const tot = terpicu.reduce((a, h) => a + (h.dampak.jiwa || 0), 0);
    const km = terpicu.reduce((a, h) => a + (h.dampak.km2 || 0), 0);
    L.push(`Zona genangan aktif (${BB_METODE[ctx.metode]}): ${terpicu.length} desa/kel, ±${bbFmt(km, 1)} km², ±${bbFmt(tot)} jiwa`);
    terpicu.slice(0, 10).forEach(h => L.push(`• ${titleCase(h.desa.desa)} — ${bbFmt(h.dampak.km2, 2)} km², ±${bbFmt(h.dampak.jiwa)} jiwa`));
    if (terpicu.length > 10) L.push(`• … dan ${terpicu.length - 10} desa/kel lain`);
  } else if (lv === 0) L.push('Tidak ada zona genangan terpicu.');
  const nihil = hasil.filter(h => h.dampak.bendera.includes('⚑ zona 0 km²')).length;
  if (nihil) L.push(`⚑ ${nihil} desa terpicu tetapi zonanya tak terpetakan (bukan berarti aman).`);
  if (ctx.eskalasi) { const ek = bbKalimatEskalasi(ctx.eskalasi); if (ek.length) { L.push('Ke depan:'); ek.forEach(t => L.push('• ' + t)); } }
  L.push('');
  L.push('_Model indikatif (uji Banjarbakula, EWS Banjir Kalsel). Konfirmasi ke BPBD setempat._');
  return { level: lv, teks: L.join('\n') };
}
function titleCase(s) { return String(s || '').toLowerCase().replace(/(^|[\s\-(])([a-z])/g, (m, a, b) => a + b.toUpperCase()); }

function bbNomorWa(s) {
  let d = String(s || '').replace(/\D/g, '');
  if (d.startsWith('0')) d = '62' + d.slice(1);
  return /^62\d{8,13}$/.test(d) ? d : null;
}
function bbTautanWa(nomor, teks) {
  return 'https://wa.me/' + (nomor || '') + '?text=' + encodeURIComponent(teks);
}
/* Perlu kirim? Level naik selalu; level sama hanya setelah cooldown; turun -> pesan pemulihan opsional. */
function bbPerluKirim(riwayat, kec, level, sekarang) {
  if (level === null || level === undefined) return { kirim: false, alasan: 'level tidak diketahui' };
  const r = riwayat[kec];
  if (!r) return { kirim: level > 0, alasan: level > 0 ? 'peringatan pertama' : 'normal' };
  if (level > r.level) return { kirim: true, alasan: 'level naik' };
  if (level < r.level) return { kirim: true, alasan: 'level turun (pembaruan)' };
  const jam = (sekarang - r.waktu) / 3.6e6;
  return jam >= BB_CONFIG.waCooldownJam && level > 0
    ? { kirim: true, alasan: `pengulangan setelah ${Math.floor(jam)} jam` }
    : { kirim: false, alasan: `sudah dikirim ${bbFmt(jam, 1)} jam lalu` };
}
/* ---------- Detail desa (panel saat poligon diklik) */
const BB_PDD = ['Tidak/belum sekolah', 'SD (tamat/belum)', 'SLTP', 'SLTA', 'Diploma/Sarjana+'];
const BB_KERJA = ['Belum/tidak bekerja', 'Pertanian/peternakan', 'Nelayan', 'Wiraswasta', 'Pelajar/mahasiswa',
  'ASN/guru/nakes', 'Pensiunan', 'Lainnya'];

/* Status desa pada ketiga metode sekaligus — supaya HAND, GFI dan irisan bisa dibandingkan. */
function bbRingkasDesa(desa, zona, pemicu) {
  const o = {}; ['h', 'g', 's'].forEach(m => o[m] = bbDampakDesa(desa, zona, pemicu, m)); return o;
}
/* Tabel zona berjenjang Z1..Z3 × metode: km², % lahan, taksiran jiwa. null bila tak terbaca. */
function bbTabelZona(desa, zona) {
  if (!zona) return null;
  const lahan = bbNum(zona.km2_lahan), popT = bbNum(zona.pop_ghsl);
  return [1, 2, 3].map(k => {
    const r = { kelas: k };
    ['h', 'g', 's'].forEach(m => {
      const km2 = bbNum(zona['km2_' + m + k]), pz = bbNum(zona['pop_' + m + k]);
      r[m] = { km2, pct: km2 !== null && lahan ? km2 / lahan : null,
        jiwa: bbJiwa(desa, pz, popT) };
    });
    return r;
  });
}
/* Perkiraan struktur umur & jenis kelamin untuk desa TANPA data Dukcapil rinci:
   proporsi WorldPop 2020 (kolom wp_* CSV zona) × jumlah jiwa desa (GHSL 2020; bila GHSL kosong,
   jumlah WorldPop sendiri). null bila kolom WorldPop belum ada/0 — bukan 0. */
function bbProfilPerkiraan(zona) {
  if (!zona) return null;
  const t = bbNum(zona.wp_total);
  if (!t) return null;
  const jiwa = bbNum(zona.pop_ghsl) !== null ? bbNum(zona.pop_ghsl) : t;
  const f = k => { const v = bbNum(zona[k]); return v === null ? null : v / t; };
  const o = { jiwa: Math.round(jiwa), sumber: 'WorldPop 2020 × GHSL 2020' };
  [['lk', 'wp_lk'], ['pr', 'wp_pr'], ['b04', 'wp_b04'], ['a514', 'wp_a514'], ['l65', 'wp_l65']].forEach(([a, b]) => {
    const p = f(b); o['p' + a] = p; o[a] = p === null ? null : Math.round(p * jiwa);
  });
  o.rentan = o.b04 !== null && o.l65 !== null ? o.b04 + o.l65 : null;
  o.pRentan = o.pb04 !== null && o.pl65 !== null ? o.pb04 + o.pl65 : null;
  return o;
}
/* Profil masyarakat (Dukcapil 2020 sem. 1). Pembagi 0 -> null, bukan 0. */
function bbProfilDesa(p) {
  const bagi = (a, b) => (a === null || a === undefined || !b) ? null : a / b;
  const sum = a => Array.isArray(a) ? a.reduce((x, y) => x + y, 0) : null;
  return {
    kepadatan: bagi(p.pend, p.luas),
    anggotaKk: bagi(p.pend, p.kk),
    rasioJk: bagi(p.lk, p.pr) === null ? null : 100 * p.lk / p.pr,
    pBalita: bagi(p.b04, p.pend), pAnak: bagi(p.a514, p.pend), pLansia: bagi(p.l65, p.pend),
    rentan: (p.b04 == null || p.l65 == null) ? null : p.b04 + p.l65,
    pRentan: (p.b04 == null || p.l65 == null) ? null : bagi(p.b04 + p.l65, p.pend),
    pPetaniNelayan: Array.isArray(p.kerja) ? bagi(p.kerja[1] + p.kerja[2], sum(p.kerja)) : null,
    pdd: Array.isArray(p.pdd) ? p.pdd.map((v, i) => ({ label: BB_PDD[i], n: v, p: bagi(v, sum(p.pdd)) })) : null,
    kerja: Array.isArray(p.kerja) ? p.kerja.map((v, i) => ({ label: BB_KERJA[i], n: v, p: bagi(v, sum(p.kerja)) })) : null
  };
}
function bbPesanDesa(p, ringkas, ctx) {
  const d = ringkas[ctx.metode], lv = d.level, pr = bbProfilDesa(p);
  const L = [];
  if (ctx.uji) L.push('*[UJI — SKENARIO, BUKAN PERINGATAN NYATA]*');
  L.push(`${bbEmoji(lv)} *PERINGATAN DINI BANJIR — ${lv === null ? 'DATA TIDAK LENGKAP' : BB_LEVEL[lv].toUpperCase()}*`);
  L.push(`${titleCase(p.desa)}, Kec. ${titleCase(p.kec)}, ${titleCase(p.kab)}`);
  L.push(`Waktu: ${ctx.waktu} WITA`);
  L.push('Pemicu: ' + (ctx.tma && ctx.tma.pos ? `TMA ${ctx.tma.pos.nama} ${bbFmt(ctx.tma.pos.tma, 2)} m` : 'TMA tidak terbaca') +
    ' | ' + (ctx.hujan72 === null ? 'hujan 72 jam tidak tersedia' : `hujan ${ctx.modeHujan} 72 jam ${bbFmt(ctx.hujan72)} mm`));
  if (lv > 0) L.push(`Zona genangan aktif (${BB_METODE[ctx.metode]}): ±${bbFmt(d.km2, 2)} km², ±${bbFmt(d.jiwa)} jiwa`);
  else L.push(`Status: ${d.status}`);
  if (p.pend !== null && p.pend !== undefined)
    L.push(`Penduduk ${bbFmt(p.pend)} jiwa (${bbFmt(p.kk)} KK); balita+lansia ±${bbFmt(pr.rentan)} jiwa perlu didahulukan.`);
  else if (ctx.umur && ctx.umur.rentan !== null)
    L.push(`Perkiraan penduduk ±${bbFmt(ctx.umur.jiwa)} jiwa; balita+lansia ±${bbFmt(ctx.umur.rentan)} jiwa perlu didahulukan (perkiraan ${ctx.umur.sumber}).`);
  else L.push('Data penduduk rinci desa ini belum tersedia; jiwa di atas perkiraan GHSL 2020.');
  if (ctx.eskalasi) { const ek = bbKalimatEskalasi(ctx.eskalasi); if (ek.length) { L.push('Ke depan:'); ek.forEach(t => L.push('• ' + t)); } }
  L.push('', '_Model indikatif (EWS Banjir Kalsel). Konfirmasi ke BPBD setempat._');
  return { level: lv, teks: L.join('\n') };
}
/* === BB-CORE:END === */
if (typeof module !== 'undefined') module.exports = { BB_CONFIG, BB_LEVEL, bbCsvParse, bbBacaPos, bbLevelPos,
  bbRasio, bbTmaKecamatan, bbKelasHujan, bbPemicu, bbDampakDesa, bbHujan72, bbPesanKecamatan, bbNomorWa,
  bbTautanWa, bbPerluKirim, bbKesegaran, bbUmurJam, bbWaktuIso, bbWaktuMs, bbNum, titleCase,
  bbRingkasDesa, bbTabelZona, bbProfilDesa, bbPesanDesa, bbHujanSkenario, bbMarginHujan,
  bbRiwayatBanding, bbRiwayatKalimat, bbHujan7, BB_RIW_PELUANG, bbJiwa, BB_BANJARBAKULA, bbDalamWilayah, bbProfilPerkiraan,
  bbTargetRiwayat, bbEskalasi, bbKalimatEskalasi, bbKurvaRiwayat, bbSetaraDh, bbDesaPadaDh, bbSimRiwayat,
  BB_RIW_JENJANG, BB_VERIF, bbLevelRiwayat, bbPaduTma, bbPemicuPadu, bbPosDiragukan, bbKunciPos };

