#!/usr/bin/env python3
"""Simpan indikator global dari hasil tool MCP World Monitor ke datamart global (SQLite lokal).

World Monitor dipakai lewat konektor MCP dengan akun gratis (login OAuth, tanpa API key). Skrip ini tidak
menghubungi internet. Alurnya dua langkah:
1. Rencana: skrip memberi daftar tool dan argumen yang perlu dipanggil (data yang masih segar dilewati,
   sisa kuota harian diperhitungkan):
       python scripts/ambil_global.py --industri garmen --negara ID --rencana
2. Simpan: AI memanggil tool itu lewat MCP, menyimpan hasil mentahnya ke satu berkas JSON, lalu skrip
   membaca angkanya secara deterministik:
       python scripts/ambil_global.py --industri garmen --negara ID --dari-berkas hasil-mcp.json

Format --dari-berkas: objek {"<nama_tool>": <hasil tool>, ...}. Hasil tool boleh berupa structuredContent
atau hasil lengkap tools/call ({"content": [{"type": "text", "text": "..."}]}).

Pengaman: hanya hasil tool baca yang diizinkan yang dibaca, setiap hasil dicatat sebagai pemakaian kuota
(akun gratis: 5 panggilan per hari), dan hanya angka serta label pendek yang lolos validasi yang disimpan.
Teks bebas dari sumber luar (berita, ringkasan) tidak pernah disimpan.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import datamart_global as dmg  # noqa: E402

KODE_NEGARA_RE = re.compile(r"^[A-Z]{2}$")
SIMBOL_RE = re.compile(r"^[A-Z0-9]{1,6}(=F)?$")
LABEL_RISIKO = {"low": "rendah", "normal": "normal", "moderate": "sedang", "medium": "sedang", "elevated": "meningkat",
                "high": "tinggi", "severe": "sangat tinggi", "critical": "kritis", "unknown": "tidak diketahui"}
BATAS_BERKAS = 16 * 1024 * 1024
BATAS_HARIAN_GRATIS = 5
SUMBER_WM = "World Monitor (MCP)"
# Satuan kontrak berjangka yang dipakai World Monitor (berbeda dengan Pink Sheet di sumber terbuka).
SATUAN_WM = {"komoditas.BZ=F": "USD/barel", "komoditas.CT=F": "sen USD/lb", "komoditas.HG=F": "USD/lb",
             "komoditas.ALI=F": "USD/ton", "komoditas.SB=F": "sen USD/lb", "komoditas.ZW=F": "sen USD/bushel",
             "selat.malaka.transit": "kapal hari ini"}

# Tool baca akun gratis World Monitor yang boleh dibaca hasilnya. Hasil tool lain diabaikan.
TOOL_DIIZINKAN = frozenset({
    "get_country_macro",
    "get_market_data",
    "get_economic_data",
    "get_price_and_debt_indicators",
    "get_chokepoint_status",
    "get_energy_intelligence",
    "get_mcp_allowance",
})


def isi_hasil_tool(result: Any) -> Any:
    """Ambil isi data dari hasil tools/call (structuredContent, atau teks JSON di content). None bila gagal."""
    if not isinstance(result, dict) or result.get("isError"):
        return None
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    for c in result.get("content") or []:
        if isinstance(c, dict) and c.get("type") == "text":
            try:
                return json.loads(c.get("text") or "")
            except json.JSONDecodeError:
                continue
    return None


def angka(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    return None


def _periode_dari(*kandidat: Any) -> str:
    for v in kandidat:
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 10_000_000_000:
            return datetime.fromtimestamp(v / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and 1900 <= v <= 2100:
            return str(int(v))
        if isinstance(v, str) and re.match(r"^\d{4}(-\d{2}(-\d{2})?)?", v.strip()):
            return v.strip()[:10]
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _data(root: Any) -> tuple[dict[str, Any], bool, Any]:
    if not isinstance(root, dict):
        return {}, False, None
    d = root.get("data") if isinstance(root.get("data"), dict) else {}
    return d, bool(root.get("stale")), root.get("cached_at")


Baris = Tuple[str, str, str, Optional[float], Optional[str], Optional[float], bool]


def ekstrak_makro(root: Any, negara: str, _: list[str]) -> list[Baris]:
    d, basi, cached = _data(root)
    hasil: list[Baris] = []
    pasang = (("macro", "inflationPct", "makro.inflasi_pct"), ("macro", "currentAccountPct", "makro.neraca_berjalan_pct_pdb"),
              ("growth", "realGdpGrowthPct", "makro.pertumbuhan_pdb_pct"))
    for dataset, field, kode in pasang:
        neg = (((d.get(dataset) or {}).get("countries") or {}).get(negara) or {}) if isinstance(d.get(dataset), dict) else {}
        v = angka(neg.get(field)) if isinstance(neg, dict) else None
        if v is not None:
            hasil.append((kode, negara, _periode_dari(neg.get("year"), cached), v, None, None, basi))
    return hasil


def ekstrak_komoditas(root: Any, _negara: str, simbol: list[str]) -> list[Baris]:
    d, basi, cached = _data(root)
    quotes = ((d.get("commodities-bootstrap") or {}).get("quotes") or []) if isinstance(d.get("commodities-bootstrap"), dict) else []
    dicari = {s.upper() for s in simbol}
    hasil: list[Baris] = []
    for q in quotes:
        if not isinstance(q, dict):
            continue
        sym = str(q.get("symbol") or "").upper()
        if sym not in dicari or not SIMBOL_RE.match(sym):
            continue
        v = angka(q.get("price"))
        if v is None:
            continue
        hasil.append((f"komoditas.{sym}", "GLOBAL", _periode_dari(q.get("priceAt"), cached), v, None, angka(q.get("change")), basi))
    return hasil


def ekstrak_bbm(root: Any, negara: str, _: list[str]) -> list[Baris]:
    d, basi, cached = _data(root)
    rows = ((d.get("fuel-prices") or {}).get("countries") or []) if isinstance(d.get("fuel-prices"), dict) else []
    for r in rows:
        if isinstance(r, dict) and str(r.get("code") or "").upper() in (negara, {"ID": "IDN"}.get(negara, negara)):
            v = angka(r.get("price"))
            mata_uang = str(r.get("currency") or "")
            if v is not None:
                mu = mata_uang if re.fullmatch(r"[A-Z]{3}", mata_uang) else None
                return [("bbm.harga", negara, _periode_dari(cached), v, mu, None, basi)]
    return []


def ekstrak_selat(root: Any, _negara: str, _: list[str]) -> list[Baris]:
    d, basi, cached = _data(root)
    summ = ((d.get("transit-summaries") or {}).get("summaries") or {}) if isinstance(d.get("transit-summaries"), dict) else {}
    fetched = (d.get("transit-summaries") or {}).get("fetchedAt") if isinstance(d.get("transit-summaries"), dict) else None
    for kunci, s in (summ.items() if isinstance(summ, dict) else []):
        if "malacca" not in str(kunci).lower() or not isinstance(s, dict):
            continue
        per = _periode_dari(fetched, cached)
        hasil: list[Baris] = []
        if angka(s.get("todayTotal")) is not None:
            hasil.append(("selat.malaka.transit", "GLOBAL", per, angka(s.get("todayTotal")), None, None, basi))
        if angka(s.get("wowChangePct")) is not None:
            hasil.append(("selat.malaka.perubahan_mingguan_pct", "GLOBAL", per, angka(s.get("wowChangePct")), None, None, basi))
        label = LABEL_RISIKO.get(str(s.get("riskLevel") or "").strip().lower())
        if label:
            hasil.append(("selat.malaka.tingkat_risiko", "GLOBAL", per, None, label, None, basi))
        return hasil
    return []


def _cari_nilai_indeks(obj: Any) -> tuple[float | None, Any, float | None]:
    if not isinstance(obj, dict):
        return None, None, None
    seri = obj.get("series") or obj.get("history") or obj.get("data")
    if isinstance(seri, list) and seri and isinstance(seri[-1], dict):
        akhir = seri[-1]
        v = angka(akhir.get("value") if "value" in akhir else akhir.get("index", akhir.get("ffpi")))
        sebelum = seri[-2] if len(seri) > 1 and isinstance(seri[-2], dict) else None
        pv = angka(sebelum.get("value") if sebelum and "value" in sebelum else (sebelum or {}).get("index")) if sebelum else None
        ubah = ((v / pv) - 1.0) * 100.0 if (v is not None and pv) else None
        return v, akhir.get("date") or akhir.get("period") or akhir.get("month"), ubah
    for k in ("value", "latest", "index", "ffpi", "current"):
        v = obj.get(k)
        if isinstance(v, dict):
            return _cari_nilai_indeks(v)
        if angka(v) is not None:
            pv = angka(obj.get("priorValue") if "priorValue" in obj else obj.get("previous"))
            ubah = ((angka(v) / pv) - 1.0) * 100.0 if pv else None
            return angka(v), obj.get("date") or obj.get("period") or obj.get("month"), ubah
    return None, None, None


def ekstrak_pangan(root: Any, _negara: str, _: list[str]) -> list[Baris]:
    d, basi, cached = _data(root)
    v, tgl, ubah = _cari_nilai_indeks(d.get("fao-ffpi"))
    if v is None:
        return []
    return [("pangan.fao_ffpi", "GLOBAL", _periode_dari(tgl, cached), v, None, ubah, basi)]


EKSTRAKTOR: dict[str, Callable[[Any, str, list[str]], list[Baris]]] = {
    "makro": ekstrak_makro,
    "komoditas": ekstrak_komoditas,
    "bbm": ekstrak_bbm,
    "selat": ekstrak_selat,
    "pangan": ekstrak_pangan,
}


def _isi_argumen(nilai: Any, negara: str, simbol: list[str]) -> Any:
    if nilai == "{simbol}":
        return list(simbol)
    if isinstance(nilai, str):
        return nilai.replace("{negara}", negara)
    if isinstance(nilai, list):
        return [_isi_argumen(x, negara, simbol) for x in nilai]
    if isinstance(nilai, dict):
        return {k: _isi_argumen(v, negara, simbol) for k, v in nilai.items()}
    return nilai


def rencana_panggilan(industri: str, negara: str) -> list[dict[str, Any]]:
    peta = dmg.muat_peta()
    if industri not in peta["industri"]:
        raise SystemExit(f"Industri '{industri}' tidak dikenal. Pilihan: {', '.join(peta['industri'])}.")
    ind = peta["industri"][industri]
    rencana = []
    for kunci in ind["panggilan"]:
        p = peta["panggilan"][kunci]
        indikator = [k for k, v in peta["indikator"].items() if v["panggilan"] == kunci
                     and (kunci != "komoditas" or k.split(".", 1)[1] in ind["simbol"])]
        rencana.append({"kunci": kunci, "tool": p["tool"], "argumen": _isi_argumen(p["argumen"], negara, ind["simbol"]),
                        "indikator": indikator, "simbol": ind["simbol"]})
    return rencana


def muat_berkas_mcp(path: Path) -> dict[str, Any]:
    if path.stat().st_size > BATAS_BERKAS:
        raise SystemExit("Berkas hasil MCP terlalu besar (batas 16 MB).")
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(obj, list):
        obj = {str(x.get("tool")): x.get("hasil", x.get("result")) for x in obj if isinstance(x, dict)}
    if not isinstance(obj, dict):
        raise SystemExit("Format berkas hasil MCP harus objek JSON {\"nama_tool\": hasil}.")
    hasil = {}
    for tool, isi in obj.items():
        if tool not in TOOL_DIIZINKAN:
            continue
        if isinstance(isi, dict) and "content" in isi and "data" not in isi:
            isi = isi_hasil_tool(isi)
            if isi is None:
                continue
        hasil[tool] = isi
    return hasil


def _target_negara(kode: str, negara: str) -> str:
    return negara if kode.startswith(("makro.", "bbm.")) else "GLOBAL"


def rencana_tersisa(industri: str, negara: str, db: Path | None = None, paksa: bool = False,
                    batas_harian: int = BATAS_HARIAN_GRATIS) -> dict[str, Any]:
    """Panggilan MCP yang masih perlu: lewati data yang masih segar dan potong sesuai sisa kuota hari ini."""
    negara = _cek_negara(negara)
    conn = dmg.koneksi(db)
    try:
        terpakai = dmg.kuota_terpakai_hari_ini(conn)
        sisa = max(0, batas_harian - terpakai)
        perlu, segar, ditunda = [], [], []
        for r in rencana_panggilan(industri, negara):
            if not paksa and r["indikator"] and all(
                dmg.masih_segar(dmg.nilai_terbaru(conn, k, _target_negara(k, negara))) for k in r["indikator"]
            ):
                segar.append(r["kunci"])
            elif len(perlu) < sisa:
                perlu.append(r)
            else:
                ditunda.append(r["kunci"])
        return {"ok": True, "industri": industri, "negara": negara, "kuota_terpakai_hari_ini": terpakai,
                "batas_harian": batas_harian, "panggil": perlu, "segar_di_datamart": segar,
                "ditunda_kuota_habis": ditunda}
    finally:
        conn.close()


def _cek_negara(negara: str) -> str:
    negara = negara.strip().upper()
    if not KODE_NEGARA_RE.match(negara):
        raise SystemExit("Kode negara harus 2 huruf ISO, mis. ID.")
    return negara


def jalankan(industri: str, negara: str, db: Path | None, dari_berkas: Path) -> dict[str, Any]:
    """Baca hasil tool MCP dari berkas dan simpan angkanya ke datamart."""
    negara = _cek_negara(negara)
    berkas = muat_berkas_mcp(dari_berkas)
    conn = dmg.koneksi(db)
    langkah = []
    try:
        for r in rencana_panggilan(industri, negara):
            if r["tool"] not in berkas:
                langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "tidak_ada_di_berkas"})
                continue
            baris = EKSTRAKTOR[r["kunci"]](berkas[r["tool"]], negara, r["simbol"])
            baris = [b for b in baris if b[0] in r["indikator"]]
            for kode, neg, periode, nilai, teks, ubah, basi in baris:
                dmg.simpan_nilai(conn, kode, neg, periode, nilai, teks, ubah, basi, sumber=SUMBER_WM,
                                 satuan=SATUAN_WM.get(kode))
            conn.commit()
            # Setiap hasil tool berarti satu panggilan data MCP dari kuota akun gratis pengguna.
            dmg.catat_log(conn, r["tool"], r["argumen"], "ok", True, f"{len(baris)} nilai dari berkas MCP")
            langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "ok", "jumlah_nilai": len(baris),
                            "perlu_data": [k for k in r["indikator"] if k not in {b[0] for b in baris}]})
        return {"ok": True, "industri": industri, "negara": negara, "db": str(db or dmg.default_db_path()),
                "kuota_terpakai_hari_ini": dmg.kuota_terpakai_hari_ini(conn), "langkah": langkah}
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Simpan indikator global World Monitor (hasil MCP) ke datamart global")
    ap.add_argument("--industri", default="umum", choices=list(dmg.muat_peta()["industri"]))
    ap.add_argument("--negara", default="ID", help="Kode negara ISO alpha-2 basis operasi (bawaan: ID)")
    ap.add_argument("--db", type=Path, help="Lokasi datamart (bawaan: datamart/global_monitor.db)")
    ap.add_argument("--rencana", action="store_true", help="Tampilkan tool MCP yang perlu dipanggil (tanpa menghubungi apa pun)")
    ap.add_argument("--paksa", action="store_true", help="Dengan --rencana: sertakan juga data yang masih segar")
    ap.add_argument("--batas-harian", type=int, default=BATAS_HARIAN_GRATIS, help="Batas panggilan data MCP per hari UTC (akun gratis: 5)")
    ap.add_argument("--dari-berkas", type=Path, help="Berkas JSON hasil tool MCP yang disimpan AI")
    ap.add_argument("--out", type=Path, help="Simpan ringkasan ke JSON")
    a = ap.parse_args(argv)
    if a.rencana:
        hasil = rencana_tersisa(a.industri, a.negara, a.db, a.paksa, max(0, a.batas_harian))
    elif a.dari_berkas:
        hasil = jalankan(a.industri, a.negara, a.db, a.dari_berkas)
    else:
        ap.error("Pilih --rencana (daftar tool MCP yang perlu dipanggil) atau --dari-berkas hasil-mcp.json.")
    teks = json.dumps(hasil, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(teks, encoding="utf-8")
    print(teks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
