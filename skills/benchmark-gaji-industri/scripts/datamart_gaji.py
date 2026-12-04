#!/usr/bin/env python3
"""Datamart lokal (SQLite) untuk benchmark biaya gaji & SDM industri sejenis.

Skema star-schema ringan tanpa dependensi tambahan (Python stdlib sqlite3):
- dim_industri                   : master industri, sektor, & sinonim pencarian
- dim_wilayah                    : master wilayah, UMP bulanan, & faktor indeks upah
- fact_benchmark_gaji            : benchmark rasio gaji/pendapatan, gaji/laba kotor, gaji/orang/bulan
- fact_benchmark_gaji_departemen : benchmark gaji/orang/bulan & porsi headcount per fungsi departemen
- log_pencarian_api              : jejak audit pencarian datamart & fallback API eksternal

Pemakaian:
    python scripts/datamart_gaji.py init [--db datamart/gaji_industri.db]
    python scripts/datamart_gaji.py daftar [--db ...] [--jenis industri|wilayah|benchmark]
    python scripts/datamart_gaji.py cari --industri "manufaktur garmen" [--wilayah "Jawa Barat"] [--fallback-api] [--simpan-api]
    python scripts/datamart_gaji.py tambah --kode-industri kopi_chain --nama-industri "Kedai Kopi" ...
    python scripts/datamart_gaji.py impor templates/template-datamart-gaji.csv [--db ...]
    python scripts/datamart_gaji.py ekspor --out backup-datamart.json
    python scripts/datamart_gaji.py hapus --id 13
    python scripts/datamart_gaji.py log [--limit 20]
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
SEED_PATH = SKILL_DIR / "references" / "seed-datamart-gaji.json"


def default_db_path() -> Path:
    """Tentukan lokasi bawaan berkas SQLite datamart (env -> root repo/datamart -> lokal skill)."""
    env_db = os.environ.get("CHC_DATAMART_GAJI_DB", "").strip()
    if env_db:
        return Path(env_db)
    repo_root = SKILL_DIR.parent.parent if SKILL_DIR.parent.name == "skills" else SKILL_DIR
    return repo_root / "datamart" / "gaji_industri.db"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dim_industri (
    kode_industri TEXT PRIMARY KEY,
    nama_industri TEXT NOT NULL,
    sektor TEXT DEFAULT '',
    sinonim TEXT DEFAULT '',
    deskripsi TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS dim_wilayah (
    kode_wilayah TEXT PRIMARY KEY,
    nama_wilayah TEXT NOT NULL,
    ump_bulanan_rp REAL DEFAULT 0,
    tahun INTEGER DEFAULT 2025,
    faktor_indeks REAL DEFAULT 1.0
);

CREATE TABLE IF NOT EXISTS fact_benchmark_gaji (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode_industri TEXT NOT NULL,
    kode_wilayah TEXT NOT NULL DEFAULT 'nasional',
    skala_usaha TEXT NOT NULL DEFAULT 'menengah',
    tahun INTEGER NOT NULL DEFAULT 2025,
    porsi_gaji_pendapatan_min REAL,
    porsi_gaji_pendapatan_median REAL,
    porsi_gaji_pendapatan_max REAL,
    porsi_gaji_laba_kotor_median REAL,
    gaji_per_karyawan_bulan_min_jt REAL,
    gaji_per_karyawan_bulan_median_jt REAL,
    gaji_per_karyawan_bulan_max_jt REAL,
    pendapatan_per_karyawan_tahun_median_jt REAL,
    sumber TEXT DEFAULT 'Input manual',
    status_verifikasi TEXT DEFAULT 'terverifikasi_internal',
    catatan TEXT DEFAULT '',
    diperbarui_pada TEXT NOT NULL,
    UNIQUE(kode_industri, kode_wilayah, skala_usaha, tahun),
    FOREIGN KEY (kode_industri) REFERENCES dim_industri(kode_industri),
    FOREIGN KEY (kode_wilayah) REFERENCES dim_wilayah(kode_wilayah)
);

CREATE TABLE IF NOT EXISTS fact_benchmark_gaji_departemen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode_industri TEXT NOT NULL,
    kategori_fungsi TEXT NOT NULL,
    skala_usaha TEXT NOT NULL DEFAULT 'menengah',
    tahun INTEGER NOT NULL DEFAULT 2025,
    gaji_bulanan_min_jt REAL,
    gaji_bulanan_median_jt REAL,
    gaji_bulanan_max_jt REAL,
    porsi_headcount_median_pct REAL,
    sumber TEXT DEFAULT 'Input manual',
    diperbarui_pada TEXT NOT NULL,
    UNIQUE(kode_industri, kategori_fungsi, skala_usaha, tahun),
    FOREIGN KEY (kode_industri) REFERENCES dim_industri(kode_industri)
);

CREATE TABLE IF NOT EXISTS log_pencarian_api (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT NOT NULL,
    query_industri TEXT NOT NULL,
    query_wilayah TEXT DEFAULT '',
    skala_usaha TEXT DEFAULT '',
    hasil_datamart TEXT NOT NULL,
    fallback_api_dipanggil INTEGER DEFAULT 0,
    sumber_api TEXT DEFAULT '',
    status TEXT NOT NULL,
    catatan TEXT DEFAULT ''
);
"""

SKALA_FAKTOR = {
    "kecil": 0.85,
    "menengah": 1.00,
    "besar": 1.20,
    "semua": 1.00,
}

STOPWORDS = {
    "pt", "cv", "ud", "tbk", "industri", "perusahaan", "usaha", "bidang",
    "sektor", "jasa", "dan", "di", "untuk", "yang", "sejenis", "indonesia",
}


def _now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _slug(teks: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (teks or "").strip().lower()).strip("_")
    return s or "industri_kustom"


def _parse_num(v: Any) -> float | None:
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


def _parse_int(v: Any, default: int = 2025) -> int:
    n = _parse_num(v)
    return int(round(n)) if n is not None else default


def _tokens(teks: str) -> set[str]:
    raw = re.findall(r"[a-z0-9]+", (teks or "").lower())
    toks = {t for t in raw if len(t) >= 2 and t not in STOPWORDS}
    return toks or set(raw)


