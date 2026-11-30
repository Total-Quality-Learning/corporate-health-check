# CLAUDE.md — Instruksi Claude Code (Corporate Health Check)

**Sumber aturan utama repositori ini adalah [`SOUL.md`](SOUL.md).** Selalu baca `SOUL.md` dan `skills/<nama-skill>/SKILL.md` yang relevan sebelum menjalankan analisis.

## Perintah Cepat & Aturan Wajib

- **Persiapan pertama kali:** jalankan `/setup` (mengeksekusi `python tools/setup.py`) untuk memasang paket Python (`openpyxl` & ekstrak PDF), paket Node.js `@mathieuc/tradingview` untuk `data-emiten`, serta membuat folder kerja `hasil/` dan `dist/`.
- **Prinsip deterministik:** seluruh angka, rasio, status KPI, red flag, stress test kas, data emiten IDX, risiko makro, dan Rp/karyawan **wajib berasal dari skrip Python/Node di repositori ini**. Jangan menghitung manual, jangan mengarang angka, dan berhenti bila neraca tidak seimbang (`exit code 2`).
- **Dialog interaktif:** ikuti titik tanya wajib di `SOUL.md` (preferensi tampilan, konteks bisnis, pemetaan akun bebas, kurasi kode emiten, jumlah karyawan, dan konfirmasi skenario kas).
- **Format & keterbatasan:** gunakan satuan rupiah eksplisit (`JT`, `.000`, `M`, `T`, atau `unit samaran`), tandai pos kosong sebagai **PERLU DATA**, dan tutup keluaran analisis dengan footer `Disusun dengan TQ Board Insight | totalquality.co.id`.
