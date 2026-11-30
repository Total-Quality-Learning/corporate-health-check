# Skema Input & Klasifikasi Profitabilitas Produk & Pelanggan

## Kolom Input (`--input`, `.csv`/`.tsv`/`.xlsx`)

Lihat `templates/template-penjualan-margin.csv`:
- `produk` (atau `sku` / `nama_produk`): nama produk atau kelompok produk
- `pelanggan` (atau `customer` / `kanal`): nama pelanggan atau segmen
- `omzet_bruto` (atau `penjualan_bruto`): penjualan sebelum diskon & retur (opsional bila hanya ada `omzet_neto`)
- `diskon` (atau `potongan`): nilai potongan harga (angka positif)
- `retur` (atau `retur_penjualan`): nilai barang kembali (angka positif)
- `omzet_neto` (atau `penjualan_neto`): bila kosong dihitung otomatis `omzet_bruto - diskon - retur`
- `hpp` (atau `beban_pokok`): harga pokok penjualan (angka positif)

## Matriks 4 Kuadran (berbasis Median Omzet Neto & Median Margin Kotor)

| Kuadran | Kriteria | Arah Keputusan |
|---|---|---|
| **Bintang** | Omzet >= median & Margin >= median | Pertahankan, jaga ketersediaan stok & layanan |
| **Volume Tipis** | Omzet >= median & Margin < median | Negosiasi ulang diskon/termin, tinjau HPP atau naikkan harga |
| **Niche Margin Tinggi** | Omzet < median & Margin >= median | Dorong volume penjualan & cross-selling |
| **Beban / Bocor** | Omzet < median & Margin < median (atau margin <= 0%) | Evaluasi hentikan diskon/produk atau tetapkan minimum order |
