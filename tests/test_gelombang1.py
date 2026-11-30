"""Uji Gelombang 1: Preset Accurate/Jurnal/Zahir, Skill bedah-modal-kerja, Ekspor .pptx, dan koneksi Portal."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / "skills"
sys.path.insert(0, str(ROOT / "tools"))

import portal_peserta as pp  # noqa: E402


def _run(*args) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(ROOT),
    )


def _http_req(url: str, body: dict | None = None) -> tuple[int, dict[str, str], bytes]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


class PresetAkuntansiTest(unittest.TestCase):
    def test_preset_accurate_jurnal_zahir_ke_rasio(self):
        kasus = [
            (
                "accurate",
                "auto",
                "Laporan Keuangan Accurate Online\n"
                "Akun,2024,2025\n"
                "1101.01 Kas & Bank,120,160\n"
                "1103.01 Piutang Usaha,220,260\n"
                "1104.01 Persediaan Barang,160,180\n"
                "Jumlah Aset Lancar,500,600\n"
                "Nilai Buku Aset Tetap,500,600\n"
                "Jumlah Aset,1000,1200\n"
                "2101.01 Hutang Usaha,180,210\n"
                "Kewajiban Lancar Lainnya,70,90\n"
                "Jumlah Kewajiban Lancar,250,300\n"
                "Kewajiban Jangka Panjang,250,260\n"
                "Jumlah Kewajiban,500,560\n"
                "Modal,350,350\n"
                "Laba Ditahan,150,290\n"
                "Jumlah Ekuitas,500,640\n"
                "Pendapatan Penjualan,1900,2200\n"
                "Beban Pokok Penjualan,1250,1420\n"
                "Beban Operasional,360,410\n"
                "Beban Bunga,40,38\n"
                "Beban Pajak Penghasilan,50,66\n"
                "Laba Rugi Bersih,200,266\n"
                "Arus Kas Bersih dari Aktivitas Operasi,210,250\n",
            ),
            (
                "jurnal",
                "auto",
                "Ekspor Mekari Jurnal\n"
                "Akun,2024,2025\n"
                "1-10001 Kas & Bank,100,130\n"
                "1-10100 Akun Piutang,200,230\n"
                "1-10200 Persediaan,150,190\n"
                "Total Aset Lancar,450,550\n"
                "1-10700 Aset Tetap,550,650\n"
                "Total Aset,1000,1200\n"
                "2-20100 Akun Hutang,170,200\n"
                "Kewajiban Lancar Lainnya,80,100\n"
                "Total Kewajiban Lancar,250,300\n"
                "Kewajiban Jangka Panjang,250,250\n"
                "Total Kewajiban,500,550\n"
                "Total Ekuitas,500,650\n"
                "4-40000 Pendapatan dari Penjualan,1750,2050\n"
                "5-50000 Beban Pokok Pendapatan,1150,1320\n"
                "6-60000 Beban Operasional,340,390\n"
                "Beban Bunga,35,34\n"
                "Pajak Penghasilan,45,60\n"
                "Pendapatan Bersih,180,246\n"
                "Kas Bersih dari Aktivitas Operasi,195,240\n",
            ),
            (
                "zahir",
                "zahir",
                "Laporan Zahir Accounting\n"
                "Akun,2024,2025\n"
                "Kas dan Bank,110,150\n"
                "Piutang Dagang,210,250\n"
                "Persediaan Barang Dagang,180,200\n"
                "Total Harta Lancar,500,600\n"
                "Harta Tetap,500,600\n"
                "Total Harta,1000,1200\n"
                "Hutang Dagang,190,220\n"
                "Kewajiban Lancar Lainnya,60,80\n"
                "Total Kewajiban Lancar,250,300\n"
                "Hutang Jangka Panjang,250,260\n"
                "Total Kewajiban,500,560\n"
                "Total Modal,500,640\n"
                "Penjualan Produk,1850,2150\n"
                "Total Biaya Atas Pendapatan,1200,1390\n"
                "Total Pengeluaran Operasional,350,400\n"
                "Biaya Bunga,38,36\n"
                "Pajak Penghasilan,52,64\n"
                "Laba Bersih,210,260\n"
                "Arus Kas Aktivitas Operasi,220,255\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for nama, flag_preset, isi in kasus:
                with self.subTest(preset=nama):
                    csv_p = d / f"{nama}.csv"
                    out_lk = d / f"{nama}-lk.json"
                    out_r = d / f"{nama}-rasio.json"
                    csv_p.write_text(isi, encoding="utf-8")
                    p1 = _run(ROOT / "tools/konversi_data.py", csv_p, "--preset", flag_preset, "--perusahaan", f"PT Uji {nama}", "--out", out_lk)
                    self.assertEqual(p1.returncode, 0, f"{p1.stdout}\n{p1.stderr}")
                    self.assertIn(f"Preset: {nama}", p1.stdout)
                    p2 = _run(SK / "baca-laporan-keuangan/scripts/hitung_rasio.py", out_lk, "--out-json", out_r, "--diam")
                    self.assertEqual(p2.returncode, 0, p2.stderr)


class BedahModalKerjaDanPptxTest(unittest.TestCase):
    def test_bedah_modal_kerja_lengkap_dan_parsial(self):
        script = SK / "bedah-modal-kerja/scripts/bedah_modal_kerja.py"
        tpl_ar = SK / "bedah-modal-kerja/templates/template-piutang-aging.csv"
        tpl_inv = SK / "bedah-modal-kerja/templates/template-stok-umur.csv"

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rasio_p = d / "rasio.json"
            p_ras = _run(
                SK / "baca-laporan-keuangan/scripts/hitung_rasio.py",
                ROOT / "sample-data/01-manufaktur-garmen/lk-tahunan.json",
                "--out-json", rasio_p, "--diam",
            )
            self.assertEqual(p_ras.returncode, 0, p_ras.stderr)

            mk_md = d / "sub" / "modal-kerja.md"
            mk_json = d / "sub" / "modal-kerja.json"
            p_mk = _run(
                script,
                "--piutang", tpl_ar,
                "--stok", tpl_inv,
                "--rasio", rasio_p,
                "--out-md", mk_md,
                "--out-json", mk_json,
                "--diam",
            )
            self.assertEqual(p_mk.returncode, 0, p_mk.stderr)
            self.assertTrue(mk_md.is_file())
            data = json.loads(mk_json.read_text(encoding="utf-8"))
            self.assertEqual(data["piutang"]["jumlah_pelanggan"], 8)
            self.assertEqual(data["persediaan"]["jumlah_sku"], 8)
            self.assertGreater(data["simulasi_kas"]["total_kas_target"], data["simulasi_kas"]["total_kas_konservatif"])
            self.assertIn("total_kas_siklus", data["simulasi_kas"]["simulasi_siklus_lk"])
            self.assertIn("Disusun dengan TQ Board Insight | totalquality.co.id", mk_md.read_text(encoding="utf-8"))

            # Uji mode per faktur (umur_hari) tanpa berkas stok -> PERLU DATA untuk persediaan
            ar_faktur = d / "faktur.csv"
            ar_faktur.write_text(
                "pelanggan,nilai,umur_hari\n"
                "PT Alpha,100,15\n"
                "PT Beta,250,75\n"
                "PT Gamma,300,110\n",
                encoding="utf-8",
            )
            mk_parsial = d / "parsial.json"
            p_p = _run(script, "--piutang", ar_faktur, "--out-json", mk_parsial, "--diam")
            self.assertEqual(p_p.returncode, 0, p_p.stderr)
            dp = json.loads(mk_parsial.read_text(encoding="utf-8"))
            self.assertIsNone(dp["persediaan"])
            self.assertAlmostEqual(dp["piutang"]["lewat_60_nilai"], 550.0, places=2)
            self.assertTrue(any("persediaan" in x.lower() for x in dp["perlu_data"]))

    @unittest.skipUnless(importlib.util.find_spec("pptx") is not None, "membutuhkan python-pptx")
    def test_ekspor_pptx_langsung_dan_via_portal(self):
        from pptx import Presentation

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rasio_p = d / "rasio.json"
            gejala_p = d / "gejala.json"
            mk_p = d / "modal-kerja.json"
            pptx_p = d / "deck" / "direksi.pptx"

            self.assertEqual(
                _run(SK / "baca-laporan-keuangan/scripts/hitung_rasio.py", ROOT / "sample-data/01-manufaktur-garmen/lk-tahunan.json", "--out-json", rasio_p, "--diam").returncode,
                0,
            )
            self.assertEqual(
                _run(SK / "red-flag-operasional/scripts/deteksi_gejala.py", rasio_p, "--out-json", gejala_p, "--diam").returncode,
                0,
            )
            self.assertEqual(
                _run(
                    SK / "bedah-modal-kerja/scripts/bedah_modal_kerja.py",
                    "--piutang", SK / "bedah-modal-kerja/templates/template-piutang-aging.csv",
                    "--stok", SK / "bedah-modal-kerja/templates/template-stok-umur.csv",
                    "--rasio", rasio_p,
                    "--out-json", mk_p,
                    "--diam",
                ).returncode,
                0,
            )

            p_ppt = _run(
                ROOT / "tools/ekspor_pptx.py",
                "--rasio", rasio_p,
                "--gejala", gejala_p,
                "--modal-kerja", mk_p,
                "--judul", "Rapat Direksi Q4",
                "--out", pptx_p,
                "--diam",
            )
            self.assertEqual(p_ppt.returncode, 0, p_ppt.stderr)
            self.assertTrue(pptx_p.is_file())
            prs = Presentation(str(pptx_p))
            self.assertGreaterEqual(len(prs.slides), 5)

            # Uji integrasi end-to-end lewat Portal Web (/api/modal-kerja + /api/report-kombinasi -> .pptx + /api/paket-ai)
            store = pp.JobStore(base_dir=d / "portal", max_jobs=20)
            srv = ThreadingHTTPServer(("127.0.0.1", 0), pp.buat_handler(store))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"
            try:
                st_t, _, raw_t = _http_req(f"{base}/api/analisis-tahunan", {"sample_case": "01-manufaktur-garmen"})
                self.assertEqual(st_t, 200)
                jt = json.loads(raw_t.decode("utf-8"))["job_id"]

                st_mk, _, raw_mk = _http_req(
                    f"{base}/api/modal-kerja",
                    {"pakai_contoh": True, "rasio_job_id": jt, "rasio_file": "rasio.json"},
                )
                self.assertEqual(st_mk, 200, raw_mk.decode("utf-8"))
                jmk = json.loads(raw_mk.decode("utf-8"))["job_id"]

                st_k, _, raw_k = _http_req(
                    f"{base}/api/report-kombinasi",
                    {
                        "judul": "Paket Direksi Lengkap",
                        "sumber": {
                            "rasio": {"job_id": jt, "file": "rasio.json"},
                            "gejala": {"job_id": jt, "file": "gejala.json"},
                            "modal_kerja": {"job_id": jmk, "file": "modal-kerja.json"},
                        },
                    },
                )
                self.assertEqual(st_k, 200, raw_k.decode("utf-8"))
                rk = json.loads(raw_k.decode("utf-8"))
                self.assertIn("report-kombinasi.pptx", rk["files"])

                st_dl, _, pptx_bytes = _http_req(f"{base}/api/job/{rk['job_id']}/report-kombinasi.pptx")
                self.assertEqual(st_dl, 200)
                self.assertTrue(pptx_bytes.startswith(b"PK"))

                st_ai, _, raw_ai = _http_req(
                    f"{base}/api/paket-ai",
                    {"preset": "direksi", "sumber": {"modal_kerja": {"job_id": jmk, "file": "modal-kerja.json"}}},
                )
                self.assertEqual(st_ai, 200, raw_ai.decode("utf-8"))
                rai = json.loads(raw_ai.decode("utf-8"))
                self.assertIn("Bedah Modal Kerja", rai["prompt_lengkap"])
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=5)
                store.tutup()


if __name__ == "__main__":
    unittest.main()
