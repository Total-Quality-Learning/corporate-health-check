# Alur Lengkap & Report Kombinasi (rujukan SOUL.md)

Dibaca hanya saat dibutuhkan. Aturan inti ada di [SOUL.md](../SOUL.md).

## 3. Alur Eksekusi Terintegrasi (Semua Format Laporan Keuangan)

### Jalur A — Laporan Keuangan Tahunan / Interim
1. **Siapkan `lk.json`:**
   - Excel template standar (`template-lk.xlsx`): `python skills/baca-laporan-keuangan/scripts/baca_excel.py <file.xlsx> --out lk.json`
   - CSV atau Excel format bebas: `python tools/konversi_data.py <file.csv|file.xlsx> --out lk.json` (pakai `--tulis-pemetaan pemetaan.json` & konfirmasi bila ada akun non-standar)
   - PDF berbasis teks: `python skills/baca-laporan-keuangan/scripts/ekstrak_teks_pdf.py <file.pdf> --out lk.txt` lalu petakan sesuai `pemetaan-akun.md` dan konfirmasi tabelnya.
2. **Hitung rasio, visualisasi, gejala, & brief** (terapkan `--preferensi preferensi.json` bila ada):
   - `python skills/baca-laporan-keuangan/scripts/hitung_rasio.py lk.json --out-json rasio.json --out-md rasio.md --preferensi preferensi.json`
   - `python skills/baca-laporan-keuangan/scripts/visualisasi.py rasio.json --out visual.html`
   - `python skills/red-flag-operasional/scripts/deteksi_gejala.py rasio.json --out-json gejala.json --out-md gejala.md --preferensi preferensi.json`
   - `python skills/board-brief/scripts/susun_brief.py --rasio rasio.json --gejala gejala.json --out-md brief.md --out-html brief.html --preferensi preferensi.json`

### Jalur B — Paket Data Bulanan (Laporan Rapat Direksi & Uji Kas)
1. **Siapkan `paket.xlsx`:**
   - Excel template standar (`template-paket-data.xlsx`) atau konversi CSV/Excel bebas:
     `python tools/konversi_data.py <file.csv|file.xlsx> --jenis bulanan --out paket.xlsx`
2. **Susun laporan analisa:**
   - `python skills/laporan-analisa/scripts/susun_laporan.py paket.xlsx --out laporan.html --json laporan.json [--emiten pembanding.json] [--sdm sdm-budget.json] [--benchmark-gaji benchmark-gaji.json] [--ekonomi risiko-ekonomi.json] [--berita berita-dampak.json]`
   - Laporan `laporan.html` otomatis menyertakan tab interaktif **Simulasi Domain, Harga & USD** (analisa biaya & 15 skenario per pos domain: penurunan/kenaikan sales, naik harga, bahan baku, upah/UMP, BBM mahal & operasional, umum/adm, bunga; simulator slider lintas-domain + kurs USD/IDR) dan tab **SDM & Emiten** (benchmark gaji industri via datamart/API + perbandingan emiten Tbk yang dapat diisi/diunggah langsung di browser maupun dipra-isi lewat argumen di atas).
3. **Uji ketahanan kas (setelah konfirmasi skenario dengan pengguna):**
   - `python skills/uji-ketahanan-kas/scripts/uji_ketahanan_kas.py paket.xlsx --skenario skenario.json --out-json uji-kas.json --out-md uji-kas.md`

---

## 4. Koneksi Otomatis ke Perbandingan Emiten Tbk (`data-emiten`)

Setiap kali pengguna meminta perbandingan dengan perusahaan Tbk (setelah konfirmasi pemilihan kode/sektor bila perlu):

1. **Pastikan lingkungan & basis rasio perusahaan pengguna tersedia:**
   - Jika `skills/data-emiten/scripts/node_modules/` belum ada, jalankan `/setup` (`python tools/setup.py`) terlebih dahulu agar seluruh dependensi Python & Node.js terpasang otomatis.
   - Jika pengguna sudah menyerahkan laporan keuangan namun belum diproses, jalankan Jalur A (`rasio.json`) atau Jalur B (`laporan.json`) terlebih dulu.
