"""Uji wrapper web portal peserta (tools/portal_peserta.py)."""
from __future__ import annotations

import base64
import json
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import portal_peserta as pp  # noqa: E402


def http_req(url: str, body: dict | None = None) -> tuple[int, dict[str, str], bytes]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


class PortalPesertaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store = pp.JobStore(base_dir=Path(cls.tmp.name), max_jobs=10)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), pp.buat_handler(cls.store))
        cls.port = cls.server.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls.store.tutup()
        cls.tmp.cleanup()

    def test_index_info_dan_template(self):
        status, _, html = http_req(f"{self.base}/")
        self.assertEqual(status, 200)
        self.assertIn("Portal Peserta", html.decode("utf-8"))

        status, _, raw = http_req(f"{self.base}/api/info")
        self.assertEqual(status, 200)
        info = json.loads(raw.decode("utf-8"))
        self.assertEqual(len(info["cases"]), 4)
        self.assertEqual(len(info["pertanyaan_kesiapan"]), 8)

        status, _, tpl = http_req(f"{self.base}/api/template/template-lk.xlsx")
        self.assertEqual(status, 200)
        self.assertTrue(tpl.startswith(b"PK"))  # format zip/xlsx

    def test_healthz(self):
        status, _, raw = http_req(f"{self.base}/healthz")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(raw.decode("utf-8"))["ok"])

    def test_env_untuk_container(self):
        """HOST/PORT/NO_BROWSER/PORTAL_MAX_JOBS dibaca bila argumen tidak diberikan (Docker/Render)."""
        import os
        from unittest import mock

        tangkap = {}

        class Palsu:
            def __init__(self, addr, handler):
                tangkap["addr"] = addr
                self.server_address = addr

            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                pass

        env = {"HOST": "0.0.0.0", "PORT": "10000", "NO_BROWSER": "1", "PORTAL_MAX_JOBS": "7"}
        with mock.patch.dict(os.environ, env), mock.patch.object(pp, "ThreadingHTTPServer", Palsu),                 mock.patch.object(pp.webbrowser, "open") as buka, mock.patch.object(pp, "JobStore", wraps=pp.JobStore) as js:
            self.assertEqual(pp.main([]), 0)
        self.assertEqual(tangkap["addr"], ("0.0.0.0", 10000))
        buka.assert_not_called()
        self.assertEqual(js.call_args.kwargs["max_jobs"], 7)

    def test_emiten_fallback_python_dan_galat_jaringan_jelas(self):
        import subprocess
        from unittest import mock

        # 1) Bila kedua penarik gagal (mis. offline), kembalikan HTTP 400 JSON dengan pesan jelas.
        gagal = subprocess.CompletedProcess(["emiten"], 1, "", "GAGAL: Gagal menghubungi TradingView (simulasi offline).")
        with mock.patch.object(pp, "_run_emiten_cli", return_value=gagal):
            status, _, raw = http_req(f"{self.base}/api/emiten", {"kode": "UNVR"})
        self.assertEqual(status, 400)
        self.assertIn("TradingView", json.loads(raw.decode("utf-8"))["error"])

        # 2) Bila Node tidak tersedia, _run_emiten_cli otomatis jatuh ke ambil_emiten.py.
        p_ok = subprocess.CompletedProcess(["python"], 0, "ok", "")
        with mock.patch.object(pp.shutil, "which", return_value=None), mock.patch.object(
            pp.subprocess, "run", return_value=p_ok
        ) as m_run:
            res = pp._run_emiten_cli("daftar", "--limit", "1")
        self.assertEqual(res.returncode, 0)
        self.assertIn("ambil_emiten.py", str(m_run.call_args[0][0][1]))

    def test_laporan_analisa_sample_dan_samarkan(self):
        status, _, raw = http_req(
            f"{self.base}/api/laporan-analisa",
            {"sample_case": "01-manufaktur-garmen", "mode": "direksi", "gaya_cerita": "narasi", "samarkan": True},
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        res = json.loads(raw.decode("utf-8"))
        self.assertTrue(res["ok"])
        self.assertIn("laporan.html", res["files"])
        self.assertIn("paket-samaran.xlsx", res["files"])
        self.assertTrue(res["ringkasan"]["meta"]["samaran"])

        s_html, _, body = http_req(f"{self.base}/api/job/{res['job_id']}/laporan.html")
        self.assertEqual(s_html, 200)
        self.assertIn("Disusun dengan TQ Board Insight", body.decode("utf-8"))

        # Pastikan path traversal ditolak
        s_bad, _, _ = http_req(f"{self.base}/api/job/{res['job_id']}/../secret.txt")
        self.assertEqual(s_bad, 404)

    def test_analisis_tahunan_upload_samarkan_dan_neraca_rusak(self):
        sample_json = ROOT / "sample-data/01-manufaktur-garmen/lk-tahunan.json"
        b64 = base64.b64encode(sample_json.read_bytes()).decode("ascii")
        status, _, raw = http_req(
            f"{self.base}/api/analisis-tahunan",
            {
                "file_name": "lk.json",
                "file_b64": b64,
                "gaya": "detail",
                "metode": "rata-rata",
                "samarkan": True,
                "kesiapan": "A,B,B,C,A,B,A,C",
            },
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        res = json.loads(raw.decode("utf-8"))
        self.assertIn("brief.html", res["files"])
        self.assertIn("lk-samaran.json", res["files"])
        self.assertIn("hasil.zip", res["files"])
        self.assertTrue(res["kesiapan_md"])
        self.assertNotIn("Garmen", res["brief_md"])

        # Neraca tidak seimbang harus berhenti dengan 422
        rusak = json.loads(sample_json.read_text(encoding="utf-8"))
        rusak["neraca"]["total_aset"]["2025"] += 5000
        b64_rusak = base64.b64encode(json.dumps(rusak).encode("utf-8")).decode("ascii")
        s_err, _, err_raw = http_req(
            f"{self.base}/api/analisis-tahunan",
            {"file_name": "rusak.json", "file_b64": b64_rusak},
        )
        self.assertEqual(s_err, 422)
        err_json = json.loads(err_raw.decode("utf-8"))
        self.assertEqual(err_json["kode"], "VALIDASI_GAGAL")

    def test_uji_kas_kustom(self):
        status, _, raw = http_req(
            f"{self.base}/api/uji-kas",
            {
                "sample_case": "03-makanan-minuman",
                "horizon": 6,
                "plafon": 500,
                "batas_dscr": 1.25,
                "skenario": [{"nama": "Uji", "penjualan_pct": -15}],
            },
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        res = json.loads(raw.decode("utf-8"))
        self.assertEqual(res["data"]["horizon"], 6)
        self.assertEqual(len(res["data"]["skenario"]), 1)
        self.assertIn("Uji balik", res["md"])

    def test_konversi_csv_tahunan_ekonomi_dan_emiten_offline(self):
        csv_lk = (
            "Akun,2024,2025\n"
            "Kas dan Setara Kas,100,140\n"
            "Piutang Usaha,200,240\n"
            "Persediaan,150,170\n"
            "Total Aset Lancar,450,550\n"
            "Aset Tetap Neto,550,650\n"
            "Total Aset,1000,1200\n"
            "Utang Usaha,150,180\n"
            "Utang Bank Jangka Pendek,100,120\n"
            "Total Liabilitas Jangka Pendek,250,300\n"
            "Utang Bank Jangka Panjang,250,260\n"
            "Total Liabilitas,500,560\n"
            "Modal Saham,350,350\n"
            "Saldo Laba,150,290\n"
            "Total Ekuitas,500,640\n"
            "Penjualan Neto,1800,2100\n"
            "Beban Pokok Penjualan,1200,1380\n"
            "Beban Usaha,350,390\n"
            "Beban Bunga,40,38\n"
            "Beban Pajak Penghasilan,46,64\n"
            "Laba Bersih,164,228\n"
            "Arus Kas Operasi,190,230\n"
        ).encode("utf-8")
        st, _, raw = http_req(
            f"{self.base}/api/analisis-tahunan",
            {
                "file_name": "lk-bebas.csv",
                "file_b64": base64.b64encode(csv_lk).decode("ascii"),
                "konversi_bebas": True,
                "perusahaan": "PT Uji Format Bebas",
                "gaya": "ringkas",
            },
        )
        self.assertEqual(st, 200, raw.decode("utf-8"))
        res_t = json.loads(raw.decode("utf-8"))
        self.assertIn("rasio.json", res_t["files"])
        rasio_job = res_t["job_id"]

        tpl_ek = (ROOT / "skills" / "kondisi-ekonomi-daerah" / "templates" / "template-ekonomi-daerah.csv").read_bytes()
        st_e, _, raw_e = http_req(
            f"{self.base}/api/ekonomi-daerah",
            {
                "daerah": "Jawa Barat",
                "offline": True,
                "file_name": "daerah.csv",
                "file_b64": base64.b64encode(tpl_ek).decode("ascii"),
                "rasio_job_id": rasio_job,
                "rasio_file": "rasio.json",
            },
        )
        self.assertEqual(st_e, 200, raw_e.decode("utf-8"))
        res_e = json.loads(raw_e.decode("utf-8"))
        self.assertIn("skenario-makro.json", res_e["files"])
        self.assertIn("risiko-ekonomi.md", res_e["files"])
        self.assertTrue(len(res_e["skenario"]) >= 1)

        em_fix = (ROOT / "tests" / "fixtures" / "emiten-contoh.json").read_bytes()
        st_em, _, raw_em = http_req(
            f"{self.base}/api/emiten",
            {
                "action": "bandingkan",
                "file_name": "emiten-contoh.json",
                "file_b64": base64.b64encode(em_fix).decode("ascii"),
                "rasio_job_id": rasio_job,
                "rasio_file": "rasio.json",
            },
        )
        self.assertEqual(st_em, 200, raw_em.decode("utf-8"))
        res_em = json.loads(raw_em.decode("utf-8"))
        self.assertIn("pembanding.md", res_em["files"])
        self.assertIn("Perusahaan Anda", res_em["md"])

    @unittest.skipUnless(
        (pp.SK / "efisiensi-sdm-departemen" / "scripts" / "analisa_sdm_budget.py").is_file(),
        "membutuhkan modul efisiensi-sdm-departemen",
    )
    def test_sdm_budget_opsional(self):
        st, _, raw = http_req(
            f"{self.base}/api/sdm-budget",
            {
                "sample_case": "01-manufaktur-garmen",
                "karyawan": 120,
                "karyawan_lalu": 115,
                "departemen": [
                    {"nama": "Produksi", "karyawan": 75},
                    {"nama": "Penjualan", "karyawan": 25},
                    {"nama": "Umum", "karyawan": 20},
                ],
            },
        )
        self.assertEqual(st, 200, raw.decode("utf-8"))
        res = json.loads(raw.decode("utf-8"))
        self.assertIn("sdm-budget.json", res["files"])

    @unittest.skipUnless(
        (pp.ROOT / "tools" / "susun_report_kombinasi.py").is_file(),
        "membutuhkan tools/susun_report_kombinasi.py",
    )
    def test_report_kombinasi_opsional(self):
        st_t, _, raw_t = http_req(
            f"{self.base}/api/analisis-tahunan",
            {"sample_case": "01-manufaktur-garmen", "gaya": "ringkas"},
        )
        self.assertEqual(st_t, 200)
        res_t = json.loads(raw_t.decode("utf-8"))
        st_k, _, raw_k = http_req(
            f"{self.base}/api/report-kombinasi",
            {
                "judul": "Paket Uji Portal",
                "sumber": {
                    "rasio": {"job_id": res_t["job_id"], "file": "rasio.json"},
                    "gejala": {"job_id": res_t["job_id"], "file": "gejala.json"},
                },
            },
        )
        self.assertEqual(st_k, 200, raw_k.decode("utf-8"))
        res_k = json.loads(raw_k.decode("utf-8"))
        self.assertIn("report-kombinasi.html", res_k["files"])

    def test_paket_ai_web_gabungan_dan_peringatan_privasi(self):
        st_info, _, raw_info = http_req(f"{self.base}/api/info")
        self.assertEqual(st_info, 200)
        info = json.loads(raw_info.decode("utf-8"))
        self.assertGreaterEqual(len(info.get("ai_presets", [])), 4)

        st_b, _, raw_b = http_req(
            f"{self.base}/api/laporan-analisa",
            {"sample_case": "02-distribusi-fmcg", "mode": "direksi", "samarkan": False},
        )
        self.assertEqual(st_b, 200, raw_b.decode("utf-8"))
        res_b = json.loads(raw_b.decode("utf-8"))
        self.assertIn("laporan-ringkas.md", res_b["files"])
        self.assertIn("15 KPI Utama", res_b["ringkas_md"])

        st_t, _, raw_t = http_req(
            f"{self.base}/api/analisis-tahunan",
            {"sample_case": "02-distribusi-fmcg", "gaya": "ringkas"},
        )
        self.assertEqual(st_t, 200, raw_t.decode("utf-8"))
        res_t = json.loads(raw_t.decode("utf-8"))

        st_ai, _, raw_ai = http_req(
            f"{self.base}/api/paket-ai",
            {
                "preset": "konsultan",
                "konteks": "Fokus rapat pada perbaikan piutang ritel modern.",
                "sumber": {
                    "laporan": {"job_id": res_b["job_id"], "file": "laporan.json"},
                    "brief": {"job_id": res_t["job_id"], "file": "brief.md"},
                    "gejala": {"job_id": res_t["job_id"], "file": "gejala.json"},
                },
            },
        )
        self.assertEqual(st_ai, 200, raw_ai.decode("utf-8"))
        res_ai = json.loads(raw_ai.decode("utf-8"))
        self.assertEqual(res_ai["preset"], "konsultan")
        self.assertEqual(len(res_ai["modul_tercakup"]), 3)
        self.assertEqual(res_ai["peringatan_privasi"], "")
        self.assertIn("DILARANG", res_ai["prompt_lengkap"])
        self.assertIn("piutang ritel modern", res_ai["prompt_lengkap"])
        self.assertIn("paket-ai-web.md", res_ai["files"])

        s_dl, _, dl_bytes = http_req(f"{self.base}/api/job/{res_ai['job_id']}/paket-ai-web.md")
        self.assertEqual(s_dl, 200)
        self.assertIn("CORPORATE HEALTH CHECK", dl_bytes.decode("utf-8"))

        sample_json = ROOT / "sample-data/01-manufaktur-garmen/lk-tahunan.json"
        b64 = base64.b64encode(sample_json.read_bytes()).decode("ascii")
        st_u, _, raw_u = http_req(
            f"{self.base}/api/analisis-tahunan",
            {"file_name": "asli.json", "file_b64": b64, "samarkan": False},
        )
        self.assertEqual(st_u, 200, raw_u.decode("utf-8"))
        res_u = json.loads(raw_u.decode("utf-8"))

        st_ai2, _, raw_ai2 = http_req(
            f"{self.base}/api/paket-ai",
            {"preset": "direksi", "sumber": {"rasio": {"job_id": res_u["job_id"], "file": "rasio.json"}}},
        )
        self.assertEqual(st_ai2, 200, raw_ai2.decode("utf-8"))
        res_ai2 = json.loads(raw_ai2.decode("utf-8"))
        self.assertTrue(bool(res_ai2["peringatan_privasi"]))
        self.assertIn("Samarkan angka", res_ai2["peringatan_privasi"])

    def test_galat_internal_tetap_kembali_json_500(self):
        with unittest.mock.patch.object(pp, "susun_paket_ai", side_effect=RuntimeError("simulasi galat internal")):
            st, _, raw = http_req(f"{self.base}/api/paket-ai", {"preset": "direksi", "sumber": {}})
        self.assertEqual(st, 500)
        body = json.loads(raw.decode("utf-8"))
        self.assertFalse(body["ok"])
        self.assertEqual(body["kode"], "GALAT_INTERNAL")
        # Rincian galat (jalur berkas, isi pengecualian) tidak boleh bocor ke peserta.
        self.assertNotIn("simulasi galat internal", body["error"])
        self.assertIn("galat internal", body["error"])


if __name__ == "__main__":
    unittest.main()
