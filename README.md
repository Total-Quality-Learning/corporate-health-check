# Corporate Health Check

Kumpulan **Agent Skills** untuk membantu direksi membaca laporan keuangan dengan AI secara konsisten:
menemukan **gejala** di laporan keuangan, menyusun laporan rapat direksi, dan memetakan pertanyaan operasional
yang perlu dijawab tim.

> Alat bantu analisis, bukan nasihat investasi atau hasil audit.

## Isi

| Skill | Fungsi | Input |
|---|---|---|
| [`tampilan-direksi`](skills/tampilan-direksi/SKILL.md) | Menanyakan & menyimpan preferensi (untuk siapa, narasi singkat/detail/checklist, grafik/penjelasan grafik, fokus) + aturan tampilan ramah direksi | 4 pertanyaan bernomor |
| [`baca-laporan-keuangan`](skills/baca-laporan-keuangan/SKILL.md) | LK → validasi → sekitar 28 rasio **dengan perhitungannya** (termasuk DuPont & Altman Z''), metode saldo akhir/rata-rata, narasi singkat/detail/checklist, grafik atau penjelasan grafik | LK tahunan (PDF/Excel/JSON) |
| [`red-flag-operasional`](skills/red-flag-operasional/SKILL.md) | Gejala keuangan → kemungkinan penyebab operasional → data pembukti → pertanyaan untuk tim | hasil rasio |
| [`cek-kesiapan-data`](skills/cek-kesiapan-data/SKILL.md) | 8 pertanyaan → Level 1-4 kesiapan data & sistem | jawaban A-D |
| [`board-brief`](skills/board-brief/SKILL.md) | Ringkasan 1 halaman untuk direksi | hasil skill di atas |
| [`data-emiten`](skills/data-emiten/SKILL.md) | Pilih perusahaan Tbk (per sektor/industri/kata kunci) → tarik data dari TradingView → tabel pembanding + posisi perusahaan Anda vs median | kode emiten |
| [`laporan-analisa`](skills/laporan-analisa/SKILL.md) | **Paket rapat direksi** (tampilan Direksi atau Lengkap; cerita narasi atau checklist) (HTML interaktif, cetak PDF): putusan & skor, 5 cerita, 15 KPI, analisa laporan, selisih vs bulan lalu/tahun lalu/target, data operasional, uji ketahanan kas, proyeksi kas 13 minggu, rencana kerja, lampiran rasio | data bulanan (Excel) |
| [`uji-ketahanan-kas`](skills/uji-ketahanan-kas/SKILL.md) | **Stress test kas**: skenario penjualan turun, bahan naik, piutang molor, pemasok, bunga, gabungan; bulan kas di bawah minimum, plafon kredit, kovenan DSCR/ICR, uji balik | data bulanan (Excel) + skenario (opsional) |
| [`kondisi-ekonomi-daerah`](skills/kondisi-ekonomi-daerah/SKILL.md) | **Forecast risiko ekonomi daerah**: PDRB, inflasi, UMP/UMK, suku bunga, kurs (World Bank API / CSV daerah / opsional BPS) → paparan ke keuangan perusahaan & skenario stress test kas | data daerah (CSV/JSON) / makro + `rasio.json`/`laporan.json` |
| [`efisiensi-sdm-departemen`](skills/efisiensi-sdm-departemen/SKILL.md) | **Rp per karyawan & KPI budgeting departemen**: menanyakan struktur organisasi & jumlah karyawan → produktivitas/beban Rp per orang & rekomendasi KPI serta arah budgeting tiap departemen | struktur organisasi & headcount (CSV/CLI) + `rasio.json`/`laporan.json` |
| [`benchmark-gaji-industri`](skills/benchmark-gaji-industri/SKILL.md) | **Benchmark biaya gaji industri sejenis (Datamart + Fallback API)**: membandingkan porsi gaji/pendapatan, gaji/laba kotor, gaji/karyawan (indeks wilayah/UMP), & per departemen dari Datamart SQLite, dengan fallback API eksternal otomatis saat tidak ada data cocok | industri + wilayah + biaya gaji/SDM (CSV/CLI) + `rasio.json`/`laporan.json` |
| [`bedah-modal-kerja`](skills/bedah-modal-kerja/SKILL.md) | **Aging piutang, stok mati, & simulasi kas cair**: membedah tunggakan per pelanggan, risiko konsentrasi Top 5, klasifikasi stok ABC & umur `>120 hari`, serta simulasi Rp kas cair | CSV/Excel aging piutang & umur stok + opsional `rasio.json`/`laporan.json` |
| [`profitabilitas-produk-pelanggan`](skills/profitabilitas-produk-pelanggan/SKILL.md) | **Pareto 80/20 & kebocoran margin**: *price waterfall* bruto ke laba kotor, matriks 4 kuadran produk/pelanggan, kebocoran diskon/retur, & simulasi naik harga vs potong diskon | CSV/Excel penjualan & HPP |
| [`cek-risiko-pajak-sp2dk`](skills/cek-risiko-pajak-sp2dk/SKILL.md) | **Pra-audit risiko pajak & SP2DK**: menghitung ETR vs 22%, CTTOR, uji batas DER 4:1 (PMK 169/2015), margin sektor, serta ekualisasi omzet LK vs SPT PPN | `rasio.json`/`laporan.json` + opsional omzet SPT PPN |
| [`rkap-dan-budget-tahunan`](skills/rkap-dan-budget-tahunan/SKILL.md) | **RKAP & budget 12 bulan**: proyeksi 3 skenario (Konservatif/Moderat/Agresif), pagu HPP & opex bulanan, serta ekspor CSV target 12 bulan siap sheet `Target` | `rasio.json`/`laporan.json` + asumsi pertumbuhan |
| [`berita-dampak-keuangan`](skills/berita-dampak-keuangan/SKILL.md) | **Berita & analisa eksternal ke angka**: menarik berita Google News dan analisa pihak luar, mengelompokkan ke 9 pemicu (bahan baku, kurs, bunga, upah, daya beli, inflasi, BBM, regulasi, persaingan), lalu memisahkan masalah yang punya pemicu eksternal dari yang kemungkinan internal | industri, daerah, bahan baku + `rasio.json`/`laporan.json`/`gejala.json` + opsional CSV analisa eksternal |
| [`tinjauan-global`](skills/tinjauan-global/SKILL.md) | **Faktor eksternal global (World Monitor, paket gratis)**: makro Indonesia, harga komoditas & BBM, lalu lintas Selat Malaka, indeks pangan FAO → status Aman/Perlu perhatian/Kritis + kaitan hipotesis ke margin, beban usaha, DSO, DIO; disimpan di datamart `global_monitor.db` agar kuota 5 panggilan/hari hemat | industri + konektor MCP World Monitor (akun gratis Anda) + opsional `rasio.json` |