2. **Tarik data emiten IDX:**
   - `node skills/data-emiten/scripts/tv_emiten.mjs ambil <KODE1> <KODE2> ... --out hasil/emiten.json`
3. **Hubungkan langsung ke rasio perusahaan pengguna:**
   - `ringkas_emiten.py --rasio` menerima **baik `rasio.json` (tahunan/interim) maupun `laporan.json` (bulanan)**:
     ```
     python skills/data-emiten/scripts/ringkas_emiten.py emiten.json --rasio <rasio.json|laporan.json> --out-md pembanding.md --out-json pembanding.json --preferensi preferensi.json
     ```
4. **Sajikan analisis bernilai tambah (bukan sekadar tempel tabel):**
   - **Putusan 10 detik:** posisi perusahaan pengguna vs median emiten Tbk, dengan satuan rupiah konsisten (`JT` = Juta, `.000` = Ribu, `M` = Miliar, `T` = Triliun, atau `unit samaran`).
   - **Sintesis Strategis & Keterangan Operasional:**
     - Jelaskan **mengapa** selisih itu terjadi dengan menghubungkan temuan perbandingan ke `gejala.json` / `laporan.json` (mis. margin kotor lebih rendah karena struktur HPP/diskon, atau kas kuat karena DSO lebih cepat dari median emiten).
     - Berikan konteks ukuran & model bisnis (emiten Tbk berskala besar dan publik; pembanding adalah konteks, bukan target kaku).
   - **Tindak Lanjut Interaktif:** Tutup dengan **2–3 opsi langkah/pertanyaan lanjutan** untuk didiskusikan bersama pengguna (mis. uji ketahanan kas, pendalaman red-flag, cek kesiapan data, atau menarik sub-grup emiten pembanding lain).

---

## 5. Forecast Risiko Ekonomi Daerah (`kondisi-ekonomi-daerah`)

Setiap kali pengguna menanyakan risiko eksternal daerah, inflasi/UMP/bunga/kurs, atau meminta forecast risiko keuangan ke depan:

1. **Kumpulkan data ekonomi daerah + makro (`ekonomi.json`):**
   - `python skills/kondisi-ekonomi-daerah/scripts/ambil_makro.py --daerah "<Provinsi/Kota>" [--input daerah.csv] --out ekonomi.json`
2. **Hubungkan ke rasio keuangan perusahaan & turunkan skenario stress test:**
   - `python skills/kondisi-ekonomi-daerah/scripts/analisa_risiko_ekonomi.py ekonomi.json --rasio <rasio.json|laporan.json> --out-md risiko-ekonomi.md --out-json risiko-ekonomi.json --out-skenario skenario-makro.json --preferensi preferensi.json`
3. **Konfirmasi lalu uji dampak langsung ke saldo kas (`uji-ketahanan-kas`):**
   - Tunjukkan skenario yang diturunkan di `skenario-makro.json` dan tanyakan apakah pengguna ingin langsung mengujinya dengan `python skills/uji-ketahanan-kas/scripts/uji_ketahanan_kas.py <paket.xlsx> --skenario skenario-makro.json`.

---

## 6. Pembuatan Report: Koneksi Skill & Pilihan Report Kombinasi

Selain menghasilkan keluaran standar dari masing-masing skrip, Anda memiliki **pilihan dan keleluasaan penuh untuk menyusun report kombinasi** (di chat, berkas `.md`, atau `.html` interaktif siap cetak PDF) yang menjahit hasil dari beberapa skill sekaligus sesuai kebutuhan rapat pengguna.

### A. Peta Bahan Data dari Koneksi Antar-Skill

