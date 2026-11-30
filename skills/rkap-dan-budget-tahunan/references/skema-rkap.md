# Skema Proyeksi RKAP & Target 12 Bulan

## Asumsi Deterministik 3 Skenario

| Parameter | Konservatif | Moderat (Utama) | Agresif |
|---|---:|---:|---:|
| Pertumbuhan pendapatan | `--tumbuh-konservatif` (bawaan `+3%`) | `--tumbuh-moderat` (bawaan `+10%`) | `--tumbuh-agresif` (bawaan `+18%`) |
| Perubahan margin kotor | `0` poin (tetap) | `+efisiensi_hpp_poin` (bawaan `+0.5` poin) | `+efisiensi_hpp_poin * 1.5` |
| Pertumbuhan beban usaha (opex) | tumbuh `50%` dari pertumbuhan omzet | tumbuh `70%` omzet dikurangi `--efisiensi-opex-pct` | tumbuh `85%` dari pertumbuhan omzet |
| Beban bunga | sama dengan basis historis | sama dengan basis historis | sama dengan basis historis |
| Estimasi tarif pajak | ETR historis (dibatasi `15% - 25%`, bawaan `22%`) | sama | sama |
| Konversi laba ke arus kas operasi | rasio historis (dibatasi `0.5x - 1.3x`, bawaan `0.9x`) | minimal `0.85x` | minimal `0.90x` |

## Pola Distribusi 12 Bulan (`--out-target-csv`)

- Bila input berasal dari `laporan.json` (data bulanan >= 12 bulan), skrip otomatis memakai **bobot musiman 12 bulan terakhir** dari pendapatan historis.
- Bila input berasal dari `rasio.json` (data tahunan), skrip memakai distribusi **merata 1/12 per bulan** dan mencantumkannya secara eksplisit di laporan.
- Kolom CSV keluaran (`bulan`, `pendapatan`, `laba_kotor`, `beban_usaha`, `ebitda`, `laba_bersih`, `arus_kas_operasi`) selaras dengan sheet `Target` pada `skills/laporan-analisa/templates/template-paket-data.xlsx`.
