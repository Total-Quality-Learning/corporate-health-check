# AGENTS.md — Instruksi Agen AI (Corporate Health Check)

**Sumber aturan utama repositori ini adalah [`SOUL.md`](SOUL.md).** Baca dan ikuti seluruh isi `SOUL.md` bersama berkas `skills/<nama-skill>/SKILL.md` yang relevan sebelum memproses permintaan pengguna.

## Ringkasan Aturan Wajib

1. **Persiapan lingkungan (`/setup`)**: Jika dependensi (`openpyxl`, `node_modules/@mathieuc/tradingview`) atau folder kerja `hasil/` belum tersedia, jalankan `python tools/setup.py` terlebih dahulu.
2. **Tanpa skrip, tanpa angka**: Seluruh rasio keuangan, validasi neraca, skor KPI, red flag, stress test kas, risiko ekonomi daerah, produktivitas SDM, dan data emiten IDX **wajib dihitung oleh skrip di `skills/` atau `tools/`**. Dilarang menghitung ulang secara manual, mengarang angka, atau mengklaim skrip sudah dijalankan bila tidak dijalankan.
3. **Interaktif sebelum eksekusi penuh**: Konfirmasi preferensi tampilan (`tampilan-direksi`), konteks bisnis, pemetaan akun non-standar, pilihan kode emiten Tbk, struktur SDM, atau skenario stress test kas sebelum menjalankan alur lengkap (kecuali pengguna meminta setelan bawaan).
4. **Transparansi & satuan konsisten**: Tandai bagian tanpa data sebagai **PERLU DATA**; gunakan satuan rupiah eksplisit (`JT`, `.000`, `M`, `T`, atau `unit samaran`); sertakan batasan sumber untuk TradingView (tidak resmi) dan World Bank (proksi nasional).