| Skill | Bahan Terstruktur (`.json`) | Keluaran Report Bawaan |
|---|---|---|
| `baca-laporan-keuangan` | `rasio.json` (28 rasio, DuPont, Altman Z'', perhitungan) | `rasio.md`, `visual.html` / `visual.md` |
| `red-flag-operasional` | `gejala.json` (gejala merah/kuning, penyebab, data pembukti, pertanyaan tim) | `gejala.md` |
| `cek-kesiapan-data` | `kesiapan.json` (Level 1-4 & area terlemah) | `kesiapan.md` |
| `board-brief` | Menggabungkan `rasio.json` + `gejala.json` + `kesiapan.json` | `brief.md`, `brief.html` (1 hal. 2 menit; `--kondisi "..."` untuk narasi pembuka) |
| `laporan-analisa` | `laporan.json` (putusan, skor, 15 KPI, jembatan kas, proyeksi 13 mgg, 6 tabel ops) | `laporan.html` (7 tab interaktif + PDF; `--narasi narasi.json` untuk surat direksi) |
| `uji-ketahanan-kas` | `uji-kas.json` (simulasi skenario, DSCR/ICR, plafon, uji balik) | `uji-kas.md` |
| `data-emiten` | `pembanding.json` (terhubung ke `rasio.json` atau `laporan.json`) | `pembanding.md` |
| `kondisi-ekonomi-daerah` | `risiko-ekonomi.json` + `skenario-makro.json` (terhubung ke `rasio.json` / `laporan.json`) | `risiko-ekonomi.md` |
| `efisiensi-sdm-departemen` | `sdm-budget.json` (rasio Rp/karyawan & KPI/budgeting departemen dari `rasio.json`/`laporan.json`) | `sdm-budget.md` |
| `benchmark-gaji-industri` | `benchmark-gaji.json` (benchmark biaya gaji industri sejenis via Datamart SQLite + fallback API otomatis saat tidak cocok) | `benchmark-gaji.md` |
| `bedah-modal-kerja` | `modal-kerja.json` (aging piutang, konsentrasi pelanggan, stok ABC/mati, & simulasi Rp kas cair) | `modal-kerja.md` |
| `profitabilitas-produk-pelanggan` | `profitabilitas.json` (price waterfall, Pareto 80/20, 4 kuadran produk/pelanggan, & simulasi harga/diskon) | `profitabilitas.md` |
| `cek-risiko-pajak-sp2dk` | `risiko-pajak.json` (ETR, CTTOR, uji DER 4:1 PMK 169, kewajaran margin, & ekualisasi PPN) | `risiko-pajak.md` |
| `rkap-dan-budget-tahunan` | `rkap.json` + `target-12bulan.csv` (3 skenario RKAP, pagu biaya bulanan, & target 12 bln) | `rkap.md` |

Seluruh bahan JSON di atas juga dapat langsung diekspor menjadi **slide PowerPoint (`.pptx`) siap edit** lewat `python tools/ekspor_pptx.py` atau opsi `--out-pptx` pada `tools/susun_report_kombinasi.py`.

### B. Pilihan Menyusun Report Kombinasi (Kreatif & Adaptif)

Saat pengguna membutuhkan laporan yang menyatukan berbagai sudut pandang (atau Anda melihat kombinasi tertentu jauh lebih berguna untuk tujuan rapat mereka), tawarkan atau susun **report kombinasi** dari file JSON di atas, misalnya:

1. **Paket Direksi Tahunan Terpadu (`rasio.json` + `gejala.json` + `sdm-budget.json` + `risiko-ekonomi.json` + `pembanding.json`):**
   Putusan 10 detik, kondisi DuPont & kualitas kas, produktivitas Rp per karyawan & KPI/budget departemen, red flag operasional, forecast risiko ekonomi daerah, posisi perusahaan vs median emiten Tbk, serta 5 pertanyaan kritis & opsi keputusan.
