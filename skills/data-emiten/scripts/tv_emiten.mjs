#!/usr/bin/env node
// Ambil data emiten IDX (perusahaan Tbk) dari TradingView scanner API (tidak resmi).
// Bekerja langsung dengan fetch bawaan Node.js >= 20 (tanpa wajib npm install),
// dengan fallback otomatis ke pustaka @mathieuc/tradingview bila terpasang.
//
// Pemakaian:
//   node scripts/tv_emiten.mjs sektor                                  daftar sektor + jumlah emiten
//   node scripts/tv_emiten.mjs daftar --sektor "Consumer Non-Durables" --limit 20
//   node scripts/tv_emiten.mjs daftar --cari garmen                    cari nama/kode emiten
//   node scripts/tv_emiten.mjs ambil UNVR ICBP MYOR --out emiten.json  ambil data fundamental
//
// PERHATIAN: TradingView tidak menyediakan API data publik resmi. Endpoint ini tidak resmi; data bisa
// tertunda, berbeda dengan laporan keuangan resmi, atau berhenti tersedia. Gunakan secara wajar dan verifikasi angka
// penting ke laporan keuangan resmi (idx.co.id / situs emiten) sebelum dipakai mengambil keputusan.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SNAPSHOT_PATH = join(HERE, '..', 'references', 'snapshot-emiten-idx.json');

function muatSnapshotLokal() {
  const emiten = {};
  let diambil = '';
  if (existsSync(SNAPSHOT_PATH)) {
    try {
      const snap = JSON.parse(readFileSync(SNAPSHOT_PATH, 'utf8'));
      Object.assign(emiten, snap.emiten || {});
      diambil = snap.diambil || '';
    } catch (_) {}
  }
  const cachePath = process.env.CHC_EMITEN_CACHE || join(HERE, '..', '..', '..', 'datamart', 'emiten_cache.json');
  if (existsSync(cachePath)) {
    try {
      const c = JSON.parse(readFileSync(cachePath, 'utf8'));
      Object.assign(emiten, c.emiten || {});
      if (c.diambil) diambil = c.diambil;
    } catch (_) {}
  }
  return { diambil, emiten };
}

function dariSnapshotDaftar(snap) {
  return Object.entries(snap.emiten || {})
    .map(([kode, v]) => ({
      kode: v.name || kode,
      nama: v.description || kode,
      sektor: v.sector || '-',
      industri: v.industry || '-',
      kapitalisasi: v.market_cap_basic ?? null,
    }))
    .sort((a, b) => (b.kapitalisasi || 0) - (a.kapitalisasi || 0));
}

const SCANNER_URL = 'https://scanner.tradingview.com/indonesia/scan';
const DEFAULT_HEADERS = {
  'Content-Type': 'application/json',
  'Accept': 'application/json, text/plain, */*',
  'Accept-Language': 'id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7',
  'Origin': 'https://www.tradingview.com',
  'Referer': 'https://www.tradingview.com/',
  'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
};

let _getScreener;
async function muatPustakaOpsional() {
  if (_getScreener !== undefined) return _getScreener;
  try {
    const mod = await import('@mathieuc/tradingview');
    _getScreener = mod.getScreener || null;
  } catch (_) {
    _getScreener = null;
  }
  return _getScreener;
}

async function fetchScreenerLangsung(query, timeoutMs = 15000) {
  const payload = {
    columns: query.columns,
    range: query.range ?? [0, 50],
    filter: query.filter ?? [],
  };
  if (query.sort) payload.sort = query.sort;
  if (query.symbols) payload.symbols = { tickers: query.symbols };

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  let res;
  let teks;
  try {
    res = await fetch(SCANNER_URL, {
      method: 'POST',
      headers: DEFAULT_HEADERS,
      body: JSON.stringify(payload),
      signal: ctrl.signal,
    });
    teks = await res.text();
  } finally {
    clearTimeout(timer);
  }

  let data;
  try {
    data = teks ? JSON.parse(teks) : null;
  } catch (_) {
    data = null;
  }
  if (!res.ok || !data || !Array.isArray(data.data)) {
    const snippet = (teks || '').replace(/\s+/g, ' ').slice(0, 140);
    throw new Error(`HTTP ${res.status}${snippet ? ` (${snippet})` : ''}`);
  }
  return {
    totalCount: data.totalCount ?? data.data.length,
    rows: data.data.map((row) => ({
      symbol: row.s,
      values: Object.fromEntries(query.columns.map((col, idx) => [col, row.d[idx]])),
    })),
  };
}

function tulisJson(targetPath, data) {
  const dir = dirname(targetPath);
  if (dir && dir !== '.') mkdirSync(dir, { recursive: true });
  writeFileSync(targetPath, JSON.stringify(data, null, 1));
}

