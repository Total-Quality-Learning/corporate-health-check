# Menulis hipotesis rantai dampak (`--rantai`)

Skrip sudah memberi **rantai dampak umum**, **data internal untuk membuktikan**, dan **pilihan tindakan** per pemicu.
Tugas AI: menulis **hipotesis khusus perusahaan ini** untuk pemicu berkaitan kuat atau sedang, lalu memasukkannya
lewat `--rantai rantai.json` agar tampil di laporan dengan label "Ditulis AI, perlu dibuktikan".

## Format

```json
{
  "harga_bahan": "Margin kotor turun 3,1 poin saat harga gula dan gandum naik; dugaan: kontrak harga jual ke ritel modern belum disesuaikan sejak awal tahun.",
  "kurs": "Margin bersih turun 2,0 poin; dugaan: kemasan impor dibayar USD tanpa lindung nilai."
}
```

Kunci wajib salah satu kode pemicu: `harga_bahan`, `kurs`, `suku_bunga`, `upah`, `permintaan`, `inflasi`,
`energi_logistik`, `regulasi_pajak`, `persaingan`. Kode lain ditolak skrip (exit 1).

## Aturan menulis

1. **Satu sampai dua kalimat** per pemicu, maksimal 300 karakter.
2. **Angka hanya dari `berita-dampak.json`** (kolom `masalah_terkait`) atau `laporan.json`/`rasio.json`. Jangan
   mengutip angka dari isi berita sebagai angka perusahaan.
3. Pola: **[metrik perusahaan memburuk] + [pemicu luar dari berita] + "dugaan:" [mekanisme spesifik di perusahaan]**.
4. Mekanisme harus bisa dibuktikan dengan salah satu `cek_internal` pemicu itu. Bila tidak bisa, jangan ditulis.
5. Gunakan konteks yang diberikan pengguna (produk, pelanggan, kontrak, pemasok). Jangan mengarang nama pemasok,
   pelanggan, atau kontrak.
6. Pemicu **belum terlihat di angka** tidak diberi hipotesis; cukup disebut sebagai risiko untuk dipantau.

## Cara membaca hasil untuk direksi

| Situasi | Arti | Yang disampaikan |
|---|---|---|
| Banyak kaitan kuat, sedikit internal | Tekanan pasar dominan | Fokus pada pertahanan margin: harga jual, kontrak, lindung nilai |
| Sedikit kaitan, banyak internal | Pesaing di kondisi yang sama mungkin baik-baik saja | Fokus pada proses internal; tawarkan red-flag-operasional |
| Metrik sama punya pemicu luar **dan** gejala operasional | Penyebab campuran | Pisahkan porsinya dengan data `cek_internal` sebelum menyimpulkan |
| Bandingkan dengan emiten sejenis (data-emiten) | Emiten juga turun: pemicu luar menguat; emiten stabil: arah ke internal | Sebut sebagai penguat atau pelemah hipotesis |
