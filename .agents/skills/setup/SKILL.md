---
name: setup
description: Perintah /setup untuk menyiapkan seluruh lingkungan Corporate Health Check dalam sekali jalan (dependensi Python/openpyxl, ekstrak PDF opsional, npm install untuk skill data-emiten TradingView, folder kerja hasil/ & dist/, serta verifikasi kesiapan semua 10 skill dan Portal Web). Gunakan saat pengguna mengetik /setup atau baru selesai clone/install repo dan ingin memastikan semua skill langsung bisa dipakai.
---

# /setup — Persiapan Total Corporate Health Check

Gunakan prosedur ini ketika pengguna menjalankan `/setup` atau mengalami kendala dependensi/folder (mis. `data-emiten` belum bisa mengambil data TradingView atau `openpyxl`/PDF belum terpasang).

## Prosedur

1. Jalankan skrip deterministik dari root repositori:
   ```bash
   python tools/setup.py
   ```
   Opsi tambahan bila diminta pengguna:
   - Hanya periksa status tanpa install: `python tools/setup.py --cek`
   - Pasang ulang semua paket: `python tools/setup.py --paksa`
   - Sekaligus uji koneksi TradingView & World Bank: `python tools/setup.py --uji-online`
   - Sekaligus perbarui paket `dist/*.zip`: `python tools/setup.py --buat-zip`
2. Sajikan hasil tabel kesiapan dari skrip secara jujur (jangan menyatakan siap jika skrip melaporkan `BELUM SIAP`).
3. Jika ada prasyarat sistem yang belum ada (mis. Node.js < 20 atau belum terpasang), beri tahu tautan resmi `https://nodejs.org` dan instruksikan menjalankan `/setup` kembali setelah selesai.
4. Setelah seluruh 10 skill berstatus `SIAP`, beri tahu pengguna bahwa seluruh skill (termasuk `data-emiten` TradingView dan Portal Web `python tools/portal_peserta.py`) sudah siap langsung digunakan.
