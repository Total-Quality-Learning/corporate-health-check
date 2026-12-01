#!/usr/bin/env python3
"""Penyusunan RKAP & Budget Tahunan (3 Skenario + Target 12 Bulan CSV siap sheet Target laporan-analisa).

Pemakaian (dari root repo):
    python skills/rkap-dan-budget-tahunan/scripts/susun_rkap.py \
        --rasio hasil/rasio.json --tahun-target 2026 \
        --out-md hasil/rkap.md --out-json hasil/rkap.json --out-target-csv hasil/target-12bulan.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any


def _idn(x: float | None, d: int = 1) -> str:
    if x is None:
        return "-"
    s = f"{abs(x):,.{d}f}".replace(",", "#").replace(".", ",").replace("#", ".")
    return f"-{s}" if x < 0 else s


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
    if "rupiah" in s or "penuh" in s:
        return 1e-6
    return 1.0


def fmt_uang(val: float | None, satuan: str = "juta", samaran: bool = False) -> str:
    if val is None:
        return "-"
    t = "-" if val < 0 else ""
    a = abs(val)
    if samaran or "samaran" in (satuan or "").lower():
        return f"{t}{_idn(a, 1)} unit samaran"
    juta = a * _skala_ke_juta(satuan)
    if juta >= 1_000_000:
        return f"{t}Rp{_idn(juta / 1_000_000, 2)} T"
    if juta >= 1_000:
        return f"{t}Rp{_idn(juta / 1_000, 2)} M"
    if juta >= 1:
        return f"{t}Rp{_idn(juta, 1)} JT"
    ribu = round(juta * 1_000)
    if ribu >= 1:
        return f"{t}Rp{_idn(ribu, 0)}.000"
    return f"{t}Rp{_idn(juta * 1_000_000, 0)}"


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
    """Parse string 'Rp184,63 M' / '-Rp141,47 M' / 'Rp650 JT' / '123,4 u' ke nilai juta."""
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


def ekstrak_basis_historis(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    meta = raw.get("meta") or {}
    basis: dict[str, Any] = {
        "perusahaan": meta.get("perusahaan") or raw.get("perusahaan") or "Perusahaan",
        "satuan": meta.get("satuan") or "juta",
        "samaran": bool(meta.get("samaran")),
        "periode_basis": "",
        "pendapatan": None,
        "hpp": None,
        "laba_kotor": None,
        "beban_usaha": None,
        "penyusutan": 0.0,
        "beban_bunga": 0.0,
        "beban_pajak": None,
        "laba_bersih": None,
        "arus_kas_operasi": None,
        "bobot_musiman": [1.0 / 12.0] * 12,
        "mode_musiman": "merata (1/12 per bulan, basis LK tahunan)",
    }

    if "rasio" in raw and "pos_utama" in raw:
        per = (meta.get("periode") or [""])[-1]
        pos = raw.get("pos_utama") or {}
        ras = raw.get("rasio") or {}
        basis["periode_basis"] = per
        g = lambda k: (pos.get(k, {}).get("nilai") or {}).get(per)
        rev = g("pendapatan")
        gp = g("laba_kotor")
        hpp = g("beban_pokok_penjualan")
        if hpp is None and rev is not None and gp is not None:
            hpp = rev - gp
        if gp is None and rev is not None and hpp is not None:
            gp = rev - hpp
        opex = g("beban_usaha")
        ebit = g("laba_usaha")
        ni = g("laba_bersih")
        cfo = g("arus_kas_operasi")
        bunga = g("beban_bunga") or 0.0
        pajak = g("beban_pajak")
        etr_pct = (ras.get("effective_tax", {}).get("nilai") or {}).get(per)
        if pajak is None and etr_pct is not None and ni is not None and 0 <= etr_pct < 95 and ni > 0:
            pajak = (ni / (1.0 - etr_pct / 100.0)) - ni
        ebitda_m = (ras.get("ebitda_margin", {}).get("nilai") or {}).get(per)
        depr = g("penyusutan")
        if depr is None and ebitda_m is not None and rev is not None and ebit is not None:
            depr = max(0.0, (rev * ebitda_m / 100.0) - ebit)
        depr = depr or 0.0

        if opex is None and gp is not None and ni is not None:
            ebit_est = ebit if ebit is not None else (ni + (pajak or 0.0) + bunga)
            opex = max(0.0, gp - ebit_est)

        basis.update({
            "pendapatan": rev,
            "hpp": hpp,
            "laba_kotor": gp,
            "beban_usaha": opex,
            "penyusutan": depr,
            "beban_bunga": bunga,
            "beban_pajak": pajak,
            "laba_bersih": ni,
            "arus_kas_operasi": cfo,
        })
    elif "seri" in raw or "pos" in raw or "bulanan" in raw:
        basis["periode_basis"] = meta.get("bulan_aktif") or ""
        seri = raw.get("seri") if isinstance(raw.get("seri"), dict) else {}
        bul = raw.get("bulanan") if isinstance(raw.get("bulanan"), dict) else {}

        rev_arr = [float(x) for x in (seri.get("pendapatan") or []) if x is not None]
        if not rev_arr and isinstance(bul.get("pendapatan"), list):
            rev_arr = [float(x) for x in bul["pendapatan"] if x is not None]
        if not rev_arr:
            raise ValueError("Data bulanan pada laporan.json tidak memiliki seri pendapatan.")

        n = min(12, len(rev_arr))
        faktor = 12.0 / n
        rev = sum(rev_arr[-n:]) * faktor

        if len(rev_arr) >= 12:
            tail12 = rev_arr[-12:]
            tot12 = sum(tail12)
            if tot12 > 0:
                basis["bobot_musiman"] = [v / tot12 for v in tail12]
                basis["mode_musiman"] = "pola musiman 12 bulan terakhir dari laporan.json"

        # Ekstrak struktur Laba Rugi dari pos YTD/bulan jika tersedia (skala ke basis 12 bulan)
        pid = "ytd" if "ytd" in (raw.get("pos") or {}) else "month"
        lr_list = (
            (((raw.get("pos") or {}).get(pid) or {}).get("yoy") or {}).get("lr")
            or (((raw.get("pos") or {}).get(pid) or {}).get("prev") or {}).get("lr")
            or []
        )
        lr_map = {row.get("nama"): _parse_uang_fmt(row.get("cur")) for row in lr_list if isinstance(row, dict)}
        rev_lr = lr_map.get("Pendapatan neto")

        if rev_lr and rev_lr > 0:
            sk = rev / rev_lr
            hpp_lr = abs(lr_map["Beban pokok penjualan"]) if lr_map.get("Beban pokok penjualan") is not None else None
            gp_lr = lr_map.get("Laba kotor")
            hpp = (hpp_lr * sk) if hpp_lr is not None else ((rev - gp_lr * sk) if gp_lr is not None else None)
            gp = (gp_lr * sk) if gp_lr is not None else ((rev - hpp) if hpp is not None else None)
            b_jual = abs(lr_map.get("Beban penjualan & distribusi") or 0.0)
            b_umum = abs(lr_map.get("Beban umum & administrasi") or 0.0)
            b_peny_op = abs(lr_map.get("Penyusutan (di luar HPP)") or 0.0)
            opex = (b_jual + b_umum + b_peny_op) * sk if (b_jual or b_umum or b_peny_op) else None
            depr = abs(lr_map.get("Penyusutan total") or 0.0) * sk
            bunga = abs(lr_map.get("Beban bunga") or 0.0) * sk
            pajak = abs(lr_map["Beban pajak"]) * sk if lr_map.get("Beban pajak") is not None else None
            ni = lr_map["Laba bersih"] * sk if lr_map.get("Laba bersih") is not None else None
            ocf_arr = [float(x) for x in (seri.get("ocf") or []) if x is not None]
            cfo = sum(ocf_arr[-n:]) * (12.0 / min(n, len(ocf_arr))) if ocf_arr else None
        else:
            sum_k = lambda d, k: sum(float(x) for x in (d.get(k) or [])[-n:] if x is not None) * faktor if isinstance(d.get(k), list) else 0.0
            hpp = sum_k(bul, "hpp") or None
            gp = sum_k(bul, "laba_kotor") or (rev - hpp if hpp is not None else None)
            if gp is None and isinstance(seri.get("gm"), list) and seri["gm"]:
                gm_avg = sum(float(x) for x in seri["gm"][-n:] if x is not None) / max(1, len([x for x in seri["gm"][-n:] if x is not None]))
                gp = rev * gm_avg / 100.0
                hpp = rev - gp
            ni_arr = [float(x) for x in (seri.get("laba_bersih") or []) if x is not None]
            ni = sum(ni_arr[-n:]) * (12.0 / min(n, len(ni_arr))) if ni_arr else (sum_k(bul, "laba_bersih") or None)
            ebitda = sum_k(bul, "ebitda")
            ocf_arr = [float(x) for x in (seri.get("ocf") or []) if x is not None]
            cfo = sum(ocf_arr[-n:]) * (12.0 / min(n, len(ocf_arr))) if ocf_arr else (sum_k(bul, "cfo") or None)
            opex = max(0.0, (gp or 0.0) - ebitda) if ebitda else (max(0.0, (gp or 0.0) - (ni or 0.0)) if gp is not None else None)
            depr = max(0.0, ebitda - ((gp or 0.0) - (opex or 0.0))) if ebitda else 0.0
            bunga = 0.0
            pajak = None

        basis.update({
            "pendapatan": rev,
            "hpp": hpp,
            "laba_kotor": gp,
            "beban_usaha": opex,
            "penyusutan": depr,
            "beban_bunga": bunga,
            "beban_pajak": pajak,
            "laba_bersih": ni,
            "arus_kas_operasi": cfo,
        })

    if not basis["pendapatan"] or basis["pendapatan"] <= 0:
        raise ValueError("Pendapatan historis tidak tersedia atau bernilai nol pada berkas input.")
    return basis


def proyeksi_skenario(
    basis: dict[str, Any],
    nama: str,
    tumbuh_pct: float,
    delta_gm_poin: float,
    rasio_elast_opex: float,
    potong_opex_pct: float,
    min_konversi_kas: float,
) -> dict[str, Any]:
    rev0 = float(basis["pendapatan"])
    hpp0 = float(basis["hpp"] if basis["hpp"] is not None else rev0 * 0.7)
    gp0 = float(basis["laba_kotor"] if basis["laba_kotor"] is not None else (rev0 - hpp0))
    opex0 = float(basis["beban_usaha"] if basis["beban_usaha"] is not None else gp0 * 0.6)
    depr0 = float(basis.get("penyusutan") or 0.0)
    bunga0 = float(basis.get("beban_bunga") or 0.0)
    ni0 = float(basis["laba_bersih"] if basis["laba_bersih"] is not None else (gp0 - opex0 - bunga0) * 0.78)
    pajak0 = basis.get("beban_pajak")
    cfo0 = basis.get("arus_kas_operasi")

    gm0 = gp0 / rev0 * 100.0
    gm1 = max(1.0, min(95.0, gm0 + delta_gm_poin))

    rev1 = rev0 * (1.0 + tumbuh_pct / 100.0)
    gp1 = rev1 * (gm1 / 100.0)
    hpp1 = rev1 - gp1

    opex_tumbuh = (tumbuh_pct / 100.0) * rasio_elast_opex
    opex1 = opex0 * (1.0 + opex_tumbuh) * (1.0 - potong_opex_pct / 100.0)
    opex1 = max(0.0, opex1)

    ebit1 = gp1 - opex1
    ebitda1 = ebit1 + depr0
    ebt1 = ebit1 - bunga0

    # ETR historis dibatasi 15%-25%, bawaan 22%
    etr = 0.22
    if pajak0 is not None and (ni0 + pajak0) > 0:
        etr_hist = pajak0 / (ni0 + pajak0)
        etr = max(0.15, min(0.25, etr_hist))
    pajak1 = max(0.0, ebt1 * etr)
    ni1 = ebt1 - pajak1

    konv_kas = 0.90
    if cfo0 is not None and ni0 > 0:
        konv_kas = max(0.50, min(1.30, cfo0 / ni0))
    konv_kas = max(konv_kas, min_konversi_kas)
    cfo1 = ni1 * konv_kas + depr0 * 0.2 if ni1 > 0 else ni1 + depr0

    return {
        "nama": nama,
        "tumbuh_pendapatan_pct": round(tumbuh_pct, 1),
        "pendapatan": round(rev1, 4),
        "hpp": round(hpp1, 4),
        "laba_kotor": round(gp1, 4),
        "margin_kotor_pct": round(gm1, 1),
        "beban_usaha": round(opex1, 4),
        "ebitda": round(ebitda1, 4),
        "beban_bunga": round(bunga0, 4),
        "beban_pajak": round(pajak1, 4),
        "laba_bersih": round(ni1, 4),
        "margin_bersih_pct": round(ni1 / rev1 * 100.0, 1) if rev1 else 0.0,
        "arus_kas_operasi": round(cfo1, 4),
        "pagu_hpp_bulanan": round(hpp1 / 12.0, 4),
        "pagu_opex_bulanan": round(opex1 / 12.0, 4),
    }


def bangun_target_bulanan(skenario_utama: dict[str, Any], tahun: int, bobot: list[float]) -> list[dict[str, Any]]:
    baris: list[dict[str, Any]] = []
    for idx in range(12):
        w = bobot[idx] if idx < len(bobot) else (1.0 / 12.0)
        baris.append({
            "bulan": f"{tahun}-{idx + 1:02d}",
            "bobot_pct": round(w * 100.0, 1),
            "pendapatan": round(skenario_utama["pendapatan"] * w, 2),
            "laba_kotor": round(skenario_utama["laba_kotor"] * w, 2),
            "beban_usaha": round(skenario_utama["beban_usaha"] / 12.0, 2),
            "ebitda": round(skenario_utama["ebitda"] * w, 2),
            "laba_bersih": round(skenario_utama["laba_bersih"] * w, 2),
            "arus_kas_operasi": round(skenario_utama["arus_kas_operasi"] * w, 2),
        })
    return baris


def _tebak_tahun_berikut(periode_basis: str) -> int:
    m = re.search(r"(20\d{2})", str(periode_basis or ""))
    return int(m.group(1)) + 1 if m else 2026


def susun_markdown(hasil: dict[str, Any]) -> str:
    m = hasil["meta"]
    sat, sam = m["satuan"], m["samaran"]
    f = lambda v: fmt_uang(v, sat, sam)
    b = hasil["basis"]
    sks = hasil["skenario"]
    mod = sks[1]

    L = [
        f"# RKAP & Budget Tahunan {m['tahun_target']}: {m['perusahaan']}",
        "",
        f"- **Basis Historis**: {m['periode_basis'] or '-'} (Pendapatan {f(b['pendapatan'])}, Laba Bersih {f(b['laba_bersih'])})",
        f"- **Target Skenario Moderat ({m['tahun_target']})**: Pendapatan **{f(mod['pendapatan'])}** (+{mod['tumbuh_pendapatan_pct']}%), "
        f"Laba Bersih **{f(mod['laba_bersih'])}** (Margin {mod['margin_bersih_pct']}%), Arus Kas Operasi **{f(mod['arus_kas_operasi'])}**.",
        f"- **Pagu Biaya Bulanan Maksimal (Moderat)**: HPP **{f(mod['pagu_hpp_bulanan'])}/bln** | Beban Usaha **{f(mod['pagu_opex_bulanan'])}/bln**.",
        f"- **Distribusi 12 Bulan**: {m['mode_musiman']}.",
        "",
        "## 1. Perbandingan 3 Skenario RKAP",
        "",
        "| Pos Keuangan | Basis Historis | Konservatif | Moderat (Utama) | Agresif |",
        "|---|---:|---:|---:|---:|",
        f"| Pendapatan | {f(b['pendapatan'])} | {f(sks[0]['pendapatan'])} (+{sks[0]['tumbuh_pendapatan_pct']}%) | **{f(sks[1]['pendapatan'])} (+{sks[1]['tumbuh_pendapatan_pct']}%)** | {f(sks[2]['pendapatan'])} (+{sks[2]['tumbuh_pendapatan_pct']}%) |",
        f"| HPP | {f(b['hpp'])} | {f(sks[0]['hpp'])} | **{f(sks[1]['hpp'])}** | {f(sks[2]['hpp'])} |",
        f"| Laba Kotor (Margin) | {f(b['laba_kotor'])} | {f(sks[0]['laba_kotor'])} ({sks[0]['margin_kotor_pct']}%) | **{f(sks[1]['laba_kotor'])} ({sks[1]['margin_kotor_pct']}%)** | {f(sks[2]['laba_kotor'])} ({sks[2]['margin_kotor_pct']}%) |",
        f"| Beban Usaha | {f(b['beban_usaha'])} | {f(sks[0]['beban_usaha'])} | **{f(sks[1]['beban_usaha'])}** | {f(sks[2]['beban_usaha'])} |",
        f"| Laba Bersih (Margin) | {f(b['laba_bersih'])} | {f(sks[0]['laba_bersih'])} ({sks[0]['margin_bersih_pct']}%) | **{f(sks[1]['laba_bersih'])} ({sks[1]['margin_bersih_pct']}%)** | {f(sks[2]['laba_bersih'])} ({sks[2]['margin_bersih_pct']}%) |",
        f"| Estimasi Arus Kas Operasi | {f(b['arus_kas_operasi'])} | {f(sks[0]['arus_kas_operasi'])} | **{f(sks[1]['arus_kas_operasi'])}** | {f(sks[2]['arus_kas_operasi'])} |",
        "",
        f"## 2. Target Bulanan {m['tahun_target']} (Skenario Moderat — Siap Sheet `Target`)",
        "",
        "| Bulan | Pendapatan | Laba Kotor | Pagu Beban Usaha | Laba Bersih | Arus Kas Operasi |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in hasil["target_bulanan"]:
        L.append(
            f"| {r['bulan']} | {f(r['pendapatan'])} | {f(r['laba_kotor'])} | {f(r['beban_usaha'])} | {f(r['laba_bersih'])} | {f(r['arus_kas_operasi'])} |"
        )
    L += [
        "",
        "_Alat bantu penyusunan anggaran; penetapan target akhir, belanja modal, dan pagu departemen diputuskan oleh direksi._",
        "",
        "Disusun dengan TQ Board Insight | totalquality.co.id",
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Penyusunan RKAP & Budget Tahunan (3 Skenario + Target 12 Bulan)")
    ap.add_argument("--rasio", type=Path, required=True, help="rasio.json atau laporan.json")
    ap.add_argument("--tahun-target", type=int, default=None, help="Tahun anggaran target (default: tahun basis + 1)")
    ap.add_argument("--tumbuh-konservatif", type=float, default=3.0)
    ap.add_argument("--tumbuh-moderat", type=float, default=10.0)
    ap.add_argument("--tumbuh-agresif", type=float, default=18.0)
    ap.add_argument("--efisiensi-hpp-poin", type=float, default=0.5)
    ap.add_argument("--efisiensi-opex-pct", type=float, default=3.0)
    ap.add_argument("--preferensi", type=Path)
    ap.add_argument("--gaya", choices=["ringkas", "detail", "checklist"], default="ringkas")
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--out-target-csv", type=Path, help="CSV target 12 bulan siap salin ke sheet Target laporan-analisa")
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    try:
        basis = ekstrak_basis_historis(a.rasio)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1

    tahun = a.tahun_target or _tebak_tahun_berikut(basis["periode_basis"])
    sk_kon = proyeksi_skenario(basis, "Konservatif", a.tumbuh_konservatif, 0.0, 0.5, 0.0, 0.80)
    sk_mod = proyeksi_skenario(basis, "Moderat", a.tumbuh_moderat, a.efisiensi_hpp_poin, 0.7, a.efisiensi_opex_pct, 0.85)
    sk_agr = proyeksi_skenario(basis, "Agresif", a.tumbuh_agresif, a.efisiensi_hpp_poin * 1.5, 0.85, 0.0, 0.90)
    target_bln = bangun_target_bulanan(sk_mod, tahun, basis["bobot_musiman"])

    hasil = {
        "versi": "1.0.0",
        "meta": {
            "perusahaan": basis["perusahaan"],
            "periode_basis": basis["periode_basis"],
            "tahun_target": tahun,
            "satuan": basis["satuan"],
            "samaran": basis["samaran"],
            "mode_musiman": basis["mode_musiman"],
        },
        "basis": {k: basis[k] for k in ("pendapatan", "hpp", "laba_kotor", "beban_usaha", "laba_bersih", "arus_kas_operasi")},
        "skenario": [sk_kon, sk_mod, sk_agr],
        "target_bulanan": target_bln,
    }
    md = susun_markdown(hasil)

    if a.out_md:
        a.out_md.parent.mkdir(parents=True, exist_ok=True)
        a.out_md.write_text(md, encoding="utf-8")
    if a.out_json:
        a.out_json.parent.mkdir(parents=True, exist_ok=True)
        a.out_json.write_text(json.dumps(hasil, indent=2, ensure_ascii=False), encoding="utf-8")
    if a.out_target_csv:
        a.out_target_csv.parent.mkdir(parents=True, exist_ok=True)
        with a.out_target_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["bulan", "pendapatan", "laba_kotor", "beban_usaha", "ebitda", "laba_bersih", "arus_kas_operasi"])
            w.writeheader()
            for r in target_bln:
                w.writerow({k: r[k] for k in w.fieldnames})
    if not a.diam:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
