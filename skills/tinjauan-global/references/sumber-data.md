# Sumber Data, Lisensi, dan Batasan

## Sumber utama (terbuka, tanpa akun, tanpa API key)

| Indikator | Sumber | Frekuensi | Masa berlaku di datamart |
|---|---|---|---|
| Inflasi, pertumbuhan PDB, neraca transaksi berjalan | World Bank, World Development Indicators (API) | Tahunan | 30 hari |
| Brent, kapas, tembaga, aluminium, gula, gandum | World Bank, Commodity Price Data (Pink Sheet) | Bulanan | 7 hari |
| Indeks Harga Pangan | FAO Food Price Index | Bulanan | 7 hari |
| Lalu lintas Selat Malaka | IMF PortWatch (data AIS kapal) | Harian | 1 hari |

Skill membawa **snapshot bawaan** (`references/snapshot-global.json`) berisi angka terakhir dari sumber di atas, sehingga langsung jalan walau tanpa internet. Bila internet tersedia dan data sudah lewat masa berlaku, skrip memperbaruinya otomatis. Pengelola repo memperbarui snapshot dengan `python scripts/sumber_terbuka.py --tulis-snapshot`.

Satuan komoditas mengikuti Pink Sheet (USD/barel, USD/kg, USD/ton). Lalu lintas Selat Malaka adalah rata-rata 7 hari terakhir, dan perubahannya dibanding rata-rata 7 hari sebelumnya.

## Sumber tambahan (opsional): World Monitor

Bila World Monitor sudah tersambung sebagai MCP (lihat `hubungkan-mcp.md`), skill bisa menambah harga BBM per negara dan tingkat risiko Selat Malaka. Tanpa itu, kedua indikator ditandai **PERLU DATA**. World Monitor memakai harga kontrak berjangka dengan satuan berbeda (misalnya sen USD/lb), sehingga perubahan hanya dibandingkan dengan data dari sumber yang sama.

## Lisensi dan pemakaian

- Data World Bank (WDI dan Pink Sheet) berlisensi CC BY 4.0: boleh dipakai dan dibagikan dengan menyebut sumber.
- FAO Food Price Index dan IMF PortWatch dipakai dengan menyebut sumber sesuai ketentuan masing-masing.
- Setiap keluaran mencantumkan sumber dan periode tiap angka.
- World Monitor (opsional) memakai akun milik pengguna sendiri dengan lisensi pribadi. Data dari World Monitor tidak dimasukkan ke snapshot bawaan.
- Skill ini tidak memuat kode World Monitor (berlisensi AGPL-3.0). World Bank, FAO, IMF, dan World Monitor tidak terafiliasi dengan TQ.

## Batasan

- Data makro bersifat tahunan dan nasional, bukan angka daerah. Untuk angka daerah, gunakan skill kondisi-ekonomi-daerah.
- Harga komoditas Pink Sheet adalah rata-rata bulanan, bukan harga hari ini.
- Kaitan ke laporan keuangan adalah hipotesis. Laporan keuangan menunjukkan gejala; penyebab pastinya butuh data operasional.
