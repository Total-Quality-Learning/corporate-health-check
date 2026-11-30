---
name: cek-risiko-pajak-sp2dk
description: Melakukan pra-audit risiko pajak dan sinyal SP2DK secara deterministik dari rasio laporan keuangan Indonesia (rasio.json atau laporan.json): menghitung Effective Tax Rate (ETR) vs tarif PPh Badan 22%, CTTOR (Corporate Tax to Turn Over Ratio), uji batas utang-modal DER 4:1 (PMK 169/2015), kewajaran margin kotor/bersih per sektor, serta rekonsiliasi omzet LK vs SPT PPN bila tersedia. Gunakan saat direksi ingin memeriksa titik rawan klarifikasi pajak sebelum pelaporan SPT atau rapat konsultan pajak.
---

# Cek Risiko Pajak & Sinyal SP2DK (Pra-Audit Rasio Fiskal RI)

Skill ini membantu direksi mengenali **indikator rasio laporan keuangan yang paling sering memicu klarifikasi SP2DK** di Indonesia sebelum SPT Tahunan dilaporkan atau saat evaluasi berkala.
Seluruh rasio (ETR, CTTOR, DER 4:1 PMK 169, selisih omzet LK vs SPT PPN, dan skor risiko) dihitung skrip Python deterministik.

> **Penting:** Alat bantu pra-audit manajemen, **bukan nasihat pajak resmi atau opini konsultan pajak**. Verifikasi seluruh temuan dengan Tax Manager atau Konsultan Pajak terdaftar sebelum mengambil keputusan perpajakan.

## Syarat mutlak: skrip harus benar-benar dijalankan

Skrip dianggap tersedia **hanya jika** berkas `scripts/cek_risiko_pajak.py` benar-benar ada di lingkungan Anda dan Anda menjalankannya. Menulis kode sendiri untuk meniru skrip **tidak dihitung**, begitu juga menaksir ETR, CTTOR, atau batas DER 4:1 secara manual.

Jika skrip tidak bisa dijalankan, **berhenti** dan jangan menampilkan angka rasio pajak sendiri. Jangan pernah menulis bahwa skrip sudah dijalankan atau berkas sudah dibuat bila itu tidak terjadi. Lakukan ini saja:

1. Katakan: "Pra-audit risiko pajak belum bisa dihitung di sini karena skrip cek_risiko_pajak.py tidak bisa dijalankan di lingkungan ini. Angkanya hanya boleh dari skrip agar bisa dipertanggungjawabkan."
2. Berikan perintah CLI di bawah agar pengguna dapat menjalankannya di komputer sendiri.

## Langkah kerja (interaktif)

1. **Konfirmasi konteks fiskal** (tanyakan ringkas):
   - Sektor usaha utama (`manufaktur`, `perdagangan`, `jasa`, atau `umum`) dan apakah memakai tarif PPh Badan normal (`22%`) atau fasilitas khusus (mis. Pasal 31E).
   - Apakah tersedia angka **omzet menurut SPT Masa PPN setahun** dan **total biaya promosi/hiburan**? (Jika belum ada, jelaskan bahwa dua pos ini akan ditandai **PERLU DATA**.)
2. **Jalankan skrip:**
   ```
   python scripts/cek_risiko_pajak.py --rasio <rasio.json|laporan.json> \
       [--sektor manufaktur|perdagangan|jasa|umum] [--tarif-pph-pct 22] \
       [--omzet-spt-ppn 125000] [--biaya-promosi-hiburan 1800] \
       [--preferensi preferensi.json] --out-md risiko-pajak.md --out-json risiko-pajak.json
   ```
3. **Sajikan gaya direksi:**
   - Mulai dengan **putusan 10 detik**: tingkat risiko sinyal SP2DK (`Rendah` / `Sedang` / `Tinggi`) dan 2 indikator paling menyimpang (ETR, CTTOR, DER 4:1, margin sektor, atau selisih omzet PPN).
   - Sajikan **daftar dokumen pembukti & pertanyaan** yang wajib disiapkan untuk tim akuntansi/konsultan pajak (mis. rekonsiliasi fiskal, daftar nominatif biaya promosi, bukti e-Faktur).
   - Tandai pos yang belum diberikan sebagai **PERLU DATA**.
4. Tutup dengan disclaimer dan footer:

> Alat bantu pra-audit manajemen, bukan nasihat pajak resmi. Verifikasi ke Tax Manager / Konsultan Pajak terdaftar.
>
> Disusun dengan TQ Board Insight | totalquality.co.id
