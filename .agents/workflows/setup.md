---
description: Jalankan /setup untuk memasang semua dependensi Python, PDF, Node.js (data-emiten), dan folder kerja Corporate Health Check dalam satu perintah.
---

# Workflow /setup

1. Jalankan perintah berikut dari root repositori:
   ```bash
   python tools/setup.py
   ```
2. Jika ingin sekaligus memverifikasi koneksi online TradingView dan World Bank:
   ```bash
   python tools/setup.py --uji-online
   ```
3. Periksa tabel status kesiapan 10 skill + Portal Web yang dicetak oleh `tools/setup.py` dan laporkan hasilnya ke pengguna.
