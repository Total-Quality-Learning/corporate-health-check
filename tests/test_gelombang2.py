"""Uji Gelombang 2: Profitabilitas Produk/Pelanggan, Risiko Pajak SP2DK, RKAP 12 Bulan, & Integrasi Portal."""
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


class Gelombang2Test(unittest.TestCase):
    def test_profitabilitas_waterfall_pareto_dan_kuadran(self):
        script = SK / "profitabilitas-produk-pelanggan/scripts/analisa_profitabilitas.py"
        tpl = SK / "profitabilitas-produk-pelanggan/templates/template-penjualan-margin.csv"
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            out_md = d / "prof.md"
            out_json = d / "prof.json"
            p = _run(script, "--input", tpl, "--out-md", out_md, "--out-json", out_json, "--diam")
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            w = data["waterfall"]
            self.assertAlmostEqual(w["omzet_bruto"] - w["diskon"] - w["retur"], w["omzet_neto"], places=2)
            self.assertAlmostEqual(w["omzet_neto"] - w["hpp"], w["laba_kotor"], places=2)
            self.assertGreater(data["produk"]["pareto_80_jumlah"], 0)
            self.assertGreater(data["simulasi"]["total_gabungan"], 0)
            self.assertIn("Disusun dengan TQ Board Insight | totalquality.co.id", out_md.read_text(encoding="utf-8"))

    def test_cek_risiko_pajak_sp2dk(self):
        script = SK / "cek-risiko-pajak-sp2dk/scripts/cek_risiko_pajak.py"
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rasio_p = d / "rasio.json"
            self.assertEqual(
                _run(SK / "baca-laporan-keuangan/scripts/hitung_rasio.py", ROOT / "sample-data/02-distribusi-fmcg/lk-tahunan.json", "--out-json", rasio_p, "--diam").returncode,
                0,
            )
            out_md = d / "pajak.md"
            out_json = d / "pajak.json"
            p = _run(
                script,
                "--rasio", rasio_p,
                "--sektor", "perdagangan",
                "--omzet-spt-ppn", "120000",
                "--biaya-promosi-hiburan", "5000",
                "--out-md", out_md,
                "--out-json", out_json,
                "--diam",
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertIn(data["tingkat_risiko"], ("Rendah", "Sedang", "Tinggi"))
            self.assertIsNotNone(data["ringkasan_rasio"]["etr_pct"])
            self.assertIsNotNone(data["ringkasan_rasio"]["der_pmk169"])
            self.assertIn("bukan nasihat pajak resmi", out_md.read_text(encoding="utf-8"))

    def test_rkap_tiga_skenario_dan_target_csv(self):
        script = SK / "rkap-dan-budget-tahunan/scripts/susun_rkap.py"
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rasio_p = d / "rasio.json"
            self.assertEqual(
                _run(SK / "baca-laporan-keuangan/scripts/hitung_rasio.py", ROOT / "sample-data/01-manufaktur-garmen/lk-tahunan.json", "--out-json", rasio_p, "--diam").returncode,
                0,
            )
            out_md = d / "rkap.md"
            out_json = d / "rkap.json"
            out_csv = d / "target.csv"
            p = _run(
                script,
                "--rasio", rasio_p,
                "--tahun-target", "2027",
                "--out-md", out_md,
                "--out-json", out_json,
                "--out-target-csv", out_csv,
                "--diam",
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["meta"]["tahun_target"], 2027)
            self.assertEqual(len(data["skenario"]), 3)
            self.assertLess(data["skenario"][0]["pendapatan"], data["skenario"][1]["pendapatan"])
            self.assertLess(data["skenario"][1]["pendapatan"], data["skenario"][2]["pendapatan"])
            self.assertEqual(len(data["target_bulanan"]), 12)
            csv_lines = out_csv.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(csv_lines), 13)
            self.assertTrue(csv_lines[1].startswith("2027-01,"))

    def test_integrasi_portal_kombinasi_pptx_dan_paket_ai(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            store = pp.JobStore(base_dir=d / "portal", max_jobs=30)
            srv = ThreadingHTTPServer(("127.0.0.1", 0), pp.buat_handler(store))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"
            try:
                st_t, _, raw_t = _http_req(f"{base}/api/analisis-tahunan", {"sample_case": "01-manufaktur-garmen"})
                self.assertEqual(st_t, 200)
                jt = json.loads(raw_t.decode("utf-8"))["job_id"]

                st_pr, _, raw_pr = _http_req(f"{base}/api/profitabilitas", {"pakai_contoh": True})
                self.assertEqual(st_pr, 200, raw_pr.decode("utf-8"))
                jpr = json.loads(raw_pr.decode("utf-8"))["job_id"]

                st_pj, _, raw_pj = _http_req(
                    f"{base}/api/risiko-pajak",
                    {"rasio_job_id": jt, "rasio_file": "rasio.json", "sektor": "manufaktur"},
                )
                self.assertEqual(st_pj, 200, raw_pj.decode("utf-8"))
                jpj = json.loads(raw_pj.decode("utf-8"))["job_id"]

                st_rk, _, raw_rk = _http_req(
                    f"{base}/api/rkap",
                    {"rasio_job_id": jt, "rasio_file": "rasio.json", "tahun_target": 2026},
                )
                self.assertEqual(st_rk, 200, raw_rk.decode("utf-8"))
                jrk = json.loads(raw_rk.decode("utf-8"))["job_id"]

                st_k, _, raw_k = _http_req(
                    f"{base}/api/report-kombinasi",
                    {
                        "judul": "Paket Direksi Gelombang 2",
                        "sumber": {
                            "rasio": {"job_id": jt, "file": "rasio.json"},
                            "profitabilitas": {"job_id": jpr, "file": "profitabilitas.json"},
                            "risiko_pajak": {"job_id": jpj, "file": "risiko-pajak.json"},
                            "rkap": {"job_id": jrk, "file": "rkap.json"},
                        },
                    },
                )
                self.assertEqual(st_k, 200, raw_k.decode("utf-8"))
                rk = json.loads(raw_k.decode("utf-8"))
                self.assertIn("9. Profitabilitas Produk", rk["md"])
                self.assertIn("10. Pra-Audit Risiko Pajak", rk["md"])
                self.assertIn("11. RKAP & Budget", rk["md"])
                if importlib.util.find_spec("pptx") is not None:
                    self.assertIn("report-kombinasi.pptx", rk["files"])

                st_ai, _, raw_ai = _http_req(
                    f"{base}/api/paket-ai",
                    {
                        "preset": "direksi",
                        "sumber": {
                            "profitabilitas": {"job_id": jpr, "file": "profitabilitas.json"},
                            "risiko_pajak": {"job_id": jpj, "file": "risiko-pajak.json"},
                            "rkap": {"job_id": jrk, "file": "rkap.json"},
                        },
                    },
                )
                self.assertEqual(st_ai, 200, raw_ai.decode("utf-8"))
                rai = json.loads(raw_ai.decode("utf-8"))
                self.assertEqual(len(rai["modul_tercakup"]), 3)
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=5)
                store.tutup()

    def test_kompatibilitas_laporan_bulanan_dan_cli_help(self):
        """Pastikan bedah-modal-kerja, cek-risiko-pajak, & rkap berjalan lancar dengan laporan.json (Tab 1) dan --help aman."""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            lap_html = tmp / "laporan.html"
            lap_json = tmp / "laporan.json"
            p_lap = _run(
                ROOT / "skills/laporan-analisa/scripts/susun_laporan.py",
                ROOT / "sample-data/01-manufaktur-garmen/Data-Keuangan-Bulanan.xlsx",
                "--out", str(lap_html), "--json", str(lap_json),
            )
            self.assertEqual(p_lap.returncode, 0, p_lap.stderr)

            # 1) bedah_modal_kerja --help + laporan.json (harus punya kas_dari_dso & kas_dari_dio)
            p_help = _run(ROOT / "skills/bedah-modal-kerja/scripts/bedah_modal_kerja.py", "--help")
            self.assertEqual(p_help.returncode, 0, p_help.stderr)
            mk_json = tmp / "mk.json"
            p_mk = _run(
                ROOT / "skills/bedah-modal-kerja/scripts/bedah_modal_kerja.py",
                "--piutang", ROOT / "skills/bedah-modal-kerja/templates/template-piutang-aging.csv",
                "--stok", ROOT / "skills/bedah-modal-kerja/templates/template-stok-umur.csv",
                "--rasio", lap_json, "--out-json", mk_json, "--diam",
            )
            self.assertEqual(p_mk.returncode, 0, p_mk.stderr)
            d_mk = json.loads(mk_json.read_text(encoding="utf-8"))
            sik = d_mk["simulasi_kas"]["simulasi_siklus_lk"]
            self.assertGreater(sik.get("kas_dari_dso", 0), 0)
            self.assertGreater(sik.get("kas_dari_dio", 0), 0)

            # 2) cek_risiko_pajak dengan laporan.json (harus dapat ETR, CTTOR, DER)
            pj_json = tmp / "pj.json"
            p_pj = _run(
                ROOT / "skills/cek-risiko-pajak-sp2dk/scripts/cek_risiko_pajak.py",
                "--rasio", lap_json, "--sektor", "manufaktur", "--out-json", pj_json, "--diam",
            )
            self.assertEqual(p_pj.returncode, 0, p_pj.stderr)
            rr = json.loads(pj_json.read_text(encoding="utf-8"))["ringkasan_rasio"]
            self.assertIsNotNone(rr.get("etr_pct"))
            self.assertIsNotNone(rr.get("cttor_pct"))
            self.assertIsNotNone(rr.get("der_pmk169"))

            # 3) susun_rkap dengan laporan.json (harus pakai pola musiman 12 bulan)
            rk_json = tmp / "rk.json"
            p_rk = _run(
                ROOT / "skills/rkap-dan-budget-tahunan/scripts/susun_rkap.py",
                "--rasio", lap_json, "--out-json", rk_json, "--diam",
            )
            self.assertEqual(p_rk.returncode, 0, p_rk.stderr)
            d_rk = json.loads(rk_json.read_text(encoding="utf-8"))
            self.assertIn("musiman", d_rk["meta"]["mode_musiman"])
            self.assertGreater(d_rk["skenario"][1]["pendapatan"], 0)

            # 4) ambil_emiten.py (Python fallback zero-dep) --help
            p_em = _run(ROOT / "skills/data-emiten/scripts/ambil_emiten.py", "--help")
            self.assertEqual(p_em.returncode, 0, p_em.stderr)


if __name__ == "__main__":
    unittest.main()
