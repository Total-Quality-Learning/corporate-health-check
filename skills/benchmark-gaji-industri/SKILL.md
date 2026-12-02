---
name: benchmark-gaji-industri
description: Membandingkan biaya gaji dan beban SDM perusahaan terhadap industri sejenis (porsi biaya gaji terhadap pendapatan dan laba kotor, gaji rata-rata per karyawan disesuaikan indeks wilayah/UMP, produktivitas pendapatan per karyawan, dan perbandingan per departemen) menggunakan Datamart SQLite lokal dengan fallback API eksternal otomatis saat AI tidak menemukan data industri yang cocok. Gunakan saat mengevaluasi kewajaran struktur gaji, menyusun anggaran SDM/RKAP, atau mengelola datamart benchmark gaji industri.
---

# Benchmark Biaya Gaji Industri Sejenis (Datamart + Fallback API)

Skill ini membandingkan **biaya gaji & SDM perusahaan** dengan **benchmark industri sejenis** melalui arsitektur dua lapis:
1. **Datamart Lokal (SQLite `datamart/gaji_industri.db`)**: menyimpan dimensi industri, wilayah/UMP, fakta benchmark rasio gaji & produktivitas, benchmark per departemen, serta jejak audit pencarian.
2. **Fallback API Otomatis**: saat AI/skrip tidak menemukan data industri yang cocok di datamart (skor kecocokan di bawah ambang), skrip otomatis menghubungi API eksternal (`SALARY_API_URL` kustom -> opsional BPS WebAPI -> proksi emiten IDX TradingView) dan dapat menyimpan hasil valid kembali ke datamart agar pencarian berikutnya langsung tersedia secara lokal.

Semua perhitungan rasio, penyesuaian wilayah, selisih rupiah tahunan/bulanan, dan status dilakukan oleh skrip Python deterministik.

## Syarat mutlak: skrip harus benar-benar dijalankan

Skrip dianggap tersedia **hanya jika** berkas `scripts/analisa_gaji_industri.py` dan `scripts/datamart_gaji.py` benar-benar ada di lingkungan Anda dan Anda menjalankannya. Menulis kode sendiri untuk meniru skrip **tidak dihitung**, begitu juga menebak angka benchmark gaji industri dari ingatan.

Jika skrip tidak bisa dijalankan, **berhenti** dan jangan menampilkan angka benchmark gaji sendiri. Jangan pernah menulis bahwa skrip sudah dijalankan atau berkas sudah dibuat bila itu tidak terjadi. Lakukan ini saja:

1. Katakan: "Benchmark biaya gaji industri belum bisa dihitung di sini karena skrip analisa_gaji_industri.py tidak bisa dijalankan di lingkungan ini. Angkanya hanya boleh dari skrip dan datamart/API agar bisa dipertanggungjawabkan."
2. Minta konteks industri, wilayah, jumlah karyawan, dan total biaya gaji perusahaan, lalu berikan `templates/template-datamart-gaji.csv` beserta perintah CLI untuk dijalankan pengguna.

## Langkah kerja (interaktif, wajib konfirmasi konteks dulu)

1. **Konfirmasi konteks perusahaan** (kecuali pengguna sudah menyediakannya):
   - Apa **industri spesifik** perusahaan (mis. manufaktur garmen, distribusi FMCG, makanan & minuman, klinik gigi, jasa IT)?
   - Di **wilayah/kota** mana basis operasi utama (untuk penyesuaian indeks wilayah/UMP)?
   - Apa **skala usaha** (`kecil`, `menengah`, atau `besar`)?
   - Berapa **total biaya gaji/SDM** (tahunan atau bulanan) dan **jumlah karyawan** (atau gunakan CSV departemen `template-sdm-departemen.csv`), serta apakah `rasio.json` / `laporan.json` sudah tersedia?
2. **Cek Datamart & jalankan analisis (otomatis fallback API jika tidak cocok):**
   ```
   python scripts/analisa_gaji_industri.py \
       --industri "<nama industri>" --wilayah "<wilayah>" --skala menengah \
       --rasio <rasio.json|laporan.json> \
       [--input sdm-departemen.csv | --karyawan 120 --biaya-gaji-tahunan 9600] \
       [--api-url https://<endpoint-api-gaji>] [--preferensi preferensi.json] \
       --out-md benchmark-gaji.md --out-json benchmark-gaji.json
   ```
   - Jika data industri **tidak ditemukan di datamart**, skrip otomatis mencoba fallback API (kecuali `--offline` atau `--tanpa-fallback-api`).
   - Jika API mengembalikan data valid, data disimpan ke datamart (kecuali `--tanpa-simpan-api`) agar siap dipakai ulang.
   - Jika datamart dan API sama-sama tidak menemukan kecocokan, tandai **PERLU DATA** dan tawarkan pengguna memasukkan data ke datamart:
     ```
     python scripts/datamart_gaji.py impor templates/template-datamart-gaji.csv
     python scripts/datamart_gaji.py tambah --kode-industri <kode> --nama-industri "<Nama>" --porsi-median 18.0 --gaji-median-jt 6.5
     ```
3. **Sajikan hasil dalam format keputusan direksi:**
   - Mulai dengan **putusan 10 detik**: posisi porsi biaya gaji/pendapatan dan biaya gaji/karyawan vs rentang industri sejenis, beserta **dampak rupiah tahunan & bulanan** (`JT`, `.000`, `M`, `T`, atau `unit samaran`).
   - Jelaskan **sumber data** secara transparan (Datamart lokal acuan awal, data terverifikasi internal, API eksternal, atau proksi emiten IDX).
   - Uraikan temuan per departemen (bila CSV departemen tersedia) dan usulkan 2 sampai 3 keputusan prioritas untuk RKAP/budgeting.
4. Tutup dengan catatan cakupan dan footer:

> Alat bantu perencanaan manajemen; angka acuan awal datamart dapat diperkaya dengan data survei resmi/internal atau REST API perusahaan.
>
> Disusun dengan TQ Board Insight | totalquality.co.id
