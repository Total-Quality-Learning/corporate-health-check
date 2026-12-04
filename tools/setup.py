#!/usr/bin/env python3
"""Satu perintah persiapan (/setup) untuk Corporate Health Check.

Memasang seluruh dependensi Python (wajib & opsional PDF), dependensi Node.js
untuk skill data-emiten (TradingView), menyiapkan folder kerja (hasil/, dist/),
dan memverifikasi kesiapan seluruh skill + Portal Web + konverter.

Pemakaian (dari root repo):
    python tools/setup.py                 # pasang semua persiapan yang belum ada
    python tools/setup.py --cek           # cek kesiapan saja (tanpa install)
    python tools/setup.py --paksa         # pasang ulang semua dependensi
    python tools/setup.py --uji-online    # sekaligus uji koneksi TradingView & World Bank
    python tools/setup.py --buat-zip      # sekaligus bangun ulang paket dist/*.zip
    python tools/setup.py --json          # keluaran ringkasan dalam JSON
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / "skills"
EMITEN_DIR = SK / "data-emiten" / "scripts"
REQ_FILE = ROOT / "requirements.txt"
REQ_OPT_FILE = ROOT / "requirements-optional.txt"
PDF_MODULES = ("pypdf", "pdfplumber", "fitz")
FOLDER_KERJA = ("hasil", "dist", "datamart")


def _ada_modul(nama: str) -> bool:
    return importlib.util.find_spec(nama) is not None


def _versi_node() -> tuple[bool, str, int]:
    node = shutil.which("node")
    if not node:
        return False, "", 0
    proc = subprocess.run([node, "-v"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return False, "", 0
    versi = proc.stdout.strip()
    m = re.match(r"^v?(\d+)", versi)
    major = int(m.group(1)) if m else 0
    return True, versi, major


def _jalan(cmd: list[str], cwd: Path | None = None, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd or ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _pasang_pip(paket_args: list[str]) -> tuple[bool, str]:
    proc = _jalan([sys.executable, "-m", "pip", "install", *paket_args])
    if proc.returncode == 0:
        return True, "terpasang"
    err = (proc.stderr or proc.stdout or "").strip()
    baris = err.splitlines()[-1] if err else f"exit code {proc.returncode}"
    return False, baris


def _siapkan_python(cek_saja: bool, paksa: bool, tanpa_opsional: bool) -> dict[str, Any]:
    v = sys.version_info
    py_ok = (v.major, v.minor) >= (3, 8)
    hasil: dict[str, Any] = {
        "python_versi": f"{v.major}.{v.minor}.{v.micro}",
        "python_ok": py_ok,
        "openpyxl_ok": _ada_modul("openpyxl"),
        "openpyxl_aksi": "sudah ada",
        "pdf_modul": [m for m in PDF_MODULES if _ada_modul(m)],
        "pdf_aksi": "sudah ada",
        "pptx_ok": _ada_modul("pptx"),
        "pptx_aksi": "sudah ada",
        "galat": [],
    }
    if not py_ok:
        hasil["galat"].append(f"Python minimal 3.8 diperlukan (saat ini {hasil['python_versi']}).")

    if not cek_saja and (paksa or not hasil["openpyxl_ok"]):
        if REQ_FILE.is_file():
            ok, msg = _pasang_pip(["-r", str(REQ_FILE)])
        else:
            ok, msg = _pasang_pip(["openpyxl>=3.1"])
        hasil["openpyxl_ok"] = _ada_modul("openpyxl")
        hasil["openpyxl_aksi"] = "dipasang" if ok and hasil["openpyxl_ok"] else f"gagal ({msg})"
        if not hasil["openpyxl_ok"]:
            hasil["galat"].append(f"Gagal memasang openpyxl: {msg}")
    elif not hasil["openpyxl_ok"]:
        hasil["openpyxl_aksi"] = "belum terpasang"

    if tanpa_opsional:
        hasil["pdf_aksi"] = "dilewati (--tanpa-opsional)"
        hasil["pptx_aksi"] = "dilewati (--tanpa-opsional)"
    elif not cek_saja and (paksa or not hasil["pdf_modul"] or not hasil["pptx_ok"]):
        if REQ_OPT_FILE.is_file():
            ok, _ = _pasang_pip(["-r", str(REQ_OPT_FILE)])
            if not ok:
                for pkg in ("pypdf", "pdfplumber", "python-pptx"):
                    _pasang_pip([pkg])
        else:
            _pasang_pip(["pypdf", "python-pptx"])
        hasil["pdf_modul"] = [m for m in PDF_MODULES if _ada_modul(m)]
        hasil["pdf_aksi"] = "dipasang" if hasil["pdf_modul"] else "gagal dipasang (opsional, PDF teks mungkin tidak terbaca)"
        hasil["pptx_ok"] = _ada_modul("pptx")
        hasil["pptx_aksi"] = "dipasang" if hasil["pptx_ok"] else "gagal dipasang (opsional untuk ekspor .pptx)"
    else:
        if not hasil["pdf_modul"]:
            hasil["pdf_aksi"] = "belum terpasang (opsional untuk ekstrak PDF)"
        if not hasil["pptx_ok"]:
            hasil["pptx_aksi"] = "belum terpasang (opsional untuk ekspor .pptx)"

    return hasil


def _siapkan_node_emiten(cek_saja: bool, paksa: bool, tanpa_node: bool) -> dict[str, Any]:
    ada_node, versi_node, major = _versi_node()
    pkg_tv = EMITEN_DIR / "node_modules" / "@mathieuc" / "tradingview" / "package.json"
    hasil: dict[str, Any] = {
        "node_ada": ada_node,
        "node_versi": versi_node or "-",
        "node_ok": ada_node and major >= 20,
        "tradingview_ok": pkg_tv.is_file(),
        "aksi": "sudah ada",
        "galat": [],
    }
    if tanpa_node:
        hasil["aksi"] = "dilewati (--tanpa-node)"
        return hasil
    if not ada_node:
        hasil["aksi"] = "Node.js belum terpasang"
        hasil["galat"].append("Node.js (>= 20) belum terpasang. Unduh dari https://nodejs.org lalu jalankan /setup lagi.")
        return hasil
    if major < 20:
        hasil["aksi"] = f"Node.js terlalu lama ({versi_node})"
        hasil["galat"].append(f"Skill data-emiten membutuhkan Node.js >= 20 (saat ini {versi_node}).")
        return hasil

    if not cek_saja and (paksa or not hasil["tradingview_ok"]):
        npm = shutil.which("npm") or shutil.which("npm.cmd")
        if not npm:
            hasil["aksi"] = "npm tidak ditemukan"
            hasil["galat"].append("Perintah npm tidak ditemukan di PATH.")
            return hasil
        proc = _jalan([npm, "install", "--no-audit", "--no-fund"], cwd=EMITEN_DIR)
        hasil["tradingview_ok"] = pkg_tv.is_file()
        if proc.returncode == 0 and hasil["tradingview_ok"]:
            hasil["aksi"] = "dipasang (npm install)"
        else:
            err = (proc.stderr or proc.stdout or "").strip()
            ringkas = err.splitlines()[-1] if err else f"exit code {proc.returncode}"
            hasil["aksi"] = f"gagal ({ringkas})"
            hasil["galat"].append(f"Gagal npm install di skills/data-emiten/scripts: {ringkas}")
    elif not hasil["tradingview_ok"]:
        hasil["aksi"] = "belum terpasang (perlu npm install)"

    return hasil


def _siapkan_folder(cek_saja: bool) -> dict[str, str]:
    status: dict[str, str] = {}
    for nama in FOLDER_KERJA:
        p = ROOT / nama
        if p.is_dir():
            status[nama] = "sudah ada"
        elif cek_saja:
            status[nama] = "belum dibuat"
        else:
            p.mkdir(parents=True, exist_ok=True)
            status[nama] = "dibuat"
    return status


def _uji_koneksi_online(node_ok: bool) -> dict[str, Any]:
    hasil: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="chc-setup-test-") as td:
        tmp = Path(td)
        out_tv = tmp / "sub" / "daftar.json"
        if node_ok:
            node = shutil.which("node") or "node"
            p_tv = _jalan([node, str(EMITEN_DIR / "tv_emiten.mjs"), "daftar", "--cari", "makanan", "--limit", "2", "--json", str(out_tv)], timeout=45)
        elif (EMITEN_DIR / "ambil_emiten.py").is_file():
            p_tv = _jalan([sys.executable, str(EMITEN_DIR / "ambil_emiten.py"), "daftar", "--cari", "makanan", "--limit", "2", "--json", str(out_tv)], timeout=45)
        else:
            p_tv = None
        if p_tv is not None:
            hasil["tradingview"] = {
                "ok": p_tv.returncode == 0 and out_tv.is_file(),
                "pesan": "berhasil tarik daftar emiten IDX" if p_tv.returncode == 0 and out_tv.is_file() else ((p_tv.stderr or p_tv.stdout).strip()[:160] or "gagal"),
            }
        else:
            hasil["tradingview"] = {"ok": False, "pesan": "dilewati (skrip penarik emiten tidak ditemukan)"}

        ek_script = SK / "kondisi-ekonomi-daerah" / "scripts" / "ambil_makro.py"
        if ek_script.is_file():
            out_ek = tmp / "ek.json"
            p_ek = _jalan([sys.executable, str(ek_script), "--daerah", "Indonesia", "--out", str(out_ek), "--diam"], timeout=45)
            hasil["world_bank"] = {
                "ok": p_ek.returncode == 0 and out_ek.is_file(),
                "pesan": "berhasil tarik indikator makro Indonesia" if p_ek.returncode == 0 and out_ek.is_file() else ((p_ek.stderr or p_ek.stdout).strip()[:160] or "gagal"),
            }
    return hasil


def _daftar_kesiapan_skill(py: dict[str, Any], nd: dict[str, Any]) -> list[dict[str, str]]:
    baris: list[dict[str, str]] = []
    excel_ok = py["python_ok"] and py["openpyxl_ok"]
    pdf_ok = bool(py["pdf_modul"])
    py_emiten_ok = py["python_ok"] and (EMITEN_DIR / "ambil_emiten.py").is_file()
    emiten_ok = nd["node_ok"] or py_emiten_ok
    if nd["node_ok"] and nd["tradingview_ok"]:
        emiten_ket = "Siap (Node.js + Python fallback TradingView)"
    elif nd["node_ok"]:
        emiten_ket = "Siap (Node.js fetch langsung + Python fallback)"
    elif py_emiten_ok:
        emiten_ket = "Siap (Python langsung tanpa wajib Node.js)"
    else:
        emiten_ket = f"Belum siap ({nd['aksi']})"

    peta = [
        ("tampilan-direksi", py["python_ok"], "Siap (Python standar)"),
        ("baca-laporan-keuangan", excel_ok, "Siap (Excel/JSON" + (" + PDF)" if pdf_ok else ", tanpa ekstrak PDF)")),
        ("red-flag-operasional", py["python_ok"], "Siap (Python standar)"),
        ("cek-kesiapan-data", py["python_ok"], "Siap (Python standar)"),
        ("board-brief", py["python_ok"], "Siap (Python standar)"),
        ("laporan-analisa", excel_ok, "Siap (Excel bulanan + HTML/PDF)"),
        ("uji-ketahanan-kas", excel_ok, "Siap (stress test kas + kovenan)"),
        ("kondisi-ekonomi-daerah", py["python_ok"], "Siap (World Bank API / CSV daerah)"),
        ("efisiensi-sdm-departemen", py["python_ok"], "Siap (Rp/karyawan + KPI budgeting)"),
        ("benchmark-gaji-industri", py["python_ok"], "Siap (Datamart SQLite + API fallback gaji industri)"),
        ("bedah-modal-kerja", excel_ok, "Siap (Aging Piutang, Stok Mati, & Kas Cair)"),
        ("profitabilitas-produk-pelanggan", excel_ok, "Siap (Waterfall, Pareto 80/20, 4 Kuadran)"),
        ("cek-risiko-pajak-sp2dk", py["python_ok"], "Siap (ETR, CTTOR, DER 4:1 PMK 169)"),
        ("rkap-dan-budget-tahunan", py["python_ok"], "Siap (3 Skenario + Target 12 Bulan CSV)"),
        ("berita-dampak-keuangan", py["python_ok"], "Siap (Google News + analisa eksternal ke angka)"),
        ("tinjauan-global", py["python_ok"], "Siap (sumber terbuka + snapshot bawaan, tanpa akun)"),
        ("data-emiten", emiten_ok, emiten_ket),
    ]
    for nama, siap, ket in peta:
        ada_dir = (SK / nama / "SKILL.md").is_file()
        if not ada_dir:
            baris.append({"skill": nama, "status": "TIDAK ADA", "keterangan": "Folder skill tidak ditemukan"})
        else:
            baris.append({"skill": nama, "status": "SIAP" if siap else "BELUM SIAP", "keterangan": ket})

    portal_ok = excel_ok and (ROOT / "tools" / "portal_peserta.py").is_file()
    baris.append({
        "skill": "portal-web-peserta",
        "status": "SIAP" if portal_ok else "BELUM SIAP",
        "keterangan": "Siap (python tools/portal_peserta.py)" if portal_ok else "Butuh Python + openpyxl",
    })
    pptx_ok = py["python_ok"] and py.get("pptx_ok", False) and (ROOT / "tools" / "ekspor_pptx.py").is_file()
    baris.append({
        "skill": "ekspor-pptx-direksi",
        "status": "SIAP" if pptx_ok else "BELUM SIAP",
        "keterangan": "Siap (python tools/ekspor_pptx.py)" if pptx_ok else f"Opsional ({py.get('pptx_aksi', 'belum ada python-pptx')})",
    })
    return baris


def jalankan_setup(
    cek_saja: bool = False,
    paksa: bool = False,
    tanpa_opsional: bool = False,
    tanpa_node: bool = False,
    buat_zip: bool = False,
    uji_online: bool = False,
) -> dict[str, Any]:
    py = _siapkan_python(cek_saja=cek_saja, paksa=paksa, tanpa_opsional=tanpa_opsional)
    nd = _siapkan_node_emiten(cek_saja=cek_saja, paksa=paksa, tanpa_node=tanpa_node)
    folders = _siapkan_folder(cek_saja=cek_saja)

    zip_info: dict[str, Any] = {"dijalankan": False, "ok": True, "pesan": "dilewati"}
    if buat_zip and not cek_saja and (ROOT / "tools" / "buat_zip.py").is_file():
        p_zip = _jalan([sys.executable, str(ROOT / "tools" / "buat_zip.py")])
        zip_info = {
            "dijalankan": True,
            "ok": p_zip.returncode == 0,
            "pesan": "berhasil membangun ulang dist/*.zip" if p_zip.returncode == 0 else (p_zip.stderr or p_zip.stdout).strip(),
        }

    online_info = _uji_koneksi_online(nd["node_ok"]) if uji_online else {}
    skills = _daftar_kesiapan_skill(py, nd)

    emiten_siap = nd["node_ok"] or (EMITEN_DIR / "ambil_emiten.py").is_file()
    kritis_ok = py["python_ok"] and py["openpyxl_ok"] and (tanpa_node or emiten_siap)
    semua_siap = all(s["status"] == "SIAP" for s in skills)
    return {
        "ok": bool(kritis_ok and zip_info["ok"]),
        "semua_siap": semua_siap,
        "mode": "cek" if cek_saja else "setup",
        "root": str(ROOT),
        "python": py,
        "node_emiten": nd,
        "folder_kerja": folders,
        "dist_zip": zip_info,
        "uji_online": online_info,
        "skills": skills,
    }


def cetak_ringkasan(res: dict[str, Any]) -> None:
    py = res["python"]
    nd = res["node_emiten"]
    judul = "Cek Kesiapan" if res["mode"] == "cek" else "Setup Selesai"
    print(f"=== Corporate Health Check — {judul} ===\n")
    print(f"1. Python          : {py['python_versi']} ({'OK' if py['python_ok'] else 'GAGAL'})")
    print(f"   - openpyxl      : {'OK' if py['openpyxl_ok'] else 'BELUM'} [{py['openpyxl_aksi']}]")
    pdf_txt = ", ".join(py["pdf_modul"]) if py["pdf_modul"] else "belum ada"
    print(f"   - Ekstrak PDF   : {pdf_txt} [{py['pdf_aksi']}]")
    print(f"2. Node & Emiten   : Node {nd['node_versi']} | @mathieuc/tradingview {'OK' if nd['tradingview_ok'] else 'BELUM'} [{nd['aksi']}]")
    print("3. Folder kerja    : " + ", ".join(f"{k}/ ({v})" for k, v in res["folder_kerja"].items()))
    if res["dist_zip"]["dijalankan"]:
        print(f"4. Paket dist/.zip : {'OK' if res['dist_zip']['ok'] else 'GAGAL'} ({res['dist_zip']['pesan']})")
    if res["uji_online"]:
        print("5. Uji online      :")
        for k, v in res["uji_online"].items():
            print(f"   - {k:<13}: {'OK' if v['ok'] else 'GAGAL'} ({v['pesan']})")

    print("\nStatus Kesiapan Skill:")
    print("| Komponen | Status | Keterangan |")
    print("|---|---|---|")
    for s in res["skills"]:
        print(f"| {s['skill']} | {s['status']} | {s['keterangan']} |")

    galat = [*py.get("galat", []), *nd.get("galat", [])]
    if galat:
        print("\nHal yang perlu diperbaiki:")
        for g in galat:
            print(f"- {g}")
    elif res["semua_siap"]:
        jumlah = sum(1 for s in res["skills"] if s["skill"] not in ("portal-web-peserta", "ekspor-pptx-direksi"))
        print(f"\nSemua {jumlah} skill + Portal Web + Ekspor PPTX SIAP DIPAKAI TOTAL.")
        print("Coba cepat:")
        print("  - Portal Web : python tools/portal_peserta.py")
        print("  - Emiten IDX : node skills/data-emiten/scripts/tv_emiten.mjs daftar --cari makanan --limit 5")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Setup satu perintah (/setup) untuk semua skill Corporate Health Check.")
    ap.add_argument("--cek", action="store_true", help="Hanya cek kesiapan tanpa memasang paket atau membuat folder")
    ap.add_argument("--paksa", action="store_true", help="Pasang ulang paket Python & Node.js meskipun sudah ada")
    ap.add_argument("--tanpa-opsional", action="store_true", help="Lewati pemasangan paket ekstrak PDF opsional")
    ap.add_argument("--tanpa-node", action="store_true", help="Lewati pemeriksaan/pemasangan Node.js untuk data-emiten")
    ap.add_argument("--buat-zip", action="store_true", help="Sekaligus bangun ulang paket dist/*.zip")
    ap.add_argument("--uji-online", action="store_true", help="Sekaligus uji koneksi singkat ke TradingView & World Bank")
    ap.add_argument("--json", action="store_true", help="Cetak hasil dalam format JSON")
    a = ap.parse_args(argv)

    res = jalankan_setup(
        cek_saja=a.cek,
        paksa=a.paksa,
        tanpa_opsional=a.tanpa_opsional,
        tanpa_node=a.tanpa_node,
        buat_zip=a.buat_zip,
        uji_online=a.uji_online,
    )
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        cetak_ringkasan(res)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
