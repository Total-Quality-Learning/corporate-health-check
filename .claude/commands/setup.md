---
description: Jalankan persiapan satu perintah (/setup) untuk memasang semua dependensi Python, paket PDF, Node.js data-emiten (TradingView), dan folder kerja agar seluruh 10 skill Corporate Health Check langsung siap pakai.
---

# /setup — Persiapan Total Corporate Health Check

Jalankan skrip persiapan otomatis repositori dari root proyek agar seluruh 10 skill (termasuk `data-emiten` TradingView, ekstrak PDF, Excel, dan Portal Web Peserta) langsung bisa dipakai tanpa error folder atau dependensi yang belum terpasang.

## Langkah eksekusi wajib

1. Jalankan perintah berikut di terminal dari root repo:
   ```bash
   python tools/setup.py
   ```
   *(Jika pengguna meminta sekaligus cek koneksi internet TradingView & World Bank, jalankan `python tools/setup.py --uji-online`. Jika hanya ingin memeriksa status tanpa memasang paket, jalankan `python tools/setup.py --cek`.)*
2. Baca keluaran tabel kesiapan dari `tools/setup.py` secara verbatim — jangan mengklaim skill sudah siap bila statusnya `BELUM SIAP`.
3. Laporkan ringkasan status kepada pengguna:
   - Python & `openpyxl` + modul ekstrak PDF (`pypdf` / `pdfplumber` / `fitz`)
   - Node.js & `@mathieuc/tradingview` (`skills/data-emiten/scripts/node_modules`)
   - Folder kerja (`hasil/`, `dist/`)
   - Tabel status 10 skill + Portal Web
4. Bila semua status `SIAP`, tawarkan langkah awal (mis. jalankan Portal Web `python tools/portal_peserta.py`, analisis data contoh, atau ambil data emiten IDX). Bila ada yang `BELUM SIAP` (mis. Node.js belum terpasang), tampilkan pesan perbaikan persis dari skrip.
