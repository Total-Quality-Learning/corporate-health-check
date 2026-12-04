#!/usr/bin/env python3
"""Datamart global (SQLite) untuk indikator makro, komoditas, BBM, dan jalur pelayaran dari World Monitor.

Pola star schema ringan, sama dengan datamart gaji (stdlib sqlite3, tanpa dependensi tambahan):
- dim_indikator          : master indikator, satuan, sumber asli, masa berlaku (TTL), saluran dampak
- fact_indikator_global  : nilai per indikator, negara, dan periode (histori tidak ditimpa)
- log_pengambilan        : jejak setiap panggilan World Monitor, sekaligus penjaga kuota harian

Datamart ini sengaja TERPISAH dari cache emiten (datamart/emiten_cache.json) karena butir datanya berbeda
(negara/komoditas/tanggal, bukan kode saham). Penghubungnya adalah kode saluran dampak dan kode industri.
Isi datamart bersifat lokal per pengguna (folder datamart/ ada di .gitignore) dan tidak boleh disebar,
karena data World Monitor berlisensi akun pribadi.

Pemakaian:
    python scripts/datamart_global.py init
    python scripts/datamart_global.py daftar [--negara ID]
    python scripts/datamart_global.py log [--limit 20]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
PETA_PATH = SKILL_DIR / "references" / "peta-indikator.json"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dim_indikator (
    kode_indikator TEXT PRIMARY KEY,
    nama_indikator TEXT NOT NULL,
    satuan TEXT NOT NULL,
    sumber_asli TEXT NOT NULL,
    ttl_jam INTEGER NOT NULL,
    saluran TEXT NOT NULL,
    panggilan TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_indikator_global (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode_indikator TEXT NOT NULL,
    kode_negara TEXT NOT NULL DEFAULT 'GLOBAL',
    periode TEXT NOT NULL,
    nilai REAL,
    nilai_teks TEXT,
    perubahan_pct REAL,
    basi INTEGER NOT NULL DEFAULT 0,
    diambil_pada TEXT NOT NULL,
    sumber TEXT,
    satuan TEXT,
    UNIQUE (kode_indikator, kode_negara, periode),
    FOREIGN KEY (kode_indikator) REFERENCES dim_indikator(kode_indikator)
);

CREATE INDEX IF NOT EXISTS ix_fact_terbaru ON fact_indikator_global (kode_indikator, kode_negara, diambil_pada);

CREATE TABLE IF NOT EXISTS log_pengambilan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu TEXT NOT NULL,
    tool TEXT NOT NULL,
    argumen TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    memakai_kuota INTEGER NOT NULL DEFAULT 0,
    catatan TEXT NOT NULL DEFAULT ''
);
"""


def sekarang() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def baca_iso(teks: str) -> datetime:
    return datetime.fromisoformat(teks.replace("Z", "+00:00"))


def muat_peta() -> dict[str, Any]:
    return json.loads(PETA_PATH.read_text(encoding="utf-8"))


def default_db_path() -> Path:
    env_db = os.environ.get("CHC_DATAMART_GLOBAL_DB", "").strip()
    if env_db:
        return Path(env_db)
    repo_root = SKILL_DIR.parent.parent if SKILL_DIR.parent.name == "skills" else SKILL_DIR
    return repo_root / "datamart" / "global_monitor.db"


def koneksi(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else default_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_SQL)
    kolom = {r[1] for r in conn.execute("PRAGMA table_info(fact_indikator_global)")}
    for k in ("sumber", "satuan"):
        if k not in kolom:  # datamart versi lama
            conn.execute(f"ALTER TABLE fact_indikator_global ADD COLUMN {k} TEXT")
    peta = muat_peta()
    for kode, d in peta["indikator"].items():
        conn.execute(
            "INSERT INTO dim_indikator (kode_indikator, nama_indikator, satuan, sumber_asli, ttl_jam, saluran, panggilan) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(kode_indikator) DO UPDATE SET nama_indikator=excluded.nama_indikator, "
            "satuan=excluded.satuan, sumber_asli=excluded.sumber_asli, ttl_jam=excluded.ttl_jam, saluran=excluded.saluran, "
            "panggilan=excluded.panggilan",
            (kode, d["nama"], d["satuan"], d["sumber_asli"], int(d["ttl_jam"]), d["saluran"], d["panggilan"]),
        )
    conn.commit()
    return conn