def _koneksi(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_datamart(db_path: Path | None = None, seed: bool = True, paksa_seed: bool = False) -> dict[str, Any]:
    """Inisialisasi SQLite datamart dan isi data acuan awal jika masih kosong."""
    target = Path(db_path) if db_path else default_db_path()
    conn = _koneksi(target)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
        cur_count = conn.execute("SELECT COUNT(*) FROM fact_benchmark_gaji").fetchone()[0]
        seeded = 0
        if seed and (cur_count == 0 or paksa_seed) and SEED_PATH.is_file():
            seeded = muat_seed(conn, SEED_PATH, timpa=paksa_seed)
            conn.commit()
        stats = ringkas_isi(conn)
        return {"db_path": str(target), "seeded_rows": seeded, **stats}
    finally:
        conn.close()


def muat_seed(conn: sqlite3.Connection, seed_file: Path, timpa: bool = False) -> int:
    """Isi tabel dimensi dan fakta dari berkas seed JSON."""
    data = json.loads(seed_file.read_text(encoding="utf-8-sig"))
    now = _now_iso()
    verb = "INSERT OR REPLACE" if timpa else "INSERT OR IGNORE"

    for w in data.get("wilayah", []):
        conn.execute(
            f"{verb} INTO dim_wilayah (kode_wilayah, nama_wilayah, ump_bulanan_rp, tahun, faktor_indeks) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                w["kode_wilayah"],
                w["nama_wilayah"],
                float(w.get("ump_bulanan_rp") or 0),
                int(w.get("tahun") or 2025),
                float(w.get("faktor_indeks") or 1.0),
            ),
        )

    for ind in data.get("industri", []):
        conn.execute(
            f"{verb} INTO dim_industri (kode_industri, nama_industri, sektor, sinonim, deskripsi) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                ind["kode_industri"],
                ind["nama_industri"],
                ind.get("sektor", ""),
                ind.get("sinonim", ""),
                ind.get("deskripsi", ""),
            ),
        )

    n_fact = 0
    for b in data.get("benchmark_gaji", []):
        cur = conn.execute(
            f"{verb} INTO fact_benchmark_gaji ("
            "kode_industri, kode_wilayah, skala_usaha, tahun, "
            "porsi_gaji_pendapatan_min, porsi_gaji_pendapatan_median, porsi_gaji_pendapatan_max, "
            "porsi_gaji_laba_kotor_median, "
            "gaji_per_karyawan_bulan_min_jt, gaji_per_karyawan_bulan_median_jt, gaji_per_karyawan_bulan_max_jt, "
            "pendapatan_per_karyawan_tahun_median_jt, sumber, status_verifikasi, catatan, diperbarui_pada"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                b["kode_industri"],
                b.get("kode_wilayah", "nasional"),
                b.get("skala_usaha", "menengah"),
                int(b.get("tahun") or 2025),
                _parse_num(b.get("porsi_gaji_pendapatan_min")),
                _parse_num(b.get("porsi_gaji_pendapatan_median")),
                _parse_num(b.get("porsi_gaji_pendapatan_max")),
                _parse_num(b.get("porsi_gaji_laba_kotor_median")),
                _parse_num(b.get("gaji_per_karyawan_bulan_min_jt")),
                _parse_num(b.get("gaji_per_karyawan_bulan_median_jt")),
                _parse_num(b.get("gaji_per_karyawan_bulan_max_jt")),
                _parse_num(b.get("pendapatan_per_karyawan_tahun_median_jt")),
                b.get("sumber", "Acuan awal datamart"),
                b.get("status_verifikasi", "acuan_awal"),
                b.get("catatan", ""),
                now,
            ),
        )
        n_fact += cur.rowcount

    for d in data.get("benchmark_departemen", []):
        conn.execute(
            f"{verb} INTO fact_benchmark_gaji_departemen ("
            "kode_industri, kategori_fungsi, skala_usaha, tahun, "
            "gaji_bulanan_min_jt, gaji_bulanan_median_jt, gaji_bulanan_max_jt, "
            "porsi_headcount_median_pct, sumber, diperbarui_pada"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                d["kode_industri"],
                d["kategori_fungsi"],
                d.get("skala_usaha", "menengah"),
                int(d.get("tahun") or 2025),
                _parse_num(d.get("gaji_bulanan_min_jt")),
                _parse_num(d.get("gaji_bulanan_median_jt")),
                _parse_num(d.get("gaji_bulanan_max_jt")),
                _parse_num(d.get("porsi_headcount_median_pct")),
                d.get("sumber", "Acuan awal datamart"),
                now,
            ),
        )
    return n_fact


def ringkas_isi(conn: sqlite3.Connection) -> dict[str, int]:
    return {
        "jumlah_industri": conn.execute("SELECT COUNT(*) FROM dim_industri").fetchone()[0],
        "jumlah_wilayah": conn.execute("SELECT COUNT(*) FROM dim_wilayah").fetchone()[0],
        "jumlah_benchmark": conn.execute("SELECT COUNT(*) FROM fact_benchmark_gaji").fetchone()[0],
        "jumlah_benchmark_departemen": conn.execute("SELECT COUNT(*) FROM fact_benchmark_gaji_departemen").fetchone()[0],
        "jumlah_log": conn.execute("SELECT COUNT(*) FROM log_pencarian_api").fetchone()[0],
    }


def _pastikan_siap(db_path: Path | None) -> Path:
    target = Path(db_path) if db_path else default_db_path()
    if not target.is_file():
        init_datamart(target, seed=True)
    else:
        conn = _koneksi(target)
        try:
            ada = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='fact_benchmark_gaji'"
            ).fetchone()
            if not ada:
                conn.close()
                init_datamart(target, seed=True)
                return target
        finally:
            try:
                conn.close()
            except Exception:
                pass
    return target


