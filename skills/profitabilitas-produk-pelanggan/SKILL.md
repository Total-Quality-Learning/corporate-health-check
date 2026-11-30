---
name: profitabilitas-produk-pelanggan
description: Membedah profitabilitas per produk dan per pelanggan secara deterministik: price waterfall (omzet bruto, diskon, retur, omzet neto, HPP, laba kotor), analisis Pareto 80/20, matriks 4 kuadran (Bintang, Volume Tipis, Niche, Beban/Bocor), daftar kebocoran diskon/retur terbesar, dan simulasi dampak kenaikan harga jual vs pemotongan diskon. Gunakan saat omzet naik tetapi margin turun, diskon/retur membengkak, atau direksi ingin meninjau portofolio produk dan pelanggan.
---

# Profitabilitas Produk & Pelanggan (Pareto 80/20 & Price Waterfall)

Skill ini membedah dari mana laba sebenarnya berasal dan di mana kebocoran margin terjadi pada tingkat **produk/SKU** dan **pelanggan**.
Seluruh penjumlahan waterfall, porsi diskon/retur, kurva Pareto 80/20, klasifikasi 4 kuadran, dan simulasi dampak laba dihitung skrip Python deterministik.

## Syarat mutlak: skrip harus benar-benar dijalankan

Skrip dianggap tersedia **hanya jika** berkas `scripts/analisa_profitabilitas.py` benar-benar ada di lingkungan Anda dan Anda menjalankannya. Menulis kode sendiri untuk meniru skrip **tidak dihitung**, begitu juga menghitung margin atau Pareto di kepala.

Jika skrip tidak bisa dijalankan, **berhenti** dan jangan menampilkan angka margin, Pareto, atau simulasi harga sendiri. Jangan pernah menulis bahwa skrip sudah dijalankan atau berkas sudah dibuat bila itu tidak terjadi. Lakukan ini saja:

1. Katakan: "Analisis profitabilitas produk dan pelanggan belum bisa dihitung di sini karena skrip analisa_profitabilitas.py tidak bisa dijalankan di lingkungan ini. Angkanya hanya boleh dari skrip agar bisa dipertanggungjawabkan."
2. Berikan `templates/template-penjualan-margin.csv` beserta perintah CLI untuk dijalankan di komputer pengguna.

## Langkah kerja (interaktif)

1. **Pastikan data penjualan & margin tersedia:**
   - Minta berkas rincian penjualan (`.csv`/`.xlsx`) berisi minimal: `produk`, `pelanggan`, `omzet_bruto` (atau `omzet_neto`), `diskon`, `retur`, `hpp` (lihat `templates/template-penjualan-margin.csv`).
   - Konfirmasikan satuan angka (`juta`, `ribu`, `rupiah`, atau `unit samaran`) serta asumsi simulasi (default: naik harga `3%` vs potong diskon `25%`).
2. **Jalankan skrip:**
   ```
   python scripts/analisa_profitabilitas.py --input penjualan-margin.csv \
       [--satuan juta] [--naik-harga-pct 3] [--potong-diskon-pct 25] \
       [--preferensi preferensi.json] --out-md profitabilitas.md --out-json profitabilitas.json
   ```
3. **Sajikan gaya direksi:**
   - Mulai dengan **putusan 10 detik**: total kebocoran diskon + retur terhadap omzet bruto, margin kotor keseluruhan, dan persentase produk/pelanggan penyumbang 80% laba kotor (Pareto).
   - Sorot **3 produk/pelanggan di kuadran Volume Tipis atau Beban/Bocor** yang menggerus laba.
   - Bandingkan **dampak simulasi naik harga vs potong diskon** dalam satuan rupiah eksplisit (`JT`, `.000`, `M`, `T`, atau `unit samaran`).
   - Tandai kolom yang kosong (mis. tanpa rincian diskon/retur) sebagai **PERLU DATA**.
4. Tutup dengan catatan cakupan dan footer:

> Alat bantu analisis komersial; keputusan harga, diskon, dan penghentian produk/pelanggan ditetapkan oleh direksi.
>
> Disusun dengan TQ Board Insight | totalquality.co.id
