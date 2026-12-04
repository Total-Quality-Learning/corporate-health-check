#!/usr/bin/env python3
"""Ambil indikator global dari World Monitor lalu simpan ke datamart global (SQLite lokal).

Dua jalur pengambilan:
1. API key (otomatis):   set WORLDMONITOR_API_KEY, lalu
       python scripts/ambil_global.py --industri garmen --negara ID
2. Hasil MCP dari AI:    AI memanggil tool World Monitor lewat MCP (login OAuth, tanpa key), menyimpan hasil
   mentahnya ke satu berkas JSON, lalu skrip ini yang membaca angka secara deterministik:
       python scripts/ambil_global.py --industri garmen --negara ID --dari-berkas hasil-mcp.json

Format --dari-berkas: objek {"<nama_tool>": <hasil tool>, ...}. Hasil tool boleh berupa structuredContent
atau hasil lengkap tools/call ({"content": [{"type": "text", "text": "..."}]}).

Pengaman: skrip hanya memanggil tool akun gratis yang diizinkan, mematuhi batas kuota harian (bawaan 5),
memakai data datamart yang masih segar tanpa menghabiskan kuota, dan hanya menyimpan angka serta label
pendek yang lolos validasi. Teks bebas dari sumber luar (berita, ringkasan) tidak pernah disimpan.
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
from wm_klien import GalatWorldMonitor, KlienWorldMonitor, TOOL_DIIZINKAN, isi_hasil_tool  # noqa: E402

KODE_NEGARA_RE = re.compile(r"^[A-Z]{2}$")
SIMBOL_RE = re.compile(r"^[A-Z0-9]{1,6}(=F)?$")
LABEL_RISIKO = {"low": "rendah", "normal": "normal", "moderate": "sedang", "medium": "sedang", "elevated": "meningkat",
                "high": "tinggi", "severe": "sangat tinggi", "critical": "kritis", "unknown": "tidak diketahui"}
BATAS_BERKAS = 16 * 1024 * 1024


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
            try:
                isi = isi_hasil_tool(isi)
            except GalatWorldMonitor:
                continue
        hasil[tool] = isi
    return hasil


def jalankan(industri: str, negara: str, db: Path | None = None, batas_harian: int = 5, paksa: bool = False,
             dari_berkas: Path | None = None, klien: KlienWorldMonitor | None = None) -> dict[str, Any]:
    negara = negara.strip().upper()
    if not KODE_NEGARA_RE.match(negara):
        raise SystemExit("Kode negara harus 2 huruf ISO, mis. ID.")
    conn = dmg.koneksi(db)
    langkah = []
    try:
        berkas = muat_berkas_mcp(dari_berkas) if dari_berkas else None
        for r in rencana_panggilan(industri, negara):
            target_negara = {k: ("GLOBAL" if not k.startswith(("makro.", "bbm.")) else negara) for k in r["indikator"]}
            if berkas is None and not paksa and r["indikator"] and all(
                dmg.masih_segar(dmg.nilai_terbaru(conn, k, target_negara[k])) for k in r["indikator"]
            ):
                langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "segar_di_datamart", "memakai_kuota": False})
                continue
            if berkas is not None:
                if r["tool"] not in berkas:
                    langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "tidak_ada_di_berkas", "memakai_kuota": False})
                    continue
                root = berkas[r["tool"]]
                sumber = "berkas_mcp"
            else:
                if dmg.kuota_terpakai_hari_ini(conn) >= batas_harian:
                    dmg.catat_log(conn, r["tool"], r["argumen"], "dilewati_kuota", False)
                    langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "dilewati_kuota_habis", "memakai_kuota": False})
                    continue
                try:
                    klien = klien or KlienWorldMonitor()
                    root = klien.panggil(r["tool"], r["argumen"])
                except GalatWorldMonitor as e:
                    dmg.catat_log(conn, r["tool"], r["argumen"], e.kode, e.kode not in ("BUTUH_KEY", "URL_DITOLAK", "TOOL_DITOLAK"), str(e))
                    langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "gagal", "kode": e.kode, "pesan": str(e)})
                    if e.kode in ("BUTUH_KEY", "KEY_DITOLAK", "KUOTA_HABIS"):
                        break
                    continue
                sumber = "api"
            baris = EKSTRAKTOR[r["kunci"]](root, negara, r["simbol"])
            baris = [b for b in baris if b[0] in r["indikator"]]
            for kode, neg, periode, nilai, teks, ubah, basi in baris:
                dmg.simpan_nilai(conn, kode, neg, periode, nilai, teks, ubah, basi)
            conn.commit()
            dmg.catat_log(conn, r["tool"], r["argumen"], "ok", sumber == "api", f"{len(baris)} nilai dari {sumber}")
            langkah.append({"panggilan": r["kunci"], "tool": r["tool"], "status": "ok", "sumber": sumber,
                            "memakai_kuota": sumber == "api", "jumlah_nilai": len(baris),
                            "perlu_data": [k for k in r["indikator"] if k not in {b[0] for b in baris}]})
        return {"ok": True, "industri": industri, "negara": negara, "db": str(db or dmg.default_db_path()),
                "kuota_terpakai_hari_ini": dmg.kuota_terpakai_hari_ini(conn), "batas_harian": batas_harian, "langkah": langkah}
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Ambil indikator global World Monitor ke datamart global")
    ap.add_argument("--industri", default="umum", choices=list(dmg.muat_peta()["industri"]))
    ap.add_argument("--negara", default="ID", help="Kode negara ISO alpha-2 basis operasi (bawaan: ID)")
    ap.add_argument("--db", type=Path, help="Lokasi datamart (bawaan: datamart/global_monitor.db)")
    ap.add_argument("--batas-harian", type=int, default=5, help="Batas panggilan World Monitor per hari UTC (akun gratis: 5)")
    ap.add_argument("--paksa", action="store_true", help="Ambil ulang walau data di datamart masih segar")
    ap.add_argument("--dari-berkas", type=Path, help="Baca hasil tool MCP yang disimpan AI (tanpa API key)")
    ap.add_argument("--rencana", action="store_true", help="Tampilkan rencana panggilan tanpa memanggil apa pun")
    ap.add_argument("--out", type=Path, help="Simpan ringkasan pengambilan ke JSON")
    a = ap.parse_args(argv)
    if a.rencana:
        print(json.dumps(rencana_panggilan(a.industri, a.negara.upper()), ensure_ascii=False, indent=1))
        return 0
    hasil = jalankan(a.industri, a.negara, a.db, max(0, a.batas_harian), a.paksa, a.dari_berkas)
    teks = json.dumps(hasil, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(teks, encoding="utf-8")
    print(teks)
    gagal_total = all(l["status"] == "gagal" for l in hasil["langkah"]) and hasil["langkah"]
    return 3 if gagal_total else 0


if __name__ == "__main__":
    raise SystemExit(main())