def _cocokkan_wilayah(conn: sqlite3.Connection, query_wilayah: str | None) -> dict[str, Any]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM dim_wilayah").fetchall()]
    nasional = next((r for r in rows if r["kode_wilayah"] == "nasional"), {
        "kode_wilayah": "nasional",
        "nama_wilayah": "Nasional (Acuan Rata-rata)",
        "ump_bulanan_rp": 3500000.0,
        "tahun": 2025,
        "faktor_indeks": 1.0,
    })
    if not query_wilayah or not query_wilayah.strip():
        return {**nasional, "cocok_wilayah": True, "disesuaikan_indeks": False}

    q = query_wilayah.strip().lower()
    q_slug = _slug(q)
    for r in rows:
        if r["kode_wilayah"].lower() == q_slug or r["nama_wilayah"].lower() == q:
            return {**r, "cocok_wilayah": True, "disesuaikan_indeks": r["kode_wilayah"] != "nasional"}

    # Alias kota/provinsi umum
    alias_kota = {
        "jakarta": "dki_jakarta", "dki": "dki_jakarta", "jabodetabek": "dki_jakarta",
        "bekasi": "jawa_barat_industri", "karawang": "jawa_barat_industri", "cikarang": "jawa_barat_industri",
        "bogor": "jawa_barat_industri", "depok": "jawa_barat_industri", "bodebek": "jawa_barat_industri",
        "bandung": "jawa_barat_lain", "jawa barat": "jawa_barat_lain", "jabar": "jawa_barat_lain",
        "tangerang": "banten", "cilegon": "banten", "serang": "banten", "banten": "banten",
        "surabaya": "jawa_timur_ring1", "sidoarjo": "jawa_timur_ring1", "gresik": "jawa_timur_ring1",
        "jawa timur": "jawa_timur_ring1", "jatim": "jawa_timur_ring1", "pasuruan": "jawa_timur_ring1",
        "semarang": "jawa_tengah", "solo": "jawa_tengah", "jawa tengah": "jawa_tengah", "jateng": "jawa_tengah",
        "yogya": "diy", "jogja": "diy", "yogyakarta": "diy", "sleman": "diy",
        "denpasar": "bali", "badung": "bali", "bali": "bali",
        "medan": "sumatera_utara", "sumut": "sumatera_utara",
        "balikpapan": "kalimantan_timur", "samarinda": "kalimantan_timur", "kaltim": "kalimantan_timur",
        "makassar": "sulawesi_selatan", "sulsel": "sulawesi_selatan",
    }
    for kata, kode in alias_kota.items():
        if kata in q:
            match = next((r for r in rows if r["kode_wilayah"] == kode), None)
            if match:
                return {**match, "cocok_wilayah": True, "disesuaikan_indeks": True}

    q_toks = _tokens(q)
    best, best_sc = None, 0.0
    for r in rows:
        r_toks = _tokens(r["nama_wilayah"] + " " + r["kode_wilayah"].replace("_", " "))
        inter = len(q_toks & r_toks)
        sc = inter / max(len(q_toks), 1)
        if sc > best_sc:
            best, best_sc = r, sc
    if best and best_sc >= 0.5:
        return {**best, "cocok_wilayah": True, "disesuaikan_indeks": best["kode_wilayah"] != "nasional"}
    return {**nasional, "cocok_wilayah": False, "wilayah_diminta": query_wilayah, "disesuaikan_indeks": False}


def _skor_kecocokan_industri(query: str, ind_row: dict[str, Any]) -> tuple[float, str]:
    q_raw = (query or "").strip().lower()
    if not q_raw:
        return 0.0, ""
    q_slug = _slug(q_raw)
    kode = (ind_row.get("kode_industri") or "").lower()
    nama = (ind_row.get("nama_industri") or "").lower()
    sinonim_list = [s.strip().lower() for s in (ind_row.get("sinonim") or "").split(",") if s.strip()]

    if q_slug == kode or q_raw == kode:
        return 1.0, "kode_persis"
    if q_raw == nama:
        return 0.98, "nama_persis"
    if q_raw in sinonim_list:
        return 0.94, "sinonim_persis"

    # Cek frasa utuh di nama atau sinonim
    q_toks = _tokens(q_raw)
    if not q_toks:
        return 0.0, ""

    for syn in sinonim_list:
        syn_toks = _tokens(syn)
        if syn_toks and syn_toks == q_toks:
            return 0.92, f"sinonim:{syn}"
        if syn and len(syn) >= 4 and (syn in q_raw or q_raw in syn):
            # Pastikan tidak memicu false-positive untuk substring pendek atau query jauh lebih spesifik
            rasio = min(len(syn), len(q_raw)) / max(len(syn), len(q_raw))
            if rasio >= 0.45:
                return round(0.75 + 0.15 * rasio, 3), f"frasa_sinonim:{syn}"

    # Token overlap terhadap gabungan kode + nama + sinonim
    kandidat_toks = _tokens(" ".join([kode.replace("_", " "), nama, *sinonim_list]))
    irisan = q_toks & kandidat_toks
    if not irisan:
        return 0.0, ""

    # Skor berbasis proporsi token query yang cocok (ketat agar industri asing seperti "penerbangan" tidak salah cocok)
    cov_query = len(irisan) / len(q_toks)
    nama_toks = _tokens(nama)
    bonus_nama = 0.08 if (irisan & nama_toks) else 0.0
    skor = min(0.90, round(cov_query * 0.82 + bonus_nama, 3))
    return skor, f"token:{','.join(sorted(irisan))}"


def catat_log(
    db_path: Path,
    query_industri: str,
    query_wilayah: str,
    skala_usaha: str,
    hasil_datamart: str,
    fallback_api_dipanggil: bool,
    sumber_api: str,
    status: str,
    catatan: str = "",
) -> None:
    conn = _koneksi(db_path)
    try:
        conn.execute(
            "INSERT INTO log_pencarian_api ("
            "waktu, query_industri, query_wilayah, skala_usaha, hasil_datamart, "
            "fallback_api_dipanggil, sumber_api, status, catatan"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                _now_iso(),
                query_industri,
                query_wilayah or "",
                skala_usaha or "",
                hasil_datamart,
                1 if fallback_api_dipanggil else 0,
                sumber_api or "",
                status,
                catatan or "",
            ),
        )
        conn.commit()
    finally:
        conn.close()