const KOLOM_PROFIL = ['name', 'description', 'sector', 'industry', 'currency', 'fundamental_currency_code', 'close', 'market_cap_basic'];
const KOLOM_RIWAYAT = ['total_revenue_fy_h', 'gross_profit_fy_h', 'net_income_fy_h', 'total_assets_fy_h', 'total_debt_fy_h',
  'ebitda_fy_h', 'free_cash_flow_fy_h'];
const KOLOM_TERAKHIR = ['total_current_assets_fy', 'total_current_liabilities_fy', 'total_liabilities_fy', 'total_equity_fy',
  'cash_n_short_term_invest_fy', 'oper_income_fy', 'cash_f_operating_activities_fy', 'capital_expenditures_fy', 'net_debt_fy',
  'long_term_debt_fy', 'short_term_debt_fy', 'current_ratio_fy', 'quick_ratio_fy', 'debt_to_equity_fy', 'return_on_equity_fy',
  'return_on_assets_fy', 'gross_margin_fy', 'operating_margin_fy', 'net_margin_fy', 'receivables_turnover_fy',
  'asset_turnover_fy', 'earnings_per_share_basic_fy'];

// kata kunci Indonesia -> istilah industri TradingView (Inggris)
const SINONIM = {
  tekstil: ['textile', 'apparel'], garmen: ['apparel', 'textile'], pakaian: ['apparel'], makanan: ['food'],
  minuman: ['beverages'], farmasi: ['pharmaceutical'], obat: ['pharmaceutical'], semen: ['construction materials'],
  otomotif: ['auto', 'motor vehicles'], komponen: ['auto parts'], logam: ['metal', 'steel'], baja: ['steel'],
  kimia: ['chemicals'], kertas: ['pulp', 'paper'], plastik: ['containers/packaging', 'plastic'], kemasan: ['packaging'],
  distribusi: ['wholesale', 'distributors'], distributor: ['wholesale', 'distributors'], ritel: ['retail'],
  rokok: ['tobacco'], kosmetik: ['household/personal care'], elektronik: ['electronic'], mesin: ['industrial machinery'],
  bank: ['banks', 'finance'], perbankan: ['banks', 'finance'], properti: ['real estate'], tambang: ['coal', 'minerals', 'metals'],
  batubara: ['coal'], sawit: ['agricultural'], perkebunan: ['agricultural'], logistik: ['transportation', 'trucking', 'shipping'],
};

// alias sektor IDX-IC / bahasa Indonesia -> nama sektor TradingView
const ALIAS_SEKTOR = {
  'consumer non-cyclicals': 'consumer non-durables',
  'consumer cyclicals': 'consumer durables',
  'barang konsumen primer': 'consumer non-durables',
  'barang konsumen non-primer': 'consumer durables',
  'keuangan': 'finance',
  'perbankan': 'finance',
  'energi': 'energy minerals',
  'tambang': 'non-energy minerals',
  'barang baku': 'process industries',
  'perindustrian': 'producer manufacturing',
  'manufaktur': 'producer manufacturing',
  'kesehatan': 'health technology',
  'farmasi': 'health technology',
  'ritel': 'retail trade',
  'perdagangan': 'retail trade',
  'distribusi': 'distribution services',
  'transportasi': 'transportation',
  'logistik': 'transportation',
  'teknologi': 'technology services',
  'telekomunikasi': 'communications',
  'infrastruktur': 'utilities',
  'utilitas': 'utilities',
};

const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
async function screener(query, coba = 3) {
  let galat;
  for (let i = 0; i < coba; i++) {
    try {
      return await fetchScreenerLangsung(query, 15000);
    } catch (e) {
      galat = e;
      const getScreener = await muatPustakaOpsional();
      if (getScreener) {
        try {
          return await getScreener({ market: 'indonesia', ...query }, { headers: DEFAULT_HEADERS });
        } catch (e2) {
          galat = e2;
        }
      }
      if (i + 1 < coba) await tidur(1200 * (i + 1));
    }
  }
  throw new Error(
    `Gagal menghubungi TradingView (scanner.tradingview.com) setelah ${coba} percobaan: ${galat?.message || galat}. ` +
    `Periksa koneksi internet/firewall, atau gunakan berkas emiten.json secara offline.`
  );
}

