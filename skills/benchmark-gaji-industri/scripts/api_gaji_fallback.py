#!/usr/bin/env python3
"""Konektor API fallback saat datamart lokal tidak menemukan benchmark gaji industri yang cocok.

Urutan pencarian otomatis (tanpa dependensi eksternal, murni stdlib Python):
1. Custom / Corporate Salary Benchmark REST API (--api-url atau env SALARY_API_URL)
2. BPS WebAPI (opsional jika --bps-key atau env BPS_API_KEY tersedia)
3. Proksi Emiten Sejenis IDX via TradingView Scanner API (tanpa API key; hanya menghasilkan
   proksi pendapatan/karyawan, sementara rasio biaya gaji murni tetap ditandai PERLU DATA)

Pemakaian langsung:
    python scripts/api_gaji_fallback.py --industri "klinik gigi" --wilayah "DKI Jakarta" --api-url https://api.contoh.id/gaji
    python scripts/api_gaji_fallback.py --industri "penerbangan" --wilayah "nasional"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

TV_SCANNER_URL = "https://scanner.tradingview.com/indonesia/scan"
TV_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.tradingview.com",
    "Referer": "https://www.tradingview.com/",
    "User-Agent": "corporate-health-check/1.0",
}

SINONIM_TV: dict[str, list[str]] = {
    "penerbangan": ["airlines", "aviation", "aerospace"],
    "maskapai": ["airlines"],
    "perhotelan": ["hotels", "resorts", "hospitality"],
    "hotel": ["hotels", "resorts", "hospitality"],
    "restoran": ["restaurants"],
    "kopi": ["restaurants", "beverages"],
    "telekomunikasi": ["telecommunications", "wireless"],
    "asuransi": ["insurance"],
    "perbankan": ["banks"],
    "rumah sakit": ["hospital", "medical", "health services"],
    "klinik": ["medical", "health services"],
    "pendidikan": ["education"],
    "media": ["media", "broadcasting", "publishing"],
    "semen": ["construction materials", "cement"],
    "pelayaran": ["marine shipping", "shipping"],
    "listrik": ["electric utilities", "power"],
    "energi terbarukan": ["alternative power", "utilities"],
    "otomotif": ["motor vehicles", "auto"],
    "elektronik": ["electronic", "semiconductors"],
    "properti": ["real estate"],
}


def _slug(teks: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (teks or "").strip().lower()).strip("_") or "industri_api"


def _num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("%", "").replace(" ", "")
    if not s or s.lower() in ("-", "--", "n/a", "na", "null", "none"):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _http_request_json(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: float = 10.0,
    coba: int = 2,
) -> Any:
    hdrs = {"Accept": "application/json", "User-Agent": "corporate-health-check/1.0"}
    if headers:
        hdrs.update(headers)
    raw_data = None
    if body is not None:
        raw_data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")

    last_err: Exception | None = None
    for i in range(coba):
        req = urllib.request.Request(url, data=raw_data, headers=hdrs, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, socket.timeout, OSError, json.JSONDecodeError) as exc:
            last_err = exc
            if i + 1 < coba:
                time.sleep(0.5)
    raise RuntimeError(f"Gagal menghubungi {url}: {last_err}")


def _ambil_alias(d: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in d and d[k] is not None and str(d[k]).strip() != "":
            return d[k]
    return None


def _ke_juta(val: float | None, is_rp_penuh: bool = False) -> float | None:
    if val is None:
        return None
    if is_rp_penuh or abs(val) >= 100_000:
        return round(val / 1_000_000.0, 3)
    return round(val, 3)


def normalisasi_payload_api(
    raw: Any,
    industri: str,
    wilayah: str,
    skala_usaha: str,
    tahun: int,
    sumber_label: str,
) -> dict[str, Any] | None:
    """Normalisasi respons JSON dari API eksternal ke skema benchmark datamart."""
    obj: dict[str, Any] | None = None
    if isinstance(raw, dict):
        if raw.get("ok") is False or raw.get("found") is False or raw.get("cocok") is False:
            return None
        for wrapper in ("benchmark", "data", "result"):
            cand = raw.get(wrapper)
            if isinstance(cand, dict):
                obj = cand
                break
            if isinstance(cand, list) and cand and isinstance(cand[0], dict):
                obj = cand[0]
                break
        if obj is None:
            if isinstance(raw.get("results"), list) and raw["results"] and isinstance(raw["results"][0], dict):
                obj = raw["results"][0]
            else:
                obj = raw
    elif isinstance(raw, list) and raw and isinstance(raw[0], dict):
        obj = raw[0]

    if not isinstance(obj, dict):
        return None

    p_min = _num(_ambil_alias(obj, "porsi_gaji_pendapatan_min", "salary_to_revenue_min_pct", "payroll_ratio_min"))
    p_med = _num(_ambil_alias(obj, "porsi_gaji_pendapatan_median", "salary_to_revenue_median_pct", "salary_to_revenue_pct", "payroll_to_revenue_pct", "payroll_ratio_median"))
    p_max = _num(_ambil_alias(obj, "porsi_gaji_pendapatan_max", "salary_to_revenue_max_pct", "payroll_ratio_max"))
    p_gk = _num(_ambil_alias(obj, "porsi_gaji_laba_kotor_median", "salary_to_gross_profit_pct", "payroll_to_gp_pct"))

    g_min_raw = _ambil_alias(obj, "gaji_per_karyawan_bulan_min_jt", "monthly_salary_min_jt", "monthly_salary_min_rp")
    g_med_raw = _ambil_alias(obj, "gaji_per_karyawan_bulan_median_jt", "avg_monthly_salary_jt", "monthly_salary_median_jt", "monthly_salary_rp", "avg_monthly_salary_rp")
    g_max_raw = _ambil_alias(obj, "gaji_per_karyawan_bulan_max_jt", "monthly_salary_max_jt", "monthly_salary_max_rp")

    g_min = _ke_juta(_num(g_min_raw), is_rp_penuh=("monthly_salary_min_rp" in obj and "gaji_per_karyawan_bulan_min_jt" not in obj))
    g_med = _ke_juta(_num(g_med_raw), is_rp_penuh=(("monthly_salary_rp" in obj or "avg_monthly_salary_rp" in obj) and "gaji_per_karyawan_bulan_median_jt" not in obj))
    g_max = _ke_juta(_num(g_max_raw), is_rp_penuh=("monthly_salary_max_rp" in obj and "gaji_per_karyawan_bulan_max_jt" not in obj))

    rev_emp = _ke_juta(_num(_ambil_alias(obj, "pendapatan_per_karyawan_tahun_median_jt", "revenue_per_employee_jt", "revenue_per_employee_rp")))

    # Minimal satu metrik utama harus tersedia agar hasil dianggap valid
    if all(v is None for v in (p_med, g_med, rev_emp)):
        return None

    nama_ind = str(_ambil_alias(obj, "nama_industri", "industry_name", "industry", "industri") or industri).strip()
    kode_ind = _slug(str(_ambil_alias(obj, "kode_industri", "industry_code") or nama_ind))
    kode_wil = _slug(str(_ambil_alias(obj, "kode_wilayah", "region_code", "wilayah", "region") or wilayah or "nasional"))
    sektor = str(_ambil_alias(obj, "sektor", "sector") or "API Eksternal").strip()
    sinonim = str(_ambil_alias(obj, "sinonim", "aliases", "keywords") or f"{industri.lower()},{nama_ind.lower()}").strip()

    depts_norm: list[dict[str, Any]] = []
    raw_depts = obj.get("departemen") or obj.get("departments") or (raw.get("departemen") if isinstance(raw, dict) else None) or []
    if isinstance(raw_depts, list):
        for d in raw_depts:
            if not isinstance(d, dict):
                continue
            kat = str(_ambil_alias(d, "kategori_fungsi", "category", "fungsi") or "").strip().lower()
            if not kat:
                continue
            depts_norm.append({
                "kategori_fungsi": kat,
                "gaji_bulanan_min_jt": _ke_juta(_num(_ambil_alias(d, "gaji_bulanan_min_jt", "min_jt", "min_rp"))),
                "gaji_bulanan_median_jt": _ke_juta(_num(_ambil_alias(d, "gaji_bulanan_median_jt", "median_jt", "median_rp"))),
                "gaji_bulanan_max_jt": _ke_juta(_num(_ambil_alias(d, "gaji_bulanan_max_jt", "max_jt", "max_rp"))),
                "porsi_headcount_median_pct": _num(_ambil_alias(d, "porsi_headcount_median_pct", "headcount_share_pct")),
                "sumber": str(d.get("sumber") or sumber_label),
            })

    return {
        "kode_industri": kode_ind,
        "nama_industri": nama_ind,
        "sektor": sektor,
        "sinonim": sinonim,
        "kode_wilayah": kode_wil,
        "skala_usaha": str(_ambil_alias(obj, "skala_usaha", "company_size", "scale") or skala_usaha or "menengah").strip().lower(),
        "tahun": int(_num(_ambil_alias(obj, "tahun", "year")) or tahun),
        "porsi_gaji_pendapatan_min": p_min,
        "porsi_gaji_pendapatan_median": p_med,
        "porsi_gaji_pendapatan_max": p_max,
        "porsi_gaji_laba_kotor_median": p_gk,
        "gaji_per_karyawan_bulan_min_jt": g_min,
        "gaji_per_karyawan_bulan_median_jt": g_med,
        "gaji_per_karyawan_bulan_max_jt": g_max,
        "pendapatan_per_karyawan_tahun_median_jt": rev_emp,
        "sumber": str(_ambil_alias(obj, "sumber", "source") or sumber_label).strip(),
        "status_verifikasi": str(_ambil_alias(obj, "status_verifikasi", "verification_status") or "api_eksternal").strip(),
        "catatan": str(_ambil_alias(obj, "catatan", "notes", "note") or f"Diperoleh melalui API fallback ({sumber_label}).").strip(),
        "departemen": depts_norm,
    }


def _coba_custom_api(
    api_url: str,
    api_key: str | None,
    industri: str,
    wilayah: str,
    skala_usaha: str,
    tahun: int,
    method: str = "GET",
    timeout: float = 10.0,
) -> tuple[dict[str, Any] | None, str]:
    parsed = urllib.parse.urlparse(api_url)
    host = parsed.netloc or api_url
    headers: dict[str, str] = {}
    header_name = os.environ.get("SALARY_API_HEADER", "Authorization").strip() or "Authorization"
    if api_key:
        headers[header_name] = f"Bearer {api_key}" if header_name.lower() == "authorization" and not api_key.lower().startswith("bearer ") else api_key

    params = {
        "industri": industri,
        "wilayah": wilayah,
        "skala_usaha": skala_usaha,
        "tahun": str(tahun),
    }
    if method.upper() == "POST":
        raw = _http_request_json(api_url, method="POST", headers=headers, body=params, timeout=timeout)
    else:
        sep = "&" if parsed.query else "?"
        full_url = f"{api_url}{sep}{urllib.parse.urlencode(params)}"
        raw = _http_request_json(full_url, method="GET", headers=headers, timeout=timeout)

    norm = normalisasi_payload_api(raw, industri, wilayah, skala_usaha, tahun, f"API Kustom ({host})")
    if not norm:
        return None, f"API Kustom ({host}) merespons, tetapi tidak ditemukan angka benchmark yang cocok."
    return norm, f"API Kustom ({host})"


def _coba_bps_api(
    bps_key: str,
    industri: str,
    wilayah: str,
    skala_usaha: str,
    tahun: int,
    timeout: float = 10.0,
) -> tuple[dict[str, Any] | None, str]:
    """Coba ambil indikator upah/gaji dari BPS WebAPI (membutuhkan BPS_API_KEY)."""
    domain = os.environ.get("BPS_DOMAIN", "0000").strip() or "0000"
    url = f"https://webapi.bps.go.id/v1/api/list/model/indicators/domain/{domain}/key/{bps_key}/"
    payload = _http_request_json(url, method="GET", timeout=timeout)
    data = payload.get("data") if isinstance(payload, dict) else None
    items = data[1] if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list) else []

    q_words = [w for w in re.findall(r"[a-z0-9]+", industri.lower()) if len(w) >= 3]
    cocok_items = []
    for it in items:
        if not isinstance(it, dict):
            continue
        judul = str(it.get("title") or "").lower()
        if any(k in judul for k in ("upah", "gaji", "buruh", "pekerja")) and (not q_words or any(w in judul for w in q_words)):
            val = _num(it.get("value"))
            if val is not None and val > 0:
                cocok_items.append((judul, val, str(it.get("unit") or "")))
    if not cocok_items:
        return None, "BPS WebAPI tidak menemukan indikator upah yang cocok untuk industri ini."

    judul, val, unit = cocok_items[0]
    gaji_jt = _ke_juta(val, is_rp_penuh=("ribu" not in unit.lower() and "juta" not in unit.lower()))
    if "ribu" in unit.lower():
        gaji_jt = round(val / 1000.0, 3)
    return {
        "kode_industri": _slug(industri),
        "nama_industri": industri.strip().title(),
        "sektor": "Statistik BPS",
        "sinonim": industri.lower(),
        "kode_wilayah": _slug(wilayah or "nasional"),
        "skala_usaha": skala_usaha,
        "tahun": tahun,
        "porsi_gaji_pendapatan_min": None,
        "porsi_gaji_pendapatan_median": None,
        "porsi_gaji_pendapatan_max": None,
        "porsi_gaji_laba_kotor_median": None,
        "gaji_per_karyawan_bulan_min_jt": round(gaji_jt * 0.85, 2) if gaji_jt else None,
        "gaji_per_karyawan_bulan_median_jt": gaji_jt,
        "gaji_per_karyawan_bulan_max_jt": round(gaji_jt * 1.25, 2) if gaji_jt else None,
        "pendapatan_per_karyawan_tahun_median_jt": None,
        "sumber": f"BPS WebAPI domain {domain} ({judul})",
        "status_verifikasi": "bps_api",
        "catatan": "Rata-rata upah diambil dari indikator strategis BPS; porsi gaji/pendapatan PERLU DATA.",
        "departemen": [],
    }, f"BPS WebAPI (domain {domain})"


def _coba_tradingview_proksi(
    industri: str,
    wilayah: str,
    skala_usaha: str,
    tahun: int,
    timeout: float = 12.0,
) -> tuple[dict[str, Any] | None, str]:
    """Proksi publik tanpa API key: tarik pendapatan/karyawan emiten sejenis IDX dari TradingView."""
    q = industri.strip().lower()
    kata_kunci = list(SINONIM_TV.get(q, []))
    for k, vals in SINONIM_TV.items():
        if k in q:
            kata_kunci.extend(vals)
    kata_kunci.extend([w for w in re.findall(r"[a-z0-9]+", q) if len(w) >= 3])
    kata_kunci = list(dict.fromkeys(kata_kunci))
    if not kata_kunci:
        return None, "Kata kunci industri terlalu pendek untuk pencarian proksi emiten IDX."

    cols = [
        "name", "description", "sector", "industry",
        "total_revenue_fy", "gross_profit_fy", "oper_income_fy",
        "number_of_employees", "market_cap_basic",
    ]
    body = {
        "columns": cols,
        "filter": [{"left": "type", "operation": "equal", "right": "stock"}],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 1000],
    }
    resp = _http_request_json(TV_SCANNER_URL, method="POST", headers=TV_HEADERS, body=body, timeout=timeout, coba=2)
    rows = resp.get("data") if isinstance(resp, dict) else None
    if not isinstance(rows, list):
        return None, "Respons TradingView tidak memuat daftar emiten."

    peers: list[dict[str, Any]] = []
    rev_per_emp_list: list[float] = []
    for row in rows:
        vals = dict(zip(cols, row.get("d", []))) if isinstance(row, dict) else {}
        hay = f"{vals.get('name', '')} {vals.get('description', '')} {vals.get('sector', '')} {vals.get('industry', '')}".lower()
        if not any(w in hay for w in kata_kunci):
            continue
        rev = _num(vals.get("total_revenue_fy"))
        emp = _num(vals.get("number_of_employees"))
        if rev and emp and emp > 0:
            rpe_jt = (rev / emp) / 1_000_000.0
            rev_per_emp_list.append(rpe_jt)
            peers.append({
                "kode": vals.get("name"),
                "nama": vals.get("description"),
                "industri": vals.get("industry"),
                "karyawan": int(round(emp)),
                "pendapatan_per_karyawan_jt": round(rpe_jt, 1),
            })

    if not rev_per_emp_list:
        return None, f"Tidak ditemukan emiten IDX dengan data jumlah karyawan untuk '{industri}'."

    med_rpe = round(statistics.median(rev_per_emp_list), 1)
    kode_list = ", ".join(p["kode"] for p in peers[:6] if p.get("kode"))
    return {
        "kode_industri": _slug(industri),
        "nama_industri": industri.strip().title(),
        "sektor": peers[0].get("industri") or "Emiten IDX",
        "sinonim": industri.lower(),
        "kode_wilayah": _slug(wilayah or "nasional"),
        "skala_usaha": skala_usaha,
        "tahun": tahun,
        "porsi_gaji_pendapatan_min": None,
        "porsi_gaji_pendapatan_median": None,
        "porsi_gaji_pendapatan_max": None,
        "porsi_gaji_laba_kotor_median": None,
        "gaji_per_karyawan_bulan_min_jt": None,
        "gaji_per_karyawan_bulan_median_jt": None,
        "gaji_per_karyawan_bulan_max_jt": None,
        "pendapatan_per_karyawan_tahun_median_jt": med_rpe,
        "sumber": f"Proksi Emiten IDX TradingView (tidak resmi; {len(peers)} emiten: {kode_list})",
        "status_verifikasi": "proksi_emiten_idx",
        "catatan": (
            "TradingView (sumber tidak resmi) hanya menyediakan jumlah karyawan & pendapatan emiten Tbk, "
            "tidak memuat beban gaji murni. Gunakan API kustom/survei internal atau impor CSV untuk melengkapi rasio gaji."
        ),
        "peer_emiten": peers[:10],
        "departemen": [],
    }, f"Proksi Emiten IDX TradingView ({len(peers)} emiten)"


def cari_dari_api(
    industri: str,
    wilayah: str = "nasional",
    skala_usaha: str = "menengah",
    tahun: int = 2025,
    api_url: str | None = None,
    api_key: str | None = None,
    bps_key: str | None = None,
    offline: bool = False,
    izinkan_proksi_tv: bool = True,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Jalankan fallback berjenjang ke API eksternal ketika datamart lokal tidak menemukan data cocok."""
    jejak: list[dict[str, Any]] = []
    if offline:
        return {
            "cocok": False,
            "sumber_api": "",
            "benchmark": None,
            "departemen": [],
            "layak_simpan_datamart": False,
            "jejak_percobaan": [{"sumber": "offline", "status": "dilewati", "pesan": "Mode --offline aktif; API eksternal tidak dipanggil."}],
            "pesan": "Mode --offline aktif. Tambahkan data industri ke datamart (CSV/Excel/JSON) atau jalankan tanpa --offline.",
        }

    url_eff = (api_url or os.environ.get("SALARY_API_URL", "")).strip()
    key_eff = (api_key or os.environ.get("SALARY_API_KEY", "")).strip() or None
    method_eff = os.environ.get("SALARY_API_METHOD", "GET").strip().upper() or "GET"
    if url_eff.upper().startswith("POST "):
        method_eff = "POST"
        url_eff = url_eff[5:].strip()
    elif url_eff.upper().startswith("GET "):
        method_eff = "GET"
        url_eff = url_eff[4:].strip()

    # Tier 1: Custom / Corporate Salary Benchmark API
    if url_eff:
        try:
            bench, label = _coba_custom_api(url_eff, key_eff, industri, wilayah, skala_usaha, tahun, method=method_eff, timeout=timeout)
            if bench:
                jejak.append({"sumber": label, "status": "ok", "pesan": "Data benchmark gaji ditemukan."})
                return {
                    "cocok": True,
                    "metode": "custom_api",
                    "sumber_api": label,
                    "benchmark": bench,
                    "departemen": bench.get("departemen") or [],
                    "layak_simpan_datamart": True,
                    "jejak_percobaan": jejak,
                    "catatan": bench.get("catatan", ""),
                }
            jejak.append({"sumber": url_eff, "status": "tidak_cocok", "pesan": label})
        except Exception as exc:  # noqa: BLE001
            jejak.append({"sumber": url_eff, "status": "galat", "pesan": str(exc)})
    else:
        jejak.append({"sumber": "Custom Salary API (SALARY_API_URL)", "status": "tidak_dikonfigurasi", "pesan": "Belum diatur (--api-url / env SALARY_API_URL)."})

    # Tier 2: BPS WebAPI (opsional jika ada API key)
    bps_eff = (bps_key or os.environ.get("BPS_API_KEY", "")).strip()
    if bps_eff:
        try:
            bench, label = _coba_bps_api(bps_eff, industri, wilayah, skala_usaha, tahun, timeout=timeout)
            if bench:
                jejak.append({"sumber": label, "status": "ok", "pesan": "Indikator upah BPS ditemukan."})
                return {
                    "cocok": True,
                    "metode": "bps_api",
                    "sumber_api": label,
                    "benchmark": bench,
                    "departemen": [],
                    "layak_simpan_datamart": True,
                    "jejak_percobaan": jejak,
                    "catatan": bench.get("catatan", ""),
                }
            jejak.append({"sumber": "BPS WebAPI", "status": "tidak_cocok", "pesan": label})
        except Exception as exc:  # noqa: BLE001
            jejak.append({"sumber": "BPS WebAPI", "status": "galat", "pesan": str(exc)})
    else:
        jejak.append({"sumber": "BPS WebAPI (BPS_API_KEY)", "status": "tidak_dikonfigurasi", "pesan": "Opsional; set --bps-key / env BPS_API_KEY untuk mengaktifkan."})

    # Tier 3: Proksi Emiten IDX (TradingView Scanner, tanpa API key)
    if izinkan_proksi_tv:
        try:
            bench, label = _coba_tradingview_proksi(industri, wilayah, skala_usaha, tahun, timeout=timeout)
            if bench:
                jejak.append({"sumber": label, "status": "ok_parsial", "pesan": "Proksi pendapatan/karyawan emiten IDX ditemukan (biaya gaji murni tetap PERLU DATA)."})
                return {
                    "cocok": True,
                    "metode": "tradingview_proksi_idx",
                    "sumber_api": label,
                    "benchmark": bench,
                    "departemen": [],
                    "layak_simpan_datamart": False,
                    "jejak_percobaan": jejak,
                    "catatan": bench.get("catatan", ""),
                }
            jejak.append({"sumber": "TradingView IDX Proxy", "status": "tidak_cocok", "pesan": label})
        except Exception as exc:  # noqa: BLE001
            jejak.append({"sumber": "TradingView IDX Proxy", "status": "galat", "pesan": str(exc)})

    return {
        "cocok": False,
        "sumber_api": "",
        "benchmark": None,
        "departemen": [],
        "layak_simpan_datamart": False,
        "jejak_percobaan": jejak,
        "pesan": (
            f"Tidak ditemukan data benchmark biaya gaji yang cocok untuk '{industri}' di datamart maupun API eksternal. "
            "Masukkan data industri via CSV/Excel (datamart_gaji.py impor) atau sambungkan REST API perusahaan (SALARY_API_URL)."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Konektor API fallback benchmark biaya gaji industri")
    ap.add_argument("--industri", required=True)
    ap.add_argument("--wilayah", default="nasional")
    ap.add_argument("--skala", default="menengah")
    ap.add_argument("--tahun", type=int, default=2025)
    ap.add_argument("--api-url", help="URL REST API kustom (atau env SALARY_API_URL)")
    ap.add_argument("--api-key", help="API key kustom (atau env SALARY_API_KEY)")
    ap.add_argument("--bps-key", help="API key BPS WebAPI (atau env BPS_API_KEY)")
    ap.add_argument("--tanpa-proksi-tv", action="store_true", help="Nonaktifkan fallback proksi emiten TradingView")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)

    res = cari_dari_api(
        industri=a.industri,
        wilayah=a.wilayah,
        skala_usaha=a.skala,
        tahun=a.tahun,
        api_url=a.api_url,
        api_key=a.api_key,
        bps_key=a.bps_key,
        offline=a.offline,
        izinkan_proksi_tv=not a.tanpa_proksi_tv,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
