# Sumber Data, Lisensi, dan Batasan

## Sumber

World Monitor (https://www.worldmonitor.app) adalah agregator data global. Angka yang dipakai skill ini berasal dari sumber asli berikut, yang dicantumkan di setiap baris keluaran:

| Indikator | Sumber asli | Masa berlaku di datamart |
|---|---|---|
| Inflasi, pertumbuhan PDB, neraca berjalan | IMF World Economic Outlook | 30 hari |
| Brent, kapas, tembaga, aluminium, gula, gandum | Bursa berjangka (ICE, COMEX, CBOT) | 6 jam |
| Harga BBM per negara | Data harga BBM yang dihimpun World Monitor | 7 hari |
| Lalu lintas dan risiko Selat Malaka | Data AIS kapal | 6 jam |
| Indeks Harga Pangan | FAO | 30 hari |

Simbol komoditas mengikuti daftar kurasi World Monitor. Jika simbol tidak tersedia, indikatornya ditandai **PERLU DATA**, tidak ditebak.

## Lisensi dan pemakaian

- Setiap pengguna memakai akun World Monitor miliknya sendiri (paket gratis: 5 panggilan data per hari). Lisensi akun gratis bersifat pribadi.
- Isi datamart global (`datamart/global_monitor.db`) hanya untuk pemakaian sendiri. Jangan menyebarkan, menjual, atau menyalinnya ke repo publik.
- Skill ini hanya membaca hasil tool MCP World Monitor dan tidak memuat kode World Monitor (berlisensi AGPL-3.0).
- World Monitor tidak terafiliasi dengan TQ. Nama World Monitor dipakai hanya untuk menyebut sumber data.

## Batasan

- Data makro IMF bersifat tahunan dan merupakan angka nasional, bukan angka daerah. Untuk angka daerah, gunakan skill kondisi-ekonomi-daerah.
- Perubahan harga dihitung dari data sebelumnya di datamart. Pada pengambilan pertama, perubahan memakai angka dari sumber (bila ada) atau ditandai sebagai Info.
- Kaitan ke laporan keuangan adalah hipotesis. Laporan keuangan menunjukkan gejala; penyebab pastinya butuh data operasional.
