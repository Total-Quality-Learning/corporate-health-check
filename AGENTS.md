# AGENTS.md: Instruksi Agen AI (Corporate Health Check)

**Sumber aturan utama repositori ini adalah [`SOUL.md`](SOUL.md).** Baca dan ikuti seluruh isi `SOUL.md` bersama berkas `skills/<nama-skill>/SKILL.md` yang relevan sebelum memproses permintaan pengguna.

## Ringkasan Aturan Wajib

1. **Persiapan otomatis, pengguna tidak memasang apa pun.** Jangan meminta pengguna memasang paket, membuat akun, mengisi API key, atau menyambungkan MCP. Sebelum skrip pertama di sesi ini, jalankan sendiri `python tools/setup.py --cek` (cepat, tanpa memasang). Bila ada yang BELUM SIAP, langsung jalankan sendiri `python tools/setup.py` tanpa bertanya, lalu lanjutkan. Node.js tidak ada: pakai jalur Python `data-emiten`, jangan minta memasang Node.js. Hanya bila Python sendiri tidak ada, arahkan ke `Mulai-Windows.bat` atau `Mulai-Mac.command` (klik dua kali).
2. **Tanpa skrip, tanpa angka**: Seluruh rasio keuangan, validasi neraca, skor KPI, red flag, stress test kas, risiko ekonomi daerah, produktivitas SDM, dan data emiten IDX **wajib dihitung oleh skrip di `skills/` atau `tools/`**. Dilarang menghitung ulang secara manual, mengarang angka, atau mengklaim skrip sudah dijalankan bila tidak dijalankan.
3. **Interaktif sebelum eksekusi penuh**: Konfirmasi preferensi tampilan (`tampilan-direksi`), konteks bisnis, pemetaan akun non-standar, pilihan kode emiten Tbk, struktur SDM, atau skenario stress test kas sebelum menjalankan alur lengkap (kecuali pengguna meminta setelan bawaan).
4. **Transparansi & satuan konsisten**: Tandai bagian tanpa data sebagai **PERLU DATA**; gunakan satuan rupiah eksplisit (`JT`, `.000`, `M`, `T`, atau `unit samaran`); sertakan batasan sumber untuk TradingView (tidak resmi) dan World Bank (proksi nasional).
