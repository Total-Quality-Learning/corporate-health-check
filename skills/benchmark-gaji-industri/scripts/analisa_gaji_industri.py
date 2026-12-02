#!/usr/bin/env python3
"""Analisa benchmark biaya gaji perusahaan terhadap industri sejenis via Datamart + Fallback API.

Alur kerja deterministik:
1. Muat angka keuangan dari rasio.json / laporan.json (opsional, atau angka pendapatan manual)
   serta data biaya gaji & karyawan (CSV departemen atau argumen CLI).
2. Cari benchmark industri sejenis di Datamart lokal (SQLite).
3. Jika datamart tidak menemukan kecocokan memadai, panggil API fallback secara otomatis
   (Custom Salary API -> BPS WebAPI -> Proksi Emiten IDX) dan opsional simpan ke datamart.
4. Hitung posisi rasio gaji/pendapatan, gaji/laba kotor, gaji/karyawan/bulan (disesuaikan wilayah),
   produktivitas pendapatan/karyawan, selisih rupiah tahunan/bulanan, serta komparasi per departemen.

Pemakaian:
    python scripts/analisa_gaji_industri.py --industri "manufaktur garmen" --wilayah "Jawa Barat" \
        --rasio rasio.json --input sdm-departemen.csv --out-md benchmark-gaji.md --out-json benchmark-gaji.json
    python scripts/analisa_gaji_industri.py --industri "klinik gigi" --wilayah "DKI Jakarta" \
        --rasio rasio.json --karyawan 45 --biaya-gaji-tahunan 6200 --api-url https://api.contoh.id/gaji
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import datamart_gaji  # noqa: E402

KATEGORI_VALID = ("produksi", "penjualan", "gudang_logistik", "keuangan_adm", "umum_it_hr", "manajemen", "umum")


def _idn(x: float | None, d: int = 1) -> str:
    if x is None:
        return "-"
    s = f"{abs(x):,.{d}f}".replace(",", "#").replace(".", ",").replace("#", ".")
    return f"-{s}" if x < 0 else s


def _parse_angka(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "")
    if not s or s.lower() in ("-", "--", "n/a", "na", "null"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        x = float(s)
        return -x if neg else x
    except ValueError:
        return None


def _parse_uang_fmt(teks: str | None) -> float | None:
    if not teks or teks == "-":
        return None
    s = teks.strip()
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.lstrip("+-").strip("()").strip()
    s = re.sub(r"^rp\.?\s*", "", s, flags=re.IGNORECASE)
    faktor = 1.0
    if s.endswith(" T"):
        faktor, s = 1_000_000.0, s[:-2].strip()
    elif s.endswith(" M"):
        faktor, s = 1_000.0, s[:-2].strip()
    elif s.endswith(" JT"):
        faktor, s = 1.0, s[:-3].strip()
    elif s.endswith(" u"):
        faktor, s = 1.0, s[:-2].strip()
    try:
        val: float | None = float(s.replace(".", "").replace(",", "."))
    except ValueError:
        val = _parse_angka(s)
    return ((-val if neg else val) * faktor) if val is not None else None


def _skala_ke_juta(satuan: str) -> float:
    s = (satuan or "").lower()
    if "samaran" in s:
        return 1.0
    if s.startswith("ribu"):
        return 0.001
    if s.startswith("miliar"):
        return 1_000.0
    if "juta" in s:
        return 1.0
    return 1e-6


def fmt_uang_juta(val_juta: float | None, samaran: bool = False) -> str:
    if val_juta is None:
        return "PERLU DATA"
    tanda = "-" if val_juta < 0 else ""
    a = abs(val_juta)
    if samaran:
        return f"{tanda}{_idn(a, 1)} u"
    if a >= 1_000_000:
        return f"{tanda}Rp{_idn(a / 1_000_000, 2)} T"
    if a >= 1_000:
        return f"{tanda}Rp{_idn(a / 1_000, 2)} M"
    if a >= 1:
        return f"{tanda}Rp{_idn(a, 1)} JT"
    ribu = round(a * 1_000)
    return f"{tanda}Rp{_idn(ribu, 0)}.000" if ribu > 0 else "Rp0"


def _tebak_kategori(nama: str) -> str:
    s = nama.lower()
    if any(k in s for k in ("produksi", "pabrik", "manufaktur", "qc", "teknik", "operasi", "engineering", "medis", "dokter")):
        return "produksi"
    if any(k in s for k in ("jual", "sales", "marketing", "pemasaran", "komersial", "bisnis")):
        return "penjualan"
    if any(k in s for k in ("gudang", "logistik", "warehouse", "supply", "pengadaan", "purchasing", "distribusi")):
        return "gudang_logistik"
    if any(k in s for k in ("keuangan", "finance", "akuntansi", "accounting", "pajak", "audit")):
        return "keuangan_adm"
    if any(k in s for k in ("hr", "sdm", "umum", "ga", "it", "legal", "admin")):
        return "umum_it_hr"
    if any(k in s for k in ("direksi", "manajemen", "management", "korporat")):
        return "manajemen"
    return "umum"


def muat_keuangan_opsional(
    path: Path | None,
    perusahaan_cli: str | None = None,
    pendapatan_cli: float | None = None,
    laba_kotor_cli: float | None = None,
    beban_usaha_cli: float | None = None,
    satuan_cli: str = "juta",
) -> dict[str, Any]:
    """Muat basis keuangan dari rasio.json / laporan.json atau parameter CLI."""
    skala_cli = _skala_ke_juta(satuan_cli)
    if path is None:
        return {
            "perusahaan": perusahaan_cli or "Perusahaan",
            "periode": "Periode berjalan",
            "samaran": False,
            "sumber_keuangan": "Input CLI / Manual" if pendapatan_cli is not None else "Tidak disediakan",
            "pendapatan_juta": (pendapatan_cli * skala_cli) if pendapatan_cli is not None else None,
            "laba_kotor_juta": (laba_kotor_cli * skala_cli) if laba_kotor_cli is not None else None,
            "beban_usaha_juta": (beban_usaha_cli * skala_cli) if beban_usaha_cli is not None else None,
            "laba_bersih_juta": None,
            "pendapatan_lalu_juta": None,
        }

    if not path.exists():
        raise FileNotFoundError(f"Berkas keuangan tidak ditemukan: {path}")
    r = json.loads(path.read_text(encoding="utf-8-sig"))

    # Jalur B: laporan.json (bulanan/YTD)
    if "kpi" in r and "rasio" not in r:
        meta = r.get("meta", {})
        samaran = bool(meta.get("samaran"))
        pid = "ytd" if "ytd" in r.get("kpi", {}) else "month"
        lr_rows = {row["nama"]: row for row in r.get("pos", {}).get(pid, {}).get("yoy", {}).get("lr", [])}

        def lr_val(nama: str, field: str = "cur") -> float | None:
            return _parse_uang_fmt((lr_rows.get(nama) or {}).get(field))

        b_jual = abs(lr_val("Beban penjualan & distribusi", "cur") or 0.0)
        b_umum = abs(lr_val("Beban umum & administrasi", "cur") or 0.0)
        b_peny = abs(lr_val("Penyusutan (di luar HPP)", "cur") or 0.0)
        beban_usaha = (b_jual + b_umum + b_peny) if (b_jual or b_umum) else None

        # Deteksi jumlah bulan YTD untuk penyetaraan tahunan jika periode < 12 bulan
        bulan_ytd = 12
        per_short = str(r.get("periode", {}).get(pid, {}).get("short") or meta.get("bulan_aktif", ""))
        m_ytd = re.search(r"(\d+)\s*bln", per_short.lower())
        if m_ytd:
            bulan_ytd = max(1, min(12, int(m_ytd.group(1))))
        elif pid == "month":
            bulan_ytd = 1
        faktor_tahunan = 12.0 / bulan_ytd if bulan_ytd < 12 else 1.0

        def _ann(v: float | None) -> float | None:
            return (v * faktor_tahunan) if v is not None else None

        return {
            "perusahaan": perusahaan_cli or meta.get("perusahaan", "Perusahaan"),
            "periode": per_short or "Periode aktif",
            "samaran": samaran,
            "sumber_keuangan": path.name + (f" (disetahunkan dari {bulan_ytd} bulan)" if bulan_ytd < 12 else ""),
            "pendapatan_juta": _ann(lr_val("Pendapatan neto", "cur")),
            "laba_kotor_juta": _ann(lr_val("Laba kotor", "cur")),
            "beban_usaha_juta": _ann(beban_usaha),
            "laba_bersih_juta": _ann(lr_val("Laba bersih", "cur")),
            "pendapatan_lalu_juta": _ann(lr_val("Pendapatan neto", "comp")),
        }

    # Jalur A: rasio.json (tahunan)
    meta = r.get("meta", {})
    per = meta.get("periode", [])
    p = per[-1] if per else "Periode kini"
    p_lalu = per[-2] if len(per) > 1 else None
    sat = meta.get("satuan", "juta")
    samaran = "samaran" in sat.lower()
    skala = _skala_ke_juta(sat)
    pos = r.get("pos_utama", {})

    def pos_v(k: str, pr: str | None) -> float | None:
        if not pr:
            return None
        v = pos.get(k, {}).get("nilai", {}).get(pr)
        return (float(v) * skala) if v is not None else None

    return {
        "perusahaan": perusahaan_cli or meta.get("perusahaan", "Perusahaan"),
        "periode": p,
        "samaran": samaran,
        "sumber_keuangan": path.name,
        "pendapatan_juta": pos_v("pendapatan", p),
        "laba_kotor_juta": pos_v("laba_kotor", p),
        "beban_usaha_juta": pos_v("beban_usaha", p),
        "laba_bersih_juta": pos_v("laba_bersih", p),
        "pendapatan_lalu_juta": pos_v("pendapatan", p_lalu),
    }


def muat_gaji_perusahaan(
    input_path: Path | None,
    karyawan_cli: int | None,
    biaya_tahunan_cli: float | None,
    biaya_bulanan_cli: float | None,
    satuan_gaji: str,
) -> dict[str, Any]:
    """Baca total karyawan, biaya gaji tahunan/bulanan, dan rincian per departemen."""
    skala = _skala_ke_juta(satuan_gaji)
    depts: list[dict[str, Any]] = []

    if input_path:
        if not input_path.exists():
            raise FileNotFoundError(f"Berkas SDM/gaji tidak ditemukan: {input_path}")
        if input_path.suffix.lower() == ".json":
            raw = json.loads(input_path.read_text(encoding="utf-8-sig"))
            rows = raw.get("departemen", raw if isinstance(raw, list) else [])
            for row in rows:
                nama = str(row.get("departemen") or "").strip()
                if not nama:
                    continue
                kat = (row.get("kategori_fungsi") or "").strip().lower() or _tebak_kategori(nama)
                bsdm = _parse_angka(row.get("biaya_sdm_tahunan"))
                depts.append({
                    "departemen": nama,
                    "kategori": kat if kat in KATEGORI_VALID else _tebak_kategori(nama),
                    "karyawan_kini": _parse_angka(row.get("karyawan_kini")),
                    "biaya_sdm_juta": (bsdm * skala) if bsdm is not None else None,
                })
        else:
            teks = input_path.read_text(encoding="utf-8-sig")
            delim = ";" if teks.count(";") > teks.count(",") else ","
            rows = list(csv.reader(teks.splitlines(), delimiter=delim))
            if not rows:
                raise ValueError("CSV SDM/gaji kosong.")
            head = [c.strip().lower() for c in rows[0]]
            idx = {k: i for i, k in enumerate(head)}
            if "departemen" not in idx or "karyawan_kini" not in idx:
                raise ValueError("CSV SDM/gaji wajib memiliki kolom 'departemen' dan 'karyawan_kini'.")
            for r in rows[1:]:
                if not r or idx["departemen"] >= len(r) or not r[idx["departemen"]].strip():
                    continue
                nama = r[idx["departemen"]].strip()

                def col(k: str) -> str:
                    return r[idx[k]].strip() if k in idx and idx[k] < len(r) else ""

                kat = col("kategori_fungsi").lower() or _tebak_kategori(nama)
                bsdm = _parse_angka(col("biaya_sdm_tahunan"))
                depts.append({
                    "departemen": nama,
                    "kategori": kat if kat in KATEGORI_VALID else _tebak_kategori(nama),
                    "karyawan_kini": _parse_angka(col("karyawan_kini")),
                    "biaya_sdm_juta": (bsdm * skala) if bsdm is not None else None,
                })

    tot_karyawan = sum(d["karyawan_kini"] for d in depts if d["karyawan_kini"] is not None) if depts else None
    if karyawan_cli is not None:
        tot_karyawan = float(karyawan_cli)

    tot_gaji_juta: float | None = None
    if depts and all(d["biaya_sdm_juta"] is not None for d in depts):
        tot_gaji_juta = sum(d["biaya_sdm_juta"] for d in depts)
    elif depts and any(d["biaya_sdm_juta"] is not None for d in depts):
        tot_gaji_juta = sum(d["biaya_sdm_juta"] for d in depts if d["biaya_sdm_juta"] is not None)

    if biaya_tahunan_cli is not None:
        tot_gaji_juta = float(biaya_tahunan_cli) * skala
    elif biaya_bulanan_cli is not None:
        tot_gaji_juta = float(biaya_bulanan_cli) * skala * 12.0

    return {
        "total_karyawan": tot_karyawan,
        "biaya_gaji_tahunan_juta": tot_gaji_juta,
        "biaya_gaji_bulanan_juta": (tot_gaji_juta / 12.0) if tot_gaji_juta is not None else None,
        "departemen": depts,
    }


def _klasifikasi_rentang(nilai: float | None, low: float | None, med: float | None, high: float | None, lebih_tinggi_lebih_berat: bool = True) -> dict[str, Any]:
    if nilai is None or med is None:
        return {"posisi": "PERLU DATA", "status": "Perlu data", "selisih_median": None}
    sel_med = nilai - med
    if high is not None and nilai > high:
        return {
            "posisi": "Di atas batas atas industri",
            "status": "Kritis" if lebih_tinggi_lebih_berat else "Aman",
            "selisih_median": round(sel_med, 2),
        }
    if low is not None and nilai < low:
        return {
            "posisi": "Di bawah batas bawah industri",
            "status": "Perlu perhatian",
            "selisih_median": round(sel_med, 2),
        }
    if lebih_tinggi_lebih_berat and nilai > med * 1.10:
        return {"posisi": "Di atas median (masih dalam rentang)", "status": "Perlu perhatian", "selisih_median": round(sel_med, 2)}
    return {"posisi": "Dalam rentang wajar industri", "status": "Aman", "selisih_median": round(sel_med, 2)}


def hitung_perbandingan(fin: dict[str, Any], gaji: dict[str, Any], cari_res: dict[str, Any]) -> dict[str, Any]:
    """Bandingkan metrik biaya gaji perusahaan terhadap benchmark datamart/API secara deterministik."""
    pend = fin.get("pendapatan_juta")
    gk = fin.get("laba_kotor_juta")
    opex = fin.get("beban_usaha_juta")
    nk = gaji.get("total_karyawan")
    tot_gaji = gaji.get("biaya_gaji_tahunan_juta")

    porsi_pend = (tot_gaji / pend * 100.0) if (tot_gaji is not None and pend and pend > 0) else None
    porsi_gk = (tot_gaji / gk * 100.0) if (tot_gaji is not None and gk and gk > 0) else None
    porsi_opex = (tot_gaji / opex * 100.0) if (tot_gaji is not None and opex and opex > 0) else None
    gaji_org_thn = (tot_gaji / nk) if (tot_gaji is not None and nk and nk > 0) else None
    gaji_org_bln = (gaji_org_thn / 12.0) if gaji_org_thn is not None else None
    rev_org_thn = (pend / nk) if (pend is not None and nk and nk > 0) else None
    multiplier = (pend / tot_gaji) if (pend is not None and tot_gaji and tot_gaji > 0) else None

    aktual = {
        "biaya_gaji_tahunan_juta": round(tot_gaji, 3) if tot_gaji is not None else None,
        "biaya_gaji_bulanan_juta": round(tot_gaji / 12.0, 3) if tot_gaji is not None else None,
        "total_karyawan": nk,
        "porsi_gaji_pendapatan_pct": round(porsi_pend, 2) if porsi_pend is not None else None,
        "porsi_gaji_laba_kotor_pct": round(porsi_gk, 2) if porsi_gk is not None else None,
        "porsi_gaji_beban_usaha_pct": round(porsi_opex, 2) if porsi_opex is not None else None,
        "gaji_per_karyawan_tahun_juta": round(gaji_org_thn, 2) if gaji_org_thn is not None else None,
        "gaji_per_karyawan_bulan_juta": round(gaji_org_bln, 2) if gaji_org_bln is not None else None,
        "pendapatan_per_karyawan_tahun_juta": round(rev_org_thn, 2) if rev_org_thn is not None else None,
        "pengganda_pendapatan_gaji": round(multiplier, 2) if multiplier is not None else None,
    }

    bench = cari_res.get("benchmark") if cari_res.get("cocok") else None
    if not bench:
        return {
            "aktual": aktual,
            "benchmark_tersedia": False,
            "status_keseluruhan": "Perlu data",
            "indikator": [],
            "dampak_rupiah": {},
            "perbandingan_departemen": [],
            "rekomendasi": [
                "Data benchmark untuk industri yang diminta belum tersedia di datamart maupun API eksternal.",
                "Tambahkan data benchmark ke datamart melalui CSV/Excel (`datamart_gaji.py impor`), CLI (`datamart_gaji.py tambah`), atau hubungkan REST API (`--api-url` / `SALARY_API_URL`).",
            ],
        }

    # Evaluasi indikator utama
    ev_porsi = _klasifikasi_rentang(
        porsi_pend,
        bench.get("porsi_gaji_pendapatan_min"),
        bench.get("porsi_gaji_pendapatan_median"),
        bench.get("porsi_gaji_pendapatan_max"),
        lebih_tinggi_lebih_berat=True,
    )
    ev_gaji_bln = _klasifikasi_rentang(
        gaji_org_bln,
        bench.get("gaji_per_karyawan_bulan_min_jt_adj"),
        bench.get("gaji_per_karyawan_bulan_median_jt_adj"),
        bench.get("gaji_per_karyawan_bulan_max_jt_adj"),
        lebih_tinggi_lebih_berat=True,
    )

    p_gk_med = bench.get("porsi_gaji_laba_kotor_median")
    ev_gk = _klasifikasi_rentang(
        porsi_gk,
        (p_gk_med * 0.75) if p_gk_med else None,
        p_gk_med,
        (p_gk_med * 1.25) if p_gk_med else None,
        lebih_tinggi_lebih_berat=True,
    )

    rev_emp_med = bench.get("pendapatan_per_karyawan_tahun_median_jt")
    if rev_org_thn is not None and rev_emp_med:
        rasio_rev = rev_org_thn / rev_emp_med
        ev_rev = {
            "posisi": "Di atas median industri" if rasio_rev >= 1.0 else ("Sedikit di bawah median" if rasio_rev >= 0.80 else "Jauh di bawah median industri"),
            "status": "Aman" if rasio_rev >= 0.90 else ("Perlu perhatian" if rasio_rev >= 0.75 else "Kritis"),
            "selisih_median": round(rev_org_thn - rev_emp_med, 2),
        }
    else:
        ev_rev = {"posisi": "PERLU DATA", "status": "Perlu data", "selisih_median": None}

    indikator = [
        {
            "kode": "porsi_gaji_pendapatan",
            "label": "Biaya gaji / Pendapatan (%)",
            "satuan": "%",
            "aktual": aktual["porsi_gaji_pendapatan_pct"],
            "min": bench.get("porsi_gaji_pendapatan_min"),
            "median": bench.get("porsi_gaji_pendapatan_median"),
            "max": bench.get("porsi_gaji_pendapatan_max"),
            **ev_porsi,
            "keterangan_operasional": (
                "Beban gaji menyerap porsi omzet di atas batas atas industri sejenis; cek utilisasi, lembur, dan struktur organisasi."
                if ev_porsi["status"] == "Kritis"
                else (
                    "Porsi gaji terhadap omzet masih terkendali terhadap acuan industri."
                    if ev_porsi["status"] == "Aman"
                    else "Pantau keseimbangan antara kompensasi dan pertumbuhan pendapatan."
                )
            ),
        },
        {
            "kode": "porsi_gaji_laba_kotor",
            "label": "Biaya gaji / Laba kotor (%)",
            "satuan": "%",
            "aktual": aktual["porsi_gaji_laba_kotor_pct"],
            "min": round(p_gk_med * 0.75, 1) if p_gk_med else None,
            "median": p_gk_med,
            "max": round(p_gk_med * 1.25, 1) if p_gk_med else None,
            **ev_gk,
            "keterangan_operasional": "Mengukur seberapa besar margin kotor yang habis untuk menutup total beban gaji.",
        },
        {
            "kode": "gaji_per_karyawan_bulan",
            "label": "Biaya gaji / karyawan / bulan (JT)",
            "satuan": "JT/bln",
            "aktual": aktual["gaji_per_karyawan_bulan_juta"],
            "min": bench.get("gaji_per_karyawan_bulan_min_jt_adj"),
            "median": bench.get("gaji_per_karyawan_bulan_median_jt_adj"),
            "max": bench.get("gaji_per_karyawan_bulan_max_jt_adj"),
            **ev_gaji_bln,
            "keterangan_operasional": (
                f"Acuan disesuaikan wilayah {bench.get('nama_wilayah_diterapkan')} (faktor {bench.get('faktor_penyesuaian_wilayah', 1.0)}x)."
                if bench.get("disesuaikan_wilayah")
                else f"Acuan wilayah {bench.get('nama_wilayah_diterapkan', 'Nasional')}."
            ),
        },
        {
            "kode": "pendapatan_per_karyawan_tahun",
            "label": "Pendapatan / karyawan / tahun (JT)",
            "satuan": "JT/thn",
            "aktual": aktual["pendapatan_per_karyawan_tahun_juta"],
            "min": None,
            "median": rev_emp_med,
            "max": None,
            **ev_rev,
            "keterangan_operasional": "Produktivitas omzet per orang; tinggi berarti struktur gaji lebih tahan terhadap kenaikan UMP.",
        },
    ]

    # Hitung dampak rupiah (gap tahunan & bulanan)
    dampak: dict[str, Any] = {}
    if tot_gaji is not None and pend and bench.get("porsi_gaji_pendapatan_median") is not None:
        gaji_target_med = pend * (bench["porsi_gaji_pendapatan_median"] / 100.0)
        gap_med = tot_gaji - gaji_target_med
        dampak["biaya_gaji_acuan_median_tahunan_juta"] = round(gaji_target_med, 2)
        dampak["selisih_vs_median_tahunan_juta"] = round(gap_med, 2)
        dampak["selisih_vs_median_bulanan_juta"] = round(gap_med / 12.0, 2)
        if bench.get("porsi_gaji_pendapatan_max") is not None:
            gaji_batas_atas = pend * (bench["porsi_gaji_pendapatan_max"] / 100.0)
            dampak["selisih_vs_batas_atas_tahunan_juta"] = round(tot_gaji - gaji_batas_atas, 2)

    if tot_gaji is not None and nk and bench.get("gaji_per_karyawan_bulan_median_jt_adj") is not None:
        gaji_hc_med = nk * bench["gaji_per_karyawan_bulan_median_jt_adj"] * 12.0
        dampak["biaya_gaji_acuan_headcount_tahunan_juta"] = round(gaji_hc_med, 2)
        dampak["selisih_vs_headcount_median_tahunan_juta"] = round(tot_gaji - gaji_hc_med, 2)

    # Perbandingan per departemen
    bench_dept_map = {d["kategori_fungsi"]: d for d in (cari_res.get("departemen") or [])}
    perb_dept: list[dict[str, Any]] = []
    for d in gaji.get("departemen") or []:
        kat = d["kategori"]
        bd = bench_dept_map.get(kat)
        n_d = d.get("karyawan_kini")
        b_d = d.get("biaya_sdm_juta")
        gaji_bln_d = (b_d / 12.0 / n_d) if (b_d is not None and n_d and n_d > 0) else None
        porsi_hc_d = (n_d / nk * 100.0) if (n_d is not None and nk and nk > 0) else None
        ev_d = _klasifikasi_rentang(
            gaji_bln_d,
            bd.get("gaji_bulanan_min_jt_adj") if bd else None,
            bd.get("gaji_bulanan_median_jt_adj") if bd else None,
            bd.get("gaji_bulanan_max_jt_adj") if bd else None,
            lebih_tinggi_lebih_berat=True,
        )
        perb_dept.append({
            "departemen": d["departemen"],
            "kategori_fungsi": kat,
            "karyawan": n_d,
            "porsi_headcount_pct": round(porsi_hc_d, 1) if porsi_hc_d is not None else None,
            "porsi_headcount_industri_pct": bd.get("porsi_headcount_median_pct") if bd else None,
            "gaji_aktual_bulan_jt": round(gaji_bln_d, 2) if gaji_bln_d is not None else None,
            "gaji_industri_min_jt": bd.get("gaji_bulanan_min_jt_adj") if bd else None,
            "gaji_industri_median_jt": bd.get("gaji_bulanan_median_jt_adj") if bd else None,
            "gaji_industri_max_jt": bd.get("gaji_bulanan_max_jt_adj") if bd else None,
            "status": ev_d["status"],
            "posisi": ev_d["posisi"],
        })

    # Tentukan status keseluruhan
    status_valid = [i["status"] for i in indikator if i["status"] != "Perlu data"]
    if not status_valid:
        status_all = "Perlu data"
    elif "Kritis" in status_valid:
        status_all = "Kritis"
    elif "Perlu perhatian" in status_valid:
        status_all = "Perlu perhatian"
    else:
        status_all = "Aman"

    rekomendasi: list[str] = []
    if ev_porsi["status"] == "Kritis":
        rekomendasi.append(
            "Rasio biaya gaji terhadap pendapatan melampaui batas atas industri sejenis: terapkan moratorium penambahan staf tetap non-inti dan tinjau jam lembur."
        )
    elif ev_porsi["posisi"] == "Di bawah batas bawah industri":
        rekomendasi.append(
            "Porsi biaya gaji terhadap pendapatan di bawah batas bawah industri: pastikan tidak ada beban tenaga kerja/outsourcing/subkontrak yang belum masuk pos biaya SDM agar perbandingan setara."
        )
    if ev_gaji_bln["posisi"] == "Di bawah batas bawah industri":
        rekomendasi.append(
            "Biaya gaji per karyawan berada di bawah batas bawah industri: evaluasi risiko turnover talenta kunci dan pastikan kepatuhan UMP/UMK setempat."
        )
    if ev_gaji_bln["status"] == "Kritis" and ev_rev["status"] != "Aman":
        rekomendasi.append(
            "Rata-rata biaya SDM/orang di atas batas atas industri sementara produktivitas omzet/orang tertinggal: kaitkan komponen variabel/insentif ke output dan kas tertagih."
        )
    if ev_rev["status"] == "Aman" and ev_porsi["status"] == "Aman":
        rekomendasi.append(
            "Struktur biaya gaji kompetitif terhadap industri sejenis: pertahankan rasio gaji/omzet pada RKAP berikutnya dan siapkan cadangan penyesuaian UMP tahunan."
        )
    if not rekomendasi:
        rekomendasi.append(
            "Lengkapi rincian biaya gaji per departemen dan bandingkan secara berkala terhadap pembaruan datamart industri."
        )

    return {
        "aktual": aktual,
        "benchmark_tersedia": True,
        "status_keseluruhan": status_all,
        "indikator": indikator,
        "dampak_rupiah": dampak,
        "perbandingan_departemen": perb_dept,
        "rekomendasi": rekomendasi,
    }


def render_markdown(
    fin: dict[str, Any],
    cari_res: dict[str, Any],
    hasil: dict[str, Any],
    gaya: str = "detail",
) -> str:
    sam = bool(fin.get("samaran"))
    perusahaan = fin.get("perusahaan", "Perusahaan")
    periode = fin.get("periode", "-")
    akt = hasil["aktual"]
    bench = cari_res.get("benchmark") if cari_res.get("cocok") else None

    L = [
        f"# Benchmark Biaya Gaji Industri Sejenis: {perusahaan} ({periode})",
        "",
    ]

    if not bench:
        L += [
            f"**Status: PERLU DATA** - Industri `{cari_res['query']['industri']}` belum ditemukan kecocokannya di datamart lokal maupun API eksternal.",
            "",
            "## 1. Ringkasan Data Perusahaan",
            "",
            f"- Total biaya gaji tahunan: **{fmt_uang_juta(akt['biaya_gaji_tahunan_juta'], sam)}** ({fmt_uang_juta(akt['biaya_gaji_bulanan_juta'], sam)}/bulan)",
            f"- Jumlah karyawan: **{int(round(akt['total_karyawan'])) if akt['total_karyawan'] else 'PERLU DATA'}**",
            f"- Biaya gaji / karyawan / bulan: **{fmt_uang_juta(akt['gaji_per_karyawan_bulan_juta'], sam)}**",
            f"- Porsi biaya gaji / pendapatan: **{_idn(akt['porsi_gaji_pendapatan_pct'], 1) + '%' if akt['porsi_gaji_pendapatan_pct'] is not None else 'PERLU DATA'}**",
            "",
            "## 2. Jejak Pencarian Datamart & Fallback API",
            "",
        ]
        for j in (cari_res.get("api_fallback") or {}).get("jejak_percobaan", []):
            L.append(f"- **{j.get('sumber', '-')}** (`{j.get('status', '-')}`): {j.get('pesan', '')}")
        if cari_res.get("saran_industri"):
            saran_txt = ", ".join(f"{s['nama_industri']} (`{s['kode_industri']}`)" for s in cari_res["saran_industri"])
            L.append(f"- Kandidat terdekat di datamart: {saran_txt}")
        L += [
            "",
            "## 3. Cara Melengkapi Data ke Datamart atau API",
            "",
            "- Impor CSV/Excel ke datamart: `python skills/benchmark-gaji-industri/scripts/datamart_gaji.py impor <file.csv>`",
            "- Atau hubungkan REST API benchmark gaji: tambahkan `--api-url https://<endpoint-anda>` (atau env `SALARY_API_URL`).",
            "",
            "_Alat bantu analisis direksi; angka benchmark acuan dapat diperkaya dengan data survei resmi/internal._",
            "",
            "Disusun dengan TQ Board Insight | totalquality.co.id",
        ]
        return "\n".join(L)

    sumber_cari = cari_res.get("sumber_pencarian", "datamart")
    label_sumber = (
        "Datamart Lokal (SQLite)"
        if sumber_cari == "datamart"
        else ("API Fallback Eksternal (tersimpan otomatis ke Datamart)" if sumber_cari == "api_fallback_tersimpan" else "API Fallback Eksternal")
    )
    dampak = hasil.get("dampak_rupiah") or {}
    sel_thn = dampak.get("selisih_vs_median_tahunan_juta")

    putusan = (
        f"**Putusan 10 Detik ({hasil['status_keseluruhan']}):** Terhadap acuan **{bench['nama_industri']}** "
        f"({bench.get('nama_wilayah_diterapkan', 'Nasional')}, skala `{bench.get('skala_diterapkan', 'menengah')}`), "
        f"porsi biaya gaji perusahaan adalah **{_idn(akt['porsi_gaji_pendapatan_pct'], 1) + '%' if akt['porsi_gaji_pendapatan_pct'] is not None else 'PERLU DATA'}** "
        f"vs median industri **{_idn(bench.get('porsi_gaji_pendapatan_median'), 1) + '%' if bench.get('porsi_gaji_pendapatan_median') is not None else 'PERLU DATA'}**."
    )
    if sel_thn is not None:
        arah = "lebih tinggi" if sel_thn > 0 else "lebih hemat"
        putusan += f" Total biaya gaji **{fmt_uang_juta(abs(sel_thn), sam)}/tahun** {arah} dari median industri sejenis."

    L += [
        putusan,
        "",
        f"> Sumber acuan: **{label_sumber}** | `{bench.get('sumber', '-')}` | Status verifikasi: `{bench.get('status_verifikasi', '-')}`.",
        "",
        "## 1. Perbandingan Biaya Gaji Perusahaan vs Industri Sejenis",
        "",
    ]

    if gaya == "checklist":
        for ind in hasil["indikator"]:
            centang = "x" if ind["status"] == "Aman" else " "
            akt_s = f"{_idn(ind['aktual'], 1)} {ind['satuan']}" if ind["aktual"] is not None else "PERLU DATA"
            med_s = f"{_idn(ind['median'], 1)} {ind['satuan']}" if ind["median"] is not None else "PERLU DATA"
            L.append(f"- [{centang}] **{ind['label']}**: Aktual {akt_s} vs Median {med_s} -> **{ind['status']}** ({ind['posisi']})")
    else:
        L += [
            "| Indikator Biaya Gaji & Produktivitas | Aktual Perusahaan | Rentang Industri (Min - Median - Max) | Selisih vs Median | Status | Keterangan Operasional |",
            "|---|---:|---:|---:|---|---|",
        ]
        for ind in hasil["indikator"]:
            if ind["satuan"] == "%":
                akt_s = f"{_idn(ind['aktual'], 1)}%" if ind["aktual"] is not None else "PERLU DATA"
                rent_s = (
                    f"{_idn(ind['min'], 1)}% - {_idn(ind['median'], 1)}% - {_idn(ind['max'], 1)}%"
                    if ind["median"] is not None and ind["min"] is not None and ind["max"] is not None
                    else (f"Median {_idn(ind['median'], 1)}%" if ind["median"] is not None else "PERLU DATA")
                )
                sel_s = (f"{'+' if ind['selisih_median'] > 0 else ''}{_idn(ind['selisih_median'], 1)} pp") if ind["selisih_median"] is not None else "-"
            else:
                akt_s = fmt_uang_juta(ind["aktual"], sam) if ind["aktual"] is not None else "PERLU DATA"
                if ind["median"] is not None and ind["min"] is not None and ind["max"] is not None:
                    rent_s = f"{fmt_uang_juta(ind['min'], sam)} - {fmt_uang_juta(ind['median'], sam)} - {fmt_uang_juta(ind['max'], sam)}"
                elif ind["median"] is not None:
                    rent_s = f"Median {fmt_uang_juta(ind['median'], sam)}"
                else:
                    rent_s = "PERLU DATA"
                sel_s = (
                    f"{'+' if ind['selisih_median'] > 0 else ''}{fmt_uang_juta(ind['selisih_median'], sam)}"
                    if ind["selisih_median"] is not None
                    else "-"
                )
            L.append(f"| {ind['label']} | {akt_s} | {rent_s} | {sel_s} | **{ind['status']}** | {ind['keterangan_operasional']} |")

    L += [
        "",
        "## 2. Dampak Rupiah & Efisiensi Kompensasi",
        "",
        f"- **Total biaya gaji perusahaan:** {fmt_uang_juta(akt['biaya_gaji_tahunan_juta'], sam)}/tahun ({fmt_uang_juta(akt['biaya_gaji_bulanan_juta'], sam)}/bulan)",
        f"- **Pendapatan per Rp1 biaya gaji (Revenue-to-Payroll):** {(_idn(akt['pengganda_pendapatan_gaji'], 2) + 'x') if akt['pengganda_pendapatan_gaji'] is not None else 'PERLU DATA'}",
    ]
    if dampak.get("biaya_gaji_acuan_median_tahunan_juta") is not None:
        L.append(
            f"- **Acuan total biaya gaji pada median porsi omzet industri:** {fmt_uang_juta(dampak['biaya_gaji_acuan_median_tahunan_juta'], sam)}/tahun "
            f"(selisih {'+' if dampak['selisih_vs_median_tahunan_juta'] > 0 else ''}{fmt_uang_juta(dampak['selisih_vs_median_tahunan_juta'], sam)}/tahun "
            f"atau {'+' if dampak['selisih_vs_median_bulanan_juta'] > 0 else ''}{fmt_uang_juta(dampak['selisih_vs_median_bulanan_juta'], sam)}/bulan)"
        )
    if dampak.get("biaya_gaji_acuan_headcount_tahunan_juta") is not None:
        L.append(
            f"- **Acuan total biaya gaji berdasar headcount x median gaji wilayah:** {fmt_uang_juta(dampak['biaya_gaji_acuan_headcount_tahunan_juta'], sam)}/tahun "
            f"(selisih {'+' if dampak['selisih_vs_headcount_median_tahunan_juta'] > 0 else ''}{fmt_uang_juta(dampak['selisih_vs_headcount_median_tahunan_juta'], sam)}/tahun)"
        )

    sec_no = 3
    if hasil["perbandingan_departemen"] and gaya != "ringkas":
        L += [
            "",
            f"## {sec_no}. Perbandingan Biaya Gaji per Departemen vs Industri Sejenis",
            "",
            "| Departemen | Fungsi | Karyawan (Porsi) | Porsi Industri | Gaji Aktual/Org/Bln | Rentang Industri/Org/Bln | Status |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
        sec_no += 1
        for d in hasil["perbandingan_departemen"]:
            hc_s = f"{int(round(d['karyawan']))} ({_idn(d['porsi_headcount_pct'], 1)}%)" if d["karyawan"] is not None else "PERLU DATA"
            pi_s = f"{_idn(d['porsi_headcount_industri_pct'], 1)}%" if d["porsi_headcount_industri_pct"] is not None else "-"
            ga_s = fmt_uang_juta(d["gaji_aktual_bulan_jt"], sam) if d["gaji_aktual_bulan_jt"] is not None else "PERLU DATA"
            gi_s = (
                f"{fmt_uang_juta(d['gaji_industri_min_jt'], sam)} - {fmt_uang_juta(d['gaji_industri_median_jt'], sam)} - {fmt_uang_juta(d['gaji_industri_max_jt'], sam)}"
                if d["gaji_industri_median_jt"] is not None
                else "PERLU DATA"
            )
            L.append(f"| {d['departemen']} | `{d['kategori_fungsi']}` | {hc_s} | {pi_s} | {ga_s} | {gi_s} | **{d['status']}** |")

    L += ["", f"## {sec_no}. Rekomendasi Keputusan Direksi", ""]
    for rek in hasil["rekomendasi"]:
        L.append(f"- {rek}")

    if bench.get("catatan"):
        L += ["", f"> Catatan industri: {bench['catatan']}"]

    L += [
        "",
        "_Alat bantu perencanaan manajemen; angka acuan awal datamart dapat diganti dengan data survei resmi/internal atau REST API perusahaan._",
        "",
        "Disusun dengan TQ Board Insight | totalquality.co.id",
    ]
    return "\n".join(L)


def jalankan_analisis(
    industri: str,
    wilayah: str = "nasional",
    skala_usaha: str = "menengah",
    tahun: int | None = None,
    rasio_path: Path | None = None,
    input_sdm_path: Path | None = None,
    karyawan: int | None = None,
    biaya_gaji_tahunan: float | None = None,
    biaya_gaji_bulanan: float | None = None,
    satuan_gaji: str = "juta",
    perusahaan: str | None = None,
    pendapatan_tahunan: float | None = None,
    laba_kotor_tahunan: float | None = None,
    beban_usaha_tahunan: float | None = None,
    db_path: Path | None = None,
    ambang_cocok: float = 0.55,
    fallback_api: bool = True,
    paksa_api: bool = False,
    api_url: str | None = None,
    api_key: str | None = None,
    bps_key: str | None = None,
    offline: bool = False,
    simpan_api: bool = True,
    gaya: str = "detail",
) -> tuple[dict[str, Any], str]:
    fin = muat_keuangan_opsional(
        rasio_path,
        perusahaan_cli=perusahaan,
        pendapatan_cli=pendapatan_tahunan,
        laba_kotor_cli=laba_kotor_tahunan,
        beban_usaha_cli=beban_usaha_tahunan,
        satuan_cli=satuan_gaji,
    )
    gaji = muat_gaji_perusahaan(
        input_sdm_path,
        karyawan_cli=karyawan,
        biaya_tahunan_cli=biaya_gaji_tahunan,
        biaya_bulanan_cli=biaya_gaji_bulanan,
        satuan_gaji=satuan_gaji,
    )
    cari_res = datamart_gaji.cari_dengan_fallback(
        industri=industri,
        wilayah=wilayah,
        skala_usaha=skala_usaha,
        tahun=tahun,
        db_path=db_path,
        ambang_cocok=ambang_cocok,
        fallback_api=fallback_api,
        paksa_api=paksa_api,
        api_url=api_url,
        api_key=api_key,
        bps_key=bps_key,
        offline=offline,
        simpan_api=simpan_api,
    )
    hasil = hitung_perbandingan(fin, gaji, cari_res)
    md = render_markdown(fin, cari_res, hasil, gaya=gaya)
    payload = {
        "perusahaan": fin["perusahaan"],
        "periode": fin["periode"],
        "keuangan": fin,
        "gaji_perusahaan": gaji,
        "pencarian_datamart_api": cari_res,
        "analisis": hasil,
    }
    return payload, md


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Benchmark biaya gaji perusahaan vs industri sejenis (Datamart + API fallback)")
    ap.add_argument("--industri", required=True, help="Nama atau kode industri sejenis (mis. 'manufaktur garmen', 'distribusi fmcg')")
    ap.add_argument("--wilayah", default="nasional", help="Wilayah operasional (mis. 'DKI Jakarta', 'Jawa Barat', 'Surabaya')")
    ap.add_argument("--skala", default="menengah", choices=["kecil", "menengah", "besar", "semua"])
    ap.add_argument("--tahun", type=int, help="Tahun acuan benchmark (opsional)")
    ap.add_argument("--rasio", type=Path, help="rasio.json (tahunan) atau laporan.json (bulanan)")
    ap.add_argument("--input", type=Path, help="CSV/JSON struktur departemen & biaya SDM (format template-sdm-departemen.csv)")
    ap.add_argument("--karyawan", type=int, help="Total jumlah karyawan perusahaan")
    ap.add_argument("--biaya-gaji-tahunan", type=float, help="Total biaya gaji/SDM tahunan (sesuai --satuan-gaji)")
    ap.add_argument("--biaya-gaji-bulanan", type=float, help="Total biaya gaji/SDM per bulan (otomatis x 12)")
    ap.add_argument("--satuan-gaji", default="juta", help="Satuan angka biaya gaji/pendapatan manual (default: juta)")
    ap.add_argument("--perusahaan", help="Nama perusahaan (jika tidak memakai --rasio)")
    ap.add_argument("--pendapatan-tahunan", type=float, help="Pendapatan tahunan manual jika tanpa --rasio")
    ap.add_argument("--laba-kotor-tahunan", type=float, help="Laba kotor tahunan manual jika tanpa --rasio")
    ap.add_argument("--beban-usaha-tahunan", type=float, help="Beban usaha tahunan manual jika tanpa --rasio")
    ap.add_argument("--db", type=Path, help="Lokasi file SQLite datamart (default: datamart/gaji_industri.db)")
    ap.add_argument("--ambang-cocok", type=float, default=0.55)
    ap.add_argument("--tanpa-fallback-api", action="store_true", help="Jangan panggil API eksternal saat datamart tidak cocok")
    ap.add_argument("--paksa-api", action="store_true", help="Langsung tarik dari API eksternal")
    ap.add_argument("--api-url", help="URL REST API kustom untuk fallback (atau env SALARY_API_URL)")
    ap.add_argument("--api-key", help="API key kustom (atau env SALARY_API_KEY)")
    ap.add_argument("--bps-key", help="API key BPS WebAPI (atau env BPS_API_KEY)")
    ap.add_argument("--offline", action="store_true", help="Mode offline murni (hanya datamart lokal)")
    ap.add_argument("--tanpa-simpan-api", action="store_true", help="Jangan simpan otomatis hasil API ke datamart")
    ap.add_argument("--gaya", choices=["ringkas", "detail", "checklist"])
    ap.add_argument("--preferensi", type=Path)
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    pref = json.loads(a.preferensi.read_text(encoding="utf-8-sig")) if a.preferensi and a.preferensi.exists() else {}
    gaya = a.gaya or pref.get("gaya_narasi") or "detail"

    try:
        payload, md = jalankan_analisis(
            industri=a.industri,
            wilayah=a.wilayah,
            skala_usaha=a.skala,
            tahun=a.tahun,
            rasio_path=a.rasio,
            input_sdm_path=a.input,
            karyawan=a.karyawan,
            biaya_gaji_tahunan=a.biaya_gaji_tahunan,
            biaya_gaji_bulanan=a.biaya_gaji_bulanan,
            satuan_gaji=a.satuan_gaji,
            perusahaan=a.perusahaan,
            pendapatan_tahunan=a.pendapatan_tahunan,
            laba_kotor_tahunan=a.laba_kotor_tahunan,
            beban_usaha_tahunan=a.beban_usaha_tahunan,
            db_path=a.db,
            ambang_cocok=a.ambang_cocok,
            fallback_api=not a.tanpa_fallback_api,
            paksa_api=a.paksa_api,
            api_url=a.api_url,
            api_key=a.api_key,
            bps_key=a.bps_key,
            offline=a.offline,
            simpan_api=not a.tanpa_simpan_api,
            gaya=gaya,
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1

    if a.out_md:
        a.out_md.parent.mkdir(parents=True, exist_ok=True)
        a.out_md.write_text(md, encoding="utf-8")
    if a.out_json:
        a.out_json.parent.mkdir(parents=True, exist_ok=True)
        a.out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    if not a.diam:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