Prinsipnya: **angka dihitung skrip Python yang deterministik; AI hanya menulis narasi.** Jika neraca tidak seimbang,
skrip berhenti dan tidak menghitung apa pun. Bagian yang tidak bisa dijawab dari data yang ada ditandai
**PERLU DATA**, tidak ditebak.

## Data contoh (fiktif): 4 case industri

| Folder | Perusahaan fiktif | Cerita utama |
|---|---|---|
| [`01-manufaktur-garmen`](sample-data/01-manufaktur-garmen/) | PT Contoh Garmen Nusantara | Laba naik, kas operasi negatif; persediaan & piutang membengkak |
| [`02-distribusi-fmcg`](sample-data/02-distribusi-fmcg/) | PT Contoh Niaga Distribusi | Omzet naik, laba anjlok; potongan & retur naik, piutang ritel modern lambat, utang bank melonjak |
| [`03-makanan-minuman`](sample-data/03-makanan-minuman/) | PT Contoh Pangan Sejahtera | Kas sehat, tetapi margin kotor tergerus harga bahan & waste |
| [`04-komponen-logam`](sample-data/04-komponen-logam/) | PT Contoh Presisi Teknik | Volume turun, utilisasi mesin baru rendah, bunga menekan laba |

Setiap folder berisi: LK tahunan 2025 (PDF bergaya laporan keuangan umum, dengan catatan), LK 2023-2025 (Excel &
JSON), data keuangan bulanan Jan 2023 - Okt 2026 (Excel), dan contoh jawaban cek kesiapan.

