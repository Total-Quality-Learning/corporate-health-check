#!/usr/bin/env python3
"""Perbarui datamart global dari sumber data terbuka, tanpa akun, tanpa API key, tanpa pemasangan apa pun.

Sumber (semua publik dan gratis):
- World Bank Indicators API   : inflasi, pertumbuhan PDB, neraca transaksi berjalan (tahunan)
- World Bank Pink Sheet       : harga komoditas bulanan (Brent, kapas, tembaga, aluminium, gula, gandum)
- FAO Food Price Index        : indeks harga pangan dunia (bulanan)
- IMF PortWatch               : jumlah kapal melintas Selat Malaka (harian, data AIS)

Pengaman: hanya alamat di daftar ALAMAT yang dihubungi (HTTPS), ukuran respons dibatasi, berkas Excel diperiksa
terhadap zip bomb, dan hanya angka yang disimpan. Tidak ada data perusahaan yang dikirim ke mana pun.
Bila tidak ada internet, fungsi berhenti dengan tenang dan skill memakai snapshot bawaan.

Hanya memakai pustaka standar Python. Pemakaian:
    python scripts/sumber_terbuka.py --industri garmen            # perbarui datamart untuk satu industri
    python scripts/sumber_terbuka.py --tulis-snapshot             # (pengelola repo) perbarui snapshot bawaan
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from xml.etree import ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import datamart_global as dmg  # noqa: E402

USER_AGENT = "corporate-health-check-tinjauan-global/1.1 (+https://github.com/Total-Quality-Learning/corporate-health-check)"
BATAS_RESPONS = 20 * 1024 * 1024
BATAS_ISI_XLSX = 120 * 1024 * 1024
HOST_DIIZINKAN = frozenset({"api.worldbank.org", "www.worldbank.org", "thedocs.worldbank.org", "www.fao.org",
                            "services9.arcgis.com"})
ALAMAT = {
    "worldbank_api": "https://api.worldbank.org/v2/country/{negara}/indicator/{kode}?source=2&format=json&mrnev=1&per_page=10",
    "pink_halaman": "https://www.worldbank.org/en/research/commodity-markets",
    "pink_cadangan": ("https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/"
                      "CMO-Historical-Data-Monthly.xlsx"),
    "fao_csv": "https://www.fao.org/media/docs/worldfoodsituationlibraries/wfs-library/food_price_indices_data.csv",
    "portwatch": ("https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/Daily_Chokepoints_Data/FeatureServer/0/"
                  "query?where=portname%3D%27Malacca+Strait%27&outFields=date,n_total&orderByFields=date+DESC"
                  "&resultRecordCount=21&f=json"),
}
PINK_RE = re.compile(r"https://thedocs\.worldbank\.org/[A-Za-z0-9/_.\-]+/CMO-Historical-Data-Monthly\.xlsx")

MAKRO_WB = {
    "makro.inflasi_pct": "FP.CPI.TOTL.ZG",
    "makro.pertumbuhan_pdb_pct": "NY.GDP.MKTP.KD.ZG",
    "makro.neraca_berjalan_pct_pdb": "BN.CAB.XOKA.GD.ZS",
}
# Kolom "Monthly Prices" di Pink Sheet dan satuannya.
KOMODITAS_PINK = {
    "BZ=F": ("Crude oil, Brent", "USD/barel"),
    "CT=F": ("Cotton, A Index", "USD/kg"),
    "HG=F": ("Copper", "USD/ton"),
    "ALI=F": ("Aluminum", "USD/ton"),
    "SB=F": ("Sugar, world", "USD/kg"),
    "ZW=F": ("Wheat, US HRW", "USD/ton"),
}
SUMBER = {
    "makro": "World Bank, World Development Indicators",
    "komoditas": "World Bank, Commodity Price Data (Pink Sheet)",
    "pangan": "FAO Food Price Index",
    "selat": "IMF PortWatch (data AIS)",
}

Baris = Dict[str, Any]


class TidakTerjangkau(RuntimeError):
    """Sumber tidak bisa dihubungi (tidak ada internet, diblokir, atau batas waktu)."""


def angka(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _ubah_pct(baru: Optional[float], lama: Optional[float]) -> Optional[float]:
    if baru is None or not lama:
        return None
    return (baru / lama - 1.0) * 100.0


def _konteks_ssl() -> ssl.SSLContext:
    """Sertifikat sistem, ditambah bundel certifi bila terpasang (Windows kadang belum memuat root CA terbaru)."""
    ctx = ssl.create_default_context()
    try:
        import certifi  # type: ignore

        ctx.load_verify_locations(certifi.where())
    except Exception:  # noqa: BLE001
        pass
    return ctx


def unduh(url: str, timeout: float = 15.0) -> bytes:
    """Unduh dari alamat yang diizinkan saja; galat jaringan menjadi TidakTerjangkau."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.hostname not in HOST_DIIZINKAN or u.username or u.password or u.port not in (None, 443):
        raise ValueError(f"Alamat tidak diizinkan: {u.hostname}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_konteks_ssl()) as resp:
            akhir = urllib.parse.urlsplit(resp.geturl())
            if akhir.scheme != "https" or akhir.hostname not in HOST_DIIZINKAN:
                raise TidakTerjangkau("dialihkan ke alamat lain")
            data = resp.read(BATAS_RESPONS + 1)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
        raise TidakTerjangkau(str(getattr(e, "reason", e))[:120]) from None
    if len(data) > BATAS_RESPONS:
        raise TidakTerjangkau("respons terlalu besar")
    return data


# ---------------------------------------------------------------- pengurai (tanpa jaringan, mudah diuji)

def urai_worldbank(raw: bytes, negara: str) -> List[Baris]:
    obj = json.loads(raw.decode("utf-8"))
    rows = obj[1] if isinstance(obj, list) and len(obj) > 1 and isinstance(obj[1], list) else []
    kebalikan = {v: k for k, v in MAKRO_WB.items()}
    hasil = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        kode = kebalikan.get(str((r.get("indicator") or {}).get("id")))
        nilai = angka(r.get("value"))
        tahun = str(r.get("date") or "")
        if kode and nilai is not None and re.fullmatch(r"\d{4}", tahun):
            hasil.append({"kode": kode, "negara": negara, "periode": tahun, "nilai": round(nilai, 4),
                          "perubahan_pct": None, "satuan": None, "sumber": SUMBER["makro"]})
    return hasil


def cari_tautan_pink(html: bytes) -> Optional[str]:
    m = PINK_RE.search(html.decode("utf-8", "replace"))
    return m.group(0) if m else None


def _baca_xlsx_sheet(raw: bytes, nama_sheet: str) -> List[List[Any]]:
    """Pembaca xlsx minimal (pustaka standar): kembalikan baris sebagai list nilai per kolom."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > BATAS_ISI_XLSX:
            raise ValueError("Isi berkas Excel terlalu besar")
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rid = None
        for s in wb.iterfind("m:sheets/m:sheet", ns):
            if s.get("name") == nama_sheet:
                rid = s.get("{%s}id" % ns["r"])
        if not rid:
            raise ValueError(f"Sheet '{nama_sheet}' tidak ditemukan")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next(r.get("Target") for r in rels if r.get("Id") == rid)
        target = target.lstrip("/")
        path = target if target.startswith("xl/") else "xl/" + target
        bersama: List[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iterfind("m:si", ns):
                bersama.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        baris: List[List[Any]] = []
        for row in ET.fromstring(z.read(path)).iterfind("m:sheetData/m:row", ns):
            isi: Dict[int, Any] = {}
            for c in row.iterfind("m:c", ns):
                ref = re.match(r"([A-Z]+)", c.get("r") or "")
                if not ref:
                    continue
                kol = 0
                for ch in ref.group(1):
                    kol = kol * 26 + (ord(ch) - 64)
                v = c.find("m:v", ns)
                if v is None or v.text is None:
                    t = c.find("m:is/m:t", ns)
                    isi[kol - 1] = t.text if t is not None else None
                elif c.get("t") == "s":
                    i = int(v.text)
                    isi[kol - 1] = bersama[i] if 0 <= i < len(bersama) else None
                else:
                    isi[kol - 1] = v.text
            lebar = max(isi) + 1 if isi else 0
            baris.append([isi.get(i) for i in range(lebar)])
        return baris


def urai_pink(raw: bytes, simbol: List[str]) -> List[Baris]:
    rows = _baca_xlsx_sheet(raw, "Monthly Prices")
    header = next((r for r in rows if r and "Crude oil, Brent" in r), None)
    if header is None:
        raise ValueError("Kolom Pink Sheet tidak dikenali")
    data = [r for r in rows if r and isinstance(r[0], str) and re.fullmatch(r"\d{4}M\d{2}", r[0])]
    hasil = []
    for sim in simbol:
        if sim not in KOMODITAS_PINK:
            continue
        nama, satuan = KOMODITAS_PINK[sim]
        if nama not in header:
            continue
        j = header.index(nama)
        seri = [(r[0], angka(r[j] if j < len(r) else None)) for r in data]
        seri = [(p, v) for p, v in seri if v is not None]
        if not seri:
            continue
        (p_akhir, v_akhir) = seri[-1]
        v_lalu = seri[-2][1] if len(seri) > 1 else None
        hasil.append({"kode": f"komoditas.{sim}", "negara": "GLOBAL", "periode": f"{p_akhir[:4]}-{p_akhir[5:]}",
                      "nilai": round(v_akhir, 4), "perubahan_pct": _ubah_pct(v_akhir, v_lalu), "satuan": satuan,
                      "sumber": SUMBER["komoditas"]})
    return hasil


def urai_fao(raw: bytes) -> List[Baris]:
    teks = raw.decode("utf-8-sig", "replace")
    seri = []
    for r in csv.reader(io.StringIO(teks)):
        if len(r) < 2:
            continue
        p = r[0].strip()
        v = angka(r[1].strip().replace(",", ""))
        if v is None:
            continue
        if re.fullmatch(r"\d{4}-\d{2}", p):
            seri.append((p, v))
        else:
            try:
                seri.append((datetime.strptime(p, "%b-%y").strftime("%Y-%m"), v))
            except ValueError:
                continue
    if not seri:
        raise ValueError("Data FAO tidak dikenali")
    seri.sort()
    (p, v) = seri[-1]
    lalu = seri[-2][1] if len(seri) > 1 else None
    return [{"kode": "pangan.fao_ffpi", "negara": "GLOBAL", "periode": p, "nilai": v, "perubahan_pct": _ubah_pct(v, lalu),
             "satuan": "indeks 2014-2016=100", "sumber": SUMBER["pangan"]}]


def urai_portwatch(raw: bytes) -> List[Baris]:
    obj = json.loads(raw.decode("utf-8"))
    hari = []
    for f in obj.get("features") or []:
        a = (f or {}).get("attributes") or {}
        tgl, n = a.get("date"), angka(a.get("n_total"))
        if isinstance(tgl, (int, float)):
            tgl = datetime.fromtimestamp(tgl / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        if isinstance(tgl, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", tgl) and n is not None:
            hari.append((tgl, n))
    hari = sorted(set(hari), reverse=True)
    if len(hari) < 7:
        raise ValueError("Data PortWatch kurang dari 7 hari")
    rata_kini = sum(n for _, n in hari[:7]) / 7
    lalu = [n for _, n in hari[7:14]]
    rata_lalu = sum(lalu) / len(lalu) if len(lalu) == 7 else None
    periode = hari[0][0]
    return [
        {"kode": "selat.malaka.transit", "negara": "GLOBAL", "periode": periode, "nilai": round(rata_kini, 1),
         "perubahan_pct": None, "satuan": "kapal per hari (rata-rata 7 hari)", "sumber": SUMBER["selat"]},
        {"kode": "selat.malaka.perubahan_mingguan_pct", "negara": "GLOBAL", "periode": periode,
         "nilai": round(_ubah_pct(rata_kini, rata_lalu), 2) if rata_lalu else None, "perubahan_pct": None,
         "satuan": "%", "sumber": SUMBER["selat"]},
    ]


# ---------------------------------------------------------------- pengambilan

def _ambil_makro(negara: str, _: List[str], timeout: float) -> List[Baris]:
    kode = ";".join(MAKRO_WB.values())
    return urai_worldbank(unduh(ALAMAT["worldbank_api"].format(negara=negara, kode=kode), timeout), negara)


def _ambil_komoditas(_: str, simbol: List[str], timeout: float) -> List[Baris]:
    try:
        tautan = cari_tautan_pink(unduh(ALAMAT["pink_halaman"], timeout)) or ALAMAT["pink_cadangan"]
    except TidakTerjangkau:
        raise
    except Exception:  # noqa: BLE001
        tautan = ALAMAT["pink_cadangan"]
    return urai_pink(unduh(tautan, max(timeout, 45.0)), simbol)


def _ambil_pangan(_: str, __: List[str], timeout: float) -> List[Baris]:
    return urai_fao(unduh(ALAMAT["fao_csv"], timeout))


def _ambil_selat(_: str, __: List[str], timeout: float) -> List[Baris]:
    return urai_portwatch(unduh(ALAMAT["portwatch"], timeout))


PENGAMBIL: Dict[str, Callable[[str, List[str], float], List[Baris]]] = {
    "makro": _ambil_makro, "komoditas": _ambil_komoditas, "pangan": _ambil_pangan, "selat": _ambil_selat,
}


def simpan(conn, baris: List[Baris], waktu: Optional[datetime] = None) -> int:
    n = 0
    for b in baris:
        if b.get("nilai") is None:
            continue
        dmg.simpan_nilai(conn, b["kode"], b["negara"], b["periode"], b["nilai"], None, b.get("perubahan_pct"), False,
                         waktu=waktu, sumber=b.get("sumber"), satuan=b.get("satuan"))
        n += 1
    conn.commit()
    return n


def kebutuhan(industri: str, negara: str) -> List[Dict[str, Any]]:
    """Kelompok sumber terbuka yang relevan untuk industri ini beserta indikatornya."""
    peta = dmg.muat_peta()
    ind = peta["industri"][industri]
    out = []
    for kunci in ind["panggilan"]:
        if kunci not in PENGAMBIL:
            continue
        indikator = [k for k, v in peta["indikator"].items() if v["panggilan"] == kunci
                     and (kunci != "komoditas" or k.split(".", 1)[1] in ind["simbol"])
                     and (kunci != "selat" or k != "selat.malaka.tingkat_risiko")]
        out.append({"kunci": kunci, "simbol": [s for s in ind["simbol"] if s in KOMODITAS_PINK], "indikator": indikator})
    return out


def perbarui(conn, industri: str, negara: str, timeout: float = 15.0, paksa: bool = False) -> List[Dict[str, Any]]:
    """Ambil ulang kelompok yang datanya sudah tidak segar. Berhenti di kegagalan jaringan pertama."""
    langkah = []
    for k in kebutuhan(industri, negara):
        tgt = {i: (negara if i.startswith("makro.") else "GLOBAL") for i in k["indikator"]}
        if not paksa and all(dmg.masih_segar(dmg.nilai_terbaru(conn, i, tgt[i])) for i in k["indikator"]):
            langkah.append({"sumber": k["kunci"], "status": "segar_di_datamart"})
            continue
        try:
            baris = PENGAMBIL[k["kunci"]](negara, k["simbol"], timeout)
            langkah.append({"sumber": k["kunci"], "status": "ok", "jumlah_nilai": simpan(conn, baris)})
        except TidakTerjangkau as e:
            langkah.append({"sumber": k["kunci"], "status": "tidak_terjangkau", "pesan": str(e)})
            langkah.extend({"sumber": s["kunci"], "status": "dilewati_offline"} for s in kebutuhan(industri, negara)
                           if s["kunci"] not in {x["sumber"] for x in langkah})
            break
        except (ValueError, KeyError, IndexError, zipfile.BadZipFile, ET.ParseError, json.JSONDecodeError) as e:
            langkah.append({"sumber": k["kunci"], "status": "format_berubah", "pesan": str(e)[:120]})
    return langkah


# ---------------------------------------------------------------- snapshot bawaan

SNAPSHOT_PATH = SCRIPT_DIR.parent / "references" / "snapshot-global.json"


def tulis_snapshot(path: Path = SNAPSHOT_PATH, negara: str = "ID", timeout: float = 30.0) -> Dict[str, Any]:
    semua_simbol = list(KOMODITAS_PINK)
    baris = (_ambil_makro(negara, [], timeout) + _ambil_komoditas(negara, semua_simbol, timeout)
             + _ambil_pangan(negara, [], timeout) + _ambil_selat(negara, [], timeout))
    snap = {
        "dibuat_pada": dmg.iso(dmg.sekarang()),
        "catatan": ("Snapshot bawaan agar skill langsung jalan tanpa internet. Diambil dari sumber terbuka "
                    "(World Bank, FAO, IMF PortWatch). Skill memperbaruinya otomatis bila ada koneksi."),
        "nilai": [b for b in baris if b.get("nilai") is not None],
    }
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"ok": True, "path": str(path), "jumlah_nilai": len(snap["nilai"])}


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Perbarui datamart global dari sumber terbuka (tanpa akun/API key)")
    ap.add_argument("--industri", default="umum", choices=list(dmg.muat_peta()["industri"]))
    ap.add_argument("--negara", default="ID")
    ap.add_argument("--db", type=Path)
    ap.add_argument("--paksa", action="store_true", help="Ambil ulang walau data masih segar")
    ap.add_argument("--tulis-snapshot", action="store_true", help="(Pengelola repo) tulis ulang snapshot bawaan")
    a = ap.parse_args(argv)
    if a.tulis_snapshot:
        print(json.dumps(tulis_snapshot(negara=a.negara.upper()), ensure_ascii=False, indent=1))
        return 0
    conn = dmg.koneksi(a.db)
    try:
        print(json.dumps({"ok": True, "langkah": perbarui(conn, a.industri, a.negara.upper(), paksa=a.paksa)},
                         ensure_ascii=False, indent=1))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
