<?php
/**
 * wa_kirim.php — jembatan EWS Banjir -> WhatsApp Business Platform (Cloud API)
 * Dipanggil tombol "Kirim otomatis (WA Business API)" di ews_banjarbakula_uji.html.
 *
 * STATUS: SIAP PASANG, BELUM AKTIF. Bawaan UJI_KERING = true: permintaan diperiksa
 * dan dicatat tetapi TIDAK dikirim ke Meta.
 *
 * Yang dibutuhkan sebelum aktif:
 *  1. Akun WhatsApp Business Platform (Meta Business, nomor pengirim terverifikasi).
 *  2. PHONE_NUMBER_ID dan token akses permanen (System User) — taruh di berkas
 *     konfigurasi DI LUAR folder web (lihat KONFIG), jangan di sini.
 *  3. Templat pesan berkategori Utility yang DISETUJUI Meta, mis. "peringatan_banjir"
 *     dengan isi berparameter, contoh:
 *        Peringatan dini banjir {{1}} untuk {{2}}. {{3}} Konfirmasi ke BPBD setempat.
 *     Pesan inisiatif bisnis (di luar jendela 24 jam setelah penerima membalas)
 *     WAJIB memakai templat; teks bebas hanya sah di dalam jendela itu.
 *  4. Penerima sudah memberi persetujuan (opt-in) menerima pesan.
 *  5. Ganti KUNCI di bawah, lalu set BB_CONFIG.waApi.aktif = true di dashboard.
 *
 * PHP 7.4+, ekstensi cURL. Pola gerbang kunci sama dengan swot_ambil.php.
 */

const KUNCI      = 'ganti-kunci-ini';          // dikirim dashboard lewat header X-Kunci
const UJI_KERING = true;                        // false = benar-benar kirim
const KONFIG     = __DIR__ . '/../wa_rahasia.php';   // di luar /htdocs bila memungkinkan
const MODE       = 'templat';                   // 'templat' (wajib utk peringatan) | 'teks'
const TEMPLAT    = 'peringatan_banjir';
const BAHASA     = 'id';
const VERSI_API  = 'v26.0';                     // periksa versi terbaru di dok Meta
const MAKS_PENERIMA = 25;
const JEDA_DETIK = 60;                          // cegah klik ganda/banjir permintaan
const LOG        = __DIR__ . '/data/wa_kirim.log';

header('Content-Type: application/json; charset=utf-8');

function keluar($kode, $isi) { http_response_code($kode); echo json_encode($isi, JSON_UNESCAPED_UNICODE); exit; }
function catat($baris) { @file_put_contents(LOG, date('c') . ' ' . $baris . "\n", FILE_APPEND | LOCK_EX); }

if ($_SERVER['REQUEST_METHOD'] !== 'POST') keluar(405, ['galat' => 'Gunakan POST']);
if (KUNCI === 'ganti-kunci-ini') keluar(503, ['galat' => 'KUNCI belum diganti di wa_kirim.php']);
$kunci = $_SERVER['HTTP_X_KUNCI'] ?? '';
if (!hash_equals(KUNCI, $kunci)) keluar(403, ['galat' => 'Kunci salah']);

$masuk = json_decode(file_get_contents('php://input'), true);
if (!is_array($masuk)) keluar(400, ['galat' => 'JSON tidak sah']);
$ke = array_values(array_unique(array_filter(array_map(function ($n) {
    $d = preg_replace('/\D/', '', (string)$n);
    if (strpos($d, '0') === 0) $d = '62' . substr($d, 1);
    return preg_match('/^62\d{8,13}$/', $d) ? $d : null;
}, (array)($masuk['ke'] ?? [])))));
if (!$ke) keluar(400, ['galat' => 'Tidak ada nomor penerima yang sah']);
if (count($ke) > MAKS_PENERIMA) keluar(400, ['galat' => 'Penerima melebihi ' . MAKS_PENERIMA]);
$level   = mb_substr(trim((string)($masuk['level'] ?? '')), 0, 40);
$wilayah = mb_substr(trim((string)($masuk['wilayah'] ?? '')), 0, 120);
$pesan   = (string)($masuk['pesan'] ?? '');
if ($pesan === '') keluar(400, ['galat' => 'Pesan kosong']);

