#!/usr/bin/env python3
"""Susun laporan analisa lengkap (paket rapat direksi, HTML interaktif) dari paket data bulanan.

Pemakaian:
    python scripts/susun_laporan.py Data-Keuangan-Bulanan.xlsx --out laporan.html
    python scripts/susun_laporan.py paket.xlsx --out laporan.html --json laporan.json --narasi narasi.json

--mode direksi|lengkap, --gaya-cerita narasi|checklist, --preferensi preferensi.json : tampilan awal (bisa diganti
           lewat tombol di laporan).
--narasi : JSON opsional {"surat_direksi": "...", "catatan_analis": "..."} hasil tulisan direksi/AI.
           Angka di dalamnya harus berasal dari laporan; skrip tidak memeriksa teks ini.
Exit code: 0 sukses | 1 input tidak terbaca | 2 validasi gagal (neraca tidak seimbang / periode tidak lengkap).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from analisa import Analisa, AnalisaError  # noqa: E402
from baca_paket import PaketError, baca  # noqa: E402

TEMPLATE = HERE.parent / "templates" / "laporan.html"


def _muat_datamart_gaji_ringkas() -> dict:
    """Muat katalog industri & wilayah dari Datamart SQLite (atau seed JSON) agar tersedia di HTML interaktif."""
    repo_skills = HERE.parents[1]
    bgi_scripts = repo_skills / "benchmark-gaji-industri" / "scripts"
    seed_candidates = [
        repo_skills / "benchmark-gaji-industri" / "references" / "seed-datamart-gaji.json",
        HERE.parent / "references" / "seed-datamart-gaji.json",
    ]
    if (bgi_scripts / "datamart_gaji.py").is_file():
        try:
            if str(bgi_scripts) not in sys.path:
                sys.path.insert(0, str(bgi_scripts))
            import datamart_gaji  # noqa: E402
            dm_bench = datamart_gaji.daftar_datamart("benchmark")
            dm_wil = datamart_gaji.daftar_datamart("wilayah")
            dm_ind = datamart_gaji.daftar_datamart("industri")
            return {
                "sumber": "datamart_sqlite",
                "industri": dm_ind.get("data", []),
                "wilayah": dm_wil.get("data", []),
                "benchmark": dm_bench.get("data", []),
            }
        except Exception:
            pass
    for seed_file in seed_candidates:
        if seed_file.is_file():
            try:
                raw = json.loads(seed_file.read_text(encoding="utf-8-sig"))
                ind_map = {i["kode_industri"]: i for i in raw.get("industri", [])}
                bench = []
                for b in raw.get("benchmark_gaji", []):
                    im = ind_map.get(b.get("kode_industri"), {})
                    bench.append({**im, **b})
                return {
                    "sumber": "seed_json",
                    "industri": raw.get("industri", []),
                    "wilayah": raw.get("wilayah", []),
                    "benchmark": bench,
                }
            except Exception:
                pass
    return {"sumber": "kosong", "industri": [], "wilayah": [], "benchmark": []}


def _baca_json_opsional(p: Path | None) -> dict | None:
    if not p or not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))


def _muat_snapshot_emiten_ringkas() -> dict:
    """Muat katalog ringkas 172 emiten IDX dari snapshot lokal agar perbandingan Tbk tetap jalan walau TradingView diblokir."""
    repo_skills = HERE.parents[1]
    cands = [
        repo_skills / "data-emiten" / "references" / "snapshot-emiten-idx.json",
        HERE.parent / "references" / "snapshot-emiten-idx.json",
    ]
    for p in cands:
        if not p.is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8-sig"))
            items = []
            for kode, v in (raw.get("emiten") or {}).items():
                if not isinstance(v, dict):
                    continue
                items.append({
                    "kode": v.get("name") or kode,
                    "nama": v.get("description") or kode,
                    "sektor": v.get("sector") or "-",
                    "industri": v.get("industry") or "-",
                    "gm": round(float(v["gross_margin_fy"]), 1) if v.get("gross_margin_fy") is not None else None,
                    "om": round(float(v["operating_margin_fy"]), 1) if v.get("operating_margin_fy") is not None else None,
                    "nm": round(float(v["net_margin_fy"]), 1) if v.get("net_margin_fy") is not None else None,
                    "roe": round(float(v["return_on_equity_fy"]), 1) if v.get("return_on_equity_fy") is not None else None,
                    "cr": round(float(v["current_ratio_fy"]), 2) if v.get("current_ratio_fy") is not None else None,
                    "der": round(float(v["debt_to_equity_fy"]), 2) if v.get("debt_to_equity_fy") is not None else None,
                })
            return {"diambil": raw.get("diambil", ""), "jumlah": len(items), "items": items}
        except Exception:
            pass
    return {"diambil": "", "jumlah": 0, "items": []}


def ringkas(vm: dict) -> str:
    m = vm["meta"]
    L = [f"Laporan: {m['perusahaan']} | {vm['periode']['month']['label']} | data: {m['tingkat_data']}",
         f"Skor kesehatan (bulanan vs tahun lalu): {vm['skor']['month']['grade']} ({vm['skor']['month']['nilai']}/100)",
         "Putusan: " + vm["putusan"]["month"]["teks"], "", "Cerita utama:"]
    for c in vm["cerita"]:
        L.append(f"  [{c['sev'].upper()}] {c['judul']}, {c['kind']}")
        L.append(f"      Fakta: {c['fakta']}")
        L.append(f"      Penyebab: {c['penyebab']}")
    L.append("")
    dom_ytd = (vm.get("domain_biaya") or {}).get("ytd") or {}
    if dom_ytd.get("skenario"):
        L.append("Skenario biaya & bisnis per pos domain (YTD):")
        for sc in dom_ytd["skenario"]:
            if sc["skenario"] in (
                "Penurunan sales -10%",
                "Kenaikan sales +10%",
                "Harga jual dinaikkan +5%",
                "Harga bahan baku naik +10%",
                "Kenaikan UMP / upah langsung +8%",
                "BBM & ongkos kirim mahal (+20%)",
            ):
                L.append(
                    f"  - [{sc['domain']}] {sc['skenario']}: dampak laba {sc['dampak_laba_teks']} "
                    f"({sc['dampak_laba_pct_teks']}), laba baru {sc['laba_baru_teks']} [{sc['status'].upper()}]"
                )
        L.append("")
    L.append("Gerbang validasi: " + ", ".join(f"{g['kode']} {g['status']}" for g in vm["gerbang"]))
    perlu = [k["bagian"] for k in vm["kelengkapan"] if not k["ada"]]
    if perlu:
        L.append("PERLU DATA: " + "; ".join(perlu))
    return "\n".join(L)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Susun laporan analisa (HTML) dari paket data bulanan")
    ap.add_argument("paket", type=Path, help="Excel template-paket-data.xlsx atau JSON")
    ap.add_argument("--out", type=Path, default=Path("laporan-analisa.html"))
    ap.add_argument("--json", type=Path, help="Simpan view model (semua angka) sebagai JSON")
    ap.add_argument("--narasi", type=Path, help="JSON surat_direksi / catatan_analis (opsional)")
    ap.add_argument("--emiten", type=Path, help="pembanding.json (ringkas_emiten.py --out-json) untuk tab SDM & Emiten")
    ap.add_argument("--sdm", type=Path, help="sdm-budget.json (analisa_sdm_budget.py --out-json) untuk tab SDM & Emiten")
    ap.add_argument("--benchmark-gaji", type=Path, help="benchmark-gaji.json (analisa_gaji_industri.py --out-json)")
    ap.add_argument("--ekonomi", type=Path, help="risiko-ekonomi.json (analisa_risiko_ekonomi.py --out-json)")
    ap.add_argument("--berita", type=Path, help="berita-dampak.json (berita_dampak.py --out-json) untuk tab Penyebab eksternal")
    ap.add_argument("--mode", choices=["direksi", "lengkap"], help="Tampilan awal laporan (bawaan: preferensi atau direksi)")
    ap.add_argument("--gaya-cerita", choices=["narasi", "checklist"], help="Bentuk cerita utama (bawaan: preferensi)")
    ap.add_argument("--preferensi", type=Path, help="preferensi.json dari skill tampilan-direksi")
    ap.add_argument("--diam", action="store_true", help="Jangan cetak ringkasan")
    a = ap.parse_args(argv)
    try:
        paket = baca(a.paket)
    except (PaketError, json.JSONDecodeError) as e:
        print(f"GAGAL membaca paket: {e}", file=sys.stderr)
        return 1
    narasi = None
    if a.narasi:
        narasi = json.loads(a.narasi.read_text(encoding="utf-8-sig"))
    try:
        vm = Analisa(paket, narasi).rakit()
    except AnalisaError as e:
        print(str(e), file=sys.stderr)
        print("Laporan TIDAK disusun. Perbaiki data input; jangan menyesuaikan angka agar lolos.", file=sys.stderr)
        return 2
    pref = {}
    if a.preferensi and a.preferensi.exists():
        pref = json.loads(a.preferensi.read_text(encoding="utf-8-sig"))
    vm["tampilan"] = {"mode": a.mode or pref.get("mode_laporan") or "direksi",
                      "cerita": a.gaya_cerita or ("checklist" if pref.get("gaya_narasi") == "checklist" else "narasi")}
    vm["eksternal"] = {
        "emiten": _baca_json_opsional(a.emiten),
        "sdm": _baca_json_opsional(a.sdm),
        "benchmark_gaji": _baca_json_opsional(a.benchmark_gaji),
        "ekonomi": _baca_json_opsional(a.ekonomi),
        "berita": _baca_json_opsional(a.berita),
        "datamart_gaji": _muat_datamart_gaji_ringkas(),
        "emiten_snapshot": _muat_snapshot_emiten_ringkas(),
    }
    data = json.dumps(vm, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", data)
    a.out.write_text(html, encoding="utf-8")
    if a.json:
        a.json.write_text(json.dumps(vm, indent=1, ensure_ascii=False), encoding="utf-8")
    if not a.diam:
        print(ringkas(vm))
        print(f"\nLaporan ditulis: {a.out}  (buka di browser; tombol 'Cetak / PDF' untuk versi kertas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
