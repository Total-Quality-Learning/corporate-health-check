# Referensi Ambang Pra-Audit Risiko Pajak & SP2DK (Indonesia)

Ambang di bawah ini merupakan **acuan pra-audit awal manajemen** (bukan aturan tarif resmi DJP; benchmark sektoral DJP bervariasi menurut KLU dan tahun pajak):

1. **Effective Tax Rate (ETR) vs Tarif PPh Badan Normal (`22%`)**:
   - Rumus: `Beban Pajak / Laba Sebelum Pajak * 100%`.
   - `Perlu perhatian` jika laba positif namun ETR `< 15%` (rawan ditanya dasar pengurangan/fasilitas) atau `> 30%` (indikasi koreksi fiskal positif tinggi / biaya tidak dapat dikurangkan).
2. **CTTOR (Corporate Tax to Turn Over Ratio)**:
   - Rumus: `Beban Pajak / Pendapatan Neto * 100%`.
   - `Perlu perhatian` jika omzet besar/tumbuh namun CTTOR `< 0.5%` (sering menjadi sinyal awal pemeriksaan rasio pajak terhadap omzet).
3. **Uji Batas Utang-Modal DER 4:1 (PMK 169/PMK.010/2015)**:
   - Untuk pembebanan biaya pinjaman secara fiskal, perbandingan utang terhadap modal maksimal `4 : 1`.
   - `Kritis` jika `DER > 4.0x` atau ekuitas `<= 0`; `Perlu perhatian` jika `DER > 3.0x`.
4. **Kewajaran Margin Kotor (GPM) Sektor (Acuan Kasar)**:
   - `manufaktur`: `>= 18%` | `perdagangan`: `>= 10%` | `jasa`: `>= 25%` | `umum`: `>= 15%`.
5. **Rekonsiliasi Omzet LK vs SPT Masa PPN (opsional `--omzet-spt-ppn`)**:
   - `Kritis` jika selisih absolut `> 5%`; `Perlu perhatian` jika selisih `2% - 5%`.
6. **Porsi Biaya Promosi & Hiburan (opsional `--biaya-promosi-hiburan`)**:
   - `Perlu perhatian` jika `> 2%` dari omzet (wajib daftar nominatif lengkap sesuai ketentuan PMK agar tidak dikoreksi fiskal).
