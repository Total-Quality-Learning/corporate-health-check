---
name: rkap-dan-budget-tahunan
description: Menyusun RKAP dan anggaran (budget) tahun depan secara deterministik dari kinerja historis (rasio.json atau laporan.json) dalam 3 skenario (Konservatif, Moderat, Agresif), menghitung pagu maksimal HPP dan beban usaha per bulan, serta menghasilkan tabel target bulanan 12 bulan (CSV siap salin ke sheet Target pada template-paket-data.xlsx untuk laporan-analisa). Gunakan saat direksi menyusun target tahunan, RKAP, atau pagu biaya operasional.
---

# Penyusunan RKAP & Budget Tahunan (3 Skenario + Target 12 Bulan)

Skill ini menerjemahkan kinerja historis laporan keuangan menjadi **rencana kerja dan anggaran perusahaan (RKAP) 12 bulan ke depan** lengkap dengan 3 skenario (**Konservatif**, **Moderat**, **Agresif**), pagu biaya bulanan, dan berkas CSV target bulanan yang langsung selaras dengan sheet `Target` pada `laporan-analisa`.
Seluruh proyeksi pendapatan, HPP, beban usaha, laba bersih, arus kas operasi, dan distribusi 12 bulan dihitung skrip Python deterministik.

## Syarat mutlak: skrip harus benar-benar dijalankan

Skrip dianggap tersedia **hanya jika** berkas `scripts/susun_rkap.py` benar-benar ada di lingkungan Anda dan Anda menjalankannya. Menulis kode sendiri untuk meniru skrip **tidak dihitung**, begitu juga menghitung proyeksi anggaran di kepala.

Jika skrip tidak bisa dijalankan, **berhenti** dan jangan menampilkan angka proyeksi RKAP sendiri. Jangan pernah menulis bahwa skrip sudah dijalankan atau berkas sudah dibuat bila itu tidak terjadi. Lakukan ini saja:

1. Katakan: "Penyusunan RKAP dan budget tahunan belum bisa dihitung di sini karena skrip susun_rkap.py tidak bisa dijalankan di lingkungan ini. Angkanya hanya boleh dari skrip agar bisa dipertanggungjawabkan."
2. Berikan perintah CLI di bawah agar pengguna dapat menjalankannya di komputer sendiri.

## Langkah kerja (interaktif)

1. **Konfirmasi asumsi target direksi** (tanyakan ringkas sebelum menjalankan):
   - Tahun anggaran target (mis. `2026` atau `2027`).
   - Target pertumbuhan pendapatan untuk skenario **Konservatif** (bawaan `3%`), **Moderat** (bawaan `10%`), dan **Agresif** (bawaan `18%`).
   - Target perbaikan margin kotor / efisiensi HPP (bawaan `+0.5` poin) dan efisiensi beban usaha (bawaan `-3%` pada skenario Moderat).
2. **Jalankan skrip:**
   ```
   python scripts/susun_rkap.py --rasio <rasio.json|laporan.json> \
       [--tahun-target 2026] [--tumbuh-konservatif 3] [--tumbuh-moderat 10] [--tumbuh-agresif 18] \
       [--efisiensi-hpp-poin 0.5] [--efisiensi-opex-pct 3] \
       [--preferensi preferensi.json] --out-md rkap.md --out-json rkap.json --out-target-csv target-12bulan.csv
   ```
3. **Sajikan gaya direksi:**
   - Mulai dengan **putusan 10 detik**: perbandingan omzet, laba bersih, dan estimasi arus kas operasi pada 3 skenario beserta selisihnya terhadap realisasi tahun berjalan (dalam satuan `JT`, `.000`, `M`, `T`, atau `unit samaran`).
   - Jelaskan **pagu HPP dan beban usaha bulanan maksimal** agar target laba bersih Moderat tercapai.
   - Beri tahu bahwa berkas `target-12bulan.csv` sudah siap disalin ke sheet `Target` pada `template-paket-data.xlsx` untuk pemantauan bulanan di `laporan-analisa`.
   - Tandai bagian yang tidak memiliki pola musiman (bila input hanya LK tahunan) secara jujur sebagai distribusi merata 1/12 per bulan.
4. Tutup dengan catatan cakupan dan footer:

> Alat bantu penyusunan anggaran; penetapan target akhir, belanja modal, dan pagu departemen diputuskan oleh direksi.
>
> Disusun dengan TQ Board Insight | totalquality.co.id