def cari_benchmark(
    industri: str,
    wilayah: str | None = None,
    skala_usaha: str = "menengah",
    tahun: int | None = None,
    db_path: Path | None = None,
    ambang_cocok: float = 0.55,
    catat_audit: bool = True,
) -> dict[str, Any]:
    """Cari benchmark biaya gaji di Datamart lokal berdasarkan industri, wilayah, skala, dan tahun."""
    target = _pastikan_siap(db_path)
    skala = (skala_usaha or "menengah").strip().lower()
    if skala not in SKALA_FAKTOR:
        skala = "menengah"

    conn = _koneksi(target)
    try:
        wil = _cocokkan_wilayah(conn, wilayah)
        ind_rows = [dict(r) for r in conn.execute("SELECT * FROM dim_industri").fetchall()]
        kandidat: list[tuple[float, str, dict[str, Any]]] = []
        for row in ind_rows:
            sc, metode = _skor_kecocokan_industri(industri, row)
            if sc > 0:
                kandidat.append((sc, metode, row))
        kandidat.sort(key=lambda x: x[0], reverse=True)

        if not kandidat or kandidat[0][0] < ambang_cocok:
            saran = [
                {"kode_industri": r["kode_industri"], "nama_industri": r["nama_industri"], "skor": sc}
                for sc, _, r in kandidat[:3]
            ]
            res = {
                "cocok": False,
                "sumber_pencarian": "datamart",
                "db_path": str(target),
                "query": {"industri": industri, "wilayah": wilayah or "nasional", "skala_usaha": skala, "tahun": tahun},
                "skor_kecocokan": kandidat[0][0] if kandidat else 0.0,
                "ambang_cocok": ambang_cocok,
                "wilayah": wil,
                "benchmark": None,
                "departemen": [],
                "saran_industri": saran,
                "pesan": (
                    f"Industri '{industri}' tidak ditemukan dengan kecocokan memadai di datamart lokal "
                    f"(skor tertinggi {kandidat[0][0] if kandidat else 0.0:.2f} < ambang {ambang_cocok:.2f}). "
                    "Gunakan fallback API eksternal atau tambahkan data industri ke datamart."
                ),
            }
            if catat_audit:
                catat_log(target, industri, wilayah or "", skala, "MISS", False, "", "TIDAK_COCOK", res["pesan"])
            return res

        skor_best, metode_best, ind_best = kandidat[0]
        kode_ind = ind_best["kode_industri"]

        # Ambil baris fact terbaik: prioritas wilayah persis -> nasional, skala persis -> menengah, tahun terbaru/diminta
        facts = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM fact_benchmark_gaji WHERE kode_industri = ? ORDER BY tahun DESC, id DESC",
                (kode_ind,),
            ).fetchall()
        ]
        if not facts:
            res = {
                "cocok": False,
                "sumber_pencarian": "datamart",
                "db_path": str(target),
                "query": {"industri": industri, "wilayah": wilayah or "nasional", "skala_usaha": skala, "tahun": tahun},
                "skor_kecocokan": skor_best,
                "wilayah": wil,
                "benchmark": None,
                "departemen": [],
                "pesan": f"Master industri '{ind_best['nama_industri']}' ada, tetapi belum memiliki angka benchmark gaji.",
            }
            if catat_audit:
                catat_log(target, industri, wilayah or "", skala, "MISS_NO_FACT", False, "", "TIDAK_COCOK", res["pesan"])
            return res

        def _prio(f: dict[str, Any]) -> tuple[int, int, int, int]:
            w_match = 2 if f["kode_wilayah"] == wil["kode_wilayah"] else (1 if f["kode_wilayah"] == "nasional" else 0)
            s_match = 2 if f["skala_usaha"] == skala else (1 if f["skala_usaha"] in ("menengah", "semua") else 0)
            t_match = 2 if (tahun and f["tahun"] == tahun) else 1
            return (w_match, s_match, t_match, f["tahun"])

        facts.sort(key=_prio, reverse=True)
        fact = dict(facts[0])

        # Penyesuaian indeks wilayah & skala bila baris fact bukan wilayah/skala yang sama persis
        faktor_wil = 1.0
        disesuaikan_wilayah = False
        if fact["kode_wilayah"] != wil["kode_wilayah"] and wil.get("faktor_indeks"):
            # Ambil faktor wilayah asal baris fact
            asal = conn.execute(
                "SELECT faktor_indeks FROM dim_wilayah WHERE kode_wilayah = ?", (fact["kode_wilayah"],)
            ).fetchone()
            faktor_asal = float(asal["faktor_indeks"]) if asal and asal["faktor_indeks"] else 1.0
            faktor_wil = float(wil["faktor_indeks"]) / faktor_asal
            disesuaikan_wilayah = abs(faktor_wil - 1.0) > 0.005

        faktor_skala = 1.0
        disesuaikan_skala = False
        if fact["skala_usaha"] != skala:
            faktor_skala = SKALA_FAKTOR.get(skala, 1.0) / SKALA_FAKTOR.get(fact["skala_usaha"], 1.0)
            disesuaikan_skala = abs(faktor_skala - 1.0) > 0.005

        faktor_total = faktor_wil * faktor_skala

        def _adj(v: float | None) -> float | None:
            return round(v * faktor_total, 2) if v is not None else None

        bench = {
            **fact,
            "nama_industri": ind_best["nama_industri"],
            "sektor": ind_best["sektor"],
            "deskripsi_industri": ind_best["deskripsi"],
            "wilayah_acuan_basis": fact["kode_wilayah"],
            "wilayah_diterapkan": wil["kode_wilayah"],
            "nama_wilayah_diterapkan": wil["nama_wilayah"],
            "skala_basis": fact["skala_usaha"],
            "skala_diterapkan": skala,
            "faktor_penyesuaian_wilayah": round(faktor_wil, 3),
            "faktor_penyesuaian_skala": round(faktor_skala, 3),
            "disesuaikan_wilayah": disesuaikan_wilayah,
            "disesuaikan_skala": disesuaikan_skala,
            "gaji_per_karyawan_bulan_min_jt_adj": _adj(fact.get("gaji_per_karyawan_bulan_min_jt")),
            "gaji_per_karyawan_bulan_median_jt_adj": _adj(fact.get("gaji_per_karyawan_bulan_median_jt")),
            "gaji_per_karyawan_bulan_max_jt_adj": _adj(fact.get("gaji_per_karyawan_bulan_max_jt")),
        }

        dept_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM fact_benchmark_gaji_departemen WHERE kode_industri = ? ORDER BY tahun DESC, kategori_fungsi ASC",
                (kode_ind,),
            ).fetchall()
        ]
        # Ambil satu per kategori_fungsi (tahun terbaru)
        seen_kat: set[str] = set()
        depts_out: list[dict[str, Any]] = []
        for d in dept_rows:
            kat = d["kategori_fungsi"]
            if kat in seen_kat:
                continue
            seen_kat.add(kat)
            depts_out.append({
                **d,
                "gaji_bulanan_min_jt_adj": _adj(d.get("gaji_bulanan_min_jt")),
                "gaji_bulanan_median_jt_adj": _adj(d.get("gaji_bulanan_median_jt")),
                "gaji_bulanan_max_jt_adj": _adj(d.get("gaji_bulanan_max_jt")),
            })

        res = {
            "cocok": True,
            "sumber_pencarian": "datamart",
            "metode_cocok": metode_best,
            "skor_kecocokan": skor_best,
            "ambang_cocok": ambang_cocok,
            "db_path": str(target),
            "query": {"industri": industri, "wilayah": wilayah or "nasional", "skala_usaha": skala, "tahun": tahun},
            "industri": ind_best,
            "wilayah": wil,
            "benchmark": bench,
            "departemen": depts_out,
        }
        if catat_audit:
            catat_log(target, industri, wilayah or "", skala, "HIT", False, "", "COCOK", f"Cocok ke {kode_ind} ({metode_best}, skor {skor_best})")
        return res
    finally:
        conn.close()


