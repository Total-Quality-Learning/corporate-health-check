"""Uji skrip /setup (tools/setup.py) dan auto-pembuatan folder keluaran data-emiten."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import setup as setup_mod  # noqa: E402


class SetupCommandTest(unittest.TestCase):
    def test_berkas_perintah_setup_tersedia(self):
        for rel in (
            "tools/setup.py",
            ".claude/commands/setup.md",
            ".agents/skills/setup/SKILL.md",
            ".agents/workflows/setup.md",
            "setup.bat",
            "setup.sh",
        ):
            p = ROOT / rel
            self.assertTrue(p.is_file(), f"Berkas {rel} belum ada")
            self.assertIn("setup.py", p.read_text(encoding="utf-8"))

    def test_cli_cek_json_mengembalikan_semua_skill(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "setup.py"), "--cek", "--tanpa-node", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["mode"], "cek")
        nama_skill = {s["skill"] for s in data["skills"]}
        for wajib in (
            "baca-laporan-keuangan",
            "laporan-analisa",
            "uji-ketahanan-kas",
            "kondisi-ekonomi-daerah",
            "efisiensi-sdm-departemen",
            "data-emiten",
            "portal-web-peserta",
        ):
            self.assertIn(wajib, nama_skill)

    def test_siapkan_folder_membuat_folder_kerja(self):
        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            with mock.patch.object(setup_mod, "ROOT", fake_root):
                st_cek = setup_mod._siapkan_folder(cek_saja=True)
                self.assertEqual(st_cek["hasil"], "belum dibuat")
                self.assertFalse((fake_root / "hasil").exists())

                st_buat = setup_mod._siapkan_folder(cek_saja=False)
                self.assertEqual(st_buat["hasil"], "dibuat")
                self.assertTrue((fake_root / "hasil").is_dir())
                self.assertTrue((fake_root / "dist").is_dir())

                st_ulang = setup_mod._siapkan_folder(cek_saja=False)
                self.assertEqual(st_ulang["hasil"], "sudah ada")

    def test_ringkas_emiten_otomatis_buat_folder_tujuan(self):
        fixture = ROOT / "tests" / "fixtures" / "emiten-contoh.json"
        with tempfile.TemporaryDirectory() as td:
            out_md = Path(td) / "sub1" / "sub2" / "pembanding.md"
            out_json = Path(td) / "sub3" / "pembanding.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "skills" / "data-emiten" / "scripts" / "ringkas_emiten.py"),
                    str(fixture),
                    "--out-md",
                    str(out_md),
                    "--out-json",
                    str(out_json),
                    "--diam",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out_md.is_file())
            self.assertTrue(out_json.is_file())

    @unittest.skipUnless(shutil.which("node"), "membutuhkan Node.js")
    def test_tv_emiten_sintaks_valid(self):
        proc = subprocess.run(
            [shutil.which("node"), "--check", str(ROOT / "skills" / "data-emiten" / "scripts" / "tv_emiten.mjs")],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_jembatan_instruksi_soul_dan_dist_zip_lengkap(self):
        for nama in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            p = ROOT / nama
            self.assertTrue(p.is_file(), f"{nama} belum ada di root repo")
            teks = p.read_text(encoding="utf-8")
            self.assertIn("SOUL.md", teks)
            self.assertIn("setup.py", teks)
        skills = sorted(d.name for d in (ROOT / "skills").iterdir() if (d / "SKILL.md").is_file())
        self.assertGreaterEqual(len(skills), 10)
        for s in skills:
            zp = ROOT / "dist" / f"{s}.zip"
            self.assertTrue(zp.is_file(), f"dist/{s}.zip belum dibangun")


if __name__ == "__main__":
    unittest.main()