function argumen(argv) {
  const opsi = { _: [] };
  const boolFlags = new Set(['offline', 'tanpa-snapshot']);
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith('--')) {
      const k = argv[i].slice(2);
      if (boolFlags.has(k)) { opsi[k] = true; }
      else { opsi[k] = argv[i + 1]; i++; }
    } else opsi._.push(argv[i]);
  }
  return opsi;
}
const filterSaham = [{ left: 'type', operation: 'equal', right: 'stock' }];
const rupiah = (v) => v == null ? '-' : (Math.abs(v) >= 1e12 ? (v / 1e12).toLocaleString('id-ID', { maximumFractionDigits: 1 }) + ' T'
  : (v / 1e9).toLocaleString('id-ID', { maximumFractionDigits: 0 }) + ' M');

async function semuaEmiten(o = {}) {
  let errTv = '';
  if (!o.offline) {
    try {
      const r = await screener({ columns: ['name', 'description', 'sector', 'industry', 'market_cap_basic'], filter: filterSaham,
        sort: { sortBy: 'market_cap_basic', sortOrder: 'desc' }, range: [0, 3000] }, 2);
      return {
        rows: r.rows.map((x) => ({ kode: x.values.name, nama: x.values.description, sektor: x.values.sector,
          industri: x.values.industry, kapitalisasi: x.values.market_cap_basic })),
        sumber: 'TradingView (tidak resmi)',
      };
    } catch (e) {
      errTv = e?.message || String(e);
    }
  }
  const apiUrl = (o['api-url'] || process.env.EMITEN_API_URL || '').trim();
  const apiKey = (o['api-key'] || process.env.EMITEN_API_KEY || '').trim();
  if (!o.offline && apiUrl) {
    try {
      const sep = apiUrl.includes('?') ? '&' : '?';
      const hdrs = { Accept: 'application/json' };
      if (apiKey) hdrs.Authorization = apiKey.toLowerCase().startsWith('bearer ') ? apiKey : `Bearer ${apiKey}`;
      const res = await fetch(`${apiUrl}${sep}cmd=daftar`, { headers: hdrs });
      const raw = await res.json();
      if (res.ok && raw && raw.emiten) return { rows: dariSnapshotDaftar(raw), sumber: `API Emiten Kustom (${apiUrl})` };
      if (res.ok && Array.isArray(raw) && raw.length) return { rows: raw, sumber: `API Emiten Kustom (${apiUrl})` };
    } catch (e) {
      errTv = errTv ? `${errTv}; API kustom: ${e.message}` : e.message;
    }
  }
  if (!o['tanpa-snapshot']) {
    const snap = muatSnapshotLokal();
    const rows = dariSnapshotDaftar(snap);
    if (rows.length) {
      const tgl = (snap.diambil || '').slice(0, 10) || 'tersimpan';
      if (!o.offline) {
        console.error(`PERINGATAN: Koneksi TradingView diblokir/tidak terjangkau; beralih otomatis ke Snapshot Lokal Emiten IDX (${rows.length} emiten, tgl ${tgl}).`);
      }
      return { rows, sumber: `Snapshot Lokal Emiten IDX (${rows.length} emiten, tgl ${tgl}; fallback saat TradingView diblokir)` };
    }
  }
  throw new Error(errTv || 'Gagal menghubungi TradingView dan snapshot lokal tidak tersedia.');
}

