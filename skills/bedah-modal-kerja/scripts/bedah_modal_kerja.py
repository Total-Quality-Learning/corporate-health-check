#!/usr/bin/env python3
"""Bedah Modal Kerja deterministik: Aging Piutang (AR), Umur Stok & ABC, serta Simulasi Kas Cair.

Pemakaian (dari root repo):
    python skills/bedah-modal-kerja/scripts/bedah_modal_kerja.py \
        --piutang skills/bedah-modal-kerja/templates/template-piutang-aging.csv \
        --stok skills/bedah-modal-kerja/templates/template-stok-umur.csv \
        --rasio rasio.json --out-md hasil/modal-kerja.md --out-json hasil/modal-kerja.json

Pustaka standar Python (openpyxl hanya diperlukan bila input berformat .xlsx).
"""
from __future__ import annotations

import argparse
import csv
import json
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


def parse_angka(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s or s.lower() in ("-", "--", "n/a", "na", "null"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("Rp", "").replace("rp", "").replace("IDR", "").replace(" ", "")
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


def _baca_tabel(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Berkas tidak ditemukan: {path}")
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError as exc:
            raise RuntimeError("Membaca .xlsx membutuhkan openpyxl (jalankan: python tools/setup.py).") from exc
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        teks = path.read_text(encoding="utf-8-sig")
        sampel = "\n".join(teks.splitlines()[:10])
        delim = "\t" if ext == ".tsv" else (";" if sampel.count(";") > sampel.count(",") else ",")
        rows = list(csv.reader(teks.splitlines(), delimiter=delim))

    rows = [r for r in rows if r and any(c not in (None, "") for c in r)]
    if len(rows) < 2:
        raise ValueError(f"Berkas {path.name} tidak memiliki baris data yang cukup.")
    head = [str(c or "").strip().lower().replace(" ", "_").replace("-", "_") for c in rows[0]]
    out: list[dict[str, Any]] = []
    for r in rows[1:]:
        ent: dict[str, Any] = {}
        for i, h in enumerate(head):
            if h:
                ent[h] = r[i] if i < len(r) else None
        out.append(ent)
    return out


def _ambil_kol(row: dict[str, Any], kandidat: tuple[str, ...]) -> Any:
    for k in kandidat:
        if k in row and row[k] not in (None, ""):
            return row[k]
    return None


def analisa_piutang(path: Path) -> dict[str, Any]:
    rows = _baca_tabel(path)
    agregat: dict[str, dict[str, Any]] = {}
    for r in rows:
        nama = str(_ambil_kol(r, ("pelanggan", "customer", "nama_pelanggan", "debitur", "nama")) or "").strip()
        if not nama:
            continue
        segmen = str(_ambil_kol(r, ("segmen", "kanal", "channel", "wilayah", "kategori")) or "-").strip()
        b0 = parse_angka(_ambil_kol(r, ("0_30", "lancar", "0_30_hari", "belum_jatuh_tempo", "current")))
        b1 = parse_angka(_ambil_kol(r, ("31_60", "31_60_hari", "jt_31_60")))
        b2 = parse_angka(_ambil_kol(r, ("61_90", "61_90_hari", "jt_61_90")))
        b3 = parse_angka(_ambil_kol(r, ("lebih_90", ">90", "gt_90", "90_plus", "diatas_90", "lebih_dari_90", "jt_90_plus")))

        if all(v is None for v in (b0, b1, b2, b3)):
            nilai = parse_angka(_ambil_kol(r, ("nilai", "saldo", "jumlah", "piutang", "total", "amount"))) or 0.0
            umur = parse_angka(_ambil_kol(r, ("umur_hari", "umur", "hari", "hari_tunggakan", "aging_days"))) or 0.0
            b0 = nilai if umur <= 30 else 0.0
            b1 = nilai if 30 < umur <= 60 else 0.0
            b2 = nilai if 60 < umur <= 90 else 0.0
            b3 = nilai if umur > 90 else 0.0
        else:
            b0, b1, b2, b3 = b0 or 0.0, b1 or 0.0, b2 or 0.0, b3 or 0.0

        ent = agregat.setdefault(nama, {"pelanggan": nama, "segmen": segmen, "b0_30": 0.0, "b31_60": 0.0, "b61_90": 0.0, "b90_plus": 0.0})
        ent["b0_30"] += max(0.0, b0)
        ent["b31_60"] += max(0.0, b1)
        ent["b61_90"] += max(0.0, b2)
        ent["b90_plus"] += max(0.0, b3)

    if not agregat:
        raise ValueError(f"Tidak ada baris piutang valid pada {path.name}.")

    daftar = []
    for e in agregat.values():
        tot = e["b0_30"] + e["b31_60"] + e["b61_90"] + e["b90_plus"]
        macet60 = e["b61_90"] + e["b90_plus"]
        daftar.append({
            **e,
            "total": round(tot, 4),
            "lewat_60": round(macet60, 4),
            "porsi_lewat_60_pct": round(macet60 / tot * 100, 1) if tot > 0 else 0.0,
        })
    total_all = sum(x["total"] for x in daftar)
    for x in daftar:
        x["porsi_total_pct"] = round(x["total"] / total_all * 100, 1) if total_all > 0 else 0.0

    tot_0_30 = sum(x["b0_30"] for x in daftar)
    tot_31_60 = sum(x["b31_60"] for x in daftar)
    tot_61_90 = sum(x["b61_90"] for x in daftar)
    tot_90 = sum(x["b90_plus"] for x in daftar)
    tot_60_plus = tot_61_90 + tot_90
    pct_60 = round(tot_60_plus / total_all * 100, 1) if total_all > 0 else 0.0
    pct_90 = round(tot_90 / total_all * 100, 1) if total_all > 0 else 0.0

    urut_total = sorted(daftar, key=lambda x: x["total"], reverse=True)
    top1_pct = urut_total[0]["porsi_total_pct"] if urut_total else 0.0
    top5_pct = round(sum(x["porsi_total_pct"] for x in urut_total[:5]), 1)
    top10_pct = round(sum(x["porsi_total_pct"] for x in urut_total[:10]), 1)

    if pct_60 > 30 or pct_90 > 15:
        status_aging = "Kritis"
    elif pct_60 >= 15 or pct_90 >= 5:
        status_aging = "Perlu perhatian"
    else:
        status_aging = "Aman"

    if top1_pct > 30 or top5_pct > 75:
        status_konsentrasi = "Kritis"
    elif top1_pct >= 20 or top5_pct >= 60:
        status_konsentrasi = "Perlu perhatian"
    else:
        status_konsentrasi = "Aman"

    prioritas_tagih = sorted([x for x in daftar if x["lewat_60"] > 0], key=lambda x: (x["b90_plus"], x["lewat_60"]), reverse=True)[:10]
    return {
        "sumber": path.name,
        "jumlah_pelanggan": len(daftar),
        "total_piutang": round(total_all, 4),
        "bucket": {
            "0_30": {"nilai": round(tot_0_30, 4), "porsi_pct": round(tot_0_30 / total_all * 100, 1) if total_all > 0 else 0.0},
            "31_60": {"nilai": round(tot_31_60, 4), "porsi_pct": round(tot_31_60 / total_all * 100, 1) if total_all > 0 else 0.0},
            "61_90": {"nilai": round(tot_61_90, 4), "porsi_pct": round(tot_61_90 / total_all * 100, 1) if total_all > 0 else 0.0},
            "lebih_90": {"nilai": round(tot_90, 4), "porsi_pct": pct_90},
        },
        "lewat_60_nilai": round(tot_60_plus, 4),
        "lewat_60_pct": pct_60,
        "lebih_90_nilai": round(tot_90, 4),
        "lebih_90_pct": pct_90,
        "konsentrasi": {
            "top1_pelanggan": urut_total[0]["pelanggan"] if urut_total else "-",
            "top1_pct": top1_pct,
            "top5_pct": top5_pct,
            "top10_pct": top10_pct,
            "status": status_konsentrasi,
        },
        "status": status_aging,
        "top_pelanggan": urut_total[:10],
        "prioritas_penagihan": prioritas_tagih,
    }


def analisa_stok(path: Path) -> dict[str, Any]:
    rows = _baca_tabel(path)
    items: list[dict[str, Any]] = []
    for r in rows:
        sku = str(_ambil_kol(r, ("sku", "kode", "kode_barang", "item")) or "").strip()
        nama = str(_ambil_kol(r, ("nama", "nama_barang", "produk", "deskripsi")) or sku).strip()
        if not sku and not nama:
            continue
        kat = str(_ambil_kol(r, ("kategori", "kelompok", "jenis", "gudang")) or "-").strip()
        nilai = parse_angka(_ambil_kol(r, ("nilai", "nilai_stok", "total_nilai", "saldo", "value")))
        qty = parse_angka(_ambil_kol(r, ("qty", "jumlah", "kuantitas", "stok")))
        harga = parse_angka(_ambil_kol(r, ("harga_satuan", "hpp_satuan", "harga", "unit_cost")))
        if nilai is None and qty is not None and harga is not None:
            nilai = qty * harga
        if nilai is None or nilai < 0:
            continue
        umur = parse_angka(_ambil_kol(r, ("umur_hari", "hari_tanpa_gerak", "hari_stok", "umur", "aging_days"))) or 0.0
        if umur > 120:
            status_umur = "Mati (>120 hr)"
        elif umur > 60:
            status_umur = "Lambat (61-120 hr)"
        else:
            status_umur = "Lancar (<=60 hr)"
        items.append({
            "sku": sku or nama,
            "nama": nama,
            "kategori": kat,
            "qty": qty,
            "nilai": round(nilai, 4),
            "umur_hari": round(umur, 1),
            "status_umur": status_umur,
        })

    if not items:
        raise ValueError(f"Tidak ada baris persediaan valid pada {path.name}.")

    items.sort(key=lambda x: x["nilai"], reverse=True)
    total_all = sum(x["nilai"] for x in items)
    kum = 0.0
    abc_ringkas = {"A": {"jumlah": 0, "nilai": 0.0}, "B": {"jumlah": 0, "nilai": 0.0}, "C": {"jumlah": 0, "nilai": 0.0}}
    for it in items:
        porsi = it["nilai"] / total_all * 100 if total_all > 0 else 0.0
        prev_kum = kum
        kum += porsi
        kelas = "A" if prev_kum < 80 else ("B" if prev_kum < 95 else "C")
        it["porsi_pct"] = round(porsi, 1)
        it["kelas_abc"] = kelas
        abc_ringkas[kelas]["jumlah"] += 1
        abc_ringkas[kelas]["nilai"] = round(abc_ringkas[kelas]["nilai"] + it["nilai"], 4)

    for k in abc_ringkas:
        abc_ringkas[k]["porsi_pct"] = round(abc_ringkas[k]["nilai"] / total_all * 100, 1) if total_all > 0 else 0.0

    lancar = sum(x["nilai"] for x in items if x["umur_hari"] <= 60)
    lambat = sum(x["nilai"] for x in items if 60 < x["umur_hari"] <= 120)
    mati = sum(x["nilai"] for x in items if x["umur_hari"] > 120)
    pct_mati = round(mati / total_all * 100, 1) if total_all > 0 else 0.0
    pct_lambat = round(lambat / total_all * 100, 1) if total_all > 0 else 0.0

    if pct_mati > 20:
        status_stok = "Kritis"
    elif pct_mati >= 10 or (pct_mati + pct_lambat) >= 35:
        status_stok = "Perlu perhatian"
    else:
        status_stok = "Aman"

    prioritas_cuci = sorted([x for x in items if x["umur_hari"] > 60], key=lambda x: (x["umur_hari"] > 120, x["nilai"]), reverse=True)[:10]
    return {
        "sumber": path.name,
        "jumlah_sku": len(items),
        "total_stok": round(total_all, 4),
        "umur": {
            "lancar_0_60": {"nilai": round(lancar, 4), "porsi_pct": round(lancar / total_all * 100, 1) if total_all > 0 else 0.0},
            "lambat_61_120": {"nilai": round(lambat, 4), "porsi_pct": pct_lambat},
            "mati_lebih_120": {"nilai": round(mati, 4), "porsi_pct": pct_mati},
        },
        "abc": abc_ringkas,
        "status": status_stok,
        "prioritas_likuidasi": prioritas_cuci,
    }


def _ekstrak_basis_lk(path: Path | None) -> dict[str, Any]:
    if not path:
        return {}
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    meta = raw.get("meta") or {}
    out: dict[str, Any] = {
        "perusahaan": meta.get("perusahaan") or raw.get("perusahaan") or "",
        "satuan": meta.get("satuan") or "juta",
        "samaran": bool(meta.get("samaran")),
    }
    if "rasio" in raw and "pos_utama" in raw:
        per = (meta.get("periode") or [""])[-1]
        pos = raw.get("pos_utama") or {}
        ras = raw.get("rasio") or {}
        out["periode"] = per
        rev = (pos.get("pendapatan", {}).get("nilai") or {}).get(per)
        gp = (pos.get("laba_kotor", {}).get("nilai") or {}).get(per)
        hpp = (pos.get("beban_pokok_penjualan", {}).get("nilai") or {}).get(per)
        if hpp is None and rev is not None and gp is not None:
            hpp = rev - gp
        out["pendapatan"] = rev
        out["hpp"] = hpp
        out["dso"] = (ras.get("dso", {}).get("nilai") or {}).get(per)
        out["dio"] = (ras.get("dio", {}).get("nilai") or {}).get(per)
        out["dpo"] = (ras.get("dpo", {}).get("nilai") or {}).get(per)
        out["ccc"] = (ras.get("ccc", {}).get("nilai") or {}).get(per)
    elif "seri" in raw or "kpi" in raw or "bulanan" in raw:
        # laporan.json (bulanan -> setahunkan 12 bulan terakhir bila tersedia)
        seri = raw.get("seri") if isinstance(raw.get("seri"), dict) else {}
        bul = raw.get("bulanan") if isinstance(raw.get("bulanan"), dict) else {}
        rev_list = [float(v) for v in (seri.get("pendapatan") or []) if v is not None]
        if not rev_list and isinstance(bul.get("pendapatan"), list):
            rev_list = [float(v) for v in bul["pendapatan"] if v is not None]
        if rev_list:
            n = min(12, len(rev_list))
            out["pendapatan"] = sum(rev_list[-n:]) * (12.0 / n)

        hpp_list = [float(v) for v in (bul.get("hpp") or []) if v is not None] if isinstance(bul.get("hpp"), list) else []
        if hpp_list:
            n = min(12, len(hpp_list))
            out["hpp"] = sum(hpp_list[-n:]) * (12.0 / n)
        elif rev_list and isinstance(seri.get("gm"), list) and len(seri["gm"]) >= len(rev_list):
            gm_tail = seri["gm"][-len(rev_list):]
            n = min(12, len(rev_list))
            hpp_est = [
                r * (1.0 - float(g) / 100.0)
                for r, g in zip(rev_list[-n:], gm_tail[-n:])
                if r is not None and g is not None
            ]
            if hpp_est:
                out["hpp"] = sum(hpp_est) * (12.0 / len(hpp_est))

        out["periode"] = meta.get("bulan_aktif") or ""
        kpi_root = raw.get("kpi") or {}
        kpi_rows = (
            ((kpi_root.get("ytd") or {}).get("yoy"))
            or ((kpi_root.get("month") or {}).get("yoy"))
            or ((kpi_root.get("month") or {}).get("prev"))
            or []
        )
        for k in kpi_rows:
            if k.get("key") in ("dso", "dio", "dpo", "ccc"):
                out[k["key"]] = k.get("v")
        if out.get("hpp") is None and out.get("pendapatan") is not None:
            gm_kpi = next((k.get("v") for k in kpi_rows if k.get("key") == "gross_margin"), None)
            if gm_kpi is not None:
                out["hpp"] = out["pendapatan"] * (1.0 - float(gm_kpi) / 100.0)
    return out


def hitung_simulasi_kas(
    ar: dict[str, Any] | None,
    inv: dict[str, Any] | None,
    basis_lk: dict[str, Any],
    target_dso_turun: float,
    target_dio_turun: float,
    diskon_stok_pct: float,
) -> dict[str, Any]:
    konservatif = 0.0
    target = 0.0
    rincian: list[dict[str, Any]] = []

    if ar:
        macet60 = ar["lewat_60_nilai"]
        c_kon = round(macet60 * 0.50, 4)
        c_tgt = round(macet60 * 0.80, 4)
        konservatif += c_kon
        target += c_tgt
        rincian.append({
            "sumber": "Penagihan piutang lewat >60 hari",
            "basis": macet60,
            "asumsi_konservatif": "50% tertagih",
            "kas_konservatif": c_kon,
            "asumsi_target": "80% tertagih",
            "kas_target": c_tgt,
        })

    if inv:
        mati = inv["umur"]["mati_lebih_120"]["nilai"]
        lambat = inv["umur"]["lambat_61_120"]["nilai"]
        faktor_bersih = max(0.0, 1.0 - diskon_stok_pct / 100.0)
        c_kon = round(mati * 0.50 * faktor_bersih, 4)
        c_tgt = round((mati * 0.80 + lambat * 0.30) * faktor_bersih, 4)
        konservatif += c_kon
        target += c_tgt
        rincian.append({
            "sumber": f"Likuidasi stok mati/lambat (diskon {diskon_stok_pct:g}%)",
            "basis": round(mati + lambat, 4),
            "asumsi_konservatif": "50% stok >120 hr terjual",
            "kas_konservatif": c_kon,
            "asumsi_target": "80% stok >120 hr + 30% stok 61-120 hr",
            "kas_target": c_tgt,
        })

    siklus_lk: dict[str, Any] = {}
    rev = basis_lk.get("pendapatan")
    hpp = basis_lk.get("hpp")
    if rev is not None and rev > 0 and target_dso_turun > 0:
        siklus_lk["dso_turun_hari"] = target_dso_turun
        siklus_lk["kas_dari_dso"] = round(rev / 365.0 * target_dso_turun, 4)
    if hpp is not None and hpp > 0 and target_dio_turun > 0:
        siklus_lk["dio_turun_hari"] = target_dio_turun
        siklus_lk["kas_dari_dio"] = round(hpp / 365.0 * target_dio_turun, 4)
    if siklus_lk:
        siklus_lk["total_kas_siklus"] = round(
            (siklus_lk.get("kas_dari_dso") or 0.0) + (siklus_lk.get("kas_dari_dio") or 0.0), 4
        )

    return {
        "diskon_stok_pct": diskon_stok_pct,
        "total_kas_konservatif": round(konservatif, 4),
        "total_kas_target": round(target, 4),
        "rincian": rincian,
        "simulasi_siklus_lk": siklus_lk,
    }


def susun_markdown(hasil: dict[str, Any], gaya: str = "ringkas") -> str:
    meta = hasil["meta"]
    sat = meta["satuan"]
    samar = meta["samaran"]
    ar = hasil.get("piutang")
    inv = hasil.get("persediaan")
    sim = hasil["simulasi_kas"]
    perlu_data = hasil["perlu_data"]

    f = lambda v: fmt_uang(v, sat, samar)
    L = [
        f"# Bedah Modal Kerja: {meta['perusahaan'] or 'Perusahaan'}",
        "",
        f"- **Status Umum**: **{hasil['status_umum']}**",
        f"- **Satuan**: {sat}" + (" (disamarkan)" if samar else ""),
        f"- **Potensi Kas Cair (Operasional)**: **{f(sim['total_kas_konservatif'])}** (konservatif) s.d. **{f(sim['total_kas_target'])}** (target)",
    ]
    if sim["simulasi_siklus_lk"]:
        sk = sim["simulasi_siklus_lk"]
        L.append(
            f"- **Simulasi Perbaikan Siklus LK**: turun DSO {sk.get('dso_turun_hari', 0):g} hr + DIO {sk.get('dio_turun_hari', 0):g} hr "
            f"membebaskan kas **{f(sk.get('total_kas_siklus'))}**"
        )

    if ar:
        b = ar["bucket"]
        L += [
            "",
            f"## 1. Aging Piutang & Risiko Konsentrasi ({ar['status']})",
            "",
            f"Total piutang **{f(ar['total_piutang'])}** dari **{ar['jumlah_pelanggan']} pelanggan**. "
            f"Piutang lewat `>60 hari` sebesar **{f(ar['lewat_60_nilai'])} ({ar['lewat_60_pct']}%)**, "
            f"dengan macet `>90 hari` sebesar **{f(ar['lebih_90_nilai'])} ({ar['lebih_90_pct']}%)**.",
            f"Konsentrasi: pelanggan terbesar ({ar['konsentrasi']['top1_pelanggan']}) memegang **{ar['konsentrasi']['top1_pct']}%**, "
            f"Top 5 memegang **{ar['konsentrasi']['top5_pct']}%** (status konsentrasi: **{ar['konsentrasi']['status']}**).",
            "",
            "| Bucket Umur Piutang | Nilai | Porsi |",
            "|---|---:|---:|",
            f"| 0-30 hari (Lancar) | {f(b['0_30']['nilai'])} | {b['0_30']['porsi_pct']}% |",
            f"| 31-60 hari | {f(b['31_60']['nilai'])} | {b['31_60']['porsi_pct']}% |",
            f"| 61-90 hari (Waspada) | {f(b['61_90']['nilai'])} | {b['61_90']['porsi_pct']}% |",
            f"| >90 hari (Macet) | {f(b['lebih_90']['nilai'])} | {b['lebih_90']['porsi_pct']}% |",
        ]
        if ar["prioritas_penagihan"]:
            batas = 5 if gaya == "ringkas" else 10
            L += [
                "",
                "### Prioritas Penagihan Minggu Ini",
                "",
                "| Pelanggan | Segmen | Total Piutang | >60 Hari | >90 Hari | Porsi Total |",
                "|---|---|---:|---:|---:|---:|",
            ]
            for p in ar["prioritas_penagihan"][:batas]:
                L.append(
                    f"| {p['pelanggan']} | {p['segmen']} | {f(p['total'])} | {f(p['lewat_60'])} | {f(p['b90_plus'])} | {p['porsi_total_pct']}% |"
                )
    else:
        L += ["", "## 1. Aging Piutang", "", "**PERLU DATA**: belum ada berkas aging piutang (`--piutang`)."]

    if inv:
        u = inv["umur"]
        abc = inv["abc"]
        L += [
            "",
            f"## 2. Umur Persediaan & Klasifikasi ABC ({inv['status']})",
            "",
            f"Total stok **{f(inv['total_stok'])}** dari **{inv['jumlah_sku']} SKU**. "
            f"Stok mati (`>120 hari`) sebesar **{f(u['mati_lebih_120']['nilai'])} ({u['mati_lebih_120']['porsi_pct']}%)**, "
            f"stok lambat (`61-120 hari`) sebesar **{f(u['lambat_61_120']['nilai'])} ({u['lambat_61_120']['porsi_pct']}%)**.",
            "",
            "| Kelompok Umur Stok | Nilai | Porsi |",
            "|---|---:|---:|",
            f"| Lancar (<=60 hari) | {f(u['lancar_0_60']['nilai'])} | {u['lancar_0_60']['porsi_pct']}% |",
            f"| Lambat (61-120 hari) | {f(u['lambat_61_120']['nilai'])} | {u['lambat_61_120']['porsi_pct']}% |",
            f"| Mati (>120 hari) | {f(u['mati_lebih_120']['nilai'])} | {u['mati_lebih_120']['porsi_pct']}% |",
            "",
            f"Distribusi ABC: Kelas A ({abc['A']['jumlah']} SKU, {abc['A']['porsi_pct']}%), "
            f"Kelas B ({abc['B']['jumlah']} SKU, {abc['B']['porsi_pct']}%), "
            f"Kelas C ({abc['C']['jumlah']} SKU, {abc['C']['porsi_pct']}%).",
        ]
        if inv["prioritas_likuidasi"]:
            batas = 5 if gaya == "ringkas" else 10
            L += [
                "",
                "### Prioritas Cuci Gudang / Hentikan PO",
                "",
                "| SKU | Nama | Kelas | Umur (hr) | Nilai Stok | Status |",
                "|---|---|---|---:|---:|---|",
            ]
            for s in inv["prioritas_likuidasi"][:batas]:
                L.append(
                    f"| {s['sku']} | {s['nama']} | {s['kelas_abc']} | {s['umur_hari']:g} | {f(s['nilai'])} | {s['status_umur']} |"
                )
    else:
        L += ["", "## 2. Umur Persediaan", "", "**PERLU DATA**: belum ada berkas umur persediaan (`--stok`)."]

    L += [
        "",
        "## 3. Simulasi Potensi Kas Cair",
        "",
        "| Sumber Pencairan | Basis | Konservatif | Target |",
        "|---|---:|---:|---:|",
    ]
    for r in sim["rincian"]:
        L.append(
            f"| {r['sumber']} | {f(r['basis'])} | {f(r['kas_konservatif'])} ({r['asumsi_konservatif']}) | {f(r['kas_target'])} ({r['asumsi_target']}) |"
        )
    L.append(f"| **Total Potensi Kas Cair** | - | **{f(sim['total_kas_konservatif'])}** | **{f(sim['total_kas_target'])}** |")

    if perlu_data:
        L += ["", "## Bagian PERLU DATA", ""]
        for item in perlu_data:
            L.append(f"- {item}")

    L += [
        "",
        "_Alat bantu analisis operasional; keputusan diskon, penghapusan piutang, dan kebijakan kredit ditetapkan oleh direksi._",
        "",
        "Disusun dengan TQ Board Insight | totalquality.co.id",
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Bedah Modal Kerja: Aging Piutang, Stok Mati, & Simulasi Kas Cair")
    ap.add_argument("--piutang", type=Path, help="Berkas aging piutang (.csv/.tsv/.xlsx)")
    ap.add_argument("--stok", type=Path, help="Berkas umur persediaan (.csv/.tsv/.xlsx)")
    ap.add_argument("--rasio", type=Path, help="Opsional: rasio.json atau laporan.json untuk simulasi DSO/DIO")
    ap.add_argument("--preferensi", type=Path, help="Opsional: preferensi.json (tampilan-direksi)")
    ap.add_argument("--perusahaan", default="", help="Nama perusahaan (override)")
    ap.add_argument("--satuan", default="", help="Satuan angka: juta | ribu | miliar | rupiah | unit samaran")
    ap.add_argument("--gaya", choices=["ringkas", "detail", "checklist"], default="")
    ap.add_argument("--target-dso-turun", type=float, default=15.0, help="Target penurunan DSO (hari, default: 15)")
    ap.add_argument("--target-dio-turun", type=float, default=20.0, help="Target penurunan DIO (hari, default: 20)")
    ap.add_argument("--diskon-stok-pct", type=float, default=25.0, help="Asumsi diskon likuidasi stok mati (%%, default: 25)")
    ap.add_argument("--out-md", type=Path, help="Berkas Markdown keluaran")
    ap.add_argument("--out-json", type=Path, help="Berkas JSON keluaran")
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    if not a.piutang and not a.stok:
        ap.error("Berikan minimal --piutang atau --stok untuk dibedah.")

    gaya = a.gaya or "ringkas"
    if a.preferensi and a.preferensi.is_file() and not a.gaya:
        pref = json.loads(a.preferensi.read_text(encoding="utf-8"))
        gaya = pref.get("gaya") or gaya

    try:
        basis_lk = _ekstrak_basis_lk(a.rasio) if a.rasio else {}
        ar = analisa_piutang(a.piutang) if a.piutang else None
        inv = analisa_stok(a.stok) if a.stok else None
    except (FileNotFoundError, ValueError, RuntimeError, json.JSONDecodeError) as e:
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1

    satuan = a.satuan or basis_lk.get("satuan") or "juta"
    samaran = bool(basis_lk.get("samaran")) or ("samaran" in satuan.lower())
    perusahaan = a.perusahaan or basis_lk.get("perusahaan") or "Perusahaan"

    sim = hitung_simulasi_kas(ar, inv, basis_lk, a.target_dso_turun, a.target_dio_turun, a.diskon_stok_pct)
    status_list = [x["status"] for x in (ar, inv) if x]
    if ar:
        status_list.append(ar["konsentrasi"]["status"])
    if "Kritis" in status_list:
        status_umum = "Kritis"
    elif "Perlu perhatian" in status_list:
        status_umum = "Perlu perhatian"
    else:
        status_umum = "Aman"

    perlu_data = []
    if not ar:
        perlu_data.append("Rincian aging piutang per pelanggan (--piutang)")
    if not inv:
        perlu_data.append("Rincian umur persediaan per SKU (--stok)")
    if not basis_lk:
        perlu_data.append("Data LK (rasio.json / laporan.json) untuk simulasi kas berbasis penurunan hari DSO/DIO")

    hasil = {
        "versi": "1.0.0",
        "meta": {"perusahaan": perusahaan, "satuan": satuan, "samaran": samaran, "periode": basis_lk.get("periode", "")},
        "status_umum": status_umum,
        "piutang": ar,
        "persediaan": inv,
        "basis_lk": basis_lk,
        "simulasi_kas": sim,
        "perlu_data": perlu_data,
    }
    md = susun_markdown(hasil, gaya=gaya)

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
