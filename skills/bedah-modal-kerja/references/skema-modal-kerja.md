# Skema Input & Ambang Risiko Bedah Modal Kerja

## 1. Input Aging Piutang (`--piutang`, `.csv`/`.xlsx`)

Mendukung 2 pola kolom (tidak peka huruf besar/kecil):

- **Pola Bucket Langsung (disarankan, lihat `templates/template-piutang-aging.csv`):**
  `pelanggan`, `segmen` (opsional), `0_30`, `31_60`, `61_90`, `lebih_90` (boleh juga `>90`, `jt_90_plus`).
- **Pola Per Faktur / Baris:**
  `pelanggan`, `nilai` (atau `saldo`/`jumlah`), `umur_hari` (atau `hari_tunggakan`). Skrip otomatis mengelompokkan ke 4 bucket: `0-30`, `31-60`, `61-90`, dan `>90 hari`.

## 2. Input Umur Persediaan (`--stok`, `.csv`/`.xlsx`)

Kolom utama (lihat `templates/template-stok-umur.csv`):
- `sku` (atau `kode`/`produk`), `nama` (opsional), `kategori` (opsional)
- `nilai` (atau `nilai_stok`; jika kosong tapi ada `qty` dan `harga_satuan`, dihitung otomatis `qty * harga_satuan`)
- `umur_hari` (atau `hari_tanpa_gerak`/`hari_stok`)

Pengelompokan umur stok:
- **Lancar**: `<= 60 hari`
- **Lambat (Slow-moving)**: `61 - 120 hari`
- **Mati (Dead stock)**: `> 120 hari`

Klasifikasi nilai ABC:
- **Kelas A**: SKU terbesar hingga kumulatif `<= 80%` nilai stok
- **Kelas B**: kumulatif `> 80%` hingga `<= 95%`
- **Kelas C**: sisa `> 95%`

## 3. Ambang Status Risiko

| Indikator | Aman | Perlu perhatian | Kritis |
|---|---|---|---|
| Piutang jatuh tempo `> 60 hari` | `< 15%` | `15% - 30%` | `> 30%` |
| Piutang macet `> 90 hari` | `< 5%` | `5% - 15%` | `> 15%` |
| Konsentrasi 1 pelanggan terbesar | `< 20%` | `20% - 30%` | `> 30%` |
| Stok mati (`> 120 hari`) | `< 10%` | `10% - 20%` | `> 20%` |
