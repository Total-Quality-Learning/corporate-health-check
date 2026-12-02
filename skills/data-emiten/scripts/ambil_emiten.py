#!/usr/bin/env python3
"""Ambil data emiten IDX (perusahaan Tbk) dari TradingView Scanner API dengan pustaka standar Python.

Tidak membutuhkan Node.js atau npm install. Antarmuka CLI & skema emiten.json identik dengan tv_emiten.mjs.

Pemakaian:
    python scripts/ambil_emiten.py sektor
    python scripts/ambil_emiten.py daftar --cari makanan --limit 15 --json daftar.json
    python scripts/ambil_emiten.py daftar --sektor "Consumer Non-Durables" --limit 15
    python scripts/ambil_emiten.py ambil UNVR ICBP MYOR --out emiten.json

PERHATIAN: TradingView tidak menyediakan API data publik resmi. Data bisa tertunda atau berbeda dengan
laporan keuangan resmi. Verifikasi angka penting ke idx.co.id / situs emiten sebelum mengambil keputusan.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCANNER_URL = "https://scanner.tradingview.com/indonesia/scan"
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
SNAPSHOT_PATH = SKILL_DIR / "references" / "snapshot-emiten-idx.json"


def _cache_path() -> Path:
    env_p = os.environ.get("CHC_EMITEN_CACHE", "").strip()
    if env_p:
        return Path(env_p)
    repo_root = SKILL_DIR.parent.parent if SKILL_DIR.parent.name == "skills" else SKILL_DIR
    return repo_root / "datamart" / "emiten_cache.json"


def muat_snapshot_lokal() -> dict[str, Any]:
    """Muat gabungan snapshot bawaan (references/snapshot-emiten-idx.json) dan cache datamart lokal."""
    emiten: dict[str, Any] = {}
    diambil = ""
    if SNAPSHOT_PATH.is_file():
        try:
            snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8-sig"))
            emiten.update(snap.get("emiten") or {})
            diambil = str(snap.get("diambil") or "")
        except Exception:
            pass
    cp = _cache_path()
    if cp.is_file():
        try:
            cache = json.loads(cp.read_text(encoding="utf-8-sig"))
            emiten.update(cache.get("emiten") or {})
            if cache.get("diambil"):
                diambil = str(cache["diambil"])
        except Exception:
            pass
    return {"diambil": diambil, "emiten": emiten}


def _simpan_ke_cache(emiten_baru: dict[str, Any]) -> None:
    if not emiten_baru:
        return
    try:
        cp = _cache_path()
        lama: dict[str, Any] = {}
        if cp.is_file():
            lama = (json.loads(cp.read_text(encoding="utf-8-sig")).get("emiten") or {})
        lama.update(emiten_baru)
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(
            json.dumps(
                {
                    "diambil": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "jumlah_emiten": len(lama),
                    "emiten": lama,
                },
                separators=(",", ":"),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass


def _coba_api_kustom(api_url: str, api_key: str | None, params: dict[str, str], timeout: float = 10.0) -> Any | None:
    if not api_url:
        return None
    hdrs = {"Accept": "application/json", "User-Agent": "corporate-health-check/1.0"}
    if api_key:
        hdrs["Authorization"] = f"Bearer {api_key}" if not api_key.lower().startswith("bearer ") else api_key
    sep = "&" if "?" in api_url else "?"
    full_url = f"{api_url}{sep}{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full_url, headers=hdrs, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _dari_snapshot_daftar(snap: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for kode, v in (snap.get("emiten") or {}).items():
        if not isinstance(v, dict):
            continue
        rows.append({
            "kode": v.get("name") or kode,
            "nama": v.get("description") or kode,
            "sektor": v.get("sector") or "-",
            "industri": v.get("industry") or "-",
            "kapitalisasi": v.get("market_cap_basic"),
        })
    rows.sort(key=lambda x: float(x["kapitalisasi"] or 0), reverse=True)
    return rows
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "Origin": "https://www.tradingview.com",
    "Referer": "https://www.tradingview.com/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}

KOLOM_PROFIL = [
    "name", "description", "sector", "industry", "currency",
    "fundamental_currency_code", "close", "market_cap_basic",
]
KOLOM_RIWAYAT = [
    "total_revenue_fy_h", "gross_profit_fy_h", "net_income_fy_h",
    "total_assets_fy_h", "total_debt_fy_h", "ebitda_fy_h", "free_cash_flow_fy_h",
]
KOLOM_TERAKHIR = [
    "total_current_assets_fy", "total_current_liabilities_fy", "total_liabilities_fy",
    "total_equity_fy", "cash_n_short_term_invest_fy", "oper_income_fy",
    "cash_f_operating_activities_fy", "capital_expenditures_fy", "net_debt_fy",
    "long_term_debt_fy", "short_term_debt_fy", "current_ratio_fy", "quick_ratio_fy",
    "debt_to_equity_fy", "return_on_equity_fy", "return_on_assets_fy",
    "gross_margin_fy", "operating_margin_fy", "net_margin_fy",
    "receivables_turnover_fy", "asset_turnover_fy", "earnings_per_share_basic_fy",
]

SINONIM: dict[str, list[str]] = {
    "tekstil": ["textile", "apparel"], "garmen": ["apparel", "textile"], "pakaian": ["apparel"],
    "makanan": ["food"], "minuman": ["beverages"], "farmasi": ["pharmaceutical"],
    "obat": ["pharmaceutical"], "semen": ["construction materials"],
    "otomotif": ["auto", "motor vehicles"], "komponen": ["auto parts"],
    "logam": ["metal", "steel"], "baja": ["steel"], "kimia": ["chemicals"],
    "kertas": ["pulp", "paper"], "plastik": ["containers/packaging", "plastic"],
    "kemasan": ["packaging"], "distribusi": ["wholesale", "distributors"],
    "distributor": ["wholesale", "distributors"], "ritel": ["retail"],
    "rokok": ["tobacco"], "kosmetik": ["household/personal care"],
    "elektronik": ["electronic"], "mesin": ["industrial machinery"],
    "bank": ["banks", "finance"], "perbankan": ["banks", "finance"],
    "properti": ["real estate"], "tambang": ["coal", "minerals", "metals"],
    "batubara": ["coal"], "sawit": ["agricultural"], "perkebunan": ["agricultural"],
    "logistik": ["transportation", "trucking", "shipping"],
}

ALIAS_SEKTOR: dict[str, str] = {
    "consumer non-cyclicals": "consumer non-durables",
    "consumer cyclicals": "consumer durables",
    "barang konsumen primer": "consumer non-durables",
    "barang konsumen non-primer": "consumer durables",
    "keuangan": "finance",
    "perbankan": "finance",
    "energi": "energy minerals",
    "tambang": "non-energy minerals",
    "barang baku": "process industries",
    "perindustrian": "producer manufacturing",
    "manufaktur": "producer manufacturing",
    "kesehatan": "health technology",
    "farmasi": "health technology",
    "ritel": "retail trade",
    "perdagangan": "retail trade",
    "distribusi": "distribution services",
    "transportasi": "transportation",
    "logistik": "transportation",
    "teknologi": "technology services",
    "telekomunikasi": "communications",
    "infrastruktur": "utilities",
    "utilitas": "utilities",
}


def screener(query: dict[str, Any], coba: int = 3, timeout: float = 15.0) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "columns": query["columns"],
        "range": query.get("range", [0, 50]),
        "filter": query.get("filter", []),
    }
    if "sort" in query and query["sort"] is not None:
        payload["sort"] = query["sort"]
    if "symbols" in query and query["symbols"] is not None:
        payload["symbols"] = {"tickers": query["symbols"]}

    raw_body = json.dumps(payload).encode("utf-8")
    last_err: Exception | None = None
    for i in range(coba):
        req = urllib.request.Request(SCANNER_URL, data=raw_body, headers=HEADERS, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            if not isinstance(body, dict) or not isinstance(body.get("data"), list):
                raise RuntimeError("Respons TradingView tidak berisi larik data.")
            cols = query["columns"]
            rows = [
                {"symbol": row.get("s"), "values": dict(zip(cols, row.get("d", [])))}
                for row in body["data"]
                if isinstance(row, dict)
            ]
            return {"totalCount": body.get("totalCount", len(rows)), "rows": rows}
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace").strip()[:120]
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {e.code} ({detail or e.reason})")
        except Exception as e:  # noqa: BLE001
            last_err = e
        if i + 1 < coba:
            time.sleep(1.2 * (i + 1))

    raise RuntimeError(
        f"Gagal menghubungi TradingView (scanner.tradingview.com) setelah {coba} percobaan: {last_err}. "
        "Periksa koneksi internet/firewall, atau unggah berkas emiten.json secara offline."
    )


def _rupiah(v: float | None) -> str:
    if v is None:
        return "-"
    a = abs(v)
    if a >= 1e12:
        s = f"{a / 1e12:,.1f}".replace(",", "#").replace(".", ",").replace("#", ".") + " T"
    else:
        s = f"{a / 1e9:,.0f}".replace(",", ".") + " M"
    return ("-" if v < 0 else "") + s


def _tulis_json(target: str | Path, data: Any) -> None:
    p = Path(target)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def semua_emiten() -> list[dict[str, Any]]:
    r = screener({
        "columns": ["name", "description", "sector", "industry", "market_cap_basic"],
        "filter": [{"left": "type", "operation": "equal", "right": "stock"}],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 3000],
    })
    return [
        {
            "kode": x["values"].get("name"),
            "nama": x["values"].get("description"),
            "sektor": x["values"].get("sector"),
            "industri": x["values"].get("industry"),
            "kapitalisasi": x["values"].get("market_cap_basic"),
        }
        for x in r["rows"]
    ]


def _parse_args(argv: list[str]) -> tuple[str, dict[str, Any]]:
    if not argv or argv[0] in ("-h", "--help"):
        return "help", {"_": []}
    cmd = argv[0]
    opsi: dict[str, Any] = {"_": []}
    flag_bool = {"offline", "tanpa-snapshot"}
    i = 1
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--"):
            key = tok[2:]
            if key in flag_bool:
                opsi[key] = True
                i += 1
            else:
                val = argv[i + 1] if i + 1 < len(argv) else ""
                opsi[key] = val
                i += 2
        else:
            opsi["_"].append(tok)
            i += 1
    return cmd, opsi


def _ambil_daftar_resilien(o: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    offline = bool(o.get("offline"))
    tanpa_snap = bool(o.get("tanpa-snapshot"))
    api_url = str(o.get("api-url") or os.environ.get("EMITEN_API_URL", "")).strip()
    api_key = str(o.get("api-key") or os.environ.get("EMITEN_API_KEY", "")).strip() or None
    err_tv = ""

    if not offline:
        try:
            return semua_emiten(), "TradingView (tidak resmi)"
        except Exception as exc:  # noqa: BLE001
            err_tv = str(exc)

    if not offline and api_url:
        try:
            raw = _coba_api_kustom(api_url, api_key, {"cmd": "daftar"})
            if isinstance(raw, dict) and isinstance(raw.get("emiten"), dict):
                return _dari_snapshot_daftar(raw), f"API Emiten Kustom ({api_url})"
            if isinstance(raw, list) and raw:
                return raw, f"API Emiten Kustom ({api_url})"
        except Exception as exc:  # noqa: BLE001
            err_tv = f"{err_tv}; API kustom: {exc}" if err_tv else str(exc)

    if not tanpa_snap:
        snap = muat_snapshot_lokal()
        rows = _dari_snapshot_daftar(snap)
        if rows:
            tgl = (snap.get("diambil") or "")[:10] or "tersimpan"
            if not offline:
                print(
                    f"PERINGATAN: Koneksi TradingView diblokir/tidak terjangkau; beralih otomatis ke Snapshot Lokal Emiten IDX ({len(rows)} emiten, tgl {tgl}).",
                    file=sys.stderr,
                )
            return rows, f"Snapshot Lokal Emiten IDX ({len(rows)} emiten, tgl {tgl}; fallback saat TradingView diblokir)"

    raise RuntimeError(err_tv or "Gagal menghubungi TradingView dan snapshot lokal tidak tersedia.")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:] if argv is None else argv
    perintah, o = _parse_args(args)
    if perintah == "help":
        print("Pemakaian: ambil_emiten.py sektor | daftar [--sektor S] [--industri I] [--cari kata] [--limit N] [--json f.json] | ambil KODE... [--out f.json] [--offline] [--api-url URL]")
        return 0
    try:
        if perintah == "sektor":
            semua, sumber_txt = _ambil_daftar_resilien(o)
            hit: dict[str, int] = {}
            for e in semua:
                s = e.get("sektor") or "-"
                hit[s] = hit.get(s, 0) + 1
            print(f"Total {len(semua)} saham IDX (sumber: {sumber_txt})\n")
            for s, n in sorted(hit.items(), key=lambda kv: kv[1], reverse=True):
                print(f"{n:4d}  {s}")
            return 0

        if perintah == "daftar":
            semua, sumber_txt = _ambil_daftar_resilien(o)
            if o.get("sektor"):
                s_raw = str(o["sektor"]).strip().lower()
                s_target = ALIAS_SEKTOR.get(s_raw, s_raw)
                exact = [e for e in semua if (e.get("sektor") or "").lower() == s_target]
                semua = exact if exact else [e for e in semua if s_target in (e.get("sektor") or "").lower()]
            if o.get("industri"):
                ind = str(o["industri"]).strip().lower()
                semua = [e for e in semua if ind in (e.get("industri") or "").lower()]
            if o.get("cari"):
                k = str(o["cari"]).strip().lower()
                padanan = list(SINONIM.get(k, [])) + [k]
                semua = [
                    e for e in semua
                    if any(
                        w in (str(e.get(f) or "")).lower()
                        for w in padanan
                        for f in ("kode", "nama", "industri", "sektor")
                    )
                ]
            n = int(o.get("limit") or 25)
            print("| No | Kode | Nama | Industri | Kapitalisasi pasar |\n|---:|---|---|---|---:|")
            for i, e in enumerate(semua[:n], 1):
                print(f"| {i} | {e['kode']} | {e['nama']} | {e.get('industri') or '-'} | Rp{_rupiah(e.get('kapitalisasi'))} |")
            print(f"\n{min(n, len(semua))} dari {len(semua)} emiten ditampilkan (urut kapitalisasi pasar). Sumber: {sumber_txt}.")
            if o.get("json"):
                _tulis_json(o["json"], semua)
            return 0

        if perintah == "ambil":
            kode = [str(k).upper().replace("IDX:", "") for k in o["_"] if str(k).strip()]
            if not kode:
                raise ValueError("Sebutkan kode emiten, mis. ambil UNVR ICBP")
            if len(kode) > 15:
                raise ValueError("Maksimal 15 emiten per permintaan.")

            offline = bool(o.get("offline"))
            tanpa_snap = bool(o.get("tanpa-snapshot"))
            api_url = str(o.get("api-url") or os.environ.get("EMITEN_API_URL", "")).strip()
            api_key = str(o.get("api-key") or os.environ.get("EMITEN_API_KEY", "")).strip() or None

            emiten: dict[str, Any] = {}
            sumber_label = "TradingView Scanner API via Python (sumber TIDAK RESMI)"
            diambil_ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            err_tv = ""

            if not offline:
                try:
                    kolom = list(dict.fromkeys([*KOLOM_PROFIL, *KOLOM_RIWAYAT, *KOLOM_TERAKHIR]))
                    r = screener({"columns": kolom, "symbols": [f"IDX:{k}" for k in kode], "range": [0, len(kode)]}, coba=2, timeout=10.0)
                    for x in r["rows"]:
                        nm = x["values"].get("name")
                        if nm:
                            emiten[nm] = {"simbol": x["symbol"], **x["values"]}
                    _simpan_ke_cache(emiten)
                except Exception as exc:  # noqa: BLE001
                    err_tv = str(exc)

            if not emiten and not offline and api_url:
                try:
                    raw = _coba_api_kustom(api_url, api_key, {"cmd": "ambil", "kode": ",".join(kode)})
                    if isinstance(raw, dict):
                        src_em = raw.get("emiten") or raw.get("data") or {}
                        if isinstance(src_em, dict):
                            for k in kode:
                                if k in src_em and isinstance(src_em[k], dict):
                                    emiten[k] = src_em[k]
                        if emiten:
                            sumber_label = str(raw.get("sumber") or f"API Emiten Kustom ({api_url})")
                            diambil_ts = str(raw.get("diambil") or diambil_ts)
                            _simpan_ke_cache(emiten)
                except Exception as exc:  # noqa: BLE001
                    err_tv = f"{err_tv}; API kustom: {exc}" if err_tv else str(exc)

            if not emiten and not tanpa_snap:
                snap = muat_snapshot_lokal()
                snap_map = snap.get("emiten") or {}
                for k in kode:
                    if k in snap_map:
                        emiten[k] = snap_map[k]
                if emiten or offline:
                    tgl = (snap.get("diambil") or "")[:10] or "tersimpan"
                    sumber_label = f"Snapshot Lokal Emiten IDX (fallback saat TradingView diblokir, tgl {tgl}; sumber awal TradingView tidak resmi)"
                    diambil_ts = snap.get("diambil") or diambil_ts
                    if not offline and err_tv:
                        print(
                            f"PERINGATAN: Koneksi TradingView diblokir/tidak terjangkau; beralih otomatis ke Snapshot Lokal Emiten IDX (tgl {tgl}).",
                            file=sys.stderr,
                        )

            if not emiten and err_tv:
                raise RuntimeError(err_tv)

            hilang = [k for k in kode if k not in emiten]
            hasil = {
                "sumber": sumber_label,
                "catatan": "Nilai uang dalam Rupiah penuh. *_fy = tahun buku terakhir yang tersedia; *_fy_h = riwayat tahunan, indeks 0 = terbaru.",
                "diambil": diambil_ts,
                "emiten": emiten,
                "tidak_ditemukan": hilang,
            }
            out = o.get("out") or "emiten.json"
            _tulis_json(out, hasil)
            tamb = f" Tidak ditemukan: {', '.join(hilang)}" if hilang else ""
            print(f"Data {len(emiten)} emiten ditulis ke {out}.{tamb}")
            print(f"Ringkas dengan: python scripts/ringkas_emiten.py {out}")
            return 0

        print("Perintah: sektor | daftar [--sektor S] [--industri I] [--cari kata] [--limit N] | ambil KODE... [--out f.json]")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
