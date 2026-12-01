#!/usr/bin/env python3
"""Pra-audit Risiko Pajak & Sinyal SP2DK (ETR, CTTOR, DER 4:1 PMK 169, Margin Sektor, Selisih PPN).

Pemakaian (dari root repo):
    python skills/cek-risiko-pajak-sp2dk/scripts/cek_risiko_pajak.py \
        --rasio hasil/rasio.json --sektor manufaktur --out-md hasil/risiko-pajak.md --out-json hasil/risiko-pajak.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

GPM_MIN_SEKTOR = {
    "manufaktur": 18.0,
    "perdagangan": 10.0,
    "jasa": 25.0,
    "umum": 15.0,
}


def _parse_angka_id(teks: str | None) -> float | None:
    if not teks or teks == "-":
        return None
    s = teks.strip()
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.lstrip("+-").strip("()").strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        x = float(s)
        return -x if neg else x
    except ValueError:
        return None


def _parse_uang_fmt(teks: str | None) -> float | None:
    """Parse string 'Rp184,63 M' / '-Rp3,52 M' / 'Rp650 JT' / '123,4 u' ke nilai juta."""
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
    elif s.endswith(".000") and "," not in s:
        faktor, s = 0.001, s[:-4].strip()
    try:
        val: float | None = float(s.replace(".", "").replace(",", "."))
    except ValueError:
        val = _parse_angka_id(s)
    if val is None:
        return None
    return (-val if neg else val) * faktor


def _parse_rasio_fmt(teks: str | None) -> float | None:
    if not teks or teks == "-":
        return None
    s = teks.strip().replace("%", "").replace("x", "").replace("hari", "").strip()
    return _parse_angka_id(s)


def _ekstrak_data_keu(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    meta = raw.get("meta") or {}
    out: dict[str, Any] = {
        "perusahaan": meta.get("perusahaan") or raw.get("perusahaan") or "Perusahaan",
        "satuan": meta.get("satuan") or "juta",
        "samaran": bool(meta.get("samaran")),
        "periode": "",
        "pendapatan": None,
        "laba_kotor": None,
        "laba_bersih": None,
        "beban_pajak": None,
        "beban_bunga": None,
        "total_liabilitas": None,
        "total_ekuitas": None,
        "gross_margin": None,
        "net_margin": None,
        "effective_tax": None,
        "der": None,
        "der_berbunga": None,
    }
    if "rasio" in raw and "pos_utama" in raw:
        per = (meta.get("periode") or [""])[-1]
        pos = raw.get("pos_utama") or {}
        ras = raw.get("rasio") or {}
        out["periode"] = per
        for k in ("pendapatan", "laba_kotor", "laba_bersih", "beban_pajak", "beban_bunga", "total_liabilitas", "total_ekuitas"):
            out[k] = (pos.get(k, {}).get("nilai") or {}).get(per)
        for k in ("gross_margin", "net_margin", "effective_tax", "der", "der_berbunga"):
            out[k] = (ras.get(k, {}).get("nilai") or {}).get(per)
        if out["beban_pajak"] is None and out["effective_tax"] is not None and out["laba_bersih"] is not None:
            etr_val = float(out["effective_tax"])
            ni_val = float(out["laba_bersih"])
            if 0 <= etr_val < 95 and ni_val > 0:
                ebt_val = ni_val / (1.0 - etr_val / 100.0)
                out["beban_pajak"] = round(ebt_val - ni_val, 4)
    elif "seri" in raw or "kpi" in raw or "pos" in raw or "bulanan" in raw:
        pid = "ytd" if "ytd" in (raw.get("pos") or {}) else "month"
        out["periode"] = (
            ((raw.get("periode") or {}).get(pid) or {}).get("short")
            or meta.get("bulan_aktif")
            or ""
        )
        # 1) Pos laba rugi dari laporan.json (ytd/month)
        lr_list = (
            (((raw.get("pos") or {}).get(pid) or {}).get("yoy") or {}).get("lr")
            or (((raw.get("pos") or {}).get(pid) or {}).get("prev") or {}).get("lr")
            or []
        )
        lr_map = {row.get("nama"): _parse_uang_fmt(row.get("cur")) for row in lr_list if isinstance(row, dict)}
        if lr_map:
            out["pendapatan"] = lr_map.get("Pendapatan neto")
            out["laba_kotor"] = lr_map.get("Laba kotor")
            out["laba_bersih"] = lr_map.get("Laba bersih")
            pajak_raw = lr_map.get("Beban pajak")
            if pajak_raw is not None:
                out["beban_pajak"] = abs(pajak_raw)
            bunga_raw = lr_map.get("Beban bunga")
            if bunga_raw is not None:
                out["beban_bunga"] = abs(bunga_raw)
            ebt_raw = lr_map.get("Laba sebelum pajak")
            if out["beban_pajak"] is not None and ebt_raw and ebt_raw > 0:
                out["effective_tax"] = round(out["beban_pajak"] / ebt_raw * 100.0, 2)

        # 2) Fallback dari seri numerik atau format bulanan sintetis
        seri = raw.get("seri") if isinstance(raw.get("seri"), dict) else {}
        bul = raw.get("bulanan") if isinstance(raw.get("bulanan"), dict) else {}
        if out["pendapatan"] is None:
            arr = seri.get("pendapatan") or (bul.get("pendapatan") if isinstance(bul.get("pendapatan"), list) else [])
            vals = [float(v) for v in arr if v is not None]
            if vals:
                n = min(12, len(vals))
                out["pendapatan"] = sum(vals[-n:]) * (12.0 / n)
        if out["laba_bersih"] is None:
            arr = seri.get("laba_bersih") or (bul.get("laba_bersih") if isinstance(bul.get("laba_bersih"), list) else [])
            vals = [float(v) for v in arr if v is not None]
            if vals:
                n = min(12, len(vals))
                out["laba_bersih"] = sum(vals[-n:]) * (12.0 / n)
        if out["laba_kotor"] is None and isinstance(bul.get("laba_kotor"), list):
            vals = [float(v) for v in bul["laba_kotor"] if v is not None]
            if vals:
                n = min(12, len(vals))
                out["laba_kotor"] = sum(vals[-n:]) * (12.0 / n)

        # 3) KPI & lampiran (margin, DER, ekuitas, liabilitas)
        kpi_root = raw.get("kpi") or {}
        kpi_rows = (
            ((kpi_root.get(pid) or {}).get("yoy"))
            or ((kpi_root.get("month") or {}).get("prev"))
            or []
        )
        for k in kpi_rows:
            if k.get("key") in ("gross_margin", "net_margin", "der", "der_berbunga"):
                out[k["key"]] = k.get("v")

        lamp_groups = (
            ((raw.get("lampiran") or {}).get(pid) or {}).get("yoy")
            or ((raw.get("lampiran") or {}).get(pid) or {}).get("prev")
            or []
        )
        lamp_raw = {
            row.get("nama"): row.get("cur")
            for grp in lamp_groups
            if isinstance(grp, dict)
            for row in (grp.get("rows") or [])
            if isinstance(row, dict)
        }
        if out["der"] is None:
            out["der"] = _parse_rasio_fmt(lamp_raw.get("DER (liabilitas ÷ ekuitas)"))
        if out["der_berbunga"] is None:
            out["der_berbunga"] = _parse_rasio_fmt(lamp_raw.get("Utang bank ÷ ekuitas"))
        if out["total_liabilitas"] is None:
            out["total_liabilitas"] = _parse_uang_fmt(lamp_raw.get("Total liabilitas"))
        if out["total_ekuitas"] is None:
            out["total_ekuitas"] = _parse_uang_fmt(lamp_raw.get("Ekuitas"))
    return out


def analisa_risiko_pajak(
    keu: dict[str, Any],
    sektor: str = "umum",
    tarif_pph_pct: float = 22.0,
    omzet_spt_ppn: float | None = None,
    biaya_promosi: float | None = None,
) -> dict[str, Any]:
    rev = keu.get("pendapatan")
    ni = keu.get("laba_bersih")
    tax = keu.get("beban_pajak")
    ebt = (ni + tax) if (ni is not None and tax is not None) else None

    etr = round(keu["effective_tax"], 1) if keu.get("effective_tax") is not None else (
        round(tax / ebt * 100, 1) if (tax is not None and ebt is not None and ebt > 0) else None
    )
    cttor = round(tax / rev * 100, 2) if (tax is not None and rev is not None and rev > 0) else None
    der_pakai = keu.get("der_berbunga") if keu.get("der_berbunga") is not None else keu.get("der")
    gm = keu.get("gross_margin")
    if gm is None and rev and keu.get("laba_kotor") is not None:
        gm = round(keu["laba_kotor"] / rev * 100, 1)

    temuan: list[dict[str, Any]] = []
    perlu_data: list[str] = []

    # 1. ETR
    if etr is None:
        perlu_data.append("Rincian beban pajak penghasilan (pos beban_pajak) untuk menghitung ETR & CTTOR")
        temuan.append({
            "kode": "etr",
            "indikator": f"Effective Tax Rate (ETR vs {tarif_pph_pct:g}%)",
            "nilai": "PERLU DATA",
            "status": "Perlu data",
            "catatan": "Beban pajak atau laba sebelum pajak tidak tersedia di berkas input.",
            "pertanyaan": "Berapa PPh Badan terutang pada SPT Tahunan terakhir dan apa koreksi fiskal utamanya?",
        })
    else:
        if etr < 15.0 and (ebt or 0) > 0:
            st = "Perlu perhatian"
            cat = f"ETR {etr}% jauh di bawah tarif normal {tarif_pph_pct:g}%; siapkan dokumentasi fasilitas (mis. Pasal 31E, kompensasi rugi, atau penghasilan final)."
        elif etr > 30.0:
            st = "Perlu perhatian"
            cat = f"ETR {etr}% jauh di atas tarif normal {tarif_pph_pct:g}%; indikasi koreksi fiskal positif tinggi (biaya tidak dapat dikurangkan)."
        else:
            st = "Aman"
            cat = f"ETR {etr}% berada dalam rentang wajar terhadap tarif normal {tarif_pph_pct:g}%."
        temuan.append({
            "kode": "etr",
            "indikator": f"Effective Tax Rate (ETR vs {tarif_pph_pct:g}%)",
            "nilai": f"{etr}%",
            "status": st,
            "catatan": cat,
            "pertanyaan": "Apakah rekonsiliasi fiskal komersial-ke-fiskal sudah terdokumentasi rapi?",
        })

    # 2. CTTOR
    if cttor is not None:
        if cttor < 0.5 and (rev or 0) > 0:
            st, cat = "Perlu perhatian", f"CTTOR {cttor}% rendah (< 0,5% dari omzet); rawan pertanyaan kewajaran margin atau koreksi biaya saat SP2DK."
        else:
            st, cat = "Aman", f"CTTOR {cttor}% dari pendapatan neto."
        temuan.append({
            "kode": "cttor",
            "indikator": "CTTOR (Beban Pajak / Omzet)",
            "nilai": f"{cttor}%",
            "status": st,
            "catatan": cat,
            "pertanyaan": "Bagaimana posisi CTTOR tahun ini dibanding rata-rata 3 tahun terakhir dan KLU sejenis?",
        })

    # 3. DER 4:1 PMK 169
    eq = keu.get("total_ekuitas")
    if eq is not None and eq <= 0:
        temuan.append({
            "kode": "der_pmk169",
            "indikator": "Batas Utang-Modal DER 4:1 (PMK 169/2015)",
            "nilai": "Ekuitas <= 0",
            "status": "Kritis",
            "catatan": "Ekuitas nol/negatif membuat seluruh biaya pinjaman berisiko tidak dapat dibiayakan secara fiskal.",
            "pertanyaan": "Berapa porsi beban bunga yang berisiko dikoreksi fiskal akibat ekuitas negatif?",
        })
    elif der_pakai is not None:
        if der_pakai > 4.0:
            st, cat = "Kritis", f"DER {der_pakai:.2f}x melampaui batas 4:1 (PMK 169/2015); sebagian biaya bunga berisiko dikoreksi positif."
        elif der_pakai > 3.0:
            st, cat = "Perlu perhatian", f"DER {der_pakai:.2f}x mendekati batas fiskal 4:1; awasi penambahan utang berbunga."
        else:
            st, cat = "Aman", f"DER {der_pakai:.2f}x berada di bawah batas 4:1 (PMK 169/2015)."
        temuan.append({
            "kode": "der_pmk169",
            "indikator": "Batas Utang-Modal DER 4:1 (PMK 169/2015)",
            "nilai": f"{der_pakai:.2f}x",
            "status": st,
            "catatan": cat,
            "pertanyaan": "Apakah perhitungan rata-rata saldo utang & modal bulanan (Lampiran DER PMK 169) sudah dibuat?",
        })
    else:
        perlu_data.append("Rasio utang terhadap ekuitas (DER) untuk uji PMK 169/2015")

    # 4. Margin Kotor Sektor
    gpm_min = GPM_MIN_SEKTOR.get(sektor, 15.0)
    if gm is not None:
        if gm < gpm_min * 0.7:
            st, cat = "Kritis", f"Margin kotor {gm:.1f}% jauh di bawah acuan kasar sektor {sektor} ({gpm_min:g}%); rawan klarifikasi HPP/transfer pricing."
        elif gm < gpm_min:
            st, cat = "Perlu perhatian", f"Margin kotor {gm:.1f}% di bawah acuan kasar sektor {sektor} ({gpm_min:g}%); siapkan penjelasan kenaikan bahan/diskon."
        else:
            st, cat = "Aman", f"Margin kotor {gm:.1f}% di atas acuan kasar sektor {sektor} ({gpm_min:g}%)."
        temuan.append({
            "kode": "margin_sektor",
            "indikator": f"Kewajaran Margin Kotor (Sektor {sektor})",
            "nilai": f"{gm:.1f}%",
            "status": st,
            "catatan": cat,
            "pertanyaan": "Apakah ada transaksi afiliasi atau lonjakan harga bahan baku yang menurunkan margin kotor?",
        })

    # 5. Rekonsiliasi Omzet LK vs SPT PPN
    selisih_ppn_pct = None
    if omzet_spt_ppn is not None and rev and rev > 0:
        selisih_ppn_pct = round((rev - omzet_spt_ppn) / rev * 100, 2)
        abs_sel = abs(selisih_ppn_pct)
        if abs_sel > 5.0:
            st, cat = "Kritis", f"Selisih omzet LK vs SPT PPN sebesar {selisih_ppn_pct:+.2f}% (>5%); pemicu paling sering SP2DK."
        elif abs_sel > 2.0:
            st, cat = "Perlu perhatian", f"Selisih omzet LK vs SPT PPN sebesar {selisih_ppn_pct:+.2f}% (2-5%); siapkan kertas kerja ekualisasi."
        else:
            st, cat = "Aman", f"Omzet LK dan SPT PPN selaras (selisih {selisih_ppn_pct:+.2f}%)."
        temuan.append({
            "kode": "ekualisasi_ppn",
            "indikator": "Ekualisasi Omzet LK vs SPT PPN",
            "nilai": f"{selisih_ppn_pct:+.2f}%",
            "status": st,
            "catatan": cat,
            "pertanyaan": "Apakah selisih timbul dari beda waktu faktur, ekspor/non-BKP, atau uang muka?",
        })
    else:
        perlu_data.append("Total omzet menurut SPT Masa PPN setahun (--omzet-spt-ppn) untuk ekualisasi omzet")

    # 6. Biaya Promosi & Hiburan
    if biaya_promosi is not None and rev and rev > 0:
        porsi_prom = round(biaya_promosi / rev * 100, 2)
        st = "Perlu perhatian" if porsi_prom > 2.0 else "Aman"
        cat = (
            f"Biaya promosi/hiburan {porsi_prom}% dari omzet (>2%); wajib daftar nominatif lengkap agar tidak dikoreksi fiskal."
            if porsi_prom > 2.0
            else f"Biaya promosi/hiburan {porsi_prom}% dari omzet (<=2%)."
        )
        temuan.append({
            "kode": "biaya_promosi",
            "indikator": "Porsi Biaya Promosi & Hiburan",
            "nilai": f"{porsi_prom}%",
            "status": st,
            "catatan": cat,
            "pertanyaan": "Apakah daftar nominatif biaya promosi & bukti potong PPh 23/21 atas promosi sudah lengkap?",
        })
    else:
        perlu_data.append("Total biaya promosi & hiburan (--biaya-promosi-hiburan) untuk cek risiko koreksi daftar nominatif")

    jml_kritis = sum(1 for t in temuan if t["status"] == "Kritis")
    jml_waspada = sum(1 for t in temuan if t["status"] == "Perlu perhatian")
    if jml_kritis >= 1:
        tingkat = "Tinggi"
    elif jml_waspada >= 2:
        tingkat = "Sedang"
    else:
        tingkat = "Rendah"

    return {
        "versi": "1.0.0",
        "meta": {
            "perusahaan": keu["perusahaan"],
            "periode": keu["periode"],
            "sektor": sektor,
            "satuan": keu["satuan"],
            "samaran": keu["samaran"],
        },
        "tingkat_risiko": tingkat,
        "ringkasan_rasio": {
            "etr_pct": etr,
            "cttor_pct": cttor,
            "der_pmk169": der_pakai,
            "gross_margin_pct": gm,
            "selisih_omzet_ppn_pct": selisih_ppn_pct,
        },
        "temuan": temuan,
        "perlu_data": perlu_data,
    }


def susun_markdown(hasil: dict[str, Any]) -> str:
    m = hasil["meta"]
    L = [
        f"# Pra-Audit Risiko Pajak & Sinyal SP2DK: {m['perusahaan']}",
        "",
        f"- **Periode**: {m['periode'] or '-'} | **Sektor**: {m['sektor']}",
        f"- **Tingkat Risiko Sinyal SP2DK**: **{hasil['tingkat_risiko']}**",
        "",
        "## Tabel Indikator Fiskal",
        "",
        "| Indikator | Nilai | Status | Keterangan Operasional / Fiskal |",
        "|---|---:|---|---|",
    ]
    for t in hasil["temuan"]:
        L.append(f"| {t['indikator']} | {t['nilai']} | **{t['status']}** | {t['catatan']} |")

    L += ["", "## Pertanyaan Verifikasi untuk Tim Pajak / Konsultan Pajak", ""]
    for i, t in enumerate(hasil["temuan"], start=1):
        L.append(f"{i}. **{t['indikator']}**: {t['pertanyaan']}")

    if hasil["perlu_data"]:
        L += ["", "## Bagian PERLU DATA", ""] + [f"- {x}" for x in hasil["perlu_data"]]

    L += [
        "",
        "_Alat bantu pra-audit manajemen, bukan nasihat pajak resmi. Verifikasi ke Tax Manager / Konsultan Pajak terdaftar._",
        "",
        "Disusun dengan TQ Board Insight | totalquality.co.id",
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Pra-audit Risiko Pajak & Sinyal SP2DK (RI)")
    ap.add_argument("--rasio", type=Path, required=True, help="rasio.json atau laporan.json")
    ap.add_argument("--sektor", choices=["manufaktur", "perdagangan", "jasa", "umum"], default="umum")
    ap.add_argument("--tarif-pph-pct", type=float, default=22.0)
    ap.add_argument("--omzet-spt-ppn", type=float, default=None, help="Total omzet menurut SPT PPN (satuan sama dengan LK)")
    ap.add_argument("--biaya-promosi-hiburan", type=float, default=None, help="Total biaya promosi/hiburan (satuan sama dengan LK)")
    ap.add_argument("--preferensi", type=Path)
    ap.add_argument("--gaya", choices=["ringkas", "detail", "checklist"], default="ringkas")
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    try:
        keu = _ekstrak_data_keu(a.rasio)
        hasil = analisa_risiko_pajak(
            keu,
            sektor=a.sektor,
            tarif_pph_pct=a.tarif_pph_pct,
            omzet_spt_ppn=a.omzet_spt_ppn,
            biaya_promosi=a.biaya_promosi_hiburan,
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1

    md = susun_markdown(hasil)
    if a.out_md:
        a.out_md.parent.mkdir(parents=True, exist_ok=True)
        a.out_md.write_text(md, encoding="utf-8")
    if a.out_json:
        a.out_json.parent.mkdir(parents=True, exist_ok=True)
        a.out_json.write_text(json.dumps(hasil, indent=2, ensure_ascii=False), encoding="utf-8")
    if not a.diam:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
