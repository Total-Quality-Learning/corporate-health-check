#!/usr/bin/env python3
"""Tinjauan faktor eksternal global: baca datamart global, nilai statusnya, dan kaitkan ke pos keuangan perusahaan.

Semua status dihitung dengan ambang tetap di skrip ini. Kaitan ke perusahaan ditulis sebagai hipotesis,
karena laporan keuangan saja tidak bisa membuktikan penyebab.

Tanpa pemasangan apa pun: skrip memuat snapshot bawaan, lalu (bila ada internet) memperbarui datamart dari
sumber terbuka World Bank, FAO, dan IMF PortWatch. Tanpa internet, analisa tetap jalan dari snapshot.

Pemakaian:
    python scripts/analisa_global.py --industri garmen --negara ID [--rasio rasio.json|laporan.json] \
        --out-json tinjauan-global.json --out-md tinjauan-global.md [--offline]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import datamart_global as dmg  # noqa: E402
import sumber_terbuka as terbuka  # noqa: E402

FOOTER = "Disusun dengan TQ Board Insight | totalquality.co.id"
DISCLAIMER = (
    "Data global dari sumber terbuka (World Bank, FAO, IMF PortWatch), dan dari World Monitor bila tersambung. "
    "Sumber dan periode tiap angka dicantumkan. Verifikasi angka penting ke sumber resmi (BPS, Bank Indonesia) "
    "sebelum mengambil keputusan. Alat bantu analisis, bukan nasihat investasi."
)
HANYA_WM = ("bbm.harga", "selat.malaka.tingkat_risiko")
AMAN, PERHATIAN, KRITIS, PERLU = "Aman", "Perlu perhatian", "Kritis", "PERLU DATA"


def fmt(v: float | None, des: int = 1) -> str:
    if v is None:
        return "-"
    s = f"{v:,.{des}f}"
    return s.replace(",", "#").replace(".", ",").replace("#", ".")


def bersih_teks(s: Any, maks: int = 120) -> str:
    t = re.sub(r"[\x00-\x1f<>|`*_\[\]]", " ", str(s or ""))
    return re.sub(r"\s+", " ", t).strip()[:maks]


def _ang(s: Any) -> float | None:
    if isinstance(s, (int, float)) and not isinstance(s, bool):
        return float(s)
    if not isinstance(s, str) or not s.strip() or s.strip() == "-":
        return None
    t = s.strip().replace("%", "").replace("x", "").replace("hari", "").strip()
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()").replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def baca_profil(path: Path) -> dict[str, Any]:
    """Metrik perusahaan dari rasio.json (tahunan, baca-laporan-keuangan) atau laporan.json (bulanan, laporan-analisa)."""
    r = json.loads(path.read_text(encoding="utf-8-sig"))
    if "kpi" in r and "rasio" not in r:
        pid = "ytd" if "ytd" in r.get("kpi", {}) else "month"
        kmap = {row.get("key"): row.get("v") for row in r.get("kpi", {}).get(pid, {}).get("yoy", []) if isinstance(row, dict)}
        lamp = {row.get("nama"): _ang(row.get("cur"))
                for grp in r.get("lampiran", {}).get(pid, {}).get("yoy", []) for row in grp.get("rows", [])}
        return {
            "perusahaan": r.get("meta", {}).get("perusahaan", "Perusahaan Anda"),
            "periode": r.get("periode", {}).get(pid, {}).get("short") or r.get("meta", {}).get("bulan_aktif", ""),
            "gross_margin": _ang(kmap.get("gross_margin")),
            "opex_ratio": lamp.get("Rasio beban usaha"),
            "dso": _ang(kmap.get("dso")),
            "dio": _ang(kmap.get("dio")) if kmap.get("dio") is not None else lamp.get("DIO (hari persediaan)"),
        }
    per = r["meta"]["periode"]
    p = per[-1]
    ras = r.get("rasio", {})

    def val(k: str) -> float | None:
        v = ras.get(k, {}).get("nilai", {}).get(p)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    return {"perusahaan": r.get("meta", {}).get("perusahaan", "Perusahaan Anda"), "periode": p,
            "gross_margin": val("gross_margin"), "opex_ratio": val("opex_ratio"), "dso": val("dso"), "dio": val("dio")}


def nilai_status(kode: str, nilai: float | None, teks: str | None, ubah: float | None) -> tuple[str, str]:
    """Status dan alasan singkat berdasar ambang tetap."""
    if kode == "makro.inflasi_pct" and nilai is not None:
        if nilai <= 3.5:
            return AMAN, "dalam rentang sasaran inflasi Bank Indonesia (1,5% sampai 3,5%)"
        return (PERHATIAN, "di atas sasaran BI, biaya bahan dan upah cenderung naik") if nilai <= 5 else (KRITIS, "jauh di atas sasaran BI")
    if kode == "makro.pertumbuhan_pdb_pct" and nilai is not None:
        if nilai >= 4.5:
            return AMAN, "permintaan dalam negeri relatif terjaga"
        return (PERHATIAN, "pertumbuhan melambat, waspadai penjualan dan penagihan") if nilai >= 3 else (KRITIS, "pertumbuhan rendah")
    if kode == "makro.neraca_berjalan_pct_pdb" and nilai is not None:
        if nilai >= -2:
            return AMAN, "tekanan terhadap rupiah dari sisi neraca berjalan terbatas"
        return (PERHATIAN, "defisit melebar, rupiah lebih rentan melemah") if nilai >= -3 else (KRITIS, "defisit besar")
    if kode == "selat.malaka.tingkat_risiko" and teks:
        if teks in ("tinggi", "sangat tinggi", "kritis"):
            return KRITIS, "risiko gangguan jalur impor utama Asia"
        return (PERHATIAN, "risiko jalur pelayaran meningkat") if teks in ("meningkat", "sedang") else (AMAN, "jalur pelayaran normal")
    if kode == "selat.malaka.perubahan_mingguan_pct" and nilai is not None:
        if nilai > -15:
            return AMAN, "lalu lintas kapal relatif normal"
        return (PERHATIAN, "lalu lintas kapal turun, lead time impor bisa memanjang") if nilai > -30 else (KRITIS, "lalu lintas kapal turun tajam")
    if kode == "selat.malaka.transit":
        return ("Info", "jumlah kapal per hari, dibaca bersama perubahan mingguan") if nilai is not None else (PERLU, "")
    if kode.startswith(("komoditas.", "bbm.", "pangan.")):
        if ubah is None:
            return ("Info", "belum ada pembanding, ambil lagi di hari lain untuk melihat arah") if nilai is not None else (PERLU, "")
        ambang = (3, 8) if kode.startswith("pangan.") else (5, 10)
        if ubah >= ambang[1]:
            return KRITIS, f"naik {fmt(ubah)}%, tekanan biaya besar"
        if ubah >= ambang[0]:
            return PERHATIAN, f"naik {fmt(ubah)}%, biaya input berpotensi naik"
        return AMAN, f"berubah {fmt(ubah)}%"
    return PERLU, ""


def susun(industri: str, negara: str, db: Path | None, rasio: Path | None, perbarui: bool = False) -> dict[str, Any]:
    peta = dmg.muat_peta()
    ind = peta["industri"][industri]
    kode_list = [k for k, v in peta["indikator"].items()
                 if v["panggilan"] in ind["panggilan"] and (v["panggilan"] != "komoditas" or k.split(".", 1)[1] in ind["simbol"])]
    profil = baca_profil(rasio) if rasio else None
    conn = dmg.koneksi(db)
    indikator = []
    pembaruan: list[dict[str, Any]] = []
    try:
        dmg.isi_snapshot(conn)
        if perbarui:
            pembaruan = terbuka.perbarui(conn, industri, negara)
        for kode in kode_list:
            info = peta["indikator"][kode]
            neg = negara if kode.startswith(("makro.", "bbm.")) else "GLOBAL"
            b = dmg.nilai_terbaru(conn, kode, neg)
            if not b:
                alasan = ("hanya tersedia lewat World Monitor MCP (opsional)" if kode in HANYA_WM
                          else "belum ada di datamart global")
                indikator.append({"kode": kode, "nama": info["nama"], "satuan": info["satuan"], "sumber_asli": info["sumber_asli"],
                                  "saluran": info["saluran"], "status": PERLU, "alasan": alasan})
                continue
            ubah = b["perubahan_pct"]
            sebelum = dmg.nilai_sebelumnya(conn, kode, neg, b["periode"], b.get("sumber"))
            if sebelum and sebelum.get("nilai") and b["nilai"] is not None:
                ubah = (b["nilai"] / sebelum["nilai"] - 1.0) * 100.0
            st, alasan = nilai_status(kode, b["nilai"], b["nilai_teks"], ubah)
            indikator.append({
                "kode": kode, "nama": info["nama"], "satuan": b.get("satuan") or info["satuan"],
                "sumber_asli": b.get("sumber") or info["sumber_asli"], "saluran": info["saluran"], "negara": neg, "periode": b["periode"], "nilai": b["nilai"],
                "nilai_teks": b["nilai_teks"], "perubahan_pct": ubah,
                "pembanding": "data sebelumnya di datamart" if sebelum else ("perubahan dari sumber" if b["perubahan_pct"] is not None else None),
                "diambil_pada": b["diambil_pada"], "segar": dmg.masih_segar(b), "basi_menurut_sumber": bool(b["basi"]),
                "status": st, "alasan": alasan,
            })
    finally:
        conn.close()

    saluran = []
    for kunci, s in peta["saluran"].items():
        terkait = [i for i in indikator if i["saluran"] == kunci]
        if not terkait:
            continue
        nilai_metrik = profil.get(s["metrik"]) if profil else None
        terburuk = KRITIS if any(i["status"] == KRITIS for i in terkait) else (
            PERHATIAN if any(i["status"] == PERHATIAN for i in terkait) else (
                PERLU if all(i["status"] == PERLU for i in terkait) else AMAN))
        saluran.append({
            "saluran": kunci, "pos": s["pos"], "status_eksternal": terburuk,
            "indikator": [i["nama"] for i in terkait],
            "metrik_perusahaan": s["label_metrik"], "nilai_metrik": nilai_metrik, "satuan_metrik": s.get("satuan_metrik", ""),
            "catatan": ("Hipotesis: tekanan eksternal ini dapat ikut menjelaskan pergerakan " + s["label_metrik"]
                        + ". Penyebab pastinya perlu dicek dengan data operasional.")
            if terburuk in (PERHATIAN, KRITIS) else "Belum ada tekanan eksternal yang menonjol pada saluran ini.",
        })

    hitung = {k: sum(1 for i in indikator if i["status"] == k) for k in (AMAN, PERHATIAN, KRITIS, PERLU)}
    return {
        "versi": "1.0.0", "industri": industri, "nama_industri": ind["nama"], "negara": negara,
        "perusahaan": bersih_teks(profil["perusahaan"]) if profil else None, "periode_perusahaan": bersih_teks(profil["periode"]) if profil else None,
        "ringkasan_status": hitung, "indikator": indikator, "saluran": saluran, "pembaruan": pembaruan,
        "perlu_data": [i["nama"] for i in indikator if i["status"] == PERLU],
        "disclaimer": DISCLAIMER, "footer": FOOTER,
    }


def ke_markdown(h: dict[str, Any]) -> str:
    rs = h["ringkasan_status"]
    out = [f"# Tinjauan Faktor Eksternal Global: {h['nama_industri']} ({h['negara']})", ""]
    if h.get("perusahaan"):
        out.append(f"Perusahaan: {h['perusahaan']}, periode {h['periode_perusahaan']}.")
        out.append("")
    out.append(f"**Putusan ringkas:** {rs[KRITIS]} indikator kritis, {rs[PERHATIAN]} perlu perhatian, {rs[AMAN]} aman, {rs[PERLU]} PERLU DATA.")
    out += ["", "## Indikator global", "", "| Indikator | Nilai | Perubahan | Periode | Status | Keterangan | Sumber asli |", "|---|---|---|---|---|---|---|"]
    for i in h["indikator"]:
        if i["status"] == PERLU:
            out.append(f"| {i['nama']} | - | - | - | PERLU DATA | {i['alasan']} | {i['sumber_asli']} |")
            continue
        nilai = i["nilai_teks"] if i["nilai"] is None else (
            f"{fmt(i['nilai'], 2)} {i['nilai_teks']} {i['satuan']}" if i["nilai_teks"] else f"{fmt(i['nilai'], 2)} {i['satuan']}")
        ubah = "-" if i["perubahan_pct"] is None else f"{fmt(i['perubahan_pct'])}%"
        catatan = i["alasan"] + ("; data ditandai basi oleh sumber" if i["basi_menurut_sumber"] else "") + ("" if i["segar"] else "; perlu diperbarui")
        out.append(f"| {i['nama']} | {nilai} | {ubah} | {i['periode']} | {i['status']} | {catatan} | {i['sumber_asli']} |")
    out += ["", "## Kaitan ke pos keuangan perusahaan", "", "| Pos keuangan | Status eksternal | Metrik perusahaan | Catatan |", "|---|---|---|---|"]
    for s in h["saluran"]:
        metrik = f"{s['metrik_perusahaan']}: {fmt(s['nilai_metrik'])}{s['satuan_metrik']}" if s["nilai_metrik"] is not None else f"{s['metrik_perusahaan']}: PERLU DATA"
        out.append(f"| {s['pos']} | {s['status_eksternal']} | {metrik} | {s['catatan']} |")
    out += ["", "Penyebab selalu hipotesis. Faktor eksternal menjelaskan tekanan dari luar, sedangkan seberapa besar dampaknya "
            "ke perusahaan baru bisa dipastikan dengan data operasional (pembelian bahan, lead time, biaya angkut).", ""]
    if h["perlu_data"]:
        out += ["**PERLU DATA:** " + ", ".join(h["perlu_data"]) + ". Indikator ini belum tersedia dari sumber terbuka "
                "atau belum ada di datamart global.", ""]
    if any(l.get("status") in ("tidak_terjangkau", "dilewati_offline") for l in h.get("pembaruan") or []) or any(
            "snapshot bawaan" in str(i.get("sumber_asli")) for i in h["indikator"]):
        out += ["Sebagian angka berasal dari snapshot bawaan yang ikut di skill. Skrip memperbaruinya otomatis dari sumber "
                "terbuka bila datanya sudah lewat masa berlaku dan internet tersedia. Periode tiap angka tercantum di tabel.", ""]
    out += [f"> {h['disclaimer']}", ">", f"> {h['footer']}", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    peta = dmg.muat_peta()
    ap = argparse.ArgumentParser(description="Tinjauan faktor eksternal global dari datamart global")
    ap.add_argument("--industri", default="umum", choices=list(peta["industri"]))
    ap.add_argument("--negara", default="ID")
    ap.add_argument("--db", type=Path)
    ap.add_argument("--rasio", type=Path, help="rasio.json (baca-laporan-keuangan) atau laporan.json (laporan-analisa)")
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--offline", action="store_true", help="Jangan menghubungi sumber terbuka; pakai datamart dan snapshot saja")
    a = ap.parse_args(argv)
    negara = a.negara.strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", negara):
        raise SystemExit("Kode negara harus 2 huruf ISO, mis. ID.")
    hasil = susun(a.industri, negara, a.db, a.rasio, perbarui=not a.offline)
    md = ke_markdown(hasil)
    if a.out_json:
        a.out_json.write_text(json.dumps(hasil, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.out_md:
        a.out_md.write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
