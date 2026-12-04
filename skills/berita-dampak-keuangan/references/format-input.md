# Format analisa pihak eksternal (`--input`)

Untuk riset sekuritas, laporan asosiasi industri, kliping, atau ringkasan rapat dengan bank. Boleh CSV atau JSON.

## CSV

```
judul,sumber,tanggal,url,ringkasan,jenis
Harga gandum dunia naik 12% karena gagal panen,Riset Sekuritas X,2026-11-20,,Kenaikan diperkirakan menekan margin produsen mi dan roti,analisa eksternal
```

## JSON

```json
[
  {"judul": "Harga gandum dunia naik 12% karena gagal panen", "sumber": "Riset Sekuritas X",
   "tanggal": "2026-11-20", "url": "", "ringkasan": "Kenaikan menekan margin produsen mi dan roti",
   "jenis": "analisa eksternal"}
]
```

- Wajib: `judul`. Lainnya boleh kosong.
- `tanggal` format `YYYY-MM-DD`. Isian `--input` tidak dibuang oleh batas `--hari`.
- Tulis inti analisa di `ringkasan`: skrip membaca judul dan ringkasan untuk menentukan pemicu.

## Pemicu dan metrik yang dicocokkan

| Pemicu | Metrik perusahaan |
|---|---|
| Harga bahan baku & komoditas | margin kotor, DIO |
| Kurs rupiah | margin kotor, DER, margin bersih |
| Suku bunga & kredit | interest coverage, net debt/EBITDA, DER |
| Upah minimum & tenaga kerja | rasio beban usaha, margin EBITDA, margin operasi |
| Daya beli & permintaan | pertumbuhan pendapatan, DSO, DIO, perputaran aset |
| Inflasi | margin kotor, rasio beban usaha |
| BBM, listrik & logistik | margin kotor, rasio beban usaha |
| Regulasi & pajak | tarif pajak efektif, margin bersih, margin kotor |
| Persaingan & impor murah | pertumbuhan pendapatan, margin kotor |

Kaitan **kuat**: metrik bermasalah cocok, minimal 3 berita, minimal 2 menyebut tekanan (naik, melemah, anjlok, dan sejenisnya). **Sedang**: metrik cocok tetapi berita lebih sedikit. **Belum terlihat di angka**: ada berita, metrik terkait belum memburuk.
