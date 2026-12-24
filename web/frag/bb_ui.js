/* === BB-UI:BEGIN === Antarmuka EWS Banjir Kalimantan Selatan (butuh Leaflet, BB_DESA, BB_KEC, BB_KEC_GARIS) */
(function () {
  const $ = id => document.getElementById(id);
  const KUNCI = { tma: 'bb_awlr_v1', kontak: 'bb_kontak_v1', riw: 'bb_riwayat_wa_v1', wil: 'bb_wilayah_v1' };
  const simpan = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* mode privat */ } };
  const muat = (k, d) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } };
  const kunciKec = k => k.kab + '|' + k.kec;
  const WARNA = ['#c7e9c0', '#fee08b', '#fc8d59', '#d73027'], NA = '#bdbdbd';
  const VERIF = '#a78bfa', VERIF_GARIS = '#6d28d9';   // ungu: ambang dalam verifikasi — cek lapangan

  const S = {
    metode: 'h', modeHujan: 'prakiraan', skenarioMm: 150, faktor: 1.5, tambahMm: 0,
    zona: null, zonaInfo: null, pos: [], posCatatan: [], posSumber: null,
    hujanPrak: null, hujanWaktu: null, hujanGagal: null,
    api: String(window.EWS_API || '').replace(/\/$/, ''), dinamis: null, dinKec: {}, tmaApi: null, apiInfo: null,
    kontak: muat(KUNCI.kontak, {}), riwayat: muat(KUNCI.riw, {}), log: muat(KUNCI.riw + '_log', []),
    hasil: [], urut: { kol: 'lv', arah: -1 }, pilih: null, risiko: null, risikoInfo: null, desaPilih: null,
    riwBanjir: null, gen: null, genSk: 'mati',
    wil: (location.hash.match(/wil=([^&]+)/) || [])[1] ? decodeURIComponent(location.hash.match(/wil=([^&]+)/)[1]) : muat(KUNCI.wil, 'KALSEL')
  };
  const desaPerKec = {}, fiturDesa = {};
  const KAB = [...new Set(BB_DESA.features.map(f => f.properties.kab))].sort();
  if (S.wil !== 'KALSEL' && S.wil !== 'BANJARBAKULA' && !KAB.includes(S.wil)) S.wil = 'KALSEL';
  const diWil = (kab, kec) => bbDalamWilayah(kab, S.wil, kec);
  const NAMA_WIL = () => S.wil === 'KALSEL' ? 'Kalimantan Selatan' : S.wil === 'BANJARBAKULA' ? 'Kawasan Banjarbakula' : titleCase(S.wil);
  const kecWil = () => BB_KEC.filter(k => diWil(k.kab, k.kec));
  BB_DESA.features.forEach(f => fiturDesa[f.properties.kode] = f);
  BB_DESA.features.forEach(f => { const k = f.properties.kab + '|' + f.properties.kec; (desaPerKec[k] = desaPerKec[k] || []).push(f); });

  /* ---------------- PETA */
  const peta = L.map('bbMap', { preferCanvas: true });
  /* Peta dasar tanpa kunci API (CARTO kini menampilkan "API KEY REQUIRED" di domain publik). */
  const SUMBER = ' | Batas desa BIG 2020 | Zona MERIT Hydro/JRC';
  const dasar = {
    'Abu-abu (Esri)': L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
      { maxZoom: 16, attribution: 'Tiles &copy; Esri' + SUMBER }),
    'OpenStreetMap': L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      { maxZoom: 19, attribution: '&copy; OpenStreetMap' + SUMBER }),
    'Citra satelit (Esri)': L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      { maxZoom: 18, attribution: 'Tiles &copy; Esri, Maxar' + SUMBER })
  };
  dasar['Abu-abu (Esri)'].addTo(peta);
  L.control.layers(dasar, null, { position: 'topright', collapsed: true }).addTo(peta);
  const lapDesa = L.geoJSON(BB_DESA, { style: () => ({ weight: 0.4, color: '#fff', fillColor: NA, fillOpacity: 0.7 }),
    onEachFeature: (f, l) => l.on('click', () => bukaDesa(f.properties.kode)) }).addTo(peta);
  L.geoJSON(BB_KEC_GARIS, { style: { color: '#555', weight: 0.9, fill: false }, interactive: false }).addTo(peta);
  const lapPos = L.layerGroup().addTo(peta);
  const lapSorot = L.layerGroup().addTo(peta);
  const lapS1 = L.layerGroup().addTo(peta);
  function fitWil() {
    const fs = BB_DESA.features.filter(f => diWil(f.properties.kab, f.properties.kec));
    if (fs.length) peta.fitBounds(L.geoJSON({ type: 'FeatureCollection', features: fs }).getBounds());
  }
  fitWil();
  const GEN_KELAS = [['≤ 0,5 m', 'rgba(158,202,225,.85)'], ['0,5–1 m', 'rgba(66,146,198,.9)'], ['1–2 m', 'rgba(8,81,156,.9)'], ['> 2 m', 'rgba(8,48,107,.95)']];
  const leg = L.control({ position: 'bottomleft' });
  const HP = window.matchMedia && window.matchMedia('(max-width: 900px)').matches;
  leg.onAdd = () => { const d = L.DomUtil.create('div', 'legend');
    d.innerHTML = `<details${HP ? '' : ' open'}><summary>Legenda · status desa</summary>` + BB_LEVEL.map((n, i) => `<i style="background:${WARNA[i]}"></i>${n}`).join('<br>') +
      `<br><i style="background:${NA}"></i>Tidak diketahui<br><i style="background:#fc8d59;opacity:.35;border-style:dashed"></i>Terpicu, zona belum ada/0 km²<br>` +
      `<i style="background:${VERIF};border-color:${VERIF_GARIS}"></i>Ambang dalam verifikasi — cek lapangan<br>` +
      '<span style="font-size:11px;color:#555">● pos AWLR (warna = level)</span>' +
      '<br><i style="background:none;border:2px solid #1d4ed8"></i>Genangan teramati Sentinel-1' +
      '<br><b style="font-size:11px">Genangan dari muka air sungai</b><br>' + GEN_KELAS.map(k => `<i style="background:${k[1]}"></i>${k[0]}`).join('<br>') +
      '</details>'; L.DomEvent.disableClickPropagation(d); return d; };
  leg.addTo(peta);
  let lapGen = null;
  peta.createPane('genangan'); peta.getPane('genangan').style.zIndex = 450; peta.getPane('genangan').style.pointerEvents = 'none';   // di atas poligon desa, di bawah penanda pos
  const kendaliGen = L.control({ position: 'topright' });
  kendaliGen.onAdd = () => { const d = L.DomUtil.create('div', 'legend gen-ctl');
    d.innerHTML = '<label style="font-weight:600;font-size:12px">Genangan dari AWLR + FABDEM<br><select id="bbGenSel" style="max-width:210px"><option value="mati">— mati —</option></select></label>';
    L.DomEvent.disableClickPropagation(d); return d; };
  kendaliGen.addTo(peta);

  const uji = () => S.modeHujan === 'naik' || S.modeHujan === 'seragam';
  const labelHujan = () => S.modeHujan === 'seragam' ? `SIMULASI seragam ${bbFmt(S.skenarioMm)} mm`
    : S.modeHujan === 'naik' ? `SIMULASI prakiraan ×${bbFmt(S.faktor, 2)}${S.tambahMm ? ' + ' + bbFmt(S.tambahMm) + ' mm' : ''}`
    : S.modeHujan === 'teramati' ? 'teramati IMERG' : 'prakiraan';

  const labelModeHujan = () => uji() ? labelHujan() : S.modeHujan === 'teramati' ? 'teramati IMERG' : 'prakiraan';

  /* ---------------- HITUNG */
  function hitung() {
    const now = Date.now();
    // Tahap 1: TMA, hujan dan tingkat riwayat genangan tiap kecamatan.
    const pra = BB_KEC.map((kec, i) => {
      const tma = bbTmaKecamatan(kec, S.pos, now);
      const din = S.dinKec[kunciKec(kec)] || null;
      // Prakiraan: Open-Meteo langsung dari peramban; cadangan GFS dari server (GitHub Actions).
      const prak = S.hujanPrak ? S.hujanPrak[i] : (din && din.rain_fcst72_mm !== undefined ? din.rain_fcst72_mm : null);
      const hujan = S.modeHujan === 'seragam' ? S.skenarioMm : S.modeHujan === 'naik' ? bbHujanSkenario(prak, S.faktor, S.tambahMm)
        : S.modeHujan === 'teramati' ? (din ? din.rain72_mm : null) : prak;
      const hujan7 = bbHujan7(din ? din.rain7d_mm : null, din ? din.rain72_mm : null, hujan, S.modeHujan);
      const riwKec = S.riwBanjir && S.riwBanjir.kecamatan ? S.riwBanjir.kecamatan[kunciKec(kec)] || null : null;
      const riw = bbRiwayatBanding(riwKec, hujan7);
      return { kec, tma, din, prak, hujan, hujan7, riwKec, riw, levelRiw: bbLevelRiwayat(riw) };
    });
    // Tahap 2: pos yang ambangnya jauh di atas riwayat genangan -> "ambang dalam verifikasi — cek lapangan".
    S.posRagu = bbPosDiragukan(pra.map(x => ({ pos: x.tma.pos, levelTma: x.tma.level, levelRiw: x.levelRiw })));
    // Daftar dari server (peta genangan, prakiraan GFS) digabung supaya peta dan tabel memakai pos yang sama.
    if (S.gen && S.gen.verifikasi) Object.keys(S.gen.verifikasi).forEach(u => S.posRagu.add(String(u)));
    S.hasil = pra.map(x => {
      const { kec, tma, din, prak, hujan, hujan7, riwKec, riw } = x;
      const padu = bbPaduTma(tma.level, x.levelRiw, !!(tma.pos && S.posRagu.has(bbKunciPos(tma.pos))));
      const pemicu = bbPemicuPadu(padu, hujan);
      const desa = (desaPerKec[kunciKec(kec)] || []).map(f => ({ desa: f.properties, f,
        dampak: bbDampakDesa(f.properties, S.zona ? S.zona[f.properties.kode] : undefined, pemicu, S.metode) }));
      const terpicu = desa.filter(d => d.dampak.level > 0);
      const lv = pemicu.kelas === null ? null : (terpicu.length ? Math.max(...terpicu.map(d => d.dampak.level)) : 0);
      // Laju hujan ke depan: prakiraan, atau hujan skenario bila mode simulasi (agar proyeksi ikut skenario).
      // Ambang yang sedang diverifikasi tidak dipakai untuk "berapa meter lagi ke ambang berikutnya".
      const esk = bbEskalasi({ kelas: pemicu.kelas, levelTma: padu.verifikasi ? null : tma.level, tmaPos: tma.pos, tmaKesegaran: tma.kesegaran,
        hujan72: hujan, prak72: uji() ? hujan : prak, sumberLaju: uji() ? 'skenario' : 'prakiraan', teramati72: din ? din.rain72_mm : null, riwKec });
      return { kec, tma, hujan, hujan7, prak, din, padu, pemicu, desa, lv, riw, riwKec, esk, margin: bbMarginHujan(pemicu, hujan), nTerpicu: terpicu.length,
        jiwa: terpicu.reduce((a, d) => a + (d.dampak.jiwa || 0), 0),
        km2: terpicu.reduce((a, d) => a + (d.dampak.km2 || 0), 0),
        jiwaNull: terpicu.some(d => d.dampak.jiwa === null) };
    });
  }

  /* ---------------- GAMBAR */
  function gambarPeta() {
    const per = {}, ver = {}; S.hasil.forEach(h => h.desa.forEach(d => { per[d.desa.kode] = d.dampak; if (h.padu.verifikasi) ver[d.desa.kode] = h; }));
    lapDesa.setStyle(f => {
      const d = per[f.properties.kode];
      if (ver[f.properties.kode]) return { fillColor: VERIF, fillOpacity: .55, weight: .8, color: VERIF_GARIS, dashArray: null };
      if (!d || d.level === null) return { fillColor: NA, fillOpacity: .6, weight: .4, color: '#fff', dashArray: null };
      const samar = ['zona belum dimuat', '⚑ zona 0 km²', 'GFI belum dihitung', 'kolom zona kosong'].some(x => d.bendera.includes(x));
      const lv = samar ? Math.max(d.level, 1) : d.level;
      return { fillColor: WARNA[lv], fillOpacity: samar ? .35 : .8, weight: samar ? .8 : .4,
        color: samar ? '#b45309' : '#fff', dashArray: samar ? '3' : null };
    });
    lapDesa.eachLayer(l => { const p = l.feature.properties, d = per[p.kode] || {};
      l.bindTooltip(`<b>${titleCase(p.desa)}</b><br>Kec. ${titleCase(p.kec)}<br>Status: ${d.status || '–'}` +
        (d.km2 > 0 ? `<br>Zona aktif ${bbFmt(d.km2, 2)} km² · ±${bbFmt(d.jiwa)} jiwa` : '') +
        (d.bendera && d.bendera.length ? `<br>${d.bendera.join('; ')}` : '') +
        (ver[p.kode] ? `<br><b style="color:${VERIF_GARIS}">${BB_VERIF}</b><br>Ambang ${ver[p.kode].tma.pos.nama}: ${BB_LEVEL[ver[p.kode].padu.levelTma]} · riwayat genangan: ${ver[p.kode].padu.levelRiw === null ? 'tak diketahui' : BB_LEVEL[ver[p.kode].padu.levelRiw]}` : ''), { sticky: true }); });
    lapPos.clearLayers();
    S.pos.filter(p => p.lat !== null).forEach(p => {
      const lv = bbLevelPos(p), rg = S.posRagu && S.posRagu.has(bbKunciPos(p));
      L.circleMarker([p.lat, p.lon], { radius: 7, weight: rg ? 3 : 2, color: rg ? VERIF_GARIS : '#222', fillOpacity: 1,
        fillColor: rg ? VERIF : lv === null ? NA : WARNA[lv] }).addTo(lapPos)
        .bindTooltip(`<b>${p.nama}</b><br>TMA ${p.tma === null ? '–' : bbFmt(p.tma, 2) + ' m'} · ${lv === null ? 'tak terbaca' : BB_LEVEL[lv] + ' menurut ambang'}` +
          (rg ? `<br><b style="color:${VERIF_GARIS}">${BB_VERIF}</b>` : '') +
          (p.bendera.length ? `<br>⚑ ${p.bendera.join(', ')}` : ''));
    });
  }

  function lvHtml(lv) { return lv === null ? '<span class="lv lvx">Tak diketahui</span>' : `<span class="lv lv${lv}">${BB_LEVEL[lv]}</span>`; }

  function gambarTabel() {
    const kol = S.urut.kol, a = S.urut.arah;
    const nilai = h => ({ kec: h.kec.kec, lv: h.lv === null ? -1 : h.lv, tma: h.tma.level === null ? -1 : h.tma.level,
      hujan: h.hujan === null ? -1 : h.hujan, desa: h.nTerpicu, jiwa: h.jiwa })[kol];
    const rows = S.hasil.filter(h => diWil(h.kec.kab, h.kec.kec)).sort((x, y) => (nilai(x) > nilai(y) ? 1 : nilai(x) < nilai(y) ? -1 : 0) * a || y.jiwa - x.jiwa);
    const now = Date.now();
    $('bbTbKec').innerHTML = rows.map(h => {
      const k = kunciKec(h.kec), pk = bbPerluKirim(S.riwayat, k, h.lv, now);
      const tma = h.tma.pos ? `${bbFmt(h.tma.pos.tma, 2)} m<br><span class="note">${h.tma.pos.nama}${h.tma.kesegaran !== 'segar' ? ' ⚠' + h.tma.kesegaran : ''}</span>`
        : `<span class="note">${h.tma.kandidat ? 'pos tak terbaca' : 'tanpa pos'}</span>`;
      return `<tr data-k="${k}" class="${S.pilih === k ? 'sel' : ''}"><td>${titleCase(h.kec.kec)}<br><span class="note">${titleCase(h.kec.kab)}</span></td>
        <td>${lvHtml(h.lv)}${h.padu.verifikasi ? `<br><span class="verif" title="Menurut ambang pos: ${BB_LEVEL[h.padu.levelTma]}; riwayat genangan: ${h.padu.levelRiw === null ? 'tak diketahui' : BB_LEVEL[h.padu.levelRiw]}">${BB_VERIF}</span>` : ''}</td><td>${tma}${h.padu.verifikasi ? `<br><span class="note">menurut ambang: ${BB_LEVEL[h.padu.levelTma]}</span>` : ''}</td><td class="n">${h.hujan === null ? '–' : bbFmt(h.hujan)}${h.margin && h.margin.ke ? `<br><span class="note" title="tambahan hujan 72 jam sampai naik ke ${BB_LEVEL[h.margin.ke]}">+${bbFmt(h.margin.mm)} → ${BB_LEVEL[h.margin.ke]}</span>` : ''}${riwSel(h.riw)}</td>
        <td class="n">${h.nTerpicu}</td><td class="n">${h.nTerpicu ? bbFmt(h.jiwa) + (h.jiwaNull ? '*' : '') : '–'}</td>
        <td><button class="btn wa ${pk.kirim ? '' : 'lemah'}" data-wa="${k}" title="${pk.alasan}">WA</button></td></tr>`;
    }).join('');
    const nNull = rows.filter(h => h.lv === null).length;
    const nFlag = rows.reduce((a, h) => a + h.desa.filter(d => d.dampak.bendera.includes('⚑ zona 0 km²')).length, 0);
    const nGhsl = rows.some(h => h.desa.some(d => d.desa.pend === null || d.desa.pend === undefined));
    const nVer = rows.filter(h => h.padu.verifikasi).length;
    $('bbCatatanKec').innerHTML = [
      nVer ? `<span class="verif">${BB_VERIF}</span> ${nVer} kecamatan: tingkat menurut ambang pos AWLR jauh di atas yang didukung riwayat genangan satelit, jadi level mengikuti riwayat dan ambangnya perlu dicek di lapangan.` : '',
      nNull ? `${nNull} kecamatan <b>tidak diketahui</b> (tanpa TMA terbaca dan tanpa hujan) — bukan berarti aman.` : '',
      nFlag ? `⚑ ${nFlag} desa terpicu tetapi zonanya 0 km² pada metode ${BB_METODE[S.metode]}.` : '',
      '* sebagian desa tanpa taksiran jiwa. Tombol WA hijau penuh = disarankan dikirim (level baru/naik/turun); garis = sudah dikirim baru-baru ini.',
      nGhsl ? '± Jiwa di desa luar Banjarbakula = perkiraan GHSL 2020 (data penduduk rinci desa belum tersedia).' : ''
    ].filter(Boolean).join('<br>');
  }

  function gambarBadge() {
    const b = [];
    if (!S.zona) b.push('<span class="badge bad">Zona: belum dimuat</span>');
    else b.push(`<span class="badge ${S.zonaInfo.gfiBelum && S.metode !== 'h' ? 'warn' : 'ok'}" title="${labelZonaTeknis()}">Peta rawan: ${S.zonaInfo.n} desa${S.zonaInfo.gfiBelum && S.metode !== 'h' ? ' · metode ini belum dihitung' : ' · perkiraan model, diuji dengan banjir Jan 2021'}</span>`);
    if (S.riwBanjir) b.push(`<span class="badge ok" title="Genangan terlihat satelit Sentinel-1 dibandingkan hujan IMERG 72 jam sebelumnya">Riwayat banjir: satelit ${(S.riwBanjir.periode || [])[0] ? S.riwBanjir.periode[0].slice(0, 4) : '?'}–${(S.riwBanjir.periode || [])[1] ? S.riwBanjir.periode[1].slice(0, 4) : '?'}</span>`);
    const layak = S.pos.filter(p => p.layak).length, baca = S.pos.filter(p => bbLevelPos(p) !== null).length;
    b.push(`<span class="badge ${baca ? 'ok' : 'bad'}">AWLR: ${baca}/${layak} pos terbaca</span>`);
    const D = S.dinamis;
    if (uji()) b.push(`<span class="badge warn">Hujan: ${labelHujan()}</span>`);
    else if (S.modeHujan === 'teramati') b.push(D ? `<span class="badge ${D.imerg_last ? 'ok' : 'bad'}">Hujan teramati: IMERG s.d. ${D.imerg_last || 'tidak ada'} UTC</span>`
      : '<span class="badge bad">Hujan teramati: data server belum ada</span>');
    else if (S.hujanPrak) b.push(`<span class="badge ok">Hujan: Open-Meteo ${S.hujanWaktu}</span>`);
    else if (D && D.gfs_run) b.push(`<span class="badge warn">Hujan: GFS server (run ${D.gfs_run} UTC) — Open-Meteo gagal</span>`);
    else b.push(`<span class="badge bad">Hujan: ${S.hujanGagal || 'memuat…'}</span>`);
    if (S.api) {
      if (D) {
        const nS1 = Object.values(D.desa || {}).filter(v => v.s1_km2 > 0).length;
        b.push(`<span class="badge ${D.s1_orbit_berpasangan ? 'ok' : 'warn'}" title="Sentinel-1, 12 hari terakhir">SAR: ${D.s1_orbit_berpasangan ? nS1 + ' desa tergenang · lintasan ' + (D.s1_last || '?') : 'tidak ada lintasan berpasangan'}</span>`);
        b.push(`<span class="badge" title="${S.apiInfo || ''}">Server: ${new Date(D.generated).toLocaleString('id-ID', { timeZone: 'Asia/Makassar', dateStyle: 'short', timeStyle: 'short' })} WITA</span>`);
      } else b.push(`<span class="badge bad" title="${S.apiInfo || ''}">Server: belum ada data harian</span>`);
    }
    $('bbBadges').innerHTML = b.join(' ');
    const w = [];
    if (uji()) w.push(`Mode <b>SIMULASI</b> (${labelHujan()}): hujan buatan untuk melihat "bagaimana jika hujan terus naik". Pesan WA otomatis berlabel UJI.`);
    if (uji() && S.modeHujan === 'naik' && !S.hujanPrak) w.push('Prakiraan belum tersedia, jadi simulasi "hujan naik" tidak punya dasar (tidak diketahui). Pakai mode Seragam.');
    if (!S.zona) w.push('Zona HAND/GFI belum dimuat — status desa hanya menunjukkan pemicu, belum luas genangan.');
    $('bbPeringatan').innerHTML = w.map(t => `<div class="warn">${t}</div>`).join('');
  }

  function gambarAwlr() {
    $('bbTbAwlr').innerHTML = S.pos.map((p, i) => {
      const lv = bbLevelPos(p);
      return `<tr><td>${p.nama}${p.bendera.length ? ' <span title="' + p.bendera.join(', ') + '">⚑</span>' : ''}</td>
      <td class="n">${bbFmt(p.waspada, 2)}</td><td class="n">${bbFmt(p.siaga, 2)}</td><td class="n">${bbFmt(p.awas, 2)}</td>
      <td class="n"><input type="number" step="0.01" style="width:70px" data-tma="${i}" value="${p.tma === null ? '' : p.tma}"></td>
      <td><input type="text" style="width:130px" data-wkt="${i}" value="${p.waktu || ''}" placeholder="YYYY-MM-DD HH:MM">${p.asal ? '<br><span class="note">' + p.asal + '</span>' : ''}</td>
      <td>${lvHtml(lv)}${S.posRagu && S.posRagu.has(bbKunciPos(p)) ? `<br><span class="verif">${BB_VERIF}</span>` : ''}</td></tr>`;
    }).join('') || '<tr><td colspan="7" class="note">Belum ada pos. Muat dari tab Data & Kontak.</td></tr>';
    $('bbAwlrInfo').textContent = S.posSumber ? 'Sumber: ' + S.posSumber : '';
  }

  function gambarKontak() {
    $('bbKontak').innerHTML = '<table>' + kecWil().map(k => `<tr><td>${titleCase(k.kec)}<br><span class="note">${titleCase(k.kab)}</span></td>
      <td><input type="text" style="width:240px" data-kontak="${kunciKec(k)}" value="${(S.kontak[kunciKec(k)] || []).join(', ')}"></td></tr>`).join('') + '</table>';
  }

  function gambarRiwayat() {
    $('bbTbRiw').innerHTML = S.log.slice().reverse().slice(0, 200).map(r =>
      `<tr><td>${new Date(r.waktu).toLocaleString('id-ID')}</td><td>${r.kec}</td><td>${lvHtml(r.level)}</td><td>${r.jalur}</td></tr>`).join('')
      || '<tr><td colspan="4" class="note">Belum ada.</td></tr>';
  }

  function render() { hitung(); const kr = [...S.posRagu].sort().join(); if (kr !== S.kunciRagu) { S.kunciRagu = kr; gambarAwlr(); } gambarPeta(); gambarTabel(); gambarBadge(); gambarBanjir(); gambarDampak(); gambarAndal(); if (S.genSk === 'riwayat') gambarGen(); if (S.desaPilih) gambarDetailDesa(); }

  /* ---------------- WA */
  function waktuWita() { return new Date().toLocaleString('id-ID', { timeZone: 'Asia/Makassar', dateStyle: 'short', timeStyle: 'short' }); }
  function catatKirim(kunci, nama, level, jalur) {
    S.riwayat[kunci] = { level, waktu: Date.now() }; simpan(KUNCI.riw, S.riwayat);
    S.log.push({ waktu: Date.now(), kec: nama, level, jalur }); if (S.log.length > 500) S.log.shift();
    simpan(KUNCI.riw + '_log', S.log); gambarRiwayat(); gambarTabel();
  }
  function bukaModal(judul, teks, level, kunci, nama, alasan, kunciKontak) {
    $('bbModalJudul').textContent = judul; $('bbModalPesan').textContent = teks;
    $('bbModalAlasan').innerHTML = alasan || '';
    const kk = kunciKontak || kunci, nomor = kk && S.kontak[kk] ? S.kontak[kk] : [];
    const t = [];
    if (nomor.length) nomor.forEach(n => t.push(`<a class="btn wa" target="_blank" rel="noopener" data-catat="1" href="${bbTautanWa(n, teks)}">Bagikan ke ${n}</a>`));
    t.push(`<a class="btn wa ${nomor.length ? 'lemah' : ''}" target="_blank" rel="noopener" data-catat="1" href="${bbTautanWa(null, teks)}">Bagikan via WA (pilih kontak/grup)</a>`);
    const api = BB_CONFIG.waApi;
    t.push(`<button class="btn" id="bbKirimApi" ${api.aktif && nomor.length ? '' : 'disabled'} title="${api.aktif ? (nomor.length ? 'Kirim lewat ' + api.endpoint : 'Isi kontak kecamatan dulu') : 'WA Business API belum dikonfigurasi — lihat wa_kirim.php'}">Kirim otomatis (WA Business API)</button>`);
    $('bbModalTombol').innerHTML = t.join('');
    $('bbModalTombol').querySelectorAll('[data-catat]').forEach(a => a.addEventListener('click', () => catatKirim(kunci || 'KAWASAN', nama, level, 'bagikan')));
    const ba = $('bbKirimApi');
    if (ba && !ba.disabled) ba.onclick = async () => {
      let k = sessionStorage.getItem('bb_kunci_api') || prompt('Kunci akses wa_kirim.php:'); if (!k) return;
      ba.disabled = true; ba.textContent = 'Mengirim…';
      try {
        const r = await fetch(api.endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kunci': k },
          body: JSON.stringify({ ke: nomor, level: BB_LEVEL[level] || 'Info', wilayah: nama, pesan: teks }) });
        const j = await r.json();
        if (!r.ok) throw new Error(j.galat || r.status);
        sessionStorage.setItem('bb_kunci_api', k);
        ba.textContent = j.uji_kering ? `Uji kering: ${j.terkirim} pesan (tidak terkirim)` : `Terkirim ${j.terkirim}/${nomor.length}`;
        if (!j.uji_kering) catatKirim(kunci, nama, level, 'API');
      } catch (e) { ba.textContent = 'Gagal: ' + e.message; ba.disabled = false; }
    };
    $('bbModal').classList.add('on');
  }
  function waKecamatan(kunci) {
    const h = S.hasil.find(x => kunciKec(x.kec) === kunci); if (!h) return;
    const ps = bbPesanKecamatan(h.kec, h.desa, { waktu: waktuWita(), metode: S.metode, hujan72: h.hujan,
      modeHujan: labelModeHujan(), pemicu: h.pemicu, tma: h.tma, riwayat: h.riw, eskalasi: h.esk, padu: h.padu });
    let teks = ps.teks;
    if (uji()) teks = '*[UJI — SIMULASI, BUKAN PERINGATAN NYATA]*\n' + teks;
    const pk = bbPerluKirim(S.riwayat, kunci, ps.level, Date.now());
    bukaModal('Pesan WA — Kec. ' + titleCase(h.kec.kec), teks, ps.level, kunci, titleCase(h.kec.kec),
      `Saran: <b>${pk.kirim ? 'kirim' : 'tahan'}</b> (${pk.alasan}).`);
  }
  function waKawasan() {
    const wil = S.hasil.filter(h => diWil(h.kec.kab, h.kec.kec));
    const naik = wil.filter(h => h.lv > 0).sort((a, b) => b.lv - a.lv || b.jiwa - a.jiwa);
    const tak = wil.filter(h => h.lv === null).length;
    const maks = naik.length ? naik[0].lv : 0;
    const L = [`${bbEmoji(maks)} *RINGKASAN EWS BANJIR — ${NAMA_WIL().toUpperCase()}*`, `Waktu: ${waktuWita()} WITA · Metode zona: ${BB_METODE[S.metode]}`];
    if (uji()) L.unshift('*[UJI — SIMULASI, BUKAN PERINGATAN NYATA]*');
    if (naik.length) {
      L.push(`${naik.length} dari ${wil.length} kecamatan berstatus Waspada atau lebih tinggi:`);
      naik.forEach(h => L.push(`• ${BB_LEVEL[h.lv]} — Kec. ${titleCase(h.kec.kec)} (${titleCase(h.kec.kab)}): ${h.nTerpicu} desa, ±${bbFmt(h.jiwa)} jiwa`));
    } else L.push('Tidak ada kecamatan berstatus Waspada atau lebih tinggi.');
    if (tak) L.push(`⚪ ${tak} kecamatan tanpa data pemicu (tidak diketahui, bukan aman).`);
    L.push('', '_Model indikatif (EWS Banjir Kalsel). Konfirmasi ke BPBD setempat._');
    bukaModal('Ringkasan ' + NAMA_WIL(), L.join('\n'), maks, 'KAWASAN|' + S.wil, NAMA_WIL(), '');
  }
  function pilihKec(k) {
    S.pilih = k; gambarTabel(); gambarBanjir();
    const fs = desaPerKec[k]; if (fs) peta.fitBounds(L.geoJSON({ type: 'FeatureCollection', features: fs }).getBounds(), { maxZoom: 13 });
    const tr = document.querySelector(`#bbTbKec tr[data-k="${k}"]`); if (tr) tr.scrollIntoView({ block: 'nearest' });
  }

  /* ---------------- GENANGAN DARI MUKA AIR SUNGAI (AWLR + FABDEM, HAND-FIM) */
  const rupiah = v => v === null || v === undefined ? '–' : v >= 1e9 ? 'Rp' + bbFmt(v / 1e9, 2) + ' M' : v >= 1e6 ? 'Rp' + bbFmt(v / 1e6, 1) + ' jt' : 'Rp' + bbFmt(v);
  const NAMA_USAHA = { sawah: 'Sawah', kebun: 'Kebun/perkebunan', ladang: 'Pertanian lahan kering', tambak: 'Tambak', permukiman: 'Permukiman' };
  const genAktif = () => S.gen && S.genSk !== 'mati' && S.gen.skenario[S.genSk] && S.gen.skenario[S.genSk].tersedia ? S.gen.skenario[S.genSk] : null;
  function skTerbaik() {          // skenario simulasi yang paling mirip banjir Jan 2021 (uji Sentinel-1)
    const u = S.gen && S.gen.uji_2021; if (!u || !u.terbaik) return null;
    const k = 's' + String(Math.round(u.terbaik.dh_m * 100)).padStart(3, '0');
    return S.gen.skenario[k] ? k : null;
  }
  function isiKendaliGen() {
    const el = $('bbGenSel'); if (!el || !S.gen) return;
    const kb = skTerbaik();
    el.innerHTML = '<option value="mati">— mati —</option>' + (S.riwBanjir ? '<option value="riwayat">Riwayat banjir × hujan saat ini/skenario (per desa)</option>' : '') + Object.entries(S.gen.skenario).map(([k, v]) =>
      `<option value="${k}"${v.tersedia ? '' : ' disabled'}>${k === 'aktual' ? 'TMA terkini' : v.label.replace('Simulasi: semua sungai ', 'Simulasi: sungai ')}${v.tersedia ? '' : ' (tidak ada TMA segar)'}${k === kb ? ' ★ paling mirip banjir 2021' : ''}</option>`).join('');
    el.value = S.genSk;
    if (el.value !== S.genSk) el.value = 'mati';
    el.onchange = () => { S.genSk = el.value; gambarGen(); gambarDampak(); if (S.desaPilih) gambarDetailDesa(); };
  }
  function gambarGen() {
    if (lapGen) { peta.removeLayer(lapGen); lapGen = null; }
    if (S.genSk === 'riwayat') { gambarGenRiwayat(); return; }
    const sk = genAktif(); if (!sk) return;
    lapGen = L.imageOverlay(S.api + '/' + sk.png + '?v=' + encodeURIComponent(S.gen.generated), S.gen.bounds, { opacity: 0.9, interactive: false, pane: 'genangan' }).addTo(peta);
  }
  /* Keandalan simulasi kenaikan SERAGAM per kabupaten (uji banjir 2021). null = belum diuji. */
  function ujiKab(kab) {
    const u = S.gen && S.gen.uji_2021; if (!u || !u.per_kab) return null;
    return u.per_kab.find(q => q.kab === kab) || null;
  }
  function peringatanAndal(kabs) {
    const u = S.gen && S.gen.uji_2021, sk = genAktif();
    if (!u || !sk || sk === S.gen.skenario.aktual) return '';
    const lemah = kabs.map(ujiKab).filter(q => q && q.andal === false);
    if (!lemah.length) return '';
    return `<p class="note" style="background:#fff4e5;border-left:3px solid #f59e0b;padding:6px 8px">⚠ Simulasi "semua sungai naik sama tinggi" <b>kurang andal</b> di ${lemah.map(q => `${titleCase(q.kab)} (CSI ${bbFmt(q.CSI, 2)})`).join(', ')}: pada banjir ${u.periode} sungai di sana tidak naik bersamaan dengan Barito–Martapura, sehingga simulasi ini lebih banyak menandai lahan yang ternyata kering. Gunakan sebagai gambaran lahan rendah saja; peringatan sebenarnya menunggu TMA terkini pos setempat.</p>`;
  }
  /* ---------------- SIMULASI BERBASIS RIWAYAT BANJIR
     Fraksi lahan basah Sentinel-1 pada hujan 7 hari serupa (kurva per kecamatan) -> km² kecamatan ->
     kenaikan muka air seragam setara (skenario FABDEM +0,5..+2 m, dijumlah sekecamatan) -> km² tiap desa. */
  const GEN_DH = [['s050', 0.5], ['s100', 1], ['s150', 1.5], ['s200', 2]];
  const genSkOk = k => S.gen && S.gen.skenario[k] && S.gen.skenario[k].tersedia && S.gen.skenario[k].desa;
  function titikDesaGen(kode) {
    const t = GEN_DH.filter(([k]) => genSkOk(k)).map(([k, dh]) => { const v = S.gen.skenario[k].desa[kode]; return [dh, v ? v.km2 || 0 : 0]; });
    return t.length ? t : null;   // desa tak tercantum = 0 km² (server hanya menulis desa yang tergenang/tak diketahui)
  }
  let cacheTitikKec = { gen: null, v: {} };
  function titikKecGen(kk) {
    if (!S.gen) return null;
    if (cacheTitikKec.gen !== S.gen.generated) cacheTitikKec = { gen: S.gen.generated, v: {} };
    if (cacheTitikKec.v[kk] !== undefined) return cacheTitikKec.v[kk];
    const fs = desaPerKec[kk] || [];
    const t = GEN_DH.filter(([k]) => genSkOk(k)).map(([k, dh]) => [dh, Math.round(fs.reduce((a, f) => { const v = S.gen.skenario[k].desa[f.properties.kode]; return a + (v ? v.km2 || 0 : 0); }, 0) * 1000) / 1000]);
    return (cacheTitikKec.v[kk] = t.length ? t : null);
  }
  const lahanKec = h => h.riwKec && h.riwKec.lahan_km2 !== undefined ? h.riwKec.lahan_km2 : null;
  function simDesa(h, kode, hujan7) {
    const sr = bbSimRiwayat(h.riwKec, hujan7, lahanKec(h), titikKecGen(kunciKec(h.kec)));
    if (!sr) return null;
    const td = titikDesaGen(kode);
    sr.d50 = sr.s50 && td ? bbDesaPadaDh(td, sr.s50.dh) : null;
    sr.d90 = sr.s90 && td ? bbDesaPadaDh(td, sr.s90.dh) : null;
    return sr;
  }
  function simRiwayatHtml(h, p) {
    if (!S.riwBanjir) return '<p class="note">Belum tersedia — riwayat banjir dihitung server pada run mode <b>semua</b>/<b>riwayat</b>.</p>';
    const r = h.riwKec, st = r && (r.sumber === 'sekitar' && r.sekitar ? r.sekitar : r);
    if (!st || !st.kurva) return '<p class="note">Kurva riwayat belum ada di data server (dibuat pada run berikutnya mode <b>harian</b>/<b>semua</b>). Bukan nol.</p>';
    if (!S.gen) return '<p class="note">Simulasi medan FABDEM belum ada, jadi riwayat belum bisa dipetakan ke desa.</p>';
    if (h.hujan7 === null) return '<p class="note">Hujan 7 hari tidak diketahui (IMERG/prakiraan kosong) — simulasi tidak dihitung.</p>';
    const luas = p.luas || null;
    const fmtKm = (x, lw) => x === null ? 'tidak diketahui' : `${bbFmt(x, 2)} km²${luas ? ` (${x > 0 && x / luas < 0.01 ? '< 1 %' : pct(x / luas, 0)} desa)` : ''}${lw ? ' ≥' : ''}`;
    const kini = simDesa(h, p.kode, h.hujan7);
    // Tangga "bila hujan terus naik": baris kurva >= hujan 7 hari kini (n >= 3)
    const tangga = st.kurva.filter(t => t[1] >= 3 && (t[0] > h.hujan7 || (kini && t[0] === kini.mm))).slice(0, 5);
    const tab = st.tabel || [];
    const rows = tangga.map(t => {
      const s = simDesa(h, p.kode, t[0]); const tb = tab.find(x => x[0] === t[0]);
      const ini = kini && t[0] === kini.mm;
      return `<tr class="${ini ? 'aktif' : ''}"><td>≥ ${bbFmt(t[0])} mm${ini ? '<br><span class="note">≈ kini</span>' : ''}</td><td class="n">${bbFmt(t[1])}</td>
        <td class="n">${tb && tb[1] ? bbFmt(100 * tb[2] / tb[1]) + ' %' : '–'}</td>
        <td class="n">${s ? fmtKm(s.d50, s.s50 && s.s50.lewat) : '–'}</td><td class="n">${s ? fmtKm(s.d90, s.s90 && s.s90.lewat) : '–'}</td></tr>`;
    }).join('');
    const kepala = kini
      ? `<div class="kv"><div><b>${fmtKm(kini.d50, kini.s50 && kini.s50.lewat)}</b><span>Desa ini, kejadian tipikal (median)</span></div>
          <div><b>${fmtKm(kini.d90, kini.s90 && kini.s90.lewat)}</b><span>Desa ini, kejadian besar (10 % terbesar)</span></div>
          <div><b>${kini.s50 ? '+' + bbFmt(kini.s50.dh, 2) + ' m' : '–'}</b><span>Setara kenaikan muka air (median)</span></div></div>
        <p class="note" style="font-size:12.5px;color:#1f2933">Dasar: ${bbFmt(kini.n)} pemotretan Sentinel-1${kini.sumber === 'sekitar' ? ' (kec. sekitar)' : ''} dengan hujan 7 hari ≥ ${bbFmt(kini.mm)} mm; lahan landai yang basah ${pct(kini.f50, 0)} (median) – ${pct(kini.f90, 0)} (p90), ${kini.a50 !== null ? pct(kini.a50, 0) + ' di atas kebiasaan bulan itu' : ''}. Hujan 7 hari ${labelH7()}: ${bbFmt(h.hujan7)} mm.</p>`
      : `<p class="note">Hujan 7 hari ${labelH7()} ${bbFmt(h.hujan7)} mm masih di bawah baris riwayat terkecil yang punya ≥ 3 pemotretan — belum ada dasar untuk simulasi.</p>`;
    const diAtas = kini && !st.kurva.some(t => t[0] > kini.mm && t[1] >= 3)
      ? `<p class="note">Hujan lebih tinggi dari ${bbFmt(kini.mm)} mm belum cukup sering terpotret satelit (< 3 kali), jadi tangga berhenti di sini${h.hujan7 > kini.mm + 25 ? ` dan angka untuk ${bbFmt(h.hujan7)} mm cenderung <b>meremehkan</b>` : ''}.</p>` : '';
    return kepala + diAtas + (rows ? `<h3>Bila hujan terus naik</h3><table><thead><tr><th>Hujan 7 hari</th><th class="n">Pemotretan</th><th class="n">Peluang genangan luar biasa</th><th class="n">Tipikal</th><th class="n">Besar (p90)</th></tr></thead><tbody>${rows}</tbody></table>` : '') +
      `<p class="note">Cara baca: luas basah yang pernah terlihat satelit pada hujan serupa di kecamatan ini dipetakan ke desa memakai simulasi kenaikan muka air FABDEM yang menghasilkan luas setara, sehingga sebaran mengikuti medan. ≥ = melampaui simulasi terbesar (+2 m). Basah mencakup sawah/rawa yang biasa tergenang. Indikatif; banjir dari hujan hulu dan pasang tidak tergambar penuh.</p>`;
  }
  function gambarGenRiwayat() {
    const kelas = [[0.05, 'rgba(198,219,239,.75)'], [0.15, 'rgba(107,174,214,.8)'], [0.3, 'rgba(33,113,181,.85)'], [Infinity, 'rgba(8,48,107,.9)']];
    const per = {};
    S.hasil.forEach(h => { if (h.hujan7 === null || !diWil(h.kec.kab, h.kec.kec)) return;
      h.desa.forEach(d => { const s = simDesa(h, d.desa.kode, h.hujan7); if (s && s.d50 !== null && d.desa.luas) per[d.desa.kode] = s.d50 / d.desa.luas; }); });
    lapGen = L.geoJSON({ type: 'FeatureCollection', features: Object.keys(per).filter(k => per[k] > 0).map(k => fiturDesa[k]) }, {
      pane: 'genangan', interactive: false,
      style: f => { const v = per[f.properties.kode]; return { fillColor: kelas.find(k => v < k[0])[1], fillOpacity: 1, weight: .3, color: '#08306b' }; }
    }).addTo(peta);
  }
  function genDesaHtml(p) {
    if (!S.gen) return '<p class="note">Belum ada — dihitung server bila cache medan (FABDEM) sudah dibangun.</p>';
    let sk = genAktif(), otomatis = false;
    if (!sk) {   // belum ada pilihan di peta: tampilkan skenario yang paling mirip banjir 2021 (atau +1 m) agar bagian ini tidak kosong
      const kb = skTerbaik() || 's100';
      if (genSkOk(kb)) { sk = S.gen.skenario[kb]; otomatis = true; }
    }
    if (!sk) {
      const ak = S.gen.skenario.aktual;
      return `<p class="note">${ak && !ak.tersedia ? 'TMA terkini: ' + ak.alasan + '. ' : ''}Pilih skenario di kotak <b>Genangan dari AWLR + FABDEM</b> pada peta.</p>`;
    }
    const v = sk.desa[p.kode];
    const ak = S.gen.skenario.aktual;
    const kepala = (otomatis ? `<p class="note" style="background:#eef6ff;padding:6px 8px">${ak && !ak.tersedia ? 'TMA terkini: ' + ak.alasan + ', jadi ' : ''}ditampilkan skenario <b>${sk.label}</b>${skTerbaik() && S.gen.skenario[skTerbaik()] === sk ? ' (paling mirip banjir Jan 2021)' : ''}. Skenario lain dapat dipilih di kotak <b>Genangan dari AWLR + FABDEM</b> pada peta.</p>`
      : `<p class="note">${sk.label}.</p>`) + `<p class="note">Sebaran mengikuti medan (FABDEM 30 m), tidak dibatasi batas desa.</p>` + peringatanAndal([p.kab]);
    if (!v || !v.km2) return kepala + `<p style="font-size:12.5px">Tidak ada genangan di desa ini pada skenario ini${v && v.tak_tahu_km2 ? ` (${bbFmt(v.tak_tahu_km2, 2)} km² tidak diketahui)` : ''}.</p>`;
    let h = kepala + `<div class="kv"><div><b>${bbFmt(v.km2, 2)} km²</b><span>Luas tergenang</span></div>
      <div><b>${v.dalam_rata_m === null ? '–' : bbFmt(v.dalam_rata_m, 2) + ' m'}</b><span>Kedalaman rata-rata</span></div>
      ${v.tak_tahu_km2 ? `<div><b>${bbFmt(v.tak_tahu_km2, 2)} km²</b><span>Tidak diketahui</span></div>` : ''}</div>
      <p class="note">Per kedalaman: ${GEN_KELAS.map((k, i) => `${k[0]} ${bbFmt(v.kelas_km2[i], 2)} km²`).join(' · ')}</p>`;
    if (v.usaha) {
      const rows = Object.entries(v.usaha).map(([n, u]) => `<tr><td>${NAMA_USAHA[n] || n}</td><td class="n">${bbFmt(u.ha.reduce((a, b) => a + b, 0), 1)}</td><td class="n">${rupiah(u.rp)}</td></tr>`).join('');
      const tot = Object.values(v.usaha).reduce((a, u) => a + u.rp, 0);
      h += `<table><thead><tr><th>Lahan usaha tergenang</th><th class="n">ha</th><th class="n">Taksiran kerugian</th></tr></thead><tbody>${rows}
        <tr><td><b>Jumlah</b></td><td></td><td class="n"><b>${rupiah(tot)}</b></td></tr></tbody></table><p class="note">Nilai indikatif — lihat dasar perhitungan di tab Dampak.</p>`;
    } else h += `<p class="note">${S.gen.lahan && S.gen.lahan.sumber ? 'Tidak ada lahan usaha tergenang.' : 'Kerugian ekonomi menunggu peta penutupan lahan KLHK.'}</p>`;
    return h;
  }
  function ujiHtml(G) {
    const u = G.uji_2021; if (!u) return '';
    const p = x => x === null || x === undefined ? '–' : bbFmt(x * 100, 0) + ' %';
    const t = u.terbaik, tr = u.terbaik_tanpa_rendah;
    const kb = skTerbaik();
    const baris = Object.entries(u.skenario).map(([k, m]) => `<tr${k === kb ? ' style="font-weight:600"' : ''}><td>+${bbFmt(parseInt(k.slice(1)) / 100, 1)} m${k === kb ? ' ★' : ''}</td><td class="n">${bbFmt(m.hit_km2 + m.fa_km2, 0)}</td><td class="n">${p(m.POD)}</td><td class="n">${p(m.FAR)}</td><td class="n">${bbFmt(m.CSI, 2)}</td></tr>`).join('');
    const kab = u.per_kab.filter(k => (k.acuan_km2 > 0 || k.prediksi_km2 > 0)).map(k => `<tr${S.wil !== 'KALSEL' && (S.wil === 'BANJARBAKULA' ? BB_KEC.some(q => q.kab === k.kab && diWil(q.kab, q.kec)) : diWil(k.kab)) ? ' style="font-weight:600"' : ''}><td>${titleCase(k.kab)}${k.andal === false ? ' ⚠' : ''}</td><td class="n">${bbFmt(k.acuan_km2, 1)}</td><td class="n">${bbFmt(k.prediksi_km2, 1)}</td><td class="n">${p(k.POD)}</td><td class="n">${bbFmt(k.CSI, 2)}</td></tr>`).join('');
    return `<h3>Uji terhadap banjir ${u.periode}</h3>
      <p class="note">Acuan: genangan terdeteksi Sentinel-1 ${bbFmt(u.acuan_km2, 1)} km² di wilayah EWS (lahan landai, di luar air tetap). <b>POD</b> = bagian banjir nyata yang tertangkap; <b>FAR</b> = bagian prediksi yang ternyata kering; <b>CSI</b> = skor gabungan (1 = sempurna).</p>
      <table><thead><tr><th>Skenario</th><th class="n">Prediksi km²</th><th class="n">POD</th><th class="n">FAR</th><th class="n">CSI</th></tr></thead><tbody>${baris}</tbody></table>
      <p class="note">Kenaikan seragam paling cocok: <b>+${bbFmt(t.dh_m, 1)} m</b> (CSI ${bbFmt(t.CSI, 2)}, POD ${p(t.POD)}, FAR ${p(t.FAR)}). Bila lahan HAND ≤ 0,1 m tidak ikut diprediksi: +${bbFmt(tr.dh_m, 1)} m, CSI ${bbFmt(tr.CSI, 2)}. Sentinel-1 tidak melihat air di bawah tajuk pohon dan di antara bangunan, jadi sebagian "FAR" bisa jadi genangan yang tidak terdeteksi satelit.</p>
      <table><thead><tr><th>Kabupaten/kota</th><th class="n">Acuan km²</th><th class="n">Prediksi km²</th><th class="n">POD</th><th class="n">CSI</th></tr></thead><tbody>${kab}</tbody></table>
      ${u.kurang_andal && u.kurang_andal.length ? `<p class="note">⚠ = CSI di bawah ${bbFmt(u.csi_andal_min, 2)}: simulasi kenaikan seragam kurang andal di kabupaten/kota itu.</p>` : ''}
      ${G.tampil ? `<p class="note">${G.tampil.catatan}</p>` : ''}`;
  }
  /* ---------- Statistik kunjungan (24 Des 2026) — /_ews_kunjungan.php di itto-pd92722.com.
     Server tidak menyimpan alamat IP; lokasi = perkiraan Cloudflare dari jaringan, bukan GPS. */
  const escK = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  function namaNegara(c) { if (c === 'XX') return 'tak diketahui'; try { return new Intl.DisplayNames(['id'], { type: 'region' }).of(c) || c; } catch (e) { return c; } }
  function gambarKunjungan(k) {
    const el = $('bbKunj'); if (!el || !k || typeof k.unik !== 'number') return;
    const lok = (k.lokasi || []).map(([n, v]) => { const b = String(n).split(', '); const c = b.pop(); return [[...b, namaNegara(c)].join(', '), v]; });
    const maks = Math.max(1, ...lok.map(x => x[1]));
    const tgl = s => { const [y, m, d] = String(s).split('-').map(Number); return new Date(y, m - 1, d).toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' }); };
    el.innerHTML = `<details><summary>${bbFmt(k.unik, 0)} pengunjung · hari ini ${bbFmt(k.unik_hari_ini, 0)}</summary><div class="isi">` +
      `<b>Sejak ${tgl(k.sejak)}:</b> ${bbFmt(k.unik, 0)} pengunjung (${bbFmt(k.total, 0)} kali halaman dibuka). Hari ini ${bbFmt(k.unik_hari_ini, 0)} pengunjung, ${bbFmt(k.hari_ini, 0)} kali dibuka.` +
      (lok.length ? `<br><b>Lokasi pengunjung${k.kota_tersedia || lok.some(x => x[0].includes(',')) ? '' : ' (tingkat negara)'}:</b><ol>` +
        lok.map(([n, v]) => `<li>${escK(n)} — ${bbFmt(v, 0)}<span class="bar" style="width:${Math.round(60 * v / maks)}px"></span></li>`).join('') + '</ol>' : '') +
      '<span class="note">Lokasi perkiraan dari jaringan internet, bukan GPS. Alamat IP tidak disimpan; satu orang dihitung sekali per hari.</span></div></details>';
  }
  async function catatKunjungan() {
    if (!/(^|\.)itto-pd92722\.com$/.test(location.hostname)) return;   // hanya situs resmi, bukan salinan/uji lokal
    try { const r = await fetch('/_ews_kunjungan.php', { method: 'POST', cache: 'no-store' }); if (r.ok) gambarKunjungan(await r.json()); } catch (e) { /* statistik tidak boleh mengganggu peringatan */ }
  }
  /* Tab Keandalan: pos yang ambangnya sedang diverifikasi saat ini (catatan tetap ada di bb_panel.html). */
  function gambarAndal() {
    const el = $('bbAndalKini'); if (!el) return;
    const per = {};
    S.hasil.filter(h => h.padu.verifikasi && h.tma.pos).forEach(h => {
      const k = bbKunciPos(h.tma.pos), o = per[k] || (per[k] = { p: h.tma.pos, lvT: h.padu.levelTma, kec: [] });
      o.kec.push(`${titleCase(h.kec.kec)} (riwayat: ${h.padu.levelRiw === null ? 'tak diketahui' : BB_LEVEL[h.padu.levelRiw]})`); });
    const daftar = Object.values(per);
    el.innerHTML = daftar.length ? `<h3>Saat ini: <span class="verif">${BB_VERIF}</span></h3><table><thead><tr><th>Pos</th><th>TMA</th><th>Kecamatan</th></tr></thead><tbody>` +
      daftar.map(o => `<tr><td>${o.p.nama}</td><td>${bbFmt(o.p.tma, 2)} m<br><span class="note">menurut ambang: ${BB_LEVEL[o.lvT]}</span></td><td>${o.kec.join(', ')}</td></tr>`).join('') +
      '</tbody></table><p class="note">Level kecamatan ini mengikuti riwayat genangan satelit. Mohon dicek di lapangan; hasilnya menjadi bahan verifikasi ambang bersama BWS.</p>'
      : '<p class="note">Saat ini tidak ada pos yang ambangnya jauh berbeda dari riwayat genangan.</p>';
  }
  function gambarDampak() {
    const el = $('bbPaneDampak'); if (!el) return;
    if (!S.gen) { el.innerHTML = '<p class="note">Genangan dari muka air sungai belum dihitung server. Jalankan workflow mode <b>semua</b> sekali untuk membangun cache medan (FABDEM).</p>'; return; }
    if (S.genSk === 'riwayat') { el.innerHTML = `<p class="note">Peta: <b>simulasi berbasis riwayat banjir</b> — tiap desa diwarnai menurut bagian luasnya yang diperkirakan basah (median kejadian serupa) pada hujan 7 hari ${labelH7()}. Warna: &lt; 5 % · 5–15 % · 15–30 % · ≥ 30 % luas desa. Klik desa untuk rincian dan tangga "bila hujan terus naik".</p>`; return; }
    const sk = genAktif(), G = S.gen;
    const pos = (G.pos || []).map(r => `<tr><td>${r.nama || r.uid}</td><td>${r.status}</td><td class="n">${r.dh === null ? '–' : '+' + bbFmt(r.dh, 2) + ' m'}</td></tr>`).join('');
    const metode = `<p class="note"><b>Metode.</b> ${G.metode}. Pos AWLR hanya mencatat tinggi relatif, jadi yang dipakai <i>kenaikan</i> muka air di atas batas normal tiap pos; nilainya diteruskan sepanjang alur sungai (≤ 20 km dari pos) lalu ke lahan yang HAND-nya (tinggi di atas alur tempat air mengalir) lebih rendah. Pos tanpa bacaan segar, dan pos yang <span class="verif">ambang dalam verifikasi — cek lapangan</span>, tidak dipakai; alurnya ditandai tidak diketahui (tidak diwarnai). ${G.sumber || ''}</p>`;
    if (!sk) { el.innerHTML = `<p class="note">Pilih skenario di kotak <b>Genangan dari AWLR + FABDEM</b> pada peta.${G.skenario.aktual && !G.skenario.aktual.tersedia ? ' TMA terkini: ' + G.skenario.aktual.alasan + '.' : ''}</p>
      <h3>Status pos AWLR</h3><table><thead><tr><th>Pos</th><th>Status</th><th class="n">Δh</th></tr></thead><tbody>${pos}</tbody></table>${ujiHtml(G)}${metode}`; return; }
    const perKec = {};
    Object.entries(sk.desa).forEach(([kode, v]) => { const f = fiturDesa[kode]; if (!f || !diWil(f.properties.kab, f.properties.kec)) return;
      const k = f.properties.kab + '|' + f.properties.kec, o = perKec[k] || (perKec[k] = { km2: 0, rp: 0, ha: 0, f });
      o.km2 += v.km2 || 0; if (v.usaha) Object.values(v.usaha).forEach(u => { o.rp += u.rp; o.ha += u.ha.reduce((a, b) => a + b, 0); }); });
    const kec = Object.values(perKec).filter(o => o.km2 > 0).sort((a, b) => (b.rp - a.rp) || (b.km2 - a.km2));
    const eko = sk.ekonomi;
    const ekoHtml = eko ? `<table><thead><tr><th>Lahan usaha</th><th class="n">ha tergenang</th><th class="n">Taksiran kerugian</th></tr></thead><tbody>` +
      Object.entries(eko).map(([n, e]) => `<tr><td>${NAMA_USAHA[n] || n}<br><span class="note">${e.dasar}; ${e.satuan}</span></td><td class="n">${bbFmt(e.ha, 1)}</td><td class="n">${rupiah(e.rp)}</td></tr>`).join('') +
      `<tr><td><b>Jumlah</b></td><td></td><td class="n"><b>${rupiah(Object.values(eko).reduce((a, e) => a + e.rp, 0))}</b></td></tr></tbody></table><p class="note">${G.lahan.catatan} Sumber lahan: ${G.lahan.sumber}.</p>`
      : `<p class="note">${G.lahan ? G.lahan.catatan : ''}</p>`;
    const kb = skTerbaik(), ub = kb && G.skenario[kb] === sk ? G.uji_2021.terbaik : null;
    // Angka ringkasan mengikuti pilihan Wilayah (ringkasan per kabupaten dari server)
    const T = { km2: sk.km2, tak_tahu_km2: sk.tak_tahu_km2, air_tetap_km2: sk.air_tetap_km2, hand_rendah_km2: sk.hand_rendah_km2, rp: null };
    if (S.wil === 'BANJARBAKULA') {          // sebagian kecamatan saja: jumlahkan per desa
      Object.keys(T).forEach(k => T[k] = 0); T.hand_rendah_km2 = null;
      Object.entries(sk.desa).forEach(([kode, v]) => { const f = fiturDesa[kode]; if (!f || !diWil(f.properties.kab, f.properties.kec)) return;
        T.km2 += v.km2 || 0; T.tak_tahu_km2 += v.tak_tahu_km2 || 0; T.air_tetap_km2 += v.air_tetap_km2 || 0;
        if (v.usaha) Object.values(v.usaha).forEach(u => T.rp += u.rp); });
      if (!eko) T.rp = null;
    } else if (S.wil !== 'KALSEL' && sk.per_kab) {
      Object.keys(T).forEach(k => T[k] = 0);
      Object.entries(sk.per_kab).filter(([kab]) => diWil(kab)).forEach(([, v]) => Object.keys(T).forEach(k => T[k] += v[k] || 0));
      if (!eko) T.rp = null;
    } else T.rp = eko ? Object.values(eko).reduce((a, e) => a + e.rp, 0) : null;
    el.innerHTML = `<h3 style="margin-top:2px">${sk.label}</h3>
      ${peringatanAndal(S.wil === 'KALSEL' ? KAB : S.wil === 'BANJARBAKULA' ? [...new Set(BB_KEC.filter(k => diWil(k.kab, k.kec)).map(k => k.kab))] : [S.wil])}
      ${ub ? `<p class="note">★ Skenario ini paling mirip pola banjir ${G.uji_2021.periode}: menangkap ${bbFmt(ub.POD * 100, 0)} % genangan yang terdeteksi Sentinel-1 (CSI ${bbFmt(ub.CSI, 2)}). Baca sebagai wilayah <b>rawan tergenang</b> bila sungai naik, bukan batas genangan yang pasti.</p>` : ''}
      <div class="kv"><div><b>${bbFmt(T.km2, 1)} km²</b><span>Tergenang (${NAMA_WIL()})</span></div><div><b>${bbFmt(T.tak_tahu_km2, 1)} km²</b><span>Tidak diketahui</span></div>
      <div><b>${T.rp === null ? '–' : rupiah(T.rp)}</b><span>Taksiran kerugian</span></div></div>
      ${T.hand_rendah_km2 ? `<p class="note">${bbFmt(T.hand_rendah_km2, 1)} km² di antaranya lahan yang hampir setinggi muka sungai (HAND ≤ 0,1 m — rawa/pasang surut, di bawah ketelitian DEM): rawan tergenang sejak kenaikan kecil.${G.uji_2021 && G.uji_2021.terbaik_tanpa_rendah ? ` Uji banjir ${G.uji_2021.periode} membuktikan lahan seperti ini banyak yang benar-benar tergenang — bila diabaikan, ketepatan peta turun (CSI ${bbFmt(G.uji_2021.terbaik.CSI, 2)} → ${bbFmt(G.uji_2021.terbaik_tanpa_rendah.CSI, 2)}).` : ''}</p>` : ''}
      ${T.air_tetap_km2 !== undefined ? `<p class="note">Air tetap (badan sungai, waduk, kolam; frekuensi air JRC ≥ 50 %) ${bbFmt(T.air_tetap_km2, 1)} km² tidak dihitung sebagai genangan.</p>` : ''}
      <h3>Kerugian lahan usaha masyarakat${S.wil !== 'KALSEL' ? ' <span class="note">(rincian per jenis: seluruh Kalsel)</span>' : ''}</h3>${ekoHtml}
      <h3>Per kecamatan</h3><table><thead><tr><th>Kecamatan</th><th class="n">km²</th><th class="n">ha usaha</th><th class="n">Kerugian</th></tr></thead><tbody>` +
      kec.map(o => `<tr data-rk="${kunciKec(o.f.properties)}" style="cursor:pointer"><td>${titleCase(o.f.properties.kec)}<br><span class="note">${titleCase(o.f.properties.kab)}</span></td><td class="n">${bbFmt(o.km2, 2)}</td><td class="n">${eko ? bbFmt(o.ha, 1) : '–'}</td><td class="n">${eko ? rupiah(o.rp) : '–'}</td></tr>`).join('') +
      `</tbody></table><h3>Status pos AWLR</h3><table><thead><tr><th>Pos</th><th>Status</th><th class="n">Δh</th></tr></thead><tbody>${pos}</tbody></table>${ujiHtml(G)}${metode}`;
    el.querySelectorAll('tr[data-rk]').forEach(tr => tr.onclick = () => pilihKec(tr.dataset.rk));
  }
  /* ---------------- RIWAYAT BANJIR (Sentinel-1 2017–kini vs hujan IMERG 7 hari) */
  function labelZonaTeknis() {
    const z = S.zonaInfo || {};
    return `Teknis: ${z.sumber || 'zona HAND/GFI'} · ambang GFI ${z.gfiKalibrasi ? 'terkalibrasi' : 'dipadankan dengan luas zona HAND'}` +
      `${z.ambang ? ' (' + z.ambang + ')' : ''}. Validasi banjir Jan 2021: HAND, GFI dan irisannya setara (CSI ±0,47).`;
  }
  const labelH7 = () => S.modeHujan === 'teramati' ? '7 hari terakhir (IMERG)'
    : `±3 hari lalu (IMERG) + 3 hari ke depan (${uji() ? 'simulasi' : 'prakiraan'})`;
  function riwSel(b) {
    if (!b) return '';
    if (!b.nBanjir) return '<br><span class="note" title="Satelit belum pernah melihat genangan luar biasa di sini sejak 2017">riwayat: –</span>';
    if (b.ambang === null) return '';
    const t = bbRiwayatKalimat(b) + (b.hujan7 !== null ? ` Hujan 7 hari ${labelH7()}: ${bbFmt(b.hujan7)} mm.` : '');
    const pel = b.peluang !== null ? ` · peluang ${bbFmt(100 * b.peluang)} %` : '';
    return `<br><span class="note ${b.waspada ? 'riw-lewat' : ''}" title="${t}${b.peluang !== null ? ` Dulu ${bbFmt(b.mSerupa)} dari ${bbFmt(b.nSerupa)} kali hujan 7 hari ≥ ${bbFmt(b.mmSerupa)} mm disertai genangan luar biasa.` : ''}">${b.waspada ? '⚠ ' : ''}riwayat${pel || ' ≥' + bbFmt(b.ambang) + '/7h'}${b.sumber === 'sekitar' ? '*' : ''}</span>`;
  }
  function kalimatKini(b) {
    if (!b || b.ambang === null) return '';
    if (b.hujan7 === null) return `<p class="note">Hujan 7 hari saat ini tidak diketahui (data IMERG atau prakiraan belum ada).</p>`;
    const pel = b.peluang === null ? (b.hujan7 < (b.ambang || 0) ? `masih ${bbFmt(b.ambang - b.hujan7)} mm di bawah hujan saat genangan biasanya mulai.` : 'data hujan setinggi ini terlalu sedikit untuk menghitung peluang.')
      : `dulu <b>${bbFmt(b.mSerupa)} dari ${bbFmt(b.nSerupa)}</b> kali hujan 7 hari ≥ ${bbFmt(b.mmSerupa)} mm disertai genangan luar biasa (<b>${bbFmt(100 * b.peluang)} %</b>).`;
    return `<div class="${b.waspada ? 'warn' : 'note'}" style="font-size:12.5px">${b.waspada ? '⚠ ' : ''}Hujan 7 hari ${labelH7()}: <b>${bbFmt(b.hujan7)} mm</b> — ${pel}` +
      (b.waspada ? ' <b class="riw-lewat">Peluang genangan ≥ 50 %.</b>' : '') + '</div>';
  }
  function riwDesaHtml(h) {
    const b = h.riw;
    if (!S.riwBanjir) return '<p class="note">Belum tersedia — dihitung server saat workflow dijalankan dengan mode <b>semua</b>.</p>';
    let s = `<p style="font-size:12.5px;margin:4px 0">${bbRiwayatKalimat(b)}</p>` + kalimatKini(b);
    return s + '<p class="note">Rincian kejadian di tab <b>Riwayat Banjir</b>.</p>';
  }
  function gambarBanjir() {
    const el = $('bbPaneBanjir'); if (!el) return;
    const R = S.riwBanjir;
    const catatan = '<p class="note"><b>Cara membaca.</b> Satelit radar Sentinel-1 memotret kawasan ini tiap 6–12 hari sejak 2017. ' +
      '"Genangan luar biasa" = air menutupi lahan landai lebih luas dari <i>kebiasaan bulan yang sama</i> (sawah yang digenangi dan rawa pasang surut sudah dihitung sebagai biasa), ' +
      'didahului hujan. Yang dicatat adalah hujan 7 hari sebelum pemotretan, karena satelit sering lewat beberapa hari setelah puncak hujan.<br>' +
      '<b>Batasan:</b> banjir singkat di antara dua pemotretan bisa terlewat; genangan di permukiman padat dan di bawah pepohonan sulit terlihat; ' +
      'yang dihitung hanya hujan di kecamatan itu, padahal banjir sungai juga dipicu hujan di hulu dan pasang. ' +
      'Lahan yang menggelap tanpa hujan (kemungkinan kering/terbakar) tidak dihitung. * = memakai kecamatan sekitar karena kejadian di kecamatan itu sendiri sedikit.</p>';
    if (!R) { el.innerHTML = '<p class="note">Riwayat banjir belum dihitung. Jalankan workflow GitHub dengan mode <b>semua</b>.</p>' + catatan; return; }
    const h = S.pilih ? S.hasil.find(x => kunciKec(x.kec) === S.pilih) : null;
    if (h && R.kecamatan[S.pilih]) {
      const r = R.kecamatan[S.pilih], b = h.riw, st = b.sumber === 'sekitar' ? r.sekitar : r;
      const kej = (r.kejadian || []).map(e => `<tr><td>${new Date(e[0] + 'T00:00:00').toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' })}</td>` +
        `<td class="n">${bbFmt(e[1], 1)}</td><td class="n">${bbFmt(100 * e[2], 0)} %</td><td class="n">+${bbFmt(100 * e[3], 0)}</td>` +
        `<td class="n">${e[4] === null ? '–' : bbFmt(e[4])}</td><td class="n">${e[5] === null ? '–' : bbFmt(e[5])}</td></tr>`).join('');
      const tab = (st.tabel || []).map(t => `<tr class="${b.mmSerupa === t[0] ? 'aktif' : ''}"><td>≥ ${t[0]} mm</td><td class="n">${t[1]}</td><td class="n">${t[2]}</td>` +
        `<td class="n">${t[1] >= 3 ? bbFmt(100 * t[2] / t[1]) + ' %' : '<span class="note">sedikit data</span>'}</td></tr>`).join('');
      el.innerHTML = `<div class="row"><button class="btn" id="bbRiwSemua">← Semua kecamatan</button></div>
        <h3 style="margin-top:4px">Kec. ${titleCase(h.kec.kec)} <span class="note">${titleCase(h.kec.kab)}</span></h3>
        <p style="font-size:12.5px">${bbRiwayatKalimat(b)}</p>
        ${b.sumber === 'sekitar' ? `<p class="note">* Kejadian di kecamatan ini sendiri hanya ${r.n_banjir}; dipakai gabungan dengan: ${b.sekitar.map(titleCase).join(', ')} (≤ ${R.parameter.tetangga_km} km).</p>` : ''}
        ${kalimatKini(b)}
        <h3>Seberapa sering hujan sebesar ini disertai genangan luar biasa</h3>
        <table><thead><tr><th>Hujan 7 hari</th><th class="n">Kali terjadi</th><th class="n">Disertai genangan</th><th class="n">Peluang</th></tr></thead><tbody>${tab}</tbody></table>
        <h3>Kejadian genangan luar biasa${r.kejadian && r.kejadian.length >= 40 ? ' (40 terbaru)' : ''}</h3>
        ${kej ? `<table><thead><tr><th>Tanggal potret</th><th class="n">Luas km²</th><th class="n">% lahan</th><th class="n" title="poin persen di atas kebiasaan bulan itu">di atas biasa</th><th class="n">Hujan 72 j</th><th class="n">Hujan 7 hari</th></tr></thead><tbody>${kej}</tbody></table>`
          : '<p class="note">Belum ada kejadian di kecamatan ini sendiri.</p>'}
        <p class="note">${bbFmt(r.n_lintasan)} pemotretan yang cukup menutupi lahan kecamatan ini (${(R.periode || []).join(' s.d. ')}); lahan landai yang dipantau ${bbFmt(r.lahan_km2, 1)} km².
          ${r.n_anomali_kering ? `${r.n_anomali_kering} pemotretan lain menunjukkan lahan menggelap tanpa hujan dan tidak dihitung.` : ''}</p>${catatan}`;
      $('bbRiwSemua').onclick = () => { S.pilih = null; gambarTabel(); gambarBanjir(); };
      return;
    }
    const rows = S.hasil.filter(x => diWil(x.kec.kab, x.kec.kec)).map(x => ({ x, r: R.kecamatan[kunciKec(x.kec)] })).filter(o => o.r)
      .sort((a, c) => (c.r.n_banjir - a.r.n_banjir) || a.x.kec.kec.localeCompare(c.x.kec.kec));
    el.innerHTML = `<p class="note">Klik kecamatan untuk melihat daftar kejadian dan peluangnya. Periode ${(R.periode || []).join(' s.d. ')} · diperbarui ${new Date(R.generated).toLocaleDateString('id-ID')}.
      Hujan 7 hari kini = ${labelH7()}. ⚠ = dulu ≥ 50 % hujan setinggi ini disertai genangan luar biasa.</p>
      <table><thead><tr><th>Kecamatan</th><th class="n">Genangan luar biasa</th><th class="n">Hujan 7 hari saat mulai</th><th class="n">Hujan 7 hari kini</th><th class="n" title="Dulu, berapa persen hujan 7 hari setinggi ini disertai genangan luar biasa">Peluang</th></tr></thead><tbody>` +
      rows.map(({ x, r }) => { const b = x.riw;
        return `<tr data-rk="${kunciKec(x.kec)}" style="cursor:pointer"><td>${titleCase(x.kec.kec)}<br><span class="note">${titleCase(x.kec.kab)}</span></td>
          <td class="n">${r.n_banjir} <span class="note">/ ${r.n_lintasan}</span></td>
          <td class="n">${b.ambang === null ? '–' : '≥ ' + bbFmt(b.ambang) + ' mm' + (b.sumber === 'sekitar' ? '*' : '')}</td>
          <td class="n">${b.hujan7 === null ? '–' : bbFmt(b.hujan7)}</td>
          <td class="n ${b.waspada ? 'riw-lewat' : ''}">${b.peluang === null ? '–' : bbFmt(100 * b.peluang) + ' %' + (b.waspada ? ' ⚠' : '')}</td></tr>`; }).join('') +
      `</tbody></table>${catatan}`;
    el.querySelectorAll('tr[data-rk]').forEach(tr => tr.onclick = () => pilihKec(tr.dataset.rk));
  }
  const umurSmap = D => D && D.smap_last ? (Date.now() - Date.parse(D.smap_last + 'T12:00:00Z')) / 864e5 : 0;
  /* ---------------- DETAIL DESA */
  const pct = (x, d) => x === null || x === undefined ? '–' : bbFmt(100 * x, d === undefined ? 1 : d) + ' %';
  function cariHasilDesa(kode) {
    for (const h of S.hasil) { const d = h.desa.find(x => x.desa.kode === kode); if (d) return { h, d }; }
    return null;
  }
  function bukaDesa(kode) {
    const f = fiturDesa[kode]; if (!f) return;
    S.desaPilih = kode;
    lapSorot.clearLayers();
    L.geoJSON(f, { style: { color: '#111', weight: 3, fill: false }, interactive: false }).addTo(lapSorot);
    S.pilih = f.properties.kab + '|' + f.properties.kec; gambarTabel(); gambarBanjir();
    document.querySelectorAll('.bb .tabs button').forEach(x => x.classList.toggle('on', x.dataset.t === 'desa'));
    document.querySelectorAll('.bb .pane').forEach(p => p.classList.toggle('on', p.id === 'bbPaneDesa'));
    gambarDetailDesa();
    if (HP) { const tb = document.querySelector('.bb .tabs button[data-t="desa"]'); if (tb) tb.scrollIntoView({ inline: 'center', block: 'nearest' });
      document.querySelector('.bb aside').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  }
  function batang(daftar, sorot) {
    return daftar.map((r, i) => `<div class="bar ${sorot && sorot.includes(i) ? 'sorot' : ''}"><span>${r.label}</span>
      <span><i style="width:${r.p === null ? 0 : Math.max(1, Math.round(100 * r.p))}%"></i></span><em>${bbFmt(r.n)} · ${pct(r.p, 0)}</em></div>`).join('');
  }
  function keDepanHtml(h, tz) {
    const e = h.esk, L = bbKalimatEskalasi(e);
    // Per desa: apa yang berubah di desa ini bila naik level (zona aktif metode terpilih)
    const dampak = (e.hujan || []).map(x => { const r = tz && tz[x.ke - 1] ? tz[x.ke - 1][S.metode] : null;
      return r && r.km2 !== null ? `<li>Bila <b>${BB_LEVEL[x.ke]}</b>: zona aktif desa ini ${bbFmt(r.km2, 2)} km² (${pct(r.pct, 0)} lahan)${r.jiwa === null ? '' : `, ±${bbFmt(r.jiwa)} jiwa`}.</li>` : ''; }).join('');
    const status = h.pemicu.kelas === null ? '' : `<p style="font-size:12.5px;margin:4px 0">Saat ini: <b>${BB_LEVEL[h.pemicu.kelas]}</b>${uji() ? ' (simulasi)' : ''}.</p>`;
    return status + `<ul style="font-size:12.5px;margin:4px 0 4px 18px;padding:0">${L.map(t => `<li>${t}</li>`).join('')}${dampak}</ul>` +
      `<p class="note">Proyeksi sederhana: laju hujan = ${uji() ? 'hujan skenario' : 'prakiraan 72 jam'} ÷ 3 per hari; jendela riwayat = 3 hari teramati + hari ke depan. ` +
      `Laju kenaikan TMA tidak dihitung selama bacaan pos hanya harian. Bukan prakiraan resmi BMKG/BPBD.</p>`;
  }
  function gambarDetailDesa() {
    const x = cariHasilDesa(S.desaPilih); if (!x) return;
    const { h, d } = x, p = d.desa, zona = S.zona ? S.zona[p.kode] : undefined;
    const rk = bbRingkasDesa(p, zona, h.pemicu), tz = bbTabelZona(p, zona), pf = bbProfilDesa(p);
    const ri = S.risiko ? S.risiko[p.kode] : undefined;
    const gfiCat = S.zona && S.zonaInfo ? ` <span class="note" title="${labelZonaTeknis()}">(perkiraan model; diuji dengan banjir Jan 2021)</span>` : '';
    const D = S.dinamis, sv = D && D.desa ? D.desa[p.kode] : undefined, dk = h.din;
    const amatHtml = !D ? '<p class="note">Belum ada data harian dari server (GitHub Actions).</p>' : `<div class="kv">
        <div><b>${sv && sv.s1_km2 !== null && sv.s1_km2 !== undefined ? bbFmt(sv.s1_km2, 2) + ' km²' : 'tidak diketahui'}</b><span>Genangan Sentinel-1, 12 hari (lintasan ${D.s1_last || '–'}) · cakupan ${sv && sv.s1_cakupan !== null && sv.s1_cakupan !== undefined ? pct(sv.s1_cakupan, 0) : '–'}</span></div>
        <div><b>${dk && dk.rain24_mm !== null ? bbFmt(dk.rain24_mm, 1) + ' mm' : 'tidak diketahui'}</b><span>Hujan teramati 24 j (IMERG, kecamatan)</span></div>
        <div><b>${dk && dk.rain72_mm !== null ? bbFmt(dk.rain72_mm, 1) + ' mm' : 'tidak diketahui'}</b><span>Hujan teramati 72 j (IMERG s.d. ${D.imerg_last || '–'} UTC)</span></div>
        <div><b>${dk && dk.rain7d_mm !== null && dk.rain7d_mm !== undefined ? bbFmt(dk.rain7d_mm, 1) + ' mm' : 'tidak diketahui'}</b><span>Hujan teramati 7 hari (IMERG)</span></div>
        <div><b>${dk && dk.rain_fcst72_mm !== null ? bbFmt(dk.rain_fcst72_mm, 0) + ' mm' : 'tidak diketahui'}</b><span>Prakiraan GFS 72 j (server)</span></div>
        <div><b>${dk && dk.api_index !== null ? bbFmt(dk.api_index, 1) : 'tidak diketahui'}</b><span>Indeks hujan anteseden (API 15 hari)</span></div>
        <div><b>${dk && dk.soil_moisture !== null ? bbFmt(dk.soil_moisture, 3) + ' m³/m³' : 'tidak diketahui'}</b><span>Lengas tanah permukaan (SMAP${D.smap_last ? ', ' + D.smap_last : ''})${umurSmap(D) > 10 ? ' <b style="color:#b45309">⚠ data ' + Math.round(umurSmap(D)) + ' hari lalu — tertunda di sumber</b>' : ''}</span></div></div>
        <p class="note">SAR meremehkan genangan di permukiman padat dan di bawah kanopi. "Tidak diketahui" = tidak ada lintasan atau data, bukan "tidak tergenang". Diperbarui ${new Date(D.generated).toLocaleString('id-ID', { timeZone: 'Asia/Makassar' })} WITA.</p>`;
    const pem = [
      h.tma.pos ? `TMA <b>${h.tma.pos.nama}</b> ${bbFmt(h.tma.pos.tma, 2)} m → ${BB_LEVEL[h.tma.level]}${h.tma.kesegaran !== 'segar' ? ' ⚠ ' + h.tma.kesegaran : ''}` +
        (h.padu.verifikasi ? ` · <span class="verif">${BB_VERIF}</span> — riwayat genangan hanya mendukung ${h.padu.levelRiw === null ? 'tingkat tak diketahui' : BB_LEVEL[h.padu.levelRiw]}` : '')
        : `TMA: ${h.tma.kandidat ? 'pos ada, tak terbaca' : 'tidak ada pos AWLR terpetakan'}`,
      h.hujan === null ? 'Hujan 72 j: tidak tersedia' : `Hujan 72 j (${labelModeHujan()}): <b>${bbFmt(h.hujan)} mm</b> → ${BB_LEVEL[bbKelasHujan(h.hujan)]}` +
        (h.margin && h.margin.ke ? ` · naik ke <b>${BB_LEVEL[h.margin.ke]}</b> bila hujan bertambah ${bbFmt(h.margin.mm)} mm` : '')
    ].join('<br>');
    const baris = ['h', 'g', 's'].map(m => { const r = rk[m];
      return `<tr class="${m === S.metode ? 'aktif' : ''}"><td>${BB_METODE[m]}</td><td>${lvHtml(r.level)}${r.level !== null && r.status === BB_LEVEL[r.level] ? '' : '<br><span class="note">' + r.status + '</span>'}</td>
        <td class="n">${r.km2 === null ? '–' : bbFmt(r.km2, 2)}</td><td class="n">${r.jiwa === null ? '–' : bbFmt(r.jiwa)}</td></tr>`; }).join('');
    const NAMA_Z = ['Z1 · HAND < 2 m / air musiman<br><span class="note">Waspada · ≥100 mm</span>',
      'Z2 · HAND < 5 m<br><span class="note">Siaga · ≥200 mm</span>', 'Z3 · HAND < 10 m<br><span class="note">Awas · ≥300 mm</span>'];
    const sel = c => c.km2 === null ? '–' : `${bbFmt(c.km2, 2)} km²<br><span class="note">${pct(c.pct, 0)} lahan · ±${c.jiwa === null ? '–' : bbFmt(c.jiwa)} jiwa</span>`;
    const zonaHtml = tz ? `<table><thead><tr><th>Jenjang</th><th>HAND</th><th>GFI</th><th>Irisan</th></tr></thead><tbody>` +
      tz.map((r, i) => `<tr class="${h.pemicu.kelas === r.kelas ? 'aktif' : ''}"><td>${NAMA_Z[i]}</td><td>${sel(r.h)}</td><td>${sel(r.g)}</td><td>${sel(r.s)}</td></tr>`).join('') +
      `</tbody></table><p class="note">Luas lahan landai (lereng < 5°, bukan air permanen): ${bbFmt(bbNum(zona.km2_lahan), 2)} km². Jenjang berwarna = yang sedang terpicu. Jiwa = ${p.pend !== null && p.pend !== undefined ? 'penduduk Dukcapil × sebaran GHSL' : 'perkiraan GHSL 2020'}, taksiran.</p>`
      : '<div class="warn">Zona HAND/GFI desa ini belum dimuat (CSV dari skrip GEE).</div>';
    const risikoHtml = ri ? `<div class="kv">
        <div><b>${bbFmt(bbNum(ri.R), 3)}</b><span>Indeks R · ${ri.kelas_R || '–'}</span></div>
        <div><b>${bbFmt(bbNum(ri.H), 3)}</b><span>Bahaya H</span></div><div><b>${bbFmt(bbNum(ri.E), 3)}</b><span>Keterpaparan E</span></div>
        <div><b>${bbFmt(bbNum(ri.V), 3)}</b><span>Kerentanan V</span></div><div><b>${pct(bbNum(ri.H1_frek))}</b><span>Frekuensi genangan S1</span></div>
        <div><b>${pct(bbNum(ri.H2_hand5))}</b><span>Luas HAND < 5 m</span></div><div><b>${pct(bbNum(ri.P_hz))}</b><span>Penduduk di zona rawan</span></div>
        <div><b>${pct(bbNum(ri.f_sawah))}</b><span>Lahan sawah</span></div><div><b>${pct(bbNum(ri.f_terbangun))}</b><span>Area terbangun</span></div></div>
        <p class="note">Indeks proksi (bukan kajian risiko resmi BNPB). Akuisisi S1 valid: ${bbFmt(bbNum(ri.n_obs))}.</p>`
      : `<p class="note">${S.risiko ? 'Desa ini tidak ada di berkas risiko.' : 'Belum dimuat. Muat <code>risiko_banjir_banjarbakula.csv</code> di tab Data & Kontak.'}</p>`;
    const adaPend = p.pend !== null && p.pend !== undefined;
    const popG = zona ? bbNum(zona.pop_ghsl) : null;
    const masyarakatHtml = adaPend ? `      <div class="sec"><h3>Masyarakat <span class="note">(Dukcapil 2020 sem. 1)</span></h3>
        <div class="kv"><div><b>${bbFmt(p.pend)}</b><span>Penduduk (jiwa)</span></div><div><b>${bbFmt(p.kk)}</b><span>Kepala keluarga · ${bbFmt(pf.anggotaKk, 1)} jiwa/KK</span></div>
          <div><b>${bbFmt(p.lk)} / ${bbFmt(p.pr)}</b><span>Laki-laki / perempuan · rasio ${bbFmt(pf.rasioJk, 0)}</span></div>
          <div><b>${bbFmt(p.luas, 2)} km²</b><span>Luas wilayah (poligon)</span></div><div><b>${bbFmt(pf.kepadatan)}</b><span>Kepadatan (jiwa/km²)</span></div>
          <div><b>${pct(pf.pPetaniNelayan)}</b><span>Petani + nelayan (mata pencaharian terdampak genangan)</span></div></div>
        <h3>Kelompok rentan saat evakuasi</h3>
        <div class="kv"><div><b>${bbFmt(p.b04)}</b><span>Balita 0–4 th · ${pct(pf.pBalita)}</span></div><div><b>${bbFmt(p.a514)}</b><span>Anak 5–14 th · ${pct(pf.pAnak)}</span></div>
          <div><b>${bbFmt(p.l65)}</b><span>Lansia ≥ 65 th · ${pct(pf.pLansia)}</span></div></div>
        <p class="note">Balita + lansia: <b>${bbFmt(pf.rentan)} jiwa (${pct(pf.pRentan)})</b>. Data penyandang disabilitas dan ibu hamil tidak tersedia di sumber ini.</p>
        <h3>Mata pencaharian</h3>${pf.kerja ? batang(pf.kerja, [1, 2]) : '<p class="note">Tidak tersedia.</p>'}
        <h3>Pendidikan</h3>${pf.pdd ? batang(pf.pdd) : '<p class="note">Tidak tersedia.</p>'}</div>` : (() => {
        const u = bbProfilPerkiraan(zona);
        const tunggu = '<p class="note" style="background:#f3f4f6;padding:6px 8px">Belum tersedia untuk desa ini — menunggu data kependudukan per desa se-Kalsel dari Dukcapil (sumber yang sama dengan desa Banjarbakula). Bukan nol.</p>';
        const rentan = u ? `<div class="kv"><div><b>±${bbFmt(u.b04)}</b><span>Balita 0–4 th · ${pct(u.pb04)}</span></div><div><b>±${bbFmt(u.a514)}</b><span>Anak 5–14 th · ${pct(u.pa514)}</span></div>
            <div><b>±${bbFmt(u.l65)}</b><span>Lansia ≥ 65 th · ${pct(u.pl65)}</span></div></div>
          <p class="note">Balita + lansia: <b>±${bbFmt(u.rentan)} jiwa (${pct(u.pRentan)})</b>. Perkiraan: struktur umur WorldPop 2020 × jumlah jiwa GHSL 2020 — bukan data Dukcapil. Penyandang disabilitas dan ibu hamil tidak tersedia.</p>`
          : `<p class="note">Belum tersedia — struktur umur WorldPop dihitung server pada run mode <b>zona</b>/<b>semua</b>. Bukan nol.</p>`;
        return `<div class="sec"><h3>Masyarakat <span class="note">(perkiraan)</span></h3>
        <div class="kv"><div><b>${popG === null ? 'tidak diketahui' : '±' + bbFmt(popG)}</b><span>Perkiraan penduduk (GHSL 2020)</span></div>
          ${u && u.lk !== null ? `<div><b>±${bbFmt(u.lk)} / ±${bbFmt(u.pr)}</b><span>Laki-laki / perempuan (WorldPop 2020)</span></div>` : ''}
          <div><b>${bbFmt(p.luas, 2)} km²</b><span>Luas wilayah (poligon)</span></div>
          <div><b>${popG === null || !p.luas ? '–' : bbFmt(popG / p.luas)}</b><span>Kepadatan perkiraan (jiwa/km²)</span></div></div>
        <h3>Kelompok rentan saat evakuasi <span class="note">(perkiraan)</span></h3>${rentan}
        <h3>Mata pencaharian</h3>${tunggu}
        <h3>Pendidikan</h3>${tunggu}</div>`;
      })();
    $('bbPaneDesa').innerHTML = `
      <div class="desa-h"><div><h2>${titleCase(p.desa)}</h2><div class="note">Kec. ${titleCase(p.kec)} · ${titleCase(p.kab)} · kode ${p.kode}${p.jenis === 'sengketa' ? '<br><b>Wilayah sengketa batas</b> antar-desa (BIG 2020): tidak dimasukkan ke salah satu desa.' : p.jenis === 'tak_terdefinisi' ? '<br><b>Area tak terdefinisi</b> pada peta batas desa BIG 2020.' : ''}</div></div>
        <div class="row" style="margin:0"><button class="btn wa" id="bbWaDesa">WA desa</button><button class="btn" id="bbZoomDesa">Perbesar</button></div></div>
      <div class="sec"><h3>Status peringatan saat ini</h3><p class="note" style="font-size:12.5px;color:#1f2933">${pem}</p>
        <table><thead><tr><th>Metode zona</th><th>Status</th><th class="n">Zona aktif km²</th><th class="n">± Jiwa</th></tr></thead><tbody>${baris}</tbody></table>
        <p class="note">Baris tebal = metode yang dipakai peta. Pemicu berlaku sekecamatan; zona berbeda per desa.</p></div>
      <div class="sec"><h3>Ke depan: kapan bisa naik level</h3>${keDepanHtml(h, tz)}</div>
      <div class="sec"><h3>Zona genangan berjenjang${gfiCat}</h3>${zonaHtml}</div>
${masyarakatHtml}
      <div class="sec"><h3>Genangan dari muka air sungai</h3>${genDesaHtml(p)}</div>
      <div class="sec"><h3>Riwayat banjir di Kec. ${titleCase(p.kec)}</h3>${riwDesaHtml(h)}</div>
      <div class="sec"><h3>Simulasi genangan berbasis riwayat banjir</h3>${simRiwayatHtml(h, p)}</div>
      <div class="sec"><h3>Pengamatan satelit</h3>${amatHtml}</div>
      <div class="sec"><h3>Indeks risiko proksi</h3>${risikoHtml}</div>
      <p class="note">Batas desa: BIG (Kemendagri) Maret 2020. Penduduk rinci: Dukcapil 2020 sem. 1 (Banjarbakula); lainnya perkiraan GHSL 2020 & WorldPop 2020. Zona: MERIT Hydro, JRC GSW, GHSL. Nilai indikatif.</p>`;
    $('bbWaDesa').onclick = () => waDesa(p.kode);
    $('bbZoomDesa').onclick = () => peta.fitBounds(L.geoJSON(fiturDesa[p.kode]).getBounds(), { maxZoom: 15 });
  }
  function waDesa(kode) {
    const x = cariHasilDesa(kode); if (!x) return;
    const { h, d } = x, p = d.desa, zona = S.zona ? S.zona[p.kode] : undefined;
    const ps = bbPesanDesa(p, bbRingkasDesa(p, zona, h.pemicu), { metode: S.metode, waktu: waktuWita(), tma: h.tma,
      hujan72: h.hujan, modeHujan: labelModeHujan(), uji: uji(), umur: bbProfilPerkiraan(zona), eskalasi: h.esk });
    bukaModal('Pesan WA — ' + titleCase(p.desa), ps.teks, ps.level, 'DESA|' + p.kode, titleCase(p.desa),
      'Kontak memakai daftar kecamatan ' + titleCase(p.kec) + '.', kunciKec(h.kec));
  }
  function terapkanRisiko(teks, sumber) {
    const p = bbCsvParse(teks);
    if (!p.kolom.includes('kode') || !p.kolom.includes('R')) { $('bbRisikoInfo').textContent = 'Berkas bukan CSV risiko (kolom kode/R tidak ada).'; return; }
    const r = {}; p.data.forEach(x => r[String(x.kode).replace(/\.0$/, '').padStart(10, '0')] = x);
    S.risiko = r;
    const cocok = BB_DESA.features.filter(f => r[f.properties.kode]).length;
    $('bbRisikoInfo').textContent = `${sumber}: ${cocok}/${BB_DESA.features.length} desa cocok`;
    if (S.desaPilih) gambarDetailDesa();
  }

  /* ---------------- DATA: zona, AWLR, hujan */
  function terapkanZona(teks, sumber) {
    const p = bbCsvParse(teks);
    if (!p.kolom.includes('kode') || !p.kolom.some(c => c.startsWith('km2_h'))) { $('bbZonaInfo').textContent = 'Berkas bukan CSV zona (kolom kode/km2_h* tidak ada).'; return; }
    const z = {}; p.data.forEach(r => z[String(r.kode).replace(/\.0$/, '').padStart(10, '0')] = r);
    const kodeDesa = new Set(BB_DESA.features.map(f => f.properties.kode));
    const cocok = Object.keys(z).filter(k => kodeDesa.has(k)).length;
    S.zona = z;
    const r0 = p.data[0] || {};
    S.zonaInfo = { n: cocok, gfiKalibrasi: r0.gfi_status === 'terkalibrasi', gfiBelum: r0.gfi_status === 'belum_dihitung', ambang: r0.gfi_ambang, dibuat: r0.dibuat_utc, sumber: r0.sumber || 'GEE HAND+GFI per desa' };
    $('bbZonaInfo').textContent = `${sumber}: ${cocok}/${BB_DESA.features.length} desa cocok · dibuat ${S.zonaInfo.dibuat || '?'} · ${S.zonaInfo.sumber} · GFI ${S.zonaInfo.gfiBelum ? 'belum dihitung' : S.zonaInfo.gfiKalibrasi ? 'terkalibrasi' : 'padanan luas HAND (belum terkalibrasi)'}` +
      (p.peringatan.length ? ' · ' + p.peringatan.length + ' peringatan baris' : '');
    render();
  }
  /* TMA terbaru per pos dari tiga sumber: simpanan modul ini, arsip Riwayat dashboard utama
     (ews_awlr_riwayat_v1) dan bacaan AWLR dashboard (ews_awlr_tma_v2). Yang terbaru menang. */
  const bbNormNama = s => String(s).toUpperCase().replace(/[^A-Z0-9]/g, '');
  const waktuMs = w => { const t = bbWaktuMs(w); return t === null ? -Infinity : t; };
  function gabungTma(pos) {
    const sendiri = muat(KUNCI.tma, {}), riw = muat('ews_awlr_riwayat_v1', null), dsb = muat('ews_awlr_tma_v2', null);
    let nDash = 0;
    pos.forEach(p => {
      const kand = [];
      if (p.tma !== null) kand.push({ tma: p.tma, waktu: p.waktu, asal: 'berkas' });
      const t = sendiri[bbNormNama(p.nama)]; if (t && t.tma !== null && t.tma !== undefined) kand.push({ ...t, asal: 'modul ini' });
      if (p.uid && riw && riw.p && Array.isArray(riw.p[p.uid]) && riw.p[p.uid].length) {
        const x = riw.p[p.uid][riw.p[p.uid].length - 1];
        if (x[1] !== null) kand.push({ tma: x[1], waktu: new Date(x[0]).toISOString(), asal: 'dashboard (riwayat)' });
      }
      if (p.uid && dsb && dsb.b && dsb.b[p.uid] && dsb.b[p.uid].tma !== null && dsb.b[p.uid].tma !== undefined)
        kand.push({ tma: dsb.b[p.uid].tma, waktu: dsb.b[p.uid].waktu || null, asal: 'dashboard (AWLR)' });
      const g = S.tmaApi && p.uid ? S.tmaApi.find(x => String(x.uid) === p.uid) : null;
      if (g && g.tma !== null && g.tma !== undefined)
        kand.push({ tma: g.tma, waktu: g.waktu, asal: 'TMA resmi (operator, ' + g.berkas + ')' + (g.jam_diketahui ? '' : ' · jam tak diketahui') });
      if (!kand.length) return;
      kand.sort((x, y) => waktuMs(y.waktu) - waktuMs(x.waktu));
      p.tma = kand[0].tma; p.waktu = kand[0].waktu; p.asal = kand[0].asal;
      if (kand[0].asal.startsWith('dashboard')) nDash++;
    });
    return nDash;
  }
  function terapkanPos(rekaman, sumber) {
    const r = bbBacaPos(rekaman);
    const nDash = gabungTma(r.pos);
    S.pos = r.pos; S.posCatatan = r.catatan;
    S.posSumber = `${sumber} (${r.pos.length} pos${r.catatan.length ? ', ' + r.catatan.length + ' ⚑' : ''})${r.info ? ' · ' + r.info : ''}` +
      (nDash ? ` · TMA ${nDash} pos dari dashboard EWS utama` : '');
    gambarAwlr(); render();
  }
  /* Berkas berisi TMA saja (format input_TMA_*.csv dashboard: ID, Nama Pos, TMA, Waktu). */
  function terapkanTmaSaja(baris, teks, sumber) {
    if (!S.pos.length) { alert('Muat daftar pos AWLR dulu (koordinat + ambang).'); return; }
    const tgl = (String(teks).match(/Tanggal:\s*(\d{4}-\d{2}-\d{2})/) || [])[1] || (String(sumber).match(/(\d{4}-\d{2}-\d{2})/) || [])[1] || null;
    let n = 0, lebihBaru = 0; const tak = [];
    baris.forEach(o => {
      const id = String(bbAmbil(o, 'uid') || '').trim(), nama = o['Nama Pos'] || bbAmbil(o, 'nama') || '';
      const v = bbNum(bbAmbil(o, 'tma')); if (v === null) return;
      const p = S.pos.find(q => (id && q.uid === id) || bbNormNama(q.nama) === bbNormNama(nama));
      if (!p) { tak.push(nama || id); return; }
      const w = bbWaktuIso(bbAmbil(o, 'waktu'), tgl);
      if (!w) { tak.push((nama || id) + ' (waktu tak terbaca)'); return; }
      if (p.tma !== null && waktuMs(p.waktu) > waktuMs(w)) { lebihBaru++; return; }   // jangan timpa bacaan lebih baru
      p.tma = v; p.waktu = w; p.asal = sumber; n++;
    });
    const tersimpan = muat(KUNCI.tma, {});
    S.pos.forEach(p => { if (p.tma !== null) tersimpan[bbNormNama(p.nama)] = { tma: p.tma, waktu: p.waktu }; });
    simpan(KUNCI.tma, tersimpan);
    S.posSumber = (S.posSumber || '') + ` · TMA ${n} pos dari ${sumber}${tgl ? ' (' + tgl + ')' : ''}${lebihBaru ? ` · ${lebihBaru} pos dilewati (sudah punya bacaan lebih baru)` : ''}`;
    if (tak.length) alert('Dilewati: ' + tak.join(', '));
    // Unggahan di sini hanya mengubah peramban ini (level, tabel, pesan). Peta "Genangan dari AWLR — TMA terkini"
    // dan halaman pengguna lain dihitung server dari data/tma/ di GitHub.
    alert(`TMA ${n} pos diterapkan di peramban ini${lebihBaru ? ` (${lebihBaru} pos dilewati karena sudah punya bacaan lebih baru)` : ''}.\n\n` +
      'Agar peta genangan "TMA terkini" dan semua pengguna ikut berubah, unggah berkas yang sama ke folder data/tma/ ' +
      'di GitHub (Add file → Upload files). Server memperbaruinya dalam ±2 menit.');
    gambarAwlr(); render();
  }
  function bacaPosTeks(teks, sumber) {
    const t = teks.trim();
    if (t.startsWith('[') || t.startsWith('{')) {
      let j = JSON.parse(t); if (!Array.isArray(j)) j = j.titik || j.pos || j.data || j.features || [];
      j = j.map(o => o.properties ? { ...o.properties, lon: o.geometry && o.geometry.coordinates[0], lat: o.geometry && o.geometry.coordinates[1] } : o);
      terapkanPos(j, sumber);
    } else {
      const p = bbCsvParse(t);
      const adaKoord = p.data.some(o => bbAmbil(o, 'lat') !== undefined && bbAmbil(o, 'lon') !== undefined);
      if (!adaKoord && p.data.some(o => bbAmbil(o, 'tma') !== undefined)) terapkanTmaSaja(p.data, teks, sumber);
      else terapkanPos(p.data, sumber);
      if (p.peringatan.length) alert(p.peringatan.join('\n'));
    }
  }
  /* ?v= per 10 menit: Cloudflare di depan itto-pd92722.com menyimpan .csv sampai 4 jam (cache-control max-age=14400),
     sehingga zona_desa.csv baru tidak terlihat. Kunci cache CDN memuat query, jadi data paling lama basi 10 menit. */
  async function cobaFetch(url) {
    const u = url + (url.includes('?') ? '&' : '?') + 'v=' + Math.floor(Date.now() / 6e5);
    const r = await fetch(u, { cache: 'no-store' }); if (!r.ok) throw new Error(r.status); return r.text();
  }
  /* Data tertanam (build_bb.py) dipakai lebih dulu — halaman jalan juga saat dibuka dobel-klik (file://),
     di mana fetch() diblokir peramban. Fetch hanya dicoba bila tak ada yang tertanam. */
  /* Data dari server statis (GitHub Pages, diisi GitHub Actions). Gagal = tetap pakai data tertanam. */
  async function muatApi() {
    if (!S.api) return;
    const info = [];
    try { terapkanZona(await cobaFetch(S.api + '/api/zona_desa.csv'), 'server (GEE per desa)'); info.push('zona: server'); }
    catch (e) { info.push('zona: tertanam (server belum menghitung zona)'); }
    try {
      const t = JSON.parse(await cobaFetch(S.api + '/api/tma.json'));
      S.tmaApi = t.pos || []; gabungTma(S.pos);
      S.posSumber = (S.posSumber || '') + ` · TMA resmi: ${S.tmaApi.length} pos (${(t.berkas || []).slice(-1)[0] || '–'})`;
      info.push('tma: ' + S.tmaApi.length + ' pos');
    } catch (e) { info.push('tma: gagal'); }
    try {
      const D = JSON.parse(await cobaFetch(S.api + '/api/dinamis.json'));
      S.dinamis = D; S.dinKec = {};
      (D.kecamatan || []).forEach(k => S.dinKec[k.kab + '|' + k.kec] = k);
      info.push('harian: ' + D.generated);
    } catch (e) { info.push('harian: gagal'); }
    try {
      S.riwBanjir = JSON.parse(await cobaFetch(S.api + '/api/riwayat.json'));
      info.push('riwayat: ' + (S.riwBanjir.periode || []).join('–'));
    } catch (e) { info.push('riwayat: belum ada'); }
    try {
      S.gen = JSON.parse(await cobaFetch(S.api + '/api/genangan.json'));
      const ak = S.gen.skenario && S.gen.skenario.aktual;
      if (S.genSk === 'mati' && ak && ak.tersedia) S.genSk = 'aktual';
      info.push('genangan AWLR: ' + S.gen.generated);
    } catch (e) { info.push('genangan AWLR: belum ada'); }
    S.apiInfo = S.api + ' — ' + info.join(' · ');
    isiKendaliGen(); gambarGen();
    gambarAwlr(); gambarS1(); render();
  }
  function gambarS1() {
    lapS1.clearLayers();
    if (!S.dinamis || !S.dinamis.desa) return;
    BB_DESA.features.forEach(f => { const v = S.dinamis.desa[f.properties.kode];
      if (v && v.s1_km2 > 0) L.geoJSON(f, { style: { color: '#1d4ed8', weight: 2, fill: false }, interactive: false }).addTo(lapS1); });
  }
  async function muatOtomatis() {
    if (BB_ZONA_TERTANAM) terapkanZona(BB_ZONA_TERTANAM, 'tertanam');
    else { try { terapkanZona(await cobaFetch('data/zona_desa_banjarbakula.csv'), 'data/zona_desa_banjarbakula.csv'); } catch (e) { $('bbZonaInfo').textContent = 'Zona belum ada — jalankan skrip GEE atau unggah CSV.'; } }
    if (BB_RISIKO_TERTANAM) terapkanRisiko(BB_RISIKO_TERTANAM, 'tertanam');
    else { try { terapkanRisiko(await cobaFetch('data/risiko_banjir_banjarbakula.csv'), 'data/risiko_banjir_banjarbakula.csv'); } catch (e) { /* opsional */ } }
    if (BB_AWLR_TERTANAM) terapkanPos(BB_AWLR_TERTANAM, 'awlr_titik.json (tertanam)');
    else for (const u of ['data/awlr_titik.json', 'data/awlr_banjarbakula.csv']) {
      try { bacaPosTeks(await cobaFetch(u), u); break; } catch (e) { /* coba berikutnya */ }
    }
    await muatApi();
  }
  async function muatHujan() {
    S.hujanGagal = null; S.hujanPrak = null; gambarBadge();
    const lat = BB_KEC.map(k => k.lat).join(','), lon = BB_KEC.map(k => k.lon).join(',');
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&hourly=precipitation&forecast_hours=72&timezone=Asia%2FMakassar`;
    try {
      const r = await fetch(url); if (!r.ok) throw new Error('HTTP ' + r.status);
      S.hujanPrak = bbHujan72(await r.json(), 72);
      S.hujanWaktu = new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
    } catch (e) { S.hujanGagal = 'prakiraan gagal (' + e.message + ') — dianggap tidak diketahui'; }
    render();
  }

  /* ---------------- PERISTIWA */
  document.querySelectorAll('#bbMetode button').forEach(b => b.onclick = () => {
    document.querySelectorAll('#bbMetode button').forEach(x => x.classList.toggle('on', x === b)); S.metode = b.dataset.m; render(); });
  document.querySelectorAll('#bbModeHujan button').forEach(b => b.onclick = () => {
    document.querySelectorAll('#bbModeHujan button').forEach(x => x.classList.toggle('on', x === b));
    S.modeHujan = b.dataset.h;
    $('bbKendaliNaik').style.display = S.modeHujan === 'naik' ? '' : 'none';
    $('bbKendaliSeragam').style.display = S.modeHujan === 'seragam' ? '' : 'none';
    if (S.modeHujan !== 'seragam' && !S.hujanPrak) muatHujan(); else render(); });
  $('bbSkenarioMm').oninput = e => { const v = bbNum(e.target.value); S.skenarioMm = v === null ? null : Math.max(0, v); render(); };
  $('bbFaktor').onchange = e => { S.faktor = bbNum(e.target.value) || 1; render(); };
  $('bbTambahMm').oninput = e => { S.tambahMm = Math.max(0, bbNum(e.target.value) || 0); render(); };
  document.querySelectorAll('.bb .tabs button').forEach(b => b.onclick = () => {
    document.querySelectorAll('.bb .tabs button').forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('.bb .pane').forEach(p => p.classList.remove('on'));
    $({ kec: 'bbPaneKec', desa: 'bbPaneDesa', awlr: 'bbPaneAwlr', data: 'bbPaneData', riw: 'bbPaneRiw', banjir: 'bbPaneBanjir', dampak: 'bbPaneDampak', andal: 'bbPaneAndal' }[b.dataset.t]).classList.add('on'); });
  $('bbTbKec').addEventListener('click', e => {
    const w = e.target.closest('[data-wa]'); if (w) { waKecamatan(w.dataset.wa); return; }
    const tr = e.target.closest('tr[data-k]'); if (tr) pilihKec(tr.dataset.k); });
  document.querySelectorAll('#bbPaneKec th[data-s]').forEach(th => th.onclick = () => {
    S.urut = { kol: th.dataset.s, arah: S.urut.kol === th.dataset.s ? -S.urut.arah : -1 }; gambarTabel(); });
  $('bbWaKawasan').onclick = waKawasan;
  $('bbTutup').onclick = () => $('bbModal').classList.remove('on');
  $('bbModal').onclick = e => { if (e.target.id === 'bbModal') $('bbModal').classList.remove('on'); };
  $('bbSalin').onclick = () => { navigator.clipboard && navigator.clipboard.writeText($('bbModalPesan').textContent); $('bbSalin').textContent = 'Tersalin ✓'; setTimeout(() => $('bbSalin').textContent = 'Salin teks', 1500); };
  $('bbFileZona').onchange = e => { const f = e.target.files[0]; if (f) f.text().then(t => terapkanZona(t, f.name)); };
  $('bbFileRisiko').onchange = e => { const f = e.target.files[0]; if (f) f.text().then(t => terapkanRisiko(t, f.name)); };
  $('bbFileAwlr').onchange = e => { const f = e.target.files[0]; if (f) f.text().then(t => bacaPosTeks(t, f.name)); };
  $('bbTempelAwlr').onclick = () => bacaPosTeks($('bbPasteAwlr').value, 'tempelan');
  $('bbSimpanTma').onclick = () => {
    const tersimpan = muat(KUNCI.tma, {});
    document.querySelectorAll('[data-tma]').forEach(inp => {
      const p = S.pos[+inp.dataset.tma], w = document.querySelector(`[data-wkt="${inp.dataset.tma}"]`).value.trim();
      const v = bbNum(inp.value);
      if (v !== p.tma || w !== (p.waktu || '')) { p.tma = v; p.waktu = w || (v === null ? null : new Date().toISOString()); }
      tersimpan[bbNormNama(p.nama)] = { tma: p.tma, waktu: p.waktu };
    });
    simpan(KUNCI.tma, tersimpan); gambarAwlr(); render();
  };
  $('bbSimpanKontak').onclick = () => {
    const salah = [];
    document.querySelectorAll('[data-kontak]').forEach(inp => {
      const n = inp.value.split(/[,;\s]+/).filter(Boolean), ok = n.map(bbNomorWa);
      n.forEach((x, i) => { if (!ok[i]) salah.push(x); });
      S.kontak[inp.dataset.kontak] = ok.filter(Boolean);
    });
    simpan(KUNCI.kontak, S.kontak); gambarKontak();
    alert(salah.length ? 'Nomor tidak sah diabaikan: ' + salah.join(', ') : 'Kontak tersimpan.');
  };
  $('bbHapusRiw').onclick = () => { if (confirm('Kosongkan riwayat WA di peramban ini?')) { S.riwayat = {}; S.log = []; simpan(KUNCI.riw, {}); simpan(KUNCI.riw + '_log', []); gambarRiwayat(); gambarTabel(); } };

  $('bbRadius').textContent = BB_CONFIG.radiusPosKm; $('bbCooldown').textContent = BB_CONFIG.waCooldownJam;
  $('bbApiInfo').innerHTML = BB_CONFIG.waApi.aktif
    ? `Aktif lewat <code>${BB_CONFIG.waApi.endpoint}</code>. Pesan inisiatif bisnis wajib memakai templat yang sudah disetujui Meta.`
    : 'Belum dikonfigurasi. Tombol "Kirim otomatis" tetap tampil tetapi nonaktif. Setelah punya akun WhatsApp Business Platform: isi <code>wa_kirim.php</code>, unggah ke server, lalu set <code>BB_CONFIG.waApi.aktif = true</code>.';
  /* Pilihan wilayah */
  const nKec = w => BB_KEC.filter(k => bbDalamWilayah(k.kab, w, k.kec)).length;
  $('bbWil').innerHTML = `<option value="KALSEL">Seluruh Kalsel (${BB_KEC.length} kec.)</option><option value="BANJARBAKULA">Banjarbakula (${nKec('BANJARBAKULA')} kec.)</option>` +
    KAB.map(k => `<option value="${k}">${titleCase(k)} (${nKec(k)} kec.)</option>`).join('');
  $('bbWil').value = S.wil;
  const tulisSub = () => { const fs = BB_DESA.features.filter(f => diWil(f.properties.kab, f.properties.kec) && f.properties.jenis !== 'sengketa' && f.properties.jenis !== 'tak_terdefinisi');
    $('bbSub').textContent = `${NAMA_WIL()}: ${bbFmt(fs.length)} desa/kelurahan · ${kecWil().length} kecamatan · zona HAND/GFI × pemicu TMA AWLR & hujan 72 jam`; };
  tulisSub();
  $('bbWil').onchange = e => {
    S.wil = e.target.value; simpan(KUNCI.wil, S.wil);
    try { history.replaceState(null, '', S.wil === 'KALSEL' ? location.pathname + location.search : '#wil=' + encodeURIComponent(S.wil)); } catch (er) { /* file:// */ }
    S.pilih = null; tulisSub(); fitWil(); gambarKontak(); render();
  };
  gambarKontak(); gambarRiwayat(); gambarAwlr(); render();
  catatKunjungan();
  window.BB_UI = { peta, bukaDesa, fiturDesa };
  muatOtomatis(); muatHujan();
})();
/* === BB-UI:END === */