## Cara memakai

### 0. Persiapan Sekali Pakai (`/setup`), Wajib Setelah Clone Repo

Agar **semua 10 skill langsung siap pakai total** (termasuk `openpyxl`, ekstrak PDF opsional, paket Node.js `@mathieuc/tradingview` untuk `data-emiten`, serta folder kerja `hasil/` dan `dist/`):

- **Di AI Agent (Claude Code / Antigravity / Codex / Cursor):** cukup ketik `/setup`
- **Di terminal (Windows / macOS / Linux):**
  ```
  python tools/setup.py
  ```
  *(Atau klik ganda `setup.bat` di Windows / jalankan `./setup.sh` di macOS/Linux. Tambahkan `--uji-online` untuk sekaligus menguji koneksi TradingView & World Bank, atau `--cek` untuk memeriksa status tanpa memasang paket.)*

### 1. Di aplikasi AI (tanpa coding)

1. Unduh file `.zip` tiap skill (folder `dist/`, atau buat sendiri: `python tools/buat_zip.py`).
2. Unggah ke aplikasi AI yang mendukung Agent Skills **dan eksekusi kode** (mis. Claude.ai: *Settings → Capabilities →
   Skills*). Ketersediaan fitur berbeda per aplikasi dan paket langganan; cek di aplikasi Anda.
3. Ketik, misalnya: *"Pakai data contoh distribusi FMCG. Buat laporan analisa Oktober 2026 untuk rapat direksi."*

### 2. Di CLI (staf IT/finance)

Salin folder `skills/` ke lokasi skill alat Anda (mis. `.claude/skills/` untuk Claude Code; untuk Codex CLI,
Gemini CLI, dan lainnya lihat dokumentasi masing-masing tentang Agent Skills), lalu minta seperti di atas.

### 3. Langsung dengan Python (tanpa AI)

```
pip install -r requirements.txt
python skills/laporan-analisa/scripts/susun_laporan.py sample-data/01-manufaktur-garmen/Data-Keuangan-Bulanan.xlsx --out laporan.html
python skills/uji-ketahanan-kas/scripts/uji_ketahanan_kas.py sample-data/02-distribusi-fmcg/Data-Keuangan-Bulanan.xlsx --horizon 6
python tools/analisis_lengkap.py sample-data/01-manufaktur-garmen/lk-tahunan.json --kesiapan B,B,A,B,A,B,A,C
```

Buka `laporan.html` di browser (tombol *Cetak / PDF* untuk versi kertas). Alur kedua menghasilkan folder `hasil/`
berisi `rasio.md`, `gejala.md`, `kesiapan.md`, `brief.md`, dan `brief.html`.

### 4. Portal Web Peserta (antarmuka browser lokal)

```
python tools/portal_peserta.py
```

Membuka antarmuka web lokal (`http://127.0.0.1:8765`) untuk mengunggah Excel/CSV/JSON (termasuk penyamaran angka, konversi format bebas, Trial Balance, & Arus Kas otomatis), menjalankan Laporan Direksi Bulanan, Analisis LK Tahunan, Stress Test Kas, Risiko Ekonomi Daerah, Benchmark Emiten IDX, Efisiensi SDM & Budgeting, serta menyusun Report Kombinasi.

## Pilih gaya tampilan