def upsert_benchmark(record: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    """Tambah atau perbarui satu baris benchmark gaji (beserta dimensi industri/wilayah jika baru)."""
    target = _pastikan_siap(db_path)
    nama_ind = str(record.get("nama_industri") or record.get("industri") or "").strip()
    kode_ind = _slug(str(record.get("kode_industri") or nama_ind))
    if not nama_ind:
        nama_ind = kode_ind.replace("_", " ").title()
    kode_wil = _slug(str(record.get("kode_wilayah") or record.get("wilayah") or "nasional"))
    nama_wil = str(record.get("nama_wilayah") or kode_wil.replace("_", " ").title()).strip()
    skala = str(record.get("skala_usaha") or "menengah").strip().lower()
    if skala not in SKALA_FAKTOR:
        skala = "menengah"
    tahun = _parse_int(record.get("tahun"), 2025)
    now = _now_iso()

    conn = _koneksi(target)
    try:
        # Pastikan dim_industri ada
        ada_ind = conn.execute("SELECT kode_industri, sinonim FROM dim_industri WHERE kode_industri = ?", (kode_ind,)).fetchone()
        sinonim_baru = str(record.get("sinonim") or "").strip()
        if not ada_ind:
            conn.execute(
                "INSERT INTO dim_industri (kode_industri, nama_industri, sektor, sinonim, deskripsi) VALUES (?, ?, ?, ?, ?)",
                (
                    kode_ind,
                    nama_ind,
                    str(record.get("sektor") or "Lainnya").strip(),
                    sinonim_baru or nama_ind.lower(),
                    str(record.get("deskripsi") or record.get("catatan") or "").strip(),
                ),
            )
        elif sinonim_baru:
            gabung = ",".join(dict.fromkeys(
                s.strip() for s in f"{ada_ind['sinonim']},{sinonim_baru}".split(",") if s.strip()
            ))
            conn.execute("UPDATE dim_industri SET sinonim = ? WHERE kode_industri = ?", (gabung, kode_ind))

        # Pastikan dim_wilayah ada
        ada_wil = conn.execute("SELECT kode_wilayah FROM dim_wilayah WHERE kode_wilayah = ?", (kode_wil,)).fetchone()
        if not ada_wil:
            conn.execute(
                "INSERT INTO dim_wilayah (kode_wilayah, nama_wilayah, ump_bulanan_rp, tahun, faktor_indeks) VALUES (?, ?, ?, ?, ?)",
                (
                    kode_wil,
                    nama_wil,
                    float(_parse_num(record.get("ump_bulanan_rp")) or 3500000.0),
                    tahun,
                    float(_parse_num(record.get("faktor_indeks")) or 1.0),
                ),
            )

        conn.execute(
            "INSERT INTO fact_benchmark_gaji ("
            "kode_industri, kode_wilayah, skala_usaha, tahun, "
            "porsi_gaji_pendapatan_min, porsi_gaji_pendapatan_median, porsi_gaji_pendapatan_max, "
            "porsi_gaji_laba_kotor_median, "
            "gaji_per_karyawan_bulan_min_jt, gaji_per_karyawan_bulan_median_jt, gaji_per_karyawan_bulan_max_jt, "
            "pendapatan_per_karyawan_tahun_median_jt, sumber, status_verifikasi, catatan, diperbarui_pada"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(kode_industri, kode_wilayah, skala_usaha, tahun) DO UPDATE SET "
            "porsi_gaji_pendapatan_min=excluded.porsi_gaji_pendapatan_min, "
            "porsi_gaji_pendapatan_median=excluded.porsi_gaji_pendapatan_median, "
            "porsi_gaji_pendapatan_max=excluded.porsi_gaji_pendapatan_max, "
            "porsi_gaji_laba_kotor_median=excluded.porsi_gaji_laba_kotor_median, "
            "gaji_per_karyawan_bulan_min_jt=excluded.gaji_per_karyawan_bulan_min_jt, "
            "gaji_per_karyawan_bulan_median_jt=excluded.gaji_per_karyawan_bulan_median_jt, "
            "gaji_per_karyawan_bulan_max_jt=excluded.gaji_per_karyawan_bulan_max_jt, "
            "pendapatan_per_karyawan_tahun_median_jt=excluded.pendapatan_per_karyawan_tahun_median_jt, "
            "sumber=excluded.sumber, status_verifikasi=excluded.status_verifikasi, "
            "catatan=excluded.catatan, diperbarui_pada=excluded.diperbarui_pada",
            (
                kode_ind,
                kode_wil,
                skala,
                tahun,
                _parse_num(record.get("porsi_gaji_pendapatan_min")),
                _parse_num(record.get("porsi_gaji_pendapatan_median")),
                _parse_num(record.get("porsi_gaji_pendapatan_max")),
                _parse_num(record.get("porsi_gaji_laba_kotor_median")),
                _parse_num(record.get("gaji_per_karyawan_bulan_min_jt")),
                _parse_num(record.get("gaji_per_karyawan_bulan_median_jt")),
                _parse_num(record.get("gaji_per_karyawan_bulan_max_jt")),
                _parse_num(record.get("pendapatan_per_karyawan_tahun_median_jt")),
                str(record.get("sumber") or "Input pengguna").strip(),
                str(record.get("status_verifikasi") or "terverifikasi_internal").strip(),
                str(record.get("catatan") or "").strip(),
                now,
            ),
        )

        # Opsional simpan benchmark per departemen jika disertakan
        n_dept = 0
        for d in record.get("departemen") or []:
            if not isinstance(d, dict) or not d.get("kategori_fungsi"):
                continue
            conn.execute(
                "INSERT INTO fact_benchmark_gaji_departemen ("
                "kode_industri, kategori_fungsi, skala_usaha, tahun, "
                "gaji_bulanan_min_jt, gaji_bulanan_median_jt, gaji_bulanan_max_jt, "
                "porsi_headcount_median_pct, sumber, diperbarui_pada"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(kode_industri, kategori_fungsi, skala_usaha, tahun) DO UPDATE SET "
                "gaji_bulanan_min_jt=excluded.gaji_bulanan_min_jt, "
                "gaji_bulanan_median_jt=excluded.gaji_bulanan_median_jt, "
                "gaji_bulanan_max_jt=excluded.gaji_bulanan_max_jt, "
                "porsi_headcount_median_pct=excluded.porsi_headcount_median_pct, "
                "sumber=excluded.sumber, diperbarui_pada=excluded.diperbarui_pada",
                (
                    kode_ind,
                    str(d["kategori_fungsi"]).strip().lower(),
                    skala,
                    tahun,
                    _parse_num(d.get("gaji_bulanan_min_jt")),
                    _parse_num(d.get("gaji_bulanan_median_jt")),
                    _parse_num(d.get("gaji_bulanan_max_jt")),
                    _parse_num(d.get("porsi_headcount_median_pct")),
                    str(d.get("sumber") or record.get("sumber") or "Input pengguna").strip(),
                    now,
                ),
            )
            n_dept += 1

        conn.commit()
        row = conn.execute(
            "SELECT * FROM fact_benchmark_gaji WHERE kode_industri=? AND kode_wilayah=? AND skala_usaha=? AND tahun=?",
            (kode_ind, kode_wil, skala, tahun),
        ).fetchone()
        return {
            "ok": True,
            "id": row["id"] if row else None,
            "kode_industri": kode_ind,
            "nama_industri": nama_ind,
            "kode_wilayah": kode_wil,
            "skala_usaha": skala,
            "tahun": tahun,
            "departemen_tersimpan": n_dept,
        }
    finally:
        conn.close()


def impor_berkas(path: Path, db_path: Path | None = None) -> dict[str, Any]:
    """Impor massal benchmark gaji ke datamart dari CSV, TSV, JSON, atau Excel (.xlsx)."""
    if not path.exists():
        raise FileNotFoundError(f"Berkas impor tidak ditemukan: {path}")
    target = _pastikan_siap(db_path)
    ext = path.suffix.lower()
    records: list[dict[str, Any]] = []

    if ext == ".json":
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(raw, list):
            records = [r for r in raw if isinstance(r, dict)]
        elif isinstance(raw, dict):
            if isinstance(raw.get("benchmark_gaji"), list):
                ind_map = {i["kode_industri"]: i for i in raw.get("industri", []) if isinstance(i, dict) and i.get("kode_industri")}
                for b in raw["benchmark_gaji"]:
                    if isinstance(b, dict):
                        meta = ind_map.get(b.get("kode_industri"), {})
                        records.append({**meta, **b})
            elif isinstance(raw.get("records"), list):
                records = [r for r in raw["records"] if isinstance(r, dict)]
            else:
                records = [raw]
    elif ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError as exc:
            raise RuntimeError("Impor Excel membutuhkan paket openpyxl.") from exc
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            raise ValueError("Lembar Excel kosong.")
        headers = [str(c or "").strip().lower() for c in rows[0]]
        for r in rows[1:]:
            if not any(v is not None and str(v).strip() for v in r):
                continue
            records.append({headers[i]: r[i] for i in range(min(len(headers), len(r))) if headers[i]})
    else:
        teks = path.read_text(encoding="utf-8-sig")
        sample = "\n".join(teks.splitlines()[:5])
        delim = "\t" if ext == ".tsv" else (";" if sample.count(";") > sample.count(",") else ",")
        reader = csv.DictReader(teks.splitlines(), delimiter=delim)
        for row in reader:
            cleaned = {(k or "").strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
            if any(cleaned.values()):
                records.append(cleaned)

    if not records:
        raise ValueError("Tidak ada baris data yang terbaca dari berkas impor.")

    tersimpan: list[dict[str, Any]] = []
    for rec in records:
        if not (rec.get("kode_industri") or rec.get("nama_industri") or rec.get("industri")):
            continue
        tersimpan.append(upsert_benchmark(rec, db_path=target))

    return {
        "ok": True,
        "berkas": path.name,
        "db_path": str(target),
        "jumlah_diimpor": len(tersimpan),
        "rincian": tersimpan,
    }


def daftar_datamart(jenis: str = "benchmark", db_path: Path | None = None, cari: str | None = None) -> dict[str, Any]:
    """Ambil daftar isi datamart (industri, wilayah, benchmark, atau log)."""
    target = _pastikan_siap(db_path)
    conn = _koneksi(target)
    try:
        stats = ringkas_isi(conn)
        q = (cari or "").strip().lower()
        if jenis == "industri":
            rows = [dict(r) for r in conn.execute("SELECT * FROM dim_industri ORDER BY nama_industri").fetchall()]
            if q:
                rows = [r for r in rows if q in (r["kode_industri"] + " " + r["nama_industri"] + " " + r["sinonim"] + " " + r["sektor"]).lower()]
        elif jenis == "wilayah":
            rows = [dict(r) for r in conn.execute("SELECT * FROM dim_wilayah ORDER BY faktor_indeks DESC, nama_wilayah").fetchall()]
            if q:
                rows = [r for r in rows if q in (r["kode_wilayah"] + " " + r["nama_wilayah"]).lower()]
        elif jenis == "log":
            rows = [dict(r) for r in conn.execute("SELECT * FROM log_pencarian_api ORDER BY id DESC LIMIT 50").fetchall()]
        else:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT f.*, i.nama_industri, i.sektor, i.sinonim, w.nama_wilayah, w.faktor_indeks "
                    "FROM fact_benchmark_gaji f "
                    "JOIN dim_industri i ON f.kode_industri = i.kode_industri "
                    "LEFT JOIN dim_wilayah w ON f.kode_wilayah = w.kode_wilayah "
                    "ORDER BY i.nama_industri, f.tahun DESC, f.id DESC"
                ).fetchall()
            ]
            if q:
                rows = [
                    r for r in rows
                    if q in (r["kode_industri"] + " " + r["nama_industri"] + " " + (r["sinonim"] or "") + " " + (r["sektor"] or "") + " " + (r["nama_wilayah"] or "")).lower()
                ]
        return {"ok": True, "db_path": str(target), "jenis": jenis, "ringkasan": stats, "jumlah": len(rows), "data": rows}
    finally:
        conn.close()


