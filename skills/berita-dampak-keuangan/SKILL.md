---
name: berita-dampak-keuangan
description: Menarik berita terbaru (Google News, tanpa API key) dan analisa pihak eksternal (riset analis, laporan asosiasi, kliping yang diberikan pengguna), mengelompokkannya ke 9 pemicu keuangan (harga bahan baku, kurs, suku bunga, upah, daya beli, inflasi, BBM/logistik, regulasi/pajak, persaingan), lalu menghubungkannya ke masalah di angka perusahaan (rasio.json, laporan.json, gejala.json) untuk memisahkan masalah yang punya pemicu eksternal dari yang kemungkinan internal. Gunakan saat pengguna atau direksi bertanya "kenapa margin/kas/penjualan memburuk", "apakah ini karena kondisi makro atau masalah internal", "berita apa yang berdampak ke keuangan kita", atau meminta analisa masalah yang tidak hanya internal.
---

# Berita & Analisa Eksternal: Dampak ke Keuangan

Skill ini menjawab pertanyaan direksi: **"Masalah keuangan kita karena kondisi luar atau karena internal?"**
Skrip menarik dan mengelompokkan berita, lalu mencocokkannya dengan metrik yang memburuk. AI hanya menulis narasi bersumber.

## Syarat mutlak: skrip harus benar-benar dijalankan

Skrip dianggap tersedia **hanya jika** berkas `scripts/berita_dampak.py` benar-benar ada di lingkungan Anda dan Anda menjalankannya. Menulis kode sendiri untuk meniru skrip **tidak dihitung**, begitu juga mencari berita sendiri lalu menyimpulkan kaitannya tanpa skrip.

Jika skrip tidak bisa dijalankan, **berhenti**: jangan menulis daftar berita, jumlah berita, tingkat kaitan, atau pembagian masalah eksternal/internal dari ingatan. Jangan pernah menulis bahwa skrip sudah dijalankan atau berkas sudah dibuat bila itu tidak terjadi. Lakukan ini saja:

1. Katakan: "Analisa berita belum bisa dijalankan di sini karena skrip berita_dampak.py tidak bisa dijalankan di lingkungan ini. Kaitan berita ke angka hanya boleh dari skrip agar bisa dipertanggungjawabkan."
2. Berikan perintah di langkah 3 agar pengguna menjalankannya di komputernya sendiri.

## Langkah kerja

1. **Bahan angka perusahaan.** Butuh minimal satu: `rasio.json` (skill baca-laporan-keuangan), `laporan.json` (laporan-analisa), atau `gejala.json` (red-flag-operasional). Bila belum ada, jalankan skill tersebut dulu. Tanpa bahan angka, skrip tetap mengelompokkan berita tetapi tidak bisa memisahkan masalah eksternal dan internal.
2. **Tanyakan konteks** dalam satu pesan bernomor (pengguna boleh menjawab "pakai bawaan"):
   1. Industri atau produk utama? (mis. "makanan ringan", "garmen ekspor")
   2. Provinsi/kota basis operasi dan pasar utama?
   3. Bahan baku atau komoditas utama? (mis. gandum, gula, kapas, baja)
   4. Kode emiten pembanding, bila ada?
   5. Ada analisa pihak luar yang ingin dimasukkan (riset sekuritas, laporan asosiasi, kliping)? Minta dalam format [references/format-input.md](references/format-input.md).
   6. Rentang berita? (bawaan 90 hari)
3. **Jalankan:**
   ```
   python scripts/berita_dampak.py --industri "<industri>" --daerah "<provinsi>" --bahan <bahan1> --bahan <bahan2> \
       [--emiten <KODE>] [--kata "<kueri bebas>"] [--input analisa-eksternal.csv] [--hari 90] \
       --bukti rasio.json --bukti gejala.json --out-json berita-dampak.json --out-md berita-dampak.md
   ```
   - Tanpa internet: tambah `--offline` dan wajib `--input`.
   - Exit 1: berkas tidak terbaca. Exit 2: tidak ada berita (koneksi gagal dan tanpa `--input`). **Jangan mengganti dengan berita dari ingatan.**
4. **Tulis hipotesis khusus perusahaan** untuk pemicu berkaitan kuat/sedang, ikuti
   [references/menulis-hipotesis.md](references/menulis-hipotesis.md), simpan sebagai `rantai.json`, lalu jalankan ulang
   langkah 3 dengan `--rantai rantai.json`.
5. **Masukkan ke laporan HTML** bila ada paket data bulanan: jalankan langkah 3 dengan `--bukti laporan.json`, lalu
   `python ../laporan-analisa/scripts/susun_laporan.py <paket.xlsx> --out laporan.html --berita berita-dampak.json`.
   Tab **Penyebab luar/dalam** menampilkan kartu pemicu, hipotesis AI berlabel, dan masalah kemungkinan internal.
6. **Sajikan** dari `berita-dampak.md`:
   - Mulai dengan kalimat putusan dari skrip: berapa masalah punya pemicu eksternal dan berapa kemungkinan internal.
   - Untuk tiap pemicu berkaitan **kuat** atau **sedang**: jelaskan rantai dampaknya (mis. harga gandum naik, HPP naik, margin kotor turun) dan kutip 2 sampai 3 berita dengan sumber, tanggal, dan link. Penjelasan rantai dampak adalah **hipotesis**, tandai demikian.
   - Pemicu **belum terlihat di angka**: sebut sebagai risiko yang perlu dipantau, bukan penyebab.
   - **Masalah kemungkinan internal**: katakan terus terang bahwa tidak ada pemicu luar yang cocok, lalu tawarkan skill red-flag-operasional, bedah-modal-kerja, atau profitabilitas-produk-pelanggan.
   - Jumlah berita, tingkat kaitan, dan pembagian eksternal/internal **tidak boleh diubah**.
   - Untuk tiap pemicu kuat, sebut **data internal untuk membuktikan** (`cek_internal`) sebagai tugas tim minggu ini, dan **pilihan tindakan** sebagai saran, bukan hasil hitung.
   - Bila ada pemicu makro kuat, tawarkan skill **kondisi-ekonomi-daerah** untuk angka resmi, **uji-ketahanan-kas** untuk menguji dampaknya ke kas, dan **data-emiten** untuk melihat apakah emiten sejenis juga terdampak.
7. Sertakan bagian Asumsi & batasan dari skrip.

## Batasan

- Klasifikasi memakai kata kunci pada judul dan ringkasan; isi artikel berbayar tidak terbaca.
- Berita adalah indikasi, bukan bukti sebab-akibat. Keputusan perlu dikonfirmasi dengan data internal.
- Akhiri jawaban dengan teks berikut, disalin persis:
  > Alat bantu analisis, bukan nasihat investasi.
  >
  > Disusun dengan TQ Board Insight | totalquality.co.id