Sebelum analisis, AI menanyakan 4 hal (untuk siapa, bentuk narasi, bentuk visual, fokus) lalu menyimpannya di
`preferensi.json`. Semua skrip menerima `--preferensi preferensi.json`:

```
python skills/tampilan-direksi/scripts/preferensi.py --pertanyaan
python skills/tampilan-direksi/scripts/preferensi.py --jawaban 1A,2C,3C,4B --out preferensi.json
python skills/baca-laporan-keuangan/scripts/hitung_rasio.py lk.json --out-json rasio.json --preferensi preferensi.json
python skills/baca-laporan-keuangan/scripts/visualisasi.py rasio.json --out visual.html --mode keduanya
```

## Benchmark Biaya Gaji Industri (Datamart SQLite + Fallback API)

Gunakan Datamart lokal (`datamart/gaji_industri.db`) untuk menyimpan dan membandingkan struktur biaya gaji terhadap industri sejenis. Jika industri belum ditemukan kecocokannya di datamart, skrip otomatis memanggil fallback API (`--api-url` / `SALARY_API_URL`, opsional BPS WebAPI, atau proksi emiten IDX) dan menyimpan hasil valid ke datamart:

```
python skills/benchmark-gaji-industri/scripts/datamart_gaji.py init
python skills/benchmark-gaji-industri/scripts/datamart_gaji.py impor skills/benchmark-gaji-industri/templates/template-datamart-gaji.csv
python skills/benchmark-gaji-industri/scripts/analisa_gaji_industri.py --industri "manufaktur garmen" --wilayah "Jawa Barat" --rasio hasil/rasio.json --karyawan 120 --biaya-gaji-tahunan 9600 --out-md hasil/benchmark-gaji.md --out-json hasil/benchmark-gaji.json
```

Portal Web (`python tools/portal_peserta.py`) juga menyediakan REST API: `GET/POST /api/datamart/gaji`, `DELETE /api/datamart/gaji/<id>`, `POST /api/datamart/gaji/sinkron-api`, dan `POST /api/benchmark-gaji`.

## Data emiten IDX (TradingView)

Pastikan sudah menjalankan `/setup` (`python tools/setup.py`) sekali agar dependensi Node.js terpasang otomatis, lalu jalankan:

```
node skills/data-emiten/scripts/tv_emiten.mjs daftar --cari tekstil --limit 15
node skills/data-emiten/scripts/tv_emiten.mjs ambil UNVR ICBP MYOR --out hasil/emiten.json
python skills/data-emiten/scripts/ringkas_emiten.py hasil/emiten.json --rasio hasil/rasio.json
```

