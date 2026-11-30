#!/usr/bin/env python3
"""Analisis Profitabilitas Produk & Pelanggan: Price Waterfall, Pareto 80/20, 4 Kuadran, & Simulasi Harga/Diskon.

Pemakaian (dari root repo):
    python skills/profitabilitas-produk-pelanggan/scripts/analisa_profitabilitas.py \
        --input skills/profitabilitas-produk-pelanggan/templates/template-penjualan-margin.csv \
        --out-md hasil/profitabilitas.md --out-json hasil/profitabilitas.json
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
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
    return [{head[i]: (r[i] if i < len(r) else None) for i in range(len(head)) if head[i]} for r in rows[1:]]


def _kol(r: dict[str, Any], cands: tuple[str, ...]) -> Any:
    for c in cands:
        if c in r and r[c] not in (None, ""):
            return r[c]
    return None


def _agregasi_dimensi(baris: list[dict[str, Any]], kunci: str) -> dict[str, Any]:
    grup: dict[str, dict[str, float]] = {}
    for b in baris:
        nama = b[kunci]
        g = grup.setdefault(nama, {"bruto": 0.0, "diskon": 0.0, "retur": 0.0, "neto": 0.0, "hpp": 0.0, "laba": 0.0})
        for f in ("bruto", "diskon", "retur", "neto", "hpp", "laba"):
            g[f] += b[f]

    items = []
    tot_laba_pos = sum(max(0.0, g["laba"]) for g in grup.values())
    tot_neto = sum(g["neto"] for g in grup.values())
    for nama, g in grup.items():
        gm_pct = round(g["laba"] / g["neto"] * 100, 1) if g["neto"] > 0 else 0.0
        bocor = g["diskon"] + g["retur"]
        bocor_pct = round(bocor / g["bruto"] * 100, 1) if g["bruto"] > 0 else 0.0
        items.append({
            "nama": nama,
            "omzet_bruto": round(g["bruto"], 4),
            "diskon": round(g["diskon"], 4),
            "retur": round(g["retur"], 4),
            "omzet_neto": round(g["neto"], 4),
            "hpp": round(g["hpp"], 4),
            "laba_kotor": round(g["laba"], 4),
            "margin_kotor_pct": gm_pct,
            "kebocoran_pct": bocor_pct,
            "porsi_omzet_pct": round(g["neto"] / tot_neto * 100, 1) if tot_neto > 0 else 0.0,
        })

    med_neto = statistics.median([x["omzet_neto"] for x in items]) if items else 0.0
    med_gm = statistics.median([x["margin_kotor_pct"] for x in items]) if items else 0.0
    hitung_k = {"Bintang": 0, "Volume Tipis": 0, "Niche Margin Tinggi": 0, "Beban / Bocor": 0}
    for x in items:
        if x["margin_kotor_pct"] <= 0:
            q = "Beban / Bocor"
        elif x["omzet_neto"] >= med_neto and x["margin_kotor_pct"] >= med_gm:
            q = "Bintang"
        elif x["omzet_neto"] >= med_neto:
            q = "Volume Tipis"
        elif x["margin_kotor_pct"] >= med_gm:
            q = "Niche Margin Tinggi"
        else:
            q = "Beban / Bocor"
        x["kuadran"] = q
        hitung_k[q] += 1

    urut_laba = sorted(items, key=lambda x: x["laba_kotor"], reverse=True)
    kum = 0.0
    jml_pareto_80 = 0
    for x in urut_laba:
        if tot_laba_pos > 0 and kum < 80.0 and x["laba_kotor"] > 0:
            kum += x["laba_kotor"] / tot_laba_pos * 100
            jml_pareto_80 += 1

    bocor_terbesar = sorted(items, key=lambda x: (x["margin_kotor_pct"] <= 0, x["diskon"] + x["retur"]), reverse=True)[:5]
    return {
        "jumlah": len(items),
        "median_omzet_neto": round(med_neto, 4),
        "median_margin_pct": round(med_gm, 1),
        "pareto_80_jumlah": jml_pareto_80,
        "pareto_80_porsi_entitas_pct": round(jml_pareto_80 / len(items) * 100, 1) if items else 0.0,
        "kuadran": hitung_k,
        "peringkat_laba": urut_laba,
        "kebocoran_terbesar": bocor_terbesar,
    }


def analisa_profitabilitas(
    path: Path,
    naik_harga_pct: float = 3.0,
    potong_diskon_pct: float = 25.0,
) -> dict[str, Any]:
    rows = _baca_tabel(path)
    baris: list[dict[str, Any]] = []
    ada_diskon = False
    ada_retur = False

    for r in rows:
        prod = str(_kol(r, ("produk", "sku", "nama_produk", "item", "barang")) or "Produk Umum").strip()
        pel = str(_kol(r, ("pelanggan", "customer", "nama_pelanggan", "kanal", "segmen")) or "Pelanggan Umum").strip()
        bruto = parse_angka(_kol(r, ("omzet_bruto", "penjualan_bruto", "gross_sales", "bruto")))
        diskon = parse_angka(_kol(r, ("diskon", "potongan", "discount")))
        retur = parse_angka(_kol(r, ("retur", "retur_penjualan", "returns")))
        neto = parse_angka(_kol(r, ("omzet_neto", "penjualan_neto", "net_sales", "penjualan", "omzet")))
        hpp = parse_angka(_kol(r, ("hpp", "beban_pokok", "cogs", "harga_pokok")))

        if diskon is not None and diskon > 0:
            ada_diskon = True
        if retur is not None and retur > 0:
            ada_retur = True
        d_val = abs(diskon or 0.0)
        r_val = abs(retur or 0.0)

        if bruto is None and neto is None:
            continue
        if bruto is None:
            bruto = (neto or 0.0) + d_val + r_val
        if neto is None:
            neto = bruto - d_val - r_val
        h_val = abs(hpp or 0.0)
        laba = neto - h_val
        baris.append({
            "produk": prod,
            "pelanggan": pel,
            "bruto": bruto,
            "diskon": d_val,
            "retur": r_val,
            "neto": neto,
            "hpp": h_val,
            "laba": laba,
        })

    if not baris:
        raise ValueError(f"Tidak ada baris penjualan valid pada {path.name}.")

    tot_bruto = sum(b["bruto"] for b in baris)
    tot_diskon = sum(b["diskon"] for b in baris)
    tot_retur = sum(b["retur"] for b in baris)
    tot_neto = sum(b["neto"] for b in baris)
    tot_hpp = sum(b["hpp"] for b in baris)
    tot_laba = sum(b["laba"] for b in baris)

    diskon_pct = round(tot_diskon / tot_bruto * 100, 1) if tot_bruto > 0 else 0.0
    retur_pct = round(tot_retur / tot_bruto * 100, 1) if tot_bruto > 0 else 0.0
    bocor_pct = round((tot_diskon + tot_retur) / tot_bruto * 100, 1) if tot_bruto > 0 else 0.0
    gm_pct = round(tot_laba / tot_neto * 100, 1) if tot_neto > 0 else 0.0

    if bocor_pct > 15 or gm_pct < 15:
        status = "Kritis"
    elif bocor_pct >= 8 or gm_pct < 25:
        status = "Perlu perhatian"
    else:
        status = "Aman"

    tambahan_naik_harga = round(tot_neto * (naik_harga_pct / 100.0), 4)
    tambahan_potong_diskon = round(tot_diskon * (potong_diskon_pct / 100.0), 4)

    perlu_data = []
    if not ada_diskon:
        perlu_data.append("Rincian nilai diskon per transaksi/produk (kolom diskon kosong)")
    if not ada_retur:
        perlu_data.append("Rincian nilai retur penjualan (kolom retur kosong)")

    return {
        "versi": "1.0.0",
        "sumber": path.name,
        "jumlah_baris": len(baris),
        "status": status,
        "waterfall": {
            "omzet_bruto": round(tot_bruto, 4),
            "diskon": round(tot_diskon, 4),
            "diskon_pct_bruto": diskon_pct,
            "retur": round(tot_retur, 4),
            "retur_pct_bruto": retur_pct,
            "total_kebocoran_pct": bocor_pct,
            "omzet_neto": round(tot_neto, 4),
            "hpp": round(tot_hpp, 4),
            "laba_kotor": round(tot_laba, 4),
            "margin_kotor_pct": gm_pct,
        },
        "produk": _agregasi_dimensi(baris, "produk"),
        "pelanggan": _agregasi_dimensi(baris, "pelanggan"),
        "simulasi": {
            "naik_harga_pct": naik_harga_pct,
            "tambahan_laba_naik_harga": tambahan_naik_harga,
            "potong_diskon_pct": potong_diskon_pct,
            "tambahan_laba_potong_diskon": tambahan_potong_diskon,
            "total_gabungan": round(tambahan_naik_harga + tambahan_potong_diskon, 4),
        },
        "perlu_data": perlu_data,
    }


def susun_markdown(hasil: dict[str, Any], satuan: str = "juta", samaran: bool = False, gaya: str = "ringkas") -> str:
    w = hasil["waterfall"]
    pr = hasil["produk"]
    pl = hasil["pelanggan"]
    sim = hasil["simulasi"]
    f = lambda v: fmt_uang(v, satuan, samaran)

    L = [
        "# Bedah Profitabilitas Produk & Pelanggan",
        "",
        f"- **Status Margin & Kebocoran**: **{hasil['status']}**",
        f"- **Margin Kotor Gabungan**: **{w['margin_kotor_pct']}%** (Laba Kotor {f(w['laba_kotor'])} dari Omzet Neto {f(w['omzet_neto'])})",
        f"- **Total Kebocoran (Diskon + Retur)**: **{w['total_kebocoran_pct']}%** dari Omzet Bruto ({f(w['diskon'] + w['retur'])})",
        f"- **Pareto 80/20**: **{pr['pareto_80_jumlah']} dari {pr['jumlah']} produk** ({pr['pareto_80_porsi_entitas_pct']}%) dan **{pl['pareto_80_jumlah']} dari {pl['jumlah']} pelanggan** ({pl['pareto_80_porsi_entitas_pct']}%) menyumbang 80% laba kotor.",
        "",
        "## 1. Price Waterfall (Bruto ke Laba Kotor)",
        "",
        "| Tahap | Nilai | % thd Bruto |",
        "|---|---:|---:|",
        f"| Omzet Bruto | {f(w['omzet_bruto'])} | 100,0% |",
        f"| (-) Diskon / Potongan | -{f(w['diskon'])} | -{w['diskon_pct_bruto']}% |",
        f"| (-) Retur Penjualan | -{f(w['retur'])} | -{w['retur_pct_bruto']}% |",
        f"| **Omzet Neto** | **{f(w['omzet_neto'])}** | {round(w['omzet_neto']/w['omzet_bruto']*100,1) if w['omzet_bruto'] else 0}% |",
        f"| (-) HPP | -{f(w['hpp'])} | {round(-w['hpp']/w['omzet_bruto']*100,1) if w['omzet_bruto'] else 0}% |",
        f"| **Laba Kotor** | **{f(w['laba_kotor'])}** | Margin Neto **{w['margin_kotor_pct']}%** |",
        "",
        "## 2. Matriks 4 Kuadran Produk",
        "",
        "| Produk | Omzet Neto | Diskon+Retur | Margin Kotor | Kuadran |",
        "|---|---:|---:|---:|---|",
    ]
    batas = 6 if gaya == "ringkas" else 15
    for it in pr["peringkat_laba"][:batas]:
        L.append(
            f"| {it['nama']} | {f(it['omzet_neto'])} | {it['kebocoran_pct']}% | {it['margin_kotor_pct']}% | {it['kuadran']} |"
        )

    L += [
        "",
        "## 3. Matriks 4 Kuadran Pelanggan",
        "",
        "| Pelanggan | Omzet Neto | Diskon+Retur | Margin Kotor | Kuadran |",
        "|---|---:|---:|---:|---|",
    ]
    for it in pl["peringkat_laba"][:batas]:
        L.append(
            f"| {it['nama']} | {f(it['omzet_neto'])} | {it['kebocoran_pct']}% | {it['margin_kotor_pct']}% | {it['kuadran']} |"
        )

    L += [
        "",
        "## 4. Simulasi Dampak Perbaikan Laba Kotor",
        "",
        f"- **Naikkan harga jual rata-rata +{sim['naik_harga_pct']:g}%** (volume tetap): tambahan laba kotor **{f(sim['tambahan_laba_naik_harga'])}**.",
        f"- **Potong kebocoran diskon -{sim['potong_diskon_pct']:g}%**: tambahan laba kotor **{f(sim['tambahan_laba_potong_diskon'])}**.",
        f"- **Kombinasi keduanya**: potensi tambahan laba kotor **{f(sim['total_gabungan'])}**.",
    ]
    if hasil["perlu_data"]:
        L += ["", "## Bagian PERLU DATA", ""] + [f"- {x}" for x in hasil["perlu_data"]]

    L += [
        "",
        "_Alat bantu analisis komersial; keputusan harga, diskon, dan penghentian produk/pelanggan ditetapkan oleh direksi._",
        "",
        "Disusun dengan TQ Board Insight | totalquality.co.id",
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Bedah Profitabilitas Produk & Pelanggan (Pareto & Waterfall)")
    ap.add_argument("--input", type=Path, required=True, help="Berkas penjualan & HPP (.csv/.tsv/.xlsx)")
    ap.add_argument("--satuan", default="juta", help="Satuan angka (juta, ribu, miliar, rupiah, unit samaran)")
    ap.add_argument("--naik-harga-pct", type=float, default=3.0)
    ap.add_argument("--potong-diskon-pct", type=float, default=25.0)
    ap.add_argument("--preferensi", type=Path)
    ap.add_argument("--gaya", choices=["ringkas", "detail", "checklist"], default="")
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    gaya = a.gaya or "ringkas"
    if a.preferensi and a.preferensi.is_file() and not a.gaya:
        gaya = json.loads(a.preferensi.read_text(encoding="utf-8")).get("gaya") or gaya

    try:
        hasil = analisa_profitabilitas(a.input, a.naik_harga_pct, a.potong_diskon_pct)
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1

    samaran = "samaran" in a.satuan.lower()
    hasil["meta"] = {"satuan": a.satuan, "samaran": samaran}
    md = susun_markdown(hasil, satuan=a.satuan, samaran=samaran, gaya=gaya)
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