def hapus_benchmark(record_id: int, db_path: Path | None = None) -> dict[str, Any]:
    target = _pastikan_siap(db_path)
    conn = _koneksi(target)
    try:
        cur = conn.execute("DELETE FROM fact_benchmark_gaji WHERE id = ?", (int(record_id),))
        conn.commit()
        return {"ok": cur.rowcount > 0, "id": int(record_id), "terhapus": cur.rowcount}
    finally:
        conn.close()


def ekspor_datamart(out_path: Path, db_path: Path | None = None) -> dict[str, Any]:
    """Ekspor isi datamart ke berkas JSON atau CSV."""
    target = _pastikan_siap(db_path)
    conn = _koneksi(target)
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.suffix.lower() == ".csv":
            rows = daftar_datamart("benchmark", db_path=target)["data"]
            cols = [
                "kode_industri", "nama_industri", "sektor", "sinonim", "kode_wilayah", "skala_usaha", "tahun",
                "porsi_gaji_pendapatan_min", "porsi_gaji_pendapatan_median", "porsi_gaji_pendapatan_max",
                "porsi_gaji_laba_kotor_median",
                "gaji_per_karyawan_bulan_min_jt", "gaji_per_karyawan_bulan_median_jt", "gaji_per_karyawan_bulan_max_jt",
                "pendapatan_per_karyawan_tahun_median_jt", "sumber", "status_verifikasi", "catatan",
            ]
            def _aman_csv(v: Any) -> Any:
                # Cegah formula injection: teks yang diawali = + - @ akan dieksekusi Excel saat CSV dibuka.
                if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
                    return "'" + v
                return v

            with out_path.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
                w.writeheader()
                w.writerows({k: _aman_csv(v) for k, v in r.items()} for r in rows)
            return {"ok": True, "out": str(out_path), "format": "csv", "jumlah": len(rows)}

        payload = {
            "diekspor_pada": _now_iso(),
            "db_path": str(target),
            "wilayah": [dict(r) for r in conn.execute("SELECT * FROM dim_wilayah").fetchall()],
            "industri": [dict(r) for r in conn.execute("SELECT * FROM dim_industri").fetchall()],
            "benchmark_gaji": [dict(r) for r in conn.execute("SELECT * FROM fact_benchmark_gaji").fetchall()],
            "benchmark_departemen": [dict(r) for r in conn.execute("SELECT * FROM fact_benchmark_gaji_departemen").fetchall()],
        }
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "out": str(out_path), "format": "json", "jumlah": len(payload["benchmark_gaji"])}
    finally:
        conn.close()