> **Penting:** TradingView tidak menyediakan API data publik resmi. Skill ini memakai pustaka komunitas
> [TradingView-API](https://github.com/Mathieu2301/TradingView-API) yang tidak berafiliasi dengan TradingView, dan
> ketentuan layanan TradingView membatasi pengambilan data otomatis. Data bisa tertunda atau berbeda dengan laporan
> keuangan resmi (uji internal: laba kotor bisa selisih hingga sekitar 4%). Gunakan secukupnya dan verifikasi ke idx.co.id.

## Tinjauan global (World Monitor MCP)

Skill `tinjauan-global` membaca data publik [World Monitor](https://worldmonitor.app) lewat MCP server resmi
`https://worldmonitor.app/mcp` (sudah tercantum di `.mcp.json`). Cukup **akun gratis** yang login lewat konektor MCP;
tidak perlu API key (menu API key World Monitor hanya untuk paket berbayar). AI memanggil tool MCP sesuai rencana
skrip, menyimpan hasil mentahnya, lalu skrip yang menyimpan angkanya ke datamart:

```
python skills/tinjauan-global/scripts/ambil_global.py --industri garmen --negara ID --rencana
python skills/tinjauan-global/scripts/ambil_global.py --industri garmen --negara ID --dari-berkas hasil-mcp.json
python skills/tinjauan-global/scripts/analisa_global.py --industri garmen --negara ID --rasio hasil/rasio.json --out-md hasil/tinjauan-global.md --out-json hasil/tinjauan-global.json
```

Paket gratis dibatasi 5 panggilan data per hari; rencana skrip melewati data datamart yang masih segar dan tidak
melebihi sisa kuota hari itu. Yang dikirim ke World Monitor hanya kode negara dan simbol komoditas, tidak pernah angka atau nama
perusahaan. Isi respons hanya disimpan sebagai angka dan label baku, sehingga teks titipan dari luar tidak ikut
masuk laporan. Cara menghubungkan MCP di Claude Code, Gemini CLI, Codex, Claude.ai, dan ChatGPT ada di
[`hubungkan-mcp.md`](skills/tinjauan-global/references/hubungkan-mcp.md). Skill ini tidak tersedia di portal peserta.

## Memakai data perusahaan Anda sendiri

Panduan lengkap: [`panduan-data-sendiri.md`](skills/baca-laporan-keuangan/references/panduan-data-sendiri.md).

Punya **CSV atau Excel format bebas** (ekspor akuntansi/ERP seperti **Accurate Online**, **Mekari Jurnal**, **Zahir**, multi-file CSV, atau format panjang/tidy)? Konversi dulu secara deterministik ke format standar:

```
python tools/konversi_data.py laporan-bebas.xlsx --preset auto --out lk.json
python tools/konversi_data.py ekspor-accurate.xlsx --preset accurate --out lk.json
python tools/konversi_data.py neraca.csv labarugi.csv aruskas.csv --out lk.json
python tools/konversi_data.py ekspor-bulanan.csv --jenis bulanan --out paket.xlsx
python tools/konversi_data.py laporan-bebas.xlsx --tulis-pemetaan pemetaan.json   # jika ada akun khusus
```

Untuk membawa hasil rapat ke **slide PowerPoint (`.pptx`) siap edit**:

```
python tools/ekspor_pptx.py --rasio hasil/rasio.json --gejala hasil/gejala.json --modal-kerja hasil/modal-kerja.json --out hasil/paket-direksi.pptx
```

| Punya data | Template | Samarkan (jalankan sendiri, tanpa AI) | Skill |
|---|---|---|---|
| LK tahunan | [`template-lk.xlsx`](skills/baca-laporan-keuangan/templates/template-lk.xlsx) | `python skills/baca-laporan-keuangan/scripts/samarkan_lk.py lk.json --out lk-samaran.json --samarkan-periode` | baca-laporan-keuangan → red-flag-operasional → board-brief |
| LK bulanan (≥ 13 bulan) | [`template-paket-data.xlsx`](skills/laporan-analisa/templates/template-paket-data.xlsx) | `python skills/laporan-analisa/scripts/samarkan_paket.py Data.xlsx --out Data-samaran.xlsx` | laporan-analisa |

Penyamaran mengalikan semua angka uang dengan satu faktor acak dan mengganti nama. **Semua rasio, hari modal kerja,
dan status KPI tetap sama persis**, tetapi omzet, laba, dan utang asli tidak terlihat. Bagikan hanya file samaran
ke AI. Sebelum mengunggah data asli ke layanan AI mana pun, cek kebijakan penggunaan AI di perusahaan Anda dan
pengaturan privasi layanan tersebut.

## Struktur

```
corporate-health-check/
├── skills/
│   ├── baca-laporan-keuangan/   SKILL.md | scripts/ | references/ | templates/template-lk.xlsx
│   ├── red-flag-operasional/    SKILL.md | scripts/ | references/peta-gejala.json
│   ├── cek-kesiapan-data/       SKILL.md | scripts/ | references/pertanyaan.json
│   ├── board-brief/             SKILL.md | scripts/ | templates/brief.md
│   ├── tampilan-direksi/        SKILL.md | scripts/preferensi.py | references/prinsip-tampilan-direksi.md
│   ├── data-emiten/             SKILL.md | scripts/ (tv_emiten.mjs, ringkas_emiten.py, package.json)
│   ├── laporan-analisa/         SKILL.md | scripts/ | references/ | templates/ (laporan.html, template-paket-data.xlsx)
│   ├── uji-ketahanan-kas/       SKILL.md | scripts/ | references/skema-skenario.md
│   ├── kondisi-ekonomi-daerah/  SKILL.md | scripts/ | references/ | templates/template-ekonomi-daerah.csv
│   ├── efisiensi-sdm-departemen/ SKILL.md | scripts/ | references/ | templates/template-sdm-departemen.csv
│   └── tinjauan-global/         SKILL.md | scripts/ (datamart_global.py, ambil_global.py, analisa_global.py) | references/
├── sample-data/                 4 case industri FIKTIF
├── tools/                       analisis_lengkap.py | buat_zip.py | format_data.py | konversi_data.py | portal_peserta.py
└── tests/                       python -m unittest discover tests -v
```

Kebutuhan: Python 3.8+. Node.js ≥ 20 hanya untuk `data-emiten`. `openpyxl` untuk Excel; `pypdf`/`pymupdf`/`pdfplumber` (salah satu, opsional) untuk
mengekstrak teks PDF.

## Batas cakupan

Skill ini menemukan **gejala** dan menyusun laporan dari data yang tersedia. Menjawab *mengapa*, pelanggan mana,
produk mana, lini mana, proses mana, membutuhkan data operasional yang terintegrasi. Tanpa data itu, laporan
menandai bagian terkait sebagai **PERLU DATA**.

## Lisensi

Lihat [`LICENSE`](LICENSE). Bebas dipakai untuk keperluan internal perusahaan; tidak untuk dijual ulang.

---

Disusun dengan TQ Board Insight | totalquality.co.id

## Kontribusi

Lihat [CONTRIBUTING.md](CONTRIBUTING.md).

## Deploy portal (Docker / Render)

```
docker build -t chc-portal .
docker run -p 8080:8080 chc-portal
```

Portal membaca `HOST`, `PORT`, `NO_BROWSER`, dan `PORTAL_MAX_JOBS` dari lingkungan, dan menyediakan `GET /healthz`.

Pengaman portal (bisa diatur lewat lingkungan):

| Variabel | Bawaan | Fungsi |
|---|---|---|
| `PORTAL_BATAS_PER_MENIT` | 30 di Docker, 0 lokal | Batas permintaan API per IP per menit (0 = tanpa batas) |
| `PORTAL_ADMIN_TOKEN` | kosong | Token (minimal 16 karakter) di header `X-Admin-Token` untuk mengubah datamart gaji dari luar komputer server |
| `PORTAL_PERCAYA_PROXY` | 0 (1 di Render) | Baca IP klien dari `X-Forwarded-For`; aktifkan hanya di belakang proxy tepercaya |
| `PORTAL_IZINKAN_API_KUSTOM` | 0 | Izinkan peserta mengirim `api_url`/`api_key` sendiri; bawaan ditolak agar server tidak bisa disuruh mengambil alamat bebas |
| `PORTAL_BATAS_WAKTU_SKRIP` | 300 | Batas detik setiap skrip analisis yang dijalankan portal |

Permintaan dari situs lain (Origin berbeda) dan permintaan selain JSON ditolak, berkas Office yang mengembang tidak
wajar ditolak, kode emiten hanya boleh huruf dan angka, dan galat internal tidak menampilkan rinciannya ke peserta.
`render.yaml` siap dipakai sebagai Blueprint di Render. Image sudah berisi Node.js dan paket `@mathieuc/tradingview`
untuk tab Emiten IDX. Menjalankan portal tanpa Docker: pasang dulu paket Node sekali dengan
`cd skills/data-emiten/scripts && npm install`.
