# Skema Datamart & Kontrak API Fallback Biaya Gaji Industri

Dokumen ini menjelaskan struktur tabel **Datamart SQLite** (`datamart/gaji_industri.db`) dan format **REST API** untuk fallback otomatis ketika AI/skrip tidak menemukan data industri yang cocok di datamart lokal.

## 1. Struktur Tabel Datamart (SQLite)

### `dim_industri`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `kode_industri` | TEXT PK | Kode slug unik industri, mis. `manufaktur_garmen`, `klinik_gigi` |
| `nama_industri` | TEXT | Nama resmi industri |
| `sektor` | TEXT | Pengelompokan sektor usaha |
| `sinonim` | TEXT | Kata kunci/alias dipisah koma untuk pencocokan teks |
| `deskripsi` | TEXT | Ringkasan karakteristik industri |

### `dim_wilayah`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `kode_wilayah` | TEXT PK | Kode wilayah, mis. `nasional`, `dki_jakarta`, `jawa_barat_industri` |
| `nama_wilayah` | TEXT | Nama wilayah/kota |
| `ump_bulanan_rp` | REAL | Acuan UMP/UMK bulanan (Rupiah penuh) |
| `tahun` | INTEGER | Tahun acuan UMP |
| `faktor_indeks` | REAL | Indeks penyesuaian upah relatif terhadap basis nasional (`1.00`) |

### `fact_benchmark_gaji`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | INTEGER PK | ID unik baris benchmark |
| `kode_industri` | TEXT FK | Referensi `dim_industri` |
| `kode_wilayah` | TEXT FK | Referensi `dim_wilayah` (default `nasional`) |
| `skala_usaha` | TEXT | `kecil`, `menengah`, `besar`, atau `semua` |
| `tahun` | INTEGER | Tahun data benchmark |
| `porsi_gaji_pendapatan_min` | REAL | Batas bawah rasio biaya gaji / pendapatan (%) |
| `porsi_gaji_pendapatan_median` | REAL | Median rasio biaya gaji / pendapatan (%) |
| `porsi_gaji_pendapatan_max` | REAL | Batas atas rasio biaya gaji / pendapatan (%) |
| `porsi_gaji_laba_kotor_median` | REAL | Median rasio biaya gaji / laba kotor (%) |
| `gaji_per_karyawan_bulan_min_jt` | REAL | Batas bawah biaya SDM total per orang per bulan (JT) |
| `gaji_per_karyawan_bulan_median_jt` | REAL | Median biaya SDM total per orang per bulan (JT) |
| `gaji_per_karyawan_bulan_max_jt` | REAL | Batas atas biaya SDM total per orang per bulan (JT) |
| `pendapatan_per_karyawan_tahun_median_jt` | REAL | Median pendapatan per karyawan per tahun (JT) |
| `sumber` | TEXT | Asal data (survei internal, BPS, API eksternal, atau acuan awal) |
| `status_verifikasi` | TEXT | `acuan_awal`, `terverifikasi_internal`, `api_eksternal`, `bps_api`, `proksi_emiten_idx` |
| `catatan` | TEXT | Keterangan operasional tambahan |
| `diperbarui_pada` | TEXT | Timestamp ISO pembaruan |

### `fact_benchmark_gaji_departemen`
Menyimpan benchmark gaji bulanan per orang (`gaji_bulanan_min_jt`, `gaji_bulanan_median_jt`, `gaji_bulanan_max_jt`) dan porsi headcount median (`porsi_headcount_median_pct`) untuk 6 kategori fungsi (`produksi`, `penjualan`, `gudang_logistik`, `keuangan_adm`, `umum_it_hr`, `manajemen`).

### `log_pencarian_api`
Mencatat setiap pencarian datamart (`HIT` / `MISS`), apakah API fallback dipanggil, sumber API yang digunakan, dan status akhir (`COCOK`, `API_COCOK_TERSIMPAN`, `PERLU_DATA`).

## 2. Kontrak External API Fallback (`SALARY_API_URL`)

Ketika pencarian datamart menghasilkan skor di bawah `--ambang-cocok` (default `0.55`), `api_gaji_fallback.py` akan menghubungi endpoint yang diatur lewat `--api-url` atau variabel lingkungan `SALARY_API_URL`.

- **Metode**: `GET` (bawaan, query params `industri`, `wilayah`, `skala_usaha`, `tahun`) atau `POST` (set `SALARY_API_METHOD=POST`, JSON body dengan 4 field tersebut).
- **Autentikasi opsional**: `--api-key` atau env `SALARY_API_KEY` (dikirim sebagai `Authorization: Bearer <key>`, atau header kustom lewat env `SALARY_API_HEADER`).
- **Contoh respons JSON yang diterima** (mendukung nama field Indonesia maupun Inggris, dan objek langsung atau di dalam `data`/`benchmark`):

```json
{
  "ok": true,
  "data": {
    "kode_industri": "klinik_gigi",
    "nama_industri": "Klinik Gigi & Estetika",
    "sektor": "Kesehatan",
    "kode_wilayah": "dki_jakarta",
    "skala_usaha": "menengah",
    "tahun": 2025,
    "porsi_gaji_pendapatan_min": 24.0,
    "porsi_gaji_pendapatan_median": 30.0,
    "porsi_gaji_pendapatan_max": 38.0,
    "porsi_gaji_laba_kotor_median": 55.0,
    "gaji_per_karyawan_bulan_min_jt": 8.0,
    "gaji_per_karyawan_bulan_median_jt": 11.5,
    "gaji_per_karyawan_bulan_max_jt": 16.5,
    "pendapatan_per_karyawan_tahun_median_jt": 460.0,
    "sumber": "API Survei Kompensasi Internal 2025",
    "departemen": [
      {"kategori_fungsi": "produksi", "gaji_bulanan_min_jt": 9.0, "gaji_bulanan_median_jt": 13.0, "gaji_bulanan_max_jt": 19.0, "porsi_headcount_median_pct": 60.0}
    ]
  }
}
```

Jika `SALARY_API_URL` belum diatur, konektor akan mencoba:
1. **BPS WebAPI** (bila `BPS_API_KEY` / `--bps-key` diatur),
2. **Proksi Emiten IDX TradingView** (tanpa API key, hanya mengisi `pendapatan_per_karyawan_tahun_median_jt` sedangkan rasio gaji murni ditandai `PERLU DATA`),
3. Mengembalikan `status: "PERLU_DATA"` tanpa mengarang angka.

## 3. REST API Portal Web (`tools/portal_peserta.py`)

- `GET /api/datamart/gaji?industri=...&wilayah=...&skala=...&fallback_api=1` : cari/daftar benchmark di datamart (otomatis fallback API jika `fallback_api=1` dan tidak cocok).
- `GET /api/datamart/gaji/industri` : daftar master industri dan wilayah di datamart.
- `POST /api/datamart/gaji` : tambah 1 baris JSON atau impor massal CSV/Excel/JSON (`file_name` + `file_b64`) ke datamart.
- `DELETE /api/datamart/gaji/<id>` : hapus baris benchmark berdasarkan ID.
- `POST /api/datamart/gaji/sinkron-api` : tarik benchmark dari API eksternal dan opsional simpan ke datamart.
- `POST /api/benchmark-gaji` : jalankan analisis benchmark biaya gaji lengkap dan hasilkan `benchmark-gaji.md` + `benchmark-gaji.json`.
