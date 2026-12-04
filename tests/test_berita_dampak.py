"""Uji skill berita-dampak-keuangan (offline). Jalankan dari root repo: python -m unittest discover tests -v"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / "skills"
SKRIP = SK / "berita-dampak-keuangan/scripts/berita_dampak.py"
sys.path.insert(0, str(SKRIP.parent))
import berita_dampak as b  # noqa: E402

ARTIKEL = [
    {"judul": "Harga gandum naik tajam, produsen mi tertekan", "sumber": "A", "tanggal": "2026-11-01"},
    {"judul": "Harga gula melonjak jelang akhir tahun", "sumber": "B", "tanggal": "2026-11-02"},
    {"judul": "Bahan baku impor makin mahal", "sumber": "C", "tanggal": "2026-11-03"},
    {"judul": "Harga gandum naik tajam, produsen mi tertekan", "sumber": "D", "tanggal": "2026-11-04"},
    {"judul": "BI rate turun 25 bps", "sumber": "E", "tanggal": "2026-11-05"},
    {"judul": "Pertandingan sepak bola akhir pekan", "sumber": "F", "tanggal": "2026-11-06"},
]


def run(*args):
    return subprocess.run([sys.executable, str(SKRIP), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")


class BeritaDampak(unittest.TestCase):
    def test_pisah_eksternal_dan_internal(self):
        art = [{**a, "url": "", "ringkasan": "", "kueri": "input", "jenis": "berita"} for a in ARTIKEL]
        masalah = {"gross_margin": "margin turun", "dso": "DSO naik"}
        h = b.analisa(art, masalah)
        self.assertEqual(h["ringkasan"]["jumlah_berita"], 5)  # judul kembar dibuang
        p = {x["kode"]: x for x in h["pemicu"]}
        self.assertEqual(p["harga_bahan"]["kaitan"], "kuat")
        self.assertEqual(p["suku_bunga"]["kaitan"], "belum terlihat di angka")
        self.assertEqual(h["masalah_kemungkinan_internal"], {"dso": "DSO naik"})
        self.assertEqual(h["berita_tanpa_pemicu"], 1)

    def test_kata_kunci_utuh(self):
        # "ump" tidak boleh cocok di dalam kata "jumpa".
        self.assertNotIn("upah", b.klasifikasi({"judul": "Jumpa pers tahunan", "ringkasan": ""}))
        self.assertIn("upah", b.klasifikasi({"judul": "UMP Jawa Barat 2027 naik", "ringkasan": ""}))

    def test_cli_offline_dengan_bukti_nyata(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            subprocess.run([sys.executable, str(SK / "baca-laporan-keuangan/scripts/hitung_rasio.py"),
                            str(ROOT / "sample-data/03-makanan-minuman/lk-tahunan.json"), "--out-json",
                            str(t / "r.json"), "--diam"], check=True, capture_output=True)
            subprocess.run([sys.executable, str(SK / "red-flag-operasional/scripts/deteksi_gejala.py"),
                            str(t / "r.json"), "--out-json", str(t / "g.json"), "--diam"], check=True,
                           capture_output=True)
            (t / "a.json").write_text(json.dumps(ARTIKEL), encoding="utf-8")
            r = run("--offline", "--input", t / "a.json", "--bukti", t / "r.json", "--bukti", t / "g.json",
                    "--out-json", t / "o.json", "--out-md", t / "o.md")
            self.assertEqual(r.returncode, 0, r.stderr)
            d = json.loads((t / "o.json").read_text(encoding="utf-8"))
            self.assertIn("gross_margin", d["pemicu"][0]["masalah_terkait"])
            md = (t / "o.md").read_text(encoding="utf-8")
            self.assertIn("Masalah yang kemungkinan internal", md)
            self.assertIn("Disusun dengan TQ Board Insight | totalquality.co.id", md)

    def test_hipotesis_ai_dan_tab_laporan(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            paket = ROOT / "sample-data/03-makanan-minuman/Data-Keuangan-Bulanan.xlsx"
            lap = SK / "laporan-analisa/scripts/susun_laporan.py"
            subprocess.run([sys.executable, str(lap), str(paket), "--out", str(t / "l0.html"), "--json",
                            str(t / "l.json"), "--diam"], check=True, capture_output=True)
            (t / "a.json").write_text(json.dumps(ARTIKEL), encoding="utf-8")
            (t / "rantai.json").write_text(json.dumps({"harga_bahan": "Hipotesis uji </script>"}), encoding="utf-8")
            r = run("--offline", "--input", t / "a.json", "--bukti", t / "l.json", "--rantai", t / "rantai.json",
                    "--out-json", t / "b.json")
            self.assertEqual(r.returncode, 0, r.stderr)
            p = {x["kode"]: x for x in json.loads((t / "b.json").read_text(encoding="utf-8"))["pemicu"]}
            self.assertEqual(p["harga_bahan"]["hipotesis_ai"], "Hipotesis uji </script>")
            self.assertTrue(p["harga_bahan"]["cek_internal"])
            subprocess.run([sys.executable, str(lap), str(paket), "--out", str(t / "l.html"), "--berita",
                            str(t / "b.json"), "--diam"], check=True, capture_output=True)
            html = (t / "l.html").read_text(encoding="utf-8")
            self.assertIn("tabEksternal", html)
            self.assertIn("Hipotesis uji <\\/script>", html)  # data tersemat tidak bisa menutup tag script

    def test_rantai_kode_salah_exit_1(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            p.write_text('{"bukan_pemicu": "x"}', encoding="utf-8")
            self.assertEqual(run("--offline", "--rantai", p).returncode, 1)

    def test_tanpa_berita_exit_2(self):
        self.assertEqual(run("--offline").returncode, 2)

    def test_bukti_salah_exit_1(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "x.json"
            p.write_text("{}", encoding="utf-8")
            self.assertEqual(run("--offline", "--bukti", p).returncode, 1)


if __name__ == "__main__":
    unittest.main()
