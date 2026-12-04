---
name: setup
description: Perintah /setup untuk menyiapkan seluruh lingkungan Corporate Health Check dalam sekali jalan (dependensi Python/openpyxl, ekstrak PDF opsional, npm install untuk skill data-emiten TradingView, folder kerja hasil/ & dist/, serta verifikasi kesiapan semua skill dan Portal Web). Gunakan saat pengguna mengetik /setup atau baru selesai clone/install repo dan ingin memastikan semua skill langsung bisa dipakai.
---

# /setup: Persiapan Total Corporate Health Check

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
3. Node.js tidak wajib: bila belum ada, `data-emiten` otomatis memakai jalur Python. Jangan meminta pengguna memasang apa pun; hanya bila Python sendiri tidak ada, arahkan ke `Mulai-Windows.bat` atau `Mulai-Mac.command` (klik dua kali).
4. Setelah seluruh skill berstatus `SIAP`, beri tahu pengguna bahwa seluruh skill (termasuk `data-emiten` TradingView dan Portal Web `python tools/portal_peserta.py`) sudah siap langsung digunakan.