// Jeda antar-permintaan per wilayah
$kunciJeda = sys_get_temp_dir() . '/wa_jeda_' . md5($wilayah . $level);
if (file_exists($kunciJeda) && time() - filemtime($kunciJeda) < JEDA_DETIK)
    keluar(429, ['galat' => 'Pesan yang sama baru saja dikirim; tunggu ' . JEDA_DETIK . ' detik']);

// Parameter templat tidak boleh memuat baris baru/tab atau >4 spasi beruntun.
function ratakan($s, $maks) {
    $s = preg_replace('/[\r\n\t]+/', ' · ', $s);
    $s = preg_replace('/ {4,}/', '   ', $s);
    return mb_substr(trim($s), 0, $maks);
}
$ringkas = ratakan(preg_replace('/^\*?\[UJI.*?\]\*?\s*/u', '', $pesan), 700);

function muatan($ke, $level, $wilayah, $ringkas, $pesan) {
    if (MODE === 'teks') return ['messaging_product' => 'whatsapp', 'to' => $ke, 'type' => 'text',
        'text' => ['body' => mb_substr($pesan, 0, 4096), 'preview_url' => false]];
    return ['messaging_product' => 'whatsapp', 'to' => $ke, 'type' => 'template',
        'template' => ['name' => TEMPLAT, 'language' => ['code' => BAHASA],
            'components' => [['type' => 'body', 'parameters' => [
                ['type' => 'text', 'text' => ratakan($level, 40)],
                ['type' => 'text', 'text' => ratakan($wilayah, 120)],
                ['type' => 'text', 'text' => $ringkas]]]]]];
}

if (UJI_KERING) {
    catat("UJI_KERING {$wilayah} {$level} -> " . implode(',', $ke));
    keluar(200, ['uji_kering' => true, 'terkirim' => count($ke),
        'contoh_muatan' => muatan($ke[0], $level, $wilayah, $ringkas, $pesan)]);
}

if (!is_file(KONFIG)) keluar(500, ['galat' => 'Berkas konfigurasi rahasia tidak ditemukan']);
$k = require KONFIG;   // return ['phone_number_id' => '...', 'token' => '...'];
if (empty($k['phone_number_id']) || empty($k['token'])) keluar(500, ['galat' => 'Konfigurasi rahasia tidak lengkap']);
if (!function_exists('curl_init')) keluar(500, ['galat' => 'Ekstensi cURL tidak tersedia']);

$url = 'https://graph.facebook.com/' . VERSI_API . '/' . rawurlencode($k['phone_number_id']) . '/messages';
$hasil = [];
foreach ($ke as $n) {
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 20,
        CURLOPT_HTTPHEADER => ['Authorization: Bearer ' . $k['token'], 'Content-Type: application/json'],
        CURLOPT_POSTFIELDS => json_encode(muatan($n, $level, $wilayah, $ringkas, $pesan), JSON_UNESCAPED_UNICODE)]);
    $badan = curl_exec($ch);
    $kode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err = curl_error($ch);
    curl_close($ch);
    $j = json_decode((string)$badan, true);
    $ok = $kode >= 200 && $kode < 300 && !empty($j['messages'][0]['id']);
    $hasil[] = ['ke' => $n, 'ok' => $ok, 'http' => $kode,
        'galat' => $ok ? null : ($j['error']['message'] ?? $err ?: 'tidak diketahui')];
    catat(($ok ? 'OK ' : 'GAGAL ') . "{$wilayah} {$level} -> {$n} http={$kode}");
}
touch($kunciJeda);
$terkirim = count(array_filter($hasil, function ($h) { return $h['ok']; }));
keluar($terkirim ? 200 : 502, ['uji_kering' => false, 'terkirim' => $terkirim, 'hasil' => $hasil]);