def simpan_nilai(
    conn: sqlite3.Connection,
    kode_indikator: str,
    kode_negara: str,
    periode: str,
    nilai: float | None = None,
    nilai_teks: str | None = None,
    perubahan_pct: float | None = None,
    basi: bool = False,
    waktu: datetime | None = None,
    sumber: str | None = None,
    satuan: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO fact_indikator_global (kode_indikator, kode_negara, periode, nilai, nilai_teks, perubahan_pct, basi, "
        "diambil_pada, sumber, satuan) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(kode_indikator, kode_negara, periode) DO UPDATE SET "
        "nilai=excluded.nilai, nilai_teks=excluded.nilai_teks, perubahan_pct=excluded.perubahan_pct, basi=excluded.basi, "
        "diambil_pada=excluded.diambil_pada, sumber=excluded.sumber, satuan=excluded.satuan",
        (kode_indikator, kode_negara, periode, nilai, nilai_teks, perubahan_pct, 1 if basi else 0, iso(waktu or sekarang()),
         sumber, satuan),
    )


SNAPSHOT_PATH = SKILL_DIR / "references" / "snapshot-global.json"


def isi_snapshot(conn: sqlite3.Connection, path: Path | None = None) -> int:
    """Masukkan snapshot bawaan (data sumber terbuka yang ikut di repo) bila periodenya belum ada di datamart."""
    path = Path(path) if path else SNAPSHOT_PATH
    if not path.is_file():
        return 0
    try:
        snap = json.loads(path.read_text(encoding="utf-8"))
        waktu = baca_iso(str(snap["dibuat_pada"]))
    except (ValueError, KeyError, TypeError):
        return 0
    kode_sah = {r[0] for r in conn.execute("SELECT kode_indikator FROM dim_indikator")}
    n = 0
    for b in snap.get("nilai") or []:
        if not isinstance(b, dict) or b.get("kode") not in kode_sah or not isinstance(b.get("nilai"), (int, float)):
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO fact_indikator_global (kode_indikator, kode_negara, periode, nilai, perubahan_pct, basi, "
            "diambil_pada, sumber, satuan) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?)",
            (b["kode"], str(b.get("negara") or "GLOBAL")[:6], str(b.get("periode"))[:10], float(b["nilai"]),
             b.get("perubahan_pct") if isinstance(b.get("perubahan_pct"), (int, float)) else None, iso(waktu),
             str(b.get("sumber") or "")[:120] + " (snapshot bawaan)", str(b.get("satuan") or "")[:60] or None),
        )
        n += cur.rowcount
    conn.commit()
    return n


def nilai_terbaru(conn: sqlite3.Connection, kode_indikator: str, kode_negara: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT f.*, d.nama_indikator, d.satuan, d.sumber_asli, d.ttl_jam, d.saluran FROM fact_indikator_global f "
        "JOIN dim_indikator d USING (kode_indikator) WHERE f.kode_indikator = ? AND f.kode_negara = ? "
        "ORDER BY f.diambil_pada DESC, f.periode DESC LIMIT 1",
        (kode_indikator, kode_negara),
    ).fetchone()
    return dict(row) if row else None


def _akar_sumber(sumber: str | None) -> str:
    return (sumber or "").replace(" (snapshot bawaan)", "")


def nilai_sebelumnya(conn: sqlite3.Connection, kode_indikator: str, kode_negara: str, periode_kini: str,
                     sumber: str | None = None) -> dict[str, Any] | None:
    """Nilai periode sebelumnya dari sumber yang sama (satuan antar sumber bisa berbeda)."""
    rows = conn.execute(
        "SELECT * FROM fact_indikator_global WHERE kode_indikator = ? AND kode_negara = ? AND periode < ? "
        "ORDER BY periode DESC LIMIT 20",
        (kode_indikator, kode_negara, periode_kini),
    ).fetchall()
    row = next((r for r in rows if _akar_sumber(r["sumber"]) == _akar_sumber(sumber)), None)
    return dict(row) if row else None


def masih_segar(baris: dict[str, Any] | None, waktu: datetime | None = None) -> bool:
    if not baris:
        return False
    umur = (waktu or sekarang()) - baca_iso(baris["diambil_pada"])
    return umur <= timedelta(hours=int(baris["ttl_jam"]))


def catat_log(conn: sqlite3.Connection, tool: str, argumen: Any, status: str, memakai_kuota: bool, catatan: str = "",
              waktu: datetime | None = None) -> None:
    conn.execute(
        "INSERT INTO log_pengambilan (waktu, tool, argumen, status, memakai_kuota, catatan) VALUES (?, ?, ?, ?, ?, ?)",
        (iso(waktu or sekarang()), tool, json.dumps(argumen, ensure_ascii=False)[:500], status, 1 if memakai_kuota else 0, catatan[:300]),
    )
    conn.commit()


def kuota_terpakai_hari_ini(conn: sqlite3.Connection, waktu: datetime | None = None) -> int:
    awal = (waktu or sekarang()).astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    row = conn.execute(
        "SELECT COUNT(*) FROM log_pengambilan WHERE memakai_kuota = 1 AND waktu >= ?", (iso(awal),)
    ).fetchone()
    return int(row[0])


def daftar(conn: sqlite3.Connection, negara: str | None = None) -> list[dict[str, Any]]:
    sql = (
        "SELECT f.kode_indikator, d.nama_indikator, f.kode_negara, f.periode, f.nilai, f.nilai_teks, f.perubahan_pct, "
        "d.satuan, d.sumber_asli, f.basi, f.diambil_pada FROM fact_indikator_global f JOIN dim_indikator d USING (kode_indikator)"
    )
    args: tuple[Any, ...] = ()
    if negara:
        sql += " WHERE f.kode_negara IN (?, 'GLOBAL')"
        args = (negara.upper(),)
    sql += " ORDER BY f.kode_indikator, f.periode"
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Datamart global World Monitor (SQLite lokal)")
    ap.add_argument("perintah", choices=["init", "daftar", "log"])
    ap.add_argument("--db", type=Path, help="Lokasi berkas SQLite (bawaan: datamart/global_monitor.db)")
    ap.add_argument("--negara", help="Saring per kode negara ISO alpha-2, mis. ID")
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args(argv)
    conn = koneksi(a.db)
    try:
        if a.perintah == "init":
            print(json.dumps({"ok": True, "db": str(a.db or default_db_path()),
                              "indikator": conn.execute("SELECT COUNT(*) FROM dim_indikator").fetchone()[0]}, ensure_ascii=False))
        elif a.perintah == "daftar":
            print(json.dumps({"ok": True, "data": daftar(conn, a.negara)}, ensure_ascii=False, indent=1))
        else:
            rows = conn.execute("SELECT * FROM log_pengambilan ORDER BY id DESC LIMIT ?", (max(1, a.limit),)).fetchall()
            print(json.dumps({"ok": True, "kuota_terpakai_hari_ini": kuota_terpakai_hari_ini(conn),
                              "data": [dict(r) for r in rows]}, ensure_ascii=False, indent=1))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