async function main() {
  const [perintah, ...sisa] = process.argv.slice(2);
  const o = argumen(sisa);
  if (perintah === 'sektor') {
    const { rows: semua, sumber } = await semuaEmiten(o);
    const hit = {};
    semua.forEach((e) => { hit[e.sektor] = (hit[e.sektor] || 0) + 1; });
    console.log(`Total ${semua.length} saham IDX (sumber: ${sumber})\n`);
    Object.entries(hit).sort((a, b) => b[1] - a[1]).forEach(([s, n]) => console.log(`${String(n).padStart(4)}  ${s}`));
    return;
  }
  if (perintah === 'daftar') {
    const { rows: awal, sumber } = await semuaEmiten(o);
    let semua = awal;
    if (o.sektor) {
      const sRaw = o.sektor.trim().toLowerCase();
      const sTarget = ALIAS_SEKTOR[sRaw] || sRaw;
      const cocokPersis = semua.filter((e) => (e.sektor || '').toLowerCase() === sTarget);
      semua = cocokPersis.length ? cocokPersis : semua.filter((e) => (e.sektor || '').toLowerCase().includes(sTarget));
    }
    if (o.industri) semua = semua.filter((e) => (e.industri || '').toLowerCase().includes(o.industri.toLowerCase()));
    if (o.cari) {
      const k = o.cari.toLowerCase();
      const padanan = (SINONIM[k] || []).concat([k]);
      semua = semua.filter((e) => padanan.some((w) => [e.kode, e.nama, e.industri, e.sektor]
        .some((f) => (f || '').toLowerCase().includes(w))));
    }
    const n = Number(o.limit || 25);
    console.log(`| No | Kode | Nama | Industri | Kapitalisasi pasar |\n|---:|---|---|---|---:|`);
    semua.slice(0, n).forEach((e, i) => console.log(`| ${i + 1} | ${e.kode} | ${e.nama} | ${e.industri || '-'} | Rp${rupiah(e.kapitalisasi)} |`));
    console.log(`\n${Math.min(n, semua.length)} dari ${semua.length} emiten ditampilkan (urut kapitalisasi pasar). Sumber: ${sumber}.`);
    if (o.json) tulisJson(o.json, semua);
    return;
  }
  if (perintah === 'ambil') {
    const kode = o._.map((k) => k.toUpperCase().replace(/^IDX:/, ''));
    if (!kode.length) throw new Error('Sebutkan kode emiten, mis. ambil UNVR ICBP');
    if (kode.length > 15) throw new Error('Maksimal 15 emiten per permintaan.');
    const kolom = [...new Set([...KOLOM_PROFIL, ...KOLOM_RIWAYAT, ...KOLOM_TERAKHIR])];
    const emiten = {};
    let sumberLabel = 'TradingView Scanner API (sumber TIDAK RESMI)';
    let diambilTs = new Date().toISOString();
    let errTv = '';

    if (!o.offline) {
      try {
        const r = await screener({ columns: kolom, symbols: kode.map((k) => 'IDX:' + k), range: [0, kode.length] }, 2);
        r.rows.forEach((x) => { emiten[x.values.name] = { simbol: x.symbol, ...x.values }; });
      } catch (e) {
        errTv = e?.message || String(e);
      }
    }
    const apiUrl = (o['api-url'] || process.env.EMITEN_API_URL || '').trim();
    const apiKey = (o['api-key'] || process.env.EMITEN_API_KEY || '').trim();
    if (!Object.keys(emiten).length && !o.offline && apiUrl) {
      try {
        const sep = apiUrl.includes('?') ? '&' : '?';
        const hdrs = { Accept: 'application/json' };
        if (apiKey) hdrs.Authorization = apiKey.toLowerCase().startsWith('bearer ') ? apiKey : `Bearer ${apiKey}`;
        const res = await fetch(`${apiUrl}${sep}cmd=ambil&kode=${encodeURIComponent(kode.join(','))}`, { headers: hdrs });
        const raw = await res.json();
        const src = (raw && (raw.emiten || raw.data)) || {};
        kode.forEach((k) => { if (src[k]) emiten[k] = src[k]; });
        if (Object.keys(emiten).length) {
          sumberLabel = raw.sumber || `API Emiten Kustom (${apiUrl})`;
          diambilTs = raw.diambil || diambilTs;
        }
      } catch (e) {
        errTv = errTv ? `${errTv}; API kustom: ${e.message}` : e.message;
      }
    }
    if (!Object.keys(emiten).length && !o['tanpa-snapshot']) {
      const snap = muatSnapshotLokal();
      kode.forEach((k) => { if (snap.emiten[k]) emiten[k] = snap.emiten[k]; });
      if (Object.keys(emiten).length || o.offline) {
        const tgl = (snap.diambil || '').slice(0, 10) || 'tersimpan';
        sumberLabel = `Snapshot Lokal Emiten IDX (fallback saat TradingView diblokir, tgl ${tgl}; sumber awal TradingView tidak resmi)`;
        diambilTs = snap.diambil || diambilTs;
        if (!o.offline && errTv) {
          console.error(`PERINGATAN: Koneksi TradingView diblokir/tidak terjangkau; beralih otomatis ke Snapshot Lokal Emiten IDX (tgl ${tgl}).`);
        }
      }
    }
    if (!Object.keys(emiten).length && errTv) throw new Error(errTv);

    const hilang = kode.filter((k) => !emiten[k]);
    const hasil = {
      sumber: sumberLabel,
      catatan: 'Nilai uang dalam Rupiah penuh. *_fy = tahun buku terakhir yang tersedia; *_fy_h = riwayat tahunan, indeks 0 = terbaru.',
      diambil: diambilTs,
      emiten,
      tidak_ditemukan: hilang,
    };
    const out = o.out || 'emiten.json';
    tulisJson(out, hasil);
    console.log(`Data ${Object.keys(emiten).length} emiten ditulis ke ${out}.` + (hilang.length ? ` Tidak ditemukan: ${hilang.join(', ')}` : ''));
    console.log('Ringkas dengan: python scripts/ringkas_emiten.py ' + out);
    return;
  }
  console.log('Perintah: sektor | daftar [--sektor S] [--industri I] [--cari kata] [--limit N] [--offline] | ambil KODE... [--out f.json] [--offline]');
  process.exitCode = 1;
}

main().catch((e) => { console.error('GAGAL:', e.message); process.exitCode = 1; });