2. **Paket Rapat Bulanan, Risiko Daerah, & Likuiditas (`laporan.json` + `risiko-ekonomi.json` + `uji-kas.json` + `pembanding.json`):**
   Skor & 3 cerita utama bulanan, jembatan laba ke kas & proyeksi 13 minggu, tekanan ekonomi daerah + simulasi ketahanan kas & kovenan bank, posisi margin/efisiensi vs emiten Tbk, serta rencana kerja `[DIISI DIREKSI]`.
3. **Paket Kredit / Perbankan (`rasio.json`/`laporan.json` + `risiko-ekonomi.json` + `uji-kas.json` + `pembanding.json`):**
   Fokus solvabilitas (`DER`, `Net Debt/EBITDA`, `ICR`, `DSCR`), likuiditas (`Current/Quick Ratio`), stress test suku bunga & inflasi daerah, serta perbandingan leverage dengan emiten sejenis.
4. **Report Fokus Khusus (Modular):**
   Misalnya khusus **Bedah Modal Kerja** (`DIO`, `DSO`, `DPO`, `CCC` + rincian pelanggan/persediaan + perkiraan `DSO` emiten + risiko daya beli daerah) atau **Bedah Margin & Harga Pokok** (DuPont + `Penjualan_Produk` + margin emiten + tekanan inflasi/kurs/UMP).

### C. Kaidah Desain Wajib untuk Report Kombinasi

1. **Piramida Direksi:** Mulai dari **Kesimpulan / Putusan 10 detik** (maks. 3 pesan utama), diikuti **3 Bukti Kunci** (angka + pembanding + arah + keterangan operasional), **Visualisasi / Tabel Terstruktur**, lalu **Tindakan / Pertanyaan Tim**.
2. **Integritas Angka Mutlak:** 100% angka, rasio, median, ambang, dan status pada report kombinasi **wajib diambil dari berkas `.json` hasil skrip** (jangan pernah menghitung ulang di kepala atau mencampur angka tak terverifikasi).
3. **Visualisasi & Keterbacaan:** Utamakan struktur visual/tabel yang mudah dipindai (*waterfall bridge* laba ke kas, perbandingan vs periode lalu/target/median Tbk, peta paparan risiko daerah) sesuai `preferensi.json`; judul grafik/bagian harus berupa **kesimpulan**, bukan label generik.
4. **Status & Satuan Konsisten:** Gunakan kata status **Aman**, **Perlu perhatian**, **Kritis**, dan **Perlu data** (bukan emoji). Gunakan satuan rupiah eksplisit (`JT`, `.000`, `M`, `T`, atau `unit samaran` bila disamarkan).
5. **Batas Cakupan & Footer:** Jangan menyebut merek vendor/konsultan tertentu; pemilik & tenggat keputusan direksi ditandai `[DIISI DIREKSI]`; serta tutup dengan catatan batasan sumber (termasuk bila memakai data TradingView tidak resmi atau proksi makro World Bank) dan footer: `Disusun dengan TQ Board Insight | totalquality.co.id`.

---

## 7. Batasan Data TradingView vs Audit Penuh Emiten Tbk

- Data emiten TradingView berasal dari `TradingView-API` (**sumber tidak resmi**, laba kotor bisa berbeda ~0,3%-4,3% karena klasifikasi biaya) dan **tidak memuat** nilai persediaan, piutang usaha, utang usaha, HPP, serta beban bunga (sehingga DIO, DPO, CCC, Interest Coverage, Altman Z'', dan `red-flag-operasional` tidak dapat dihitung dari `emiten.json`).
- Jika pengguna meminta analisis penuh 28 rasio dan red-flag atas satu emiten Tbk tertentu, jelaskan batasan tersebut dan tawarkan memproses laporan keuangan resmi emiten (`idx.co.id`) melalui **Jalur A**.
- Jika grup memuat emiten sektor `Finance`, ingatkan bahwa struktur rasio likuiditas/utangnya tidak sebanding dengan perusahaan non-keuangan.

