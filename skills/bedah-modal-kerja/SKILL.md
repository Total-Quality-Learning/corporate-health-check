---
name: bedah-modal-kerja
description: Membedah modal kerja secara deterministik dari daftar umur piutang (aging AR per pelanggan) dan umur persediaan (slow/dead stock & klasifikasi ABC), menghitung risiko konsentrasi pelanggan, menyusun prioritas penagihan & cuci gudang, serta mensimulasikan potensi rupiah kas yang dapat dicairkan (terhubung ke rasio.json atau laporan.json). Gunakan saat laba naik tetapi kas seret, DSO atau DIO membengkak, atau direksi ingin mencairkan kas dari piutang dan persediaan.
---

# Bedah Modal Kerja (Aging Piutang, Stok Mati, & Simulasi Kas Cair)

Skill ini membedah penyebab nyata mengapa kas tertahan di modal kerja: **pelanggan mana yang menunggak paling lama**, **SKU mana yang macet di gudang**, dan **berapa rupiah kas yang bisa dicairkan** dari penagihan serta likuidasi stok.
Seluruh penjumlahan, persentase aging, konsentrasi pelanggan, klasifikasi ABC, dan simulasi kas cair dihitung skrip Python deterministik.

## Syarat mutlak: skrip harus benar-benar dijalankan

Skrip dianggap tersedia **hanya jika** berkas `scripts/bedah_modal_kerja.py` benar-benar ada di lingkungan Anda dan Anda menjalankannya. Menulis kode sendiri untuk meniru skrip **tidak dihitung**, begitu juga menjumlahkan aging atau memperkirakan kas cair di kepala.

Jika skrip tidak bisa dijalankan, **berhenti** dan jangan menampilkan angka aging, ABC, atau potensi kas cair sendiri. Jangan pernah menulis bahwa skrip sudah dijalankan atau berkas sudah dibuat bila itu tidak terjadi. Lakukan ini saja:

1. Katakan: "Bedah modal kerja belum bisa dihitung di sini karena skrip bedah_modal_kerja.py tidak bisa dijalankan di lingkungan ini. Angkanya hanya boleh dari skrip agar bisa dipertanggungjawabkan."
2. Berikan `templates/template-piutang-aging.csv` dan `templates/template-stok-umur.csv` beserta perintah CLI untuk dijalankan di komputer pengguna.

## Langkah kerja (interaktif)

1. **Pastikan data yang tersedia** (tanyakan singkat bila belum lengkap):
   - Apakah tersedia daftar **umur piutang per pelanggan** (`.csv`/`.xlsx`, lihat `templates/template-piutang-aging.csv`)?
   - Apakah tersedia daftar **umur persediaan per SKU** (`.csv`/`.xlsx`, lihat `templates/template-stok-umur.csv`)?
   - Jika hanya salah satu yang tersedia, lanjutkan membedah sisi yang ada dan tandai sisi lainnya sebagai **PERLU DATA**.
   - Konfirmasikan satuan angka (`juta`, `ribu`, `rupiah`, atau `unit samaran`) dan target penurunan hari DSO/DIO serta diskon likuidasi stok bila pengguna ingin simulasi khusus.
2. **Jalankan skrip:**
   ```
   python scripts/bedah_modal_kerja.py \
       [--piutang piutang-aging.csv] [--stok stok-umur.csv] \
       [--rasio rasio.json|laporan.json] [--satuan juta] \
       [--target-dso-turun 15] [--target-dio-turun 20] [--diskon-stok-pct 25] \
       [--preferensi preferensi.json] --out-md modal-kerja.md --out-json modal-kerja.json
   ```
3. **Sajikan gaya direksi (ringkas & berorientasi tindakan):**
   - Mulai dengan **putusan 10 detik**: total kas tertahan di piutang macet (`>60 hari`) dan stok mati (`>120 hari`), serta rentang **potensi kas cair** (konservatif vs target) dalam satuan rupiah konsisten (`JT`, `.000`, `M`, `T`, atau `unit samaran`).
   - Sorot **risiko konsentrasi pelanggan** (Top 5 pelanggan) dan **3 pelanggan teratas untuk ditagih minggu ini**.
   - Sorot **3 SKU prioritas cuci gudang / penghentian PO** beserta estimasi kas bersih setelah diskon.
   - Sambungkan dengan angka DSO/DIO dari `rasio.json`/`laporan.json` bila tersedia, dan daftar bagian yang masih **PERLU DATA**.
4. Tutup dengan catatan cakupan dan footer:

> Alat bantu analisis operasional; keputusan diskon, penghapusan piutang, dan kebijakan kredit ditetapkan oleh direksi.
>
> Disusun dengan TQ Board Insight | totalquality.co.id