def cari_dengan_fallback(
    industri: str,
    wilayah: str | None = None,
    skala_usaha: str = "menengah",
    tahun: int | None = None,
    db_path: Path | None = None,
    ambang_cocok: float = 0.55,
    fallback_api: bool = True,
    paksa_api: bool = False,
    api_url: str | None = None,
    api_key: str | None = None,
    bps_key: str | None = None,
    offline: bool = False,
    simpan_api: bool = True,
) -> dict[str, Any]:
    """Cari di datamart terlebih dulu; jika tidak cocok (atau paksa_api), panggil API fallback."""
    target = _pastikan_siap(db_path)
    hasil_dm = cari_benchmark(
        industri=industri,
        wilayah=wilayah,
        skala_usaha=skala_usaha,
        tahun=tahun,
        db_path=target,
        ambang_cocok=ambang_cocok,
        catat_audit=not paksa_api,
    )
    if hasil_dm["cocok"] and not paksa_api:
        return hasil_dm

    if not fallback_api and not paksa_api:
        return hasil_dm

    # Muat modul API fallback dari folder scripts yang sama
    script_dir = Path(__file__).resolve().parent
    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))
    import api_gaji_fallback  # noqa: E402

    api_res = api_gaji_fallback.cari_dari_api(
        industri=industri,
        wilayah=wilayah or "nasional",
        skala_usaha=skala_usaha,
        tahun=tahun or 2025,
        api_url=api_url,
        api_key=api_key,
        bps_key=bps_key,
        offline=offline,
    )

    if api_res.get("cocok") and api_res.get("benchmark"):
        bench_api = dict(api_res["benchmark"])
        tersimpan_info = None
        if simpan_api and api_res.get("layak_simpan_datamart", True):
            tersimpan_info = upsert_benchmark(bench_api, db_path=target)
            # Baca ulang agar memiliki struktur lengkap + penyesuaian wilayah/skala yang konsisten
            re_dm = cari_benchmark(
                industri=tersimpan_info["kode_industri"],
                wilayah=wilayah,
                skala_usaha=skala_usaha,
                tahun=tersimpan_info["tahun"],
                db_path=target,
                ambang_cocok=0.5,
                catat_audit=False,
            )
            if re_dm.get("cocok"):
                re_dm["sumber_pencarian"] = "api_fallback_tersimpan"
                re_dm["api_fallback"] = {
                    "dipanggil": True,
                    "sumber_api": api_res.get("sumber_api", ""),
                    "disimpan_ke_datamart": True,
                    "jejak_percobaan": api_res.get("jejak_percobaan", []),
                    "catatan_api": api_res.get("catatan", ""),
                }
                catat_log(
                    target, industri, wilayah or "", skala_usaha, "MISS", True,
                    api_res.get("sumber_api", ""), "API_COCOK_TERSIMPAN",
                    f"Diambil dari {api_res.get('sumber_api', '')} dan disimpan sebagai {tersimpan_info['kode_industri']}",
                )
                return re_dm

        # Jika tidak disimpan ke datamart (mis. simpan_api=False atau proksi parsial)
        wil_info = hasil_dm.get("wilayah") or {"kode_wilayah": wilayah or "nasional", "nama_wilayah": wilayah or "Nasional", "faktor_indeks": 1.0}
        bench_api.setdefault("gaji_per_karyawan_bulan_min_jt_adj", bench_api.get("gaji_per_karyawan_bulan_min_jt"))
        bench_api.setdefault("gaji_per_karyawan_bulan_median_jt_adj", bench_api.get("gaji_per_karyawan_bulan_median_jt"))
        bench_api.setdefault("gaji_per_karyawan_bulan_max_jt_adj", bench_api.get("gaji_per_karyawan_bulan_max_jt"))
        bench_api.setdefault("nama_wilayah_diterapkan", wil_info.get("nama_wilayah", wilayah or "Nasional"))
        bench_api.setdefault("disesuaikan_wilayah", False)
        bench_api.setdefault("disesuaikan_skala", False)
        catat_log(
            target, industri, wilayah or "", skala_usaha, "MISS", True,
            api_res.get("sumber_api", ""), "API_COCOK",
            api_res.get("catatan", ""),
        )
        return {
            "cocok": True,
            "sumber_pencarian": "api_fallback",
            "metode_cocok": api_res.get("metode", "api_eksternal"),
            "skor_kecocokan": 1.0,
            "ambang_cocok": ambang_cocok,
            "db_path": str(target),
            "query": hasil_dm["query"],
            "wilayah": wil_info,
            "benchmark": bench_api,
            "departemen": api_res.get("departemen") or [],
            "api_fallback": {
                "dipanggil": True,
                "sumber_api": api_res.get("sumber_api", ""),
                "disimpan_ke_datamart": False,
                "jejak_percobaan": api_res.get("jejak_percobaan", []),
                "catatan_api": api_res.get("catatan", ""),
            },
        }

    # Datamart dan API sama-sama tidak menemukan data yang cocok -> PERLU_DATA
    catat_log(
        target, industri, wilayah or "", skala_usaha, "MISS", True,
        "; ".join(j.get("sumber", "") for j in api_res.get("jejak_percobaan", [])),
        "PERLU_DATA",
        api_res.get("pesan", "Tidak ditemukan data cocok di datamart maupun API"),
    )
    hasil_dm["api_fallback"] = {
        "dipanggil": True,
        "sumber_api": "",
        "disimpan_ke_datamart": False,
        "jejak_percobaan": api_res.get("jejak_percobaan", []),
        "pesan_api": api_res.get("pesan", ""),
    }
    hasil_dm["status"] = "PERLU_DATA"
    return hasil_dm


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Pengelola Datamart Benchmark Biaya Gaji Industri (SQLite)")
    ap.add_argument("--db", type=Path, help="Lokasi file SQLite datamart (default: datamart/gaji_industri.db)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Inisialisasi dan isi acuan awal datamart")
    p_init.add_argument("--paksa", action="store_true", help="Timpa ulang baris acuan awal dari seed JSON")

    p_daf = sub.add_parser("daftar", help="Tampilkan isi datamart")
    p_daf.add_argument("--jenis", choices=["benchmark", "industri", "wilayah", "log"], default="benchmark")
    p_daf.add_argument("--cari", help="Filter kata kunci")

    p_cari = sub.add_parser("cari", help="Cari benchmark industri (dengan opsi API fallback jika tidak cocok)")
    p_cari.add_argument("--industri", required=True, help="Nama/kode industri yang dicari")
    p_cari.add_argument("--wilayah", default="nasional", help="Wilayah operasional (mis. DKI Jakarta, Jawa Barat, Surabaya)")
    p_cari.add_argument("--skala", default="menengah", choices=["kecil", "menengah", "besar", "semua"])
    p_cari.add_argument("--tahun", type=int)
    p_cari.add_argument("--ambang-cocok", type=float, default=0.55)
    p_cari.add_argument("--fallback-api", action="store_true", help="Panggil API eksternal jika datamart tidak cocok")
    p_cari.add_argument("--paksa-api", action="store_true", help="Langsung tarik dari API eksternal")
    p_cari.add_argument("--api-url", help="URL REST API eksternal kustom (atau env SALARY_API_URL)")
    p_cari.add_argument("--api-key", help="API key kustom (atau env SALARY_API_KEY)")
    p_cari.add_argument("--bps-key", help="API key BPS WebAPI (atau env BPS_API_KEY)")
    p_cari.add_argument("--offline", action="store_true", help="Jangan panggil API eksternal")
    p_cari.add_argument("--tanpa-simpan-api", action="store_true", help="Jangan simpan otomatis hasil API ke datamart")

    p_tmb = sub.add_parser("tambah", help="Tambah atau perbarui satu baris benchmark gaji")
    p_tmb.add_argument("--kode-industri", required=True)
    p_tmb.add_argument("--nama-industri", required=True)
    p_tmb.add_argument("--sektor", default="Lainnya")
    p_tmb.add_argument("--sinonim", default="")
    p_tmb.add_argument("--wilayah", default="nasional")
    p_tmb.add_argument("--skala", default="menengah", choices=["kecil", "menengah", "besar", "semua"])
    p_tmb.add_argument("--tahun", type=int, default=2025)
    p_tmb.add_argument("--porsi-min", type=float)
    p_tmb.add_argument("--porsi-median", type=float, required=True)
    p_tmb.add_argument("--porsi-max", type=float)
    p_tmb.add_argument("--porsi-laba-kotor", type=float)
    p_tmb.add_argument("--gaji-min-jt", type=float)
    p_tmb.add_argument("--gaji-median-jt", type=float, required=True)
    p_tmb.add_argument("--gaji-max-jt", type=float)
    p_tmb.add_argument("--pendapatan-per-orang-jt", type=float)
    p_tmb.add_argument("--sumber", default="Input CLI")
    p_tmb.add_argument("--status-verifikasi", default="terverifikasi_internal")
    p_tmb.add_argument("--catatan", default="")

    p_imp = sub.add_parser("impor", help="Impor massal benchmark dari CSV/Excel/JSON")
    p_imp.add_argument("berkas", type=Path)

    p_eks = sub.add_parser("ekspor", help="Ekspor datamart ke JSON atau CSV")
    p_eks.add_argument("--out", type=Path, required=True)

    p_hps = sub.add_parser("hapus", help="Hapus baris benchmark berdasarkan ID")
    p_hps.add_argument("--id", type=int, required=True)

    sub.add_parser("log", help="Tampilkan riwayat pencarian datamart & API fallback")

    a = ap.parse_args(argv)
    try:
        if a.cmd == "init":
            res = init_datamart(a.db, seed=True, paksa_seed=a.paksa)
        elif a.cmd == "daftar":
            res = daftar_datamart(a.jenis, db_path=a.db, cari=a.cari)
        elif a.cmd == "cari":
            res = cari_dengan_fallback(
                industri=a.industri,
                wilayah=a.wilayah,
                skala_usaha=a.skala,
                tahun=a.tahun,
                db_path=a.db,
                ambang_cocok=a.ambang_cocok,
                fallback_api=a.fallback_api,
                paksa_api=a.paksa_api,
                api_url=a.api_url,
                api_key=a.api_key,
                bps_key=a.bps_key,
                offline=a.offline,
                simpan_api=not a.tanpa_simpan_api,
            )
        elif a.cmd == "tambah":
            res = upsert_benchmark({
                "kode_industri": a.kode_industri,
                "nama_industri": a.nama_industri,
                "sektor": a.sektor,
                "sinonim": a.sinonim,
                "kode_wilayah": a.wilayah,
                "skala_usaha": a.skala,
                "tahun": a.tahun,
                "porsi_gaji_pendapatan_min": a.porsi_min,
                "porsi_gaji_pendapatan_median": a.porsi_median,
                "porsi_gaji_pendapatan_max": a.porsi_max,
                "porsi_gaji_laba_kotor_median": a.porsi_laba_kotor,
                "gaji_per_karyawan_bulan_min_jt": a.gaji_min_jt,
                "gaji_per_karyawan_bulan_median_jt": a.gaji_median_jt,
                "gaji_per_karyawan_bulan_max_jt": a.gaji_max_jt,
                "pendapatan_per_karyawan_tahun_median_jt": a.pendapatan_per_orang_jt,
                "sumber": a.sumber,
                "status_verifikasi": a.status_verifikasi,
                "catatan": a.catatan,
            }, db_path=a.db)
        elif a.cmd == "impor":
            res = impor_berkas(a.berkas, db_path=a.db)
        elif a.cmd == "ekspor":
            res = ekspor_datamart(a.out, db_path=a.db)
        elif a.cmd == "hapus":
            res = hapus_benchmark(a.id, db_path=a.db)
        elif a.cmd == "log":
            res = daftar_datamart("log", db_path=a.db)
        else:
            return 1
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
