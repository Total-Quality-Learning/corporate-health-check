"""Uji skill benchmark-gaji-industri: Datamart SQLite, API Fallback otomatis, analitik gaji, dan REST API Portal."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / "skills"
BGI_SCRIPTS = SK / "benchmark-gaji-industri" / "scripts"
DATAMART_SCRIPT = BGI_SCRIPTS / "datamart_gaji.py"
ANALISA_SCRIPT = BGI_SCRIPTS / "analisa_gaji_industri.py"
TEMPLATE_DM = SK / "benchmark-gaji-industri" / "templates" / "template-datamart-gaji.csv"
SDM_SCRIPT = SK / "efisiensi-sdm-departemen" / "scripts" / "analisa_sdm_budget.py"
RASIO_SCRIPT = SK / "baca-laporan-keuangan" / "scripts" / "hitung_rasio.py"
LAPORAN_SCRIPT = SK / "laporan-analisa" / "scripts" / "susun_laporan.py"
KOMBINASI_SCRIPT = ROOT / "tools" / "susun_report_kombinasi.py"
SAMPLE_GARMEN = ROOT / "sample-data" / "01-manufaktur-garmen"
SAMPLE_MAMIN = ROOT / "sample-data" / "03-makanan-minuman"

sys.path.insert(0, str(ROOT / "tools"))
import portal_peserta as portal  # noqa: E402


def run(*args, env: dict[str, str] | None = None):
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        [sys.executable, *map(str, args)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=merged_env,
    )


class _MockSalaryApiServer:
    """Server REST API tiruan untuk menguji fallback otomatis saat datamart tidak cocok."""

    def __init__(self, expected_token: str = "rahasia123"):
        self.expected_token = expected_token
        self.calls: list[dict] = []
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                parsed = urllib.parse.urlparse(self.path)
                qs = urllib.parse.parse_qs(parsed.query)
                auth = self.headers.get("Authorization", "")
                ind = (qs.get("industri") or [""])[0]
                wil = (qs.get("wilayah") or ["nasional"])[0]
                parent.calls.append({"path": self.path, "auth": auth, "industri": ind, "wilayah": wil})

                if parent.expected_token and auth != f"Bearer {parent.expected_token}":
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"ok": false, "error": "Unauthorized"}')
                    return

                if "panel surya" in ind.lower() or "solar" in ind.lower():
                    body = {
                        "ok": True,
                        "data": {
                            "kode_industri": "energi_panel_surya",
                            "nama_industri": "Manufaktur & EPC Panel Surya",
                            "sektor": "Energi Terbarukan",
                            "sinonim": "panel surya,solar,plts,fotovoltaik",
                            "kode_wilayah": "nasional",
                            "skala_usaha": "menengah",
                            "tahun": 2025,
                            "porsi_gaji_pendapatan_min": 11.0,
                            "porsi_gaji_pendapatan_median": 15.0,
                            "porsi_gaji_pendapatan_max": 21.0,
                            "porsi_gaji_laba_kotor_median": 48.0,
                            "gaji_per_karyawan_bulan_min_jt": 7.0,
                            "gaji_per_karyawan_bulan_median_jt": 9.5,
                            "gaji_per_karyawan_bulan_max_jt": 13.0,
                            "pendapatan_per_karyawan_tahun_median_jt": 780.0,
                            "sumber": "API Survei Energi Terbarukan 2025",
                            "departemen": [
                                {
                                    "kategori_fungsi": "produksi",
                                    "gaji_bulanan_min_jt": 6.5,
                                    "gaji_bulanan_median_jt": 8.5,
                                    "gaji_bulanan_max_jt": 11.5,
                                    "porsi_headcount_median_pct": 60.0,
                                }
                            ],
                        },
                    }
                    raw = json.dumps(body).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return

                raw = json.dumps({"ok": False, "found": False}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1/benchmark-gaji"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class BenchmarkGajiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="chc-bgi-test-"))
        cls.rasio_json = cls.tmp / "rasio-garmen.json"
        r = run(RASIO_SCRIPT, SAMPLE_GARMEN / "lk-tahunan.json", "--out-json", cls.rasio_json, "--diam")
        assert r.returncode == 0, r.stderr

        cls.lap_json = cls.tmp / "laporan-mamin.json"
        r2 = run(
            LAPORAN_SCRIPT,
            SAMPLE_MAMIN / "Data-Keuangan-Bulanan.xlsx",
            "--out",
            cls.tmp / "lap.html",
            "--json",
            cls.lap_json,
            "--diam",
        )
        assert r2.returncode == 0, r2.stderr

    def test_datamart_init_cari_dan_miss(self):
        db = self.tmp / "dm1.db"
        r = run(DATAMART_SCRIPT, "--db", db, "init")
        self.assertEqual(r.returncode, 0, r.stderr)
        info = json.loads(r.stdout)
        self.assertGreaterEqual(info["jumlah_industri"], 12)
        self.assertGreaterEqual(info["jumlah_wilayah"], 12)

        # Cari dengan sinonim + wilayah Jakarta (faktor 1.25)
        r_hit = run(DATAMART_SCRIPT, "--db", db, "cari", "--industri", "konveksi", "--wilayah", "DKI Jakarta", "--offline")
        self.assertEqual(r_hit.returncode, 0, r_hit.stderr)
        hit = json.loads(r_hit.stdout)
        self.assertTrue(hit["cocok"])
        self.assertEqual(hit["benchmark"]["kode_industri"], "manufaktur_garmen")
        self.assertAlmostEqual(hit["benchmark"]["faktor_penyesuaian_wilayah"], 1.25, 2)
        self.assertAlmostEqual(
            hit["benchmark"]["gaji_per_karyawan_bulan_median_jt_adj"],
            round(hit["benchmark"]["gaji_per_karyawan_bulan_median_jt"] * 1.25, 2),
            2,
        )

        # Cari industri yang tidak ada -> MISS
        r_miss = run(DATAMART_SCRIPT, "--db", db, "cari", "--industri", "eksplorasi antariksa", "--offline")
        self.assertEqual(r_miss.returncode, 0, r_miss.stderr)
        miss = json.loads(r_miss.stdout)
        self.assertFalse(miss["cocok"])

    def test_datamart_impor_csv_excel_tambah_ekspor_dan_hapus(self):
        db = self.tmp / "dm2.db"
        run(DATAMART_SCRIPT, "--db", db, "init")

        # Impor CSV template
        r_csv = run(DATAMART_SCRIPT, "--db", db, "impor", TEMPLATE_DM)
        self.assertEqual(r_csv.returncode, 0, r_csv.stderr)
        imp_csv = json.loads(r_csv.stdout)
        self.assertEqual(imp_csv["jumlah_diimpor"], 2)

        # Impor Excel (.xlsx)
        xlsx = self.tmp / "impor-gaji.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([
            "kode_industri", "nama_industri", "sektor", "sinonim", "kode_wilayah", "skala_usaha", "tahun",
            "porsi_gaji_pendapatan_min", "porsi_gaji_pendapatan_median", "porsi_gaji_pendapatan_max",
            "gaji_per_karyawan_bulan_min_jt", "gaji_per_karyawan_bulan_median_jt", "gaji_per_karyawan_bulan_max_jt",
            "sumber",
        ])
        ws.append([
            "bengkel_mobil", "Bengkel & Servis Otomotif", "Jasa Otomotif", "bengkel,servis mobil,auto care",
            "surabaya", "menengah", 2025, 18.0, 24.0, 31.0, 4.8, 6.2, 8.5, "Survei Bengkel 2025",
        ])
        wb.save(xlsx)

        r_xl = run(DATAMART_SCRIPT, "--db", db, "impor", xlsx)
        self.assertEqual(r_xl.returncode, 0, r_xl.stderr)
        imp_xl = json.loads(r_xl.stdout)
        self.assertEqual(imp_xl["jumlah_diimpor"], 1)
        rec_id = imp_xl["rincian"][0]["id"]

        # Cari industri baru dari Excel
        r_cari = run(DATAMART_SCRIPT, "--db", db, "cari", "--industri", "servis mobil", "--offline")
        self.assertTrue(json.loads(r_cari.stdout)["cocok"])

        # Ekspor JSON dan CSV
        ek_json = self.tmp / "ekspor.json"
        ek_csv = self.tmp / "ekspor.csv"
        self.assertEqual(run(DATAMART_SCRIPT, "--db", db, "ekspor", "--out", ek_json).returncode, 0)
        self.assertEqual(run(DATAMART_SCRIPT, "--db", db, "ekspor", "--out", ek_csv).returncode, 0)
        self.assertTrue(ek_json.is_file() and ek_csv.is_file())

        # Hapus baris kustom
        r_del = run(DATAMART_SCRIPT, "--db", db, "hapus", "--id", str(rec_id))
        self.assertEqual(r_del.returncode, 0, r_del.stderr)
        self.assertTrue(json.loads(r_del.stdout)["ok"])

    def test_fallback_api_otomatis_dan_simpan_ke_datamart(self):
        db = self.tmp / "dm-api.db"
        mock_api = _MockSalaryApiServer(expected_token="rahasia123")
        try:
            out_md = self.tmp / "panel-surya.md"
            out_json = self.tmp / "panel-surya.json"
            r = run(
                ANALISA_SCRIPT,
                "--db", db,
                "--industri", "panel surya",
                "--wilayah", "DKI Jakarta",
                "--rasio", self.rasio_json,
                "--karyawan", "100",
                "--biaya-gaji-tahunan", "14400",
                "--api-url", mock_api.url,
                "--api-key", "rahasia123",
                "--out-md", out_md,
                "--out-json", out_json,
                "--diam",
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(len(mock_api.calls), 1)
            self.assertEqual(mock_api.calls[0]["auth"], "Bearer rahasia123")

            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertTrue(data["pencarian_datamart_api"]["cocok"])
            self.assertEqual(data["pencarian_datamart_api"]["sumber_pencarian"], "api_fallback_tersimpan")
            self.assertTrue(data["pencarian_datamart_api"]["api_fallback"]["disimpan_ke_datamart"])
            self.assertEqual(data["pencarian_datamart_api"]["benchmark"]["kode_industri"], "energi_panel_surya")
            self.assertTrue(data["analisis"]["benchmark_tersedia"])

            # Panggilan kedua dengan --offline harus langsung HIT dari Datamart (tanpa panggil API lagi)
            out_json2 = self.tmp / "panel-surya-offline.json"
            r2 = run(
                ANALISA_SCRIPT,
                "--db", db,
                "--industri", "panel surya",
                "--wilayah", "DKI Jakarta",
                "--rasio", self.rasio_json,
                "--karyawan", "100",
                "--biaya-gaji-tahunan", "14400",
                "--offline",
                "--out-json", out_json2,
                "--diam",
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(len(mock_api.calls), 1)
            data2 = json.loads(out_json2.read_text(encoding="utf-8"))
            self.assertTrue(data2["pencarian_datamart_api"]["cocok"])
            self.assertEqual(data2["pencarian_datamart_api"]["sumber_pencarian"], "datamart")
        finally:
            mock_api.close()

    def test_perlu_data_saat_offline_dan_tidak_cocok(self):
        db = self.tmp / "dm-miss.db"
        out_md = self.tmp / "miss.md"
        out_json = self.tmp / "miss.json"
        r = run(
            ANALISA_SCRIPT,
            "--db", db,
            "--industri", "industri fiktif tak dikenal",
            "--rasio", self.rasio_json,
            "--karyawan", "50",
            "--biaya-gaji-tahunan", "4000",
            "--offline",
            "--out-md", out_md,
            "--out-json", out_json,
            "--diam",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertFalse(data["analisis"]["benchmark_tersedia"])
        self.assertEqual(data["analisis"]["status_keseluruhan"], "Perlu data")
        md = out_md.read_text(encoding="utf-8")
        self.assertIn("PERLU DATA", md)
        self.assertIn("Disusun dengan TQ Board Insight | totalquality.co.id", md)

    def test_analisa_lengkap_departemen_laporan_bulanan_sdm_dan_kombinasi(self):
        db = self.tmp / "dm-full.db"
        csv_sdm = self.tmp / "sdm-garmen.csv"
        csv_sdm.write_text(
            "departemen,kategori_fungsi,karyawan_kini,karyawan_lalu,biaya_sdm_tahunan,anggaran_tahun_depan\n"
            "Produksi Jahit,produksi,80,75,4800,5100\n"
            "Penjualan,penjualan,15,14,1620,1700\n"
            "Gudang,gudang_logistik,15,14,1080,1150\n"
            "Keuangan,keuangan_adm,10,9,1080,1120\n",
            encoding="utf-8",
        )
        out_md = self.tmp / "bg-garmen.md"
        out_json = self.tmp / "bg-garmen.json"
        r = run(
            ANALISA_SCRIPT,
            "--db", db,
            "--industri", "manufaktur garmen",
            "--wilayah", "Jawa Barat",
            "--rasio", self.rasio_json,
            "--input", csv_sdm,
            "--offline",
            "--out-md", out_md,
            "--out-json", out_json,
            "--diam",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(out_json.read_text(encoding="utf-8"))
        lk = json.loads((SAMPLE_GARMEN / "lk-tahunan.json").read_text(encoding="utf-8"))
        pend_2025 = lk["laba_rugi"]["pendapatan"]["2025"]
        tot_gaji = 4800 + 1620 + 1080 + 1080  # 8580 juta
        self.assertAlmostEqual(res["analisis"]["aktual"]["biaya_gaji_tahunan_juta"], tot_gaji, 2)
        self.assertAlmostEqual(res["analisis"]["aktual"]["porsi_gaji_pendapatan_pct"], tot_gaji / pend_2025 * 100.0, 1)
        self.assertEqual(len(res["analisis"]["perbandingan_departemen"]), 4)
        self.assertIn("selisih_vs_median_tahunan_juta", res["analisis"]["dampak_rupiah"])

        # Uji dengan laporan.json (bulanan)
        r_bln = run(
            ANALISA_SCRIPT,
            "--db", db,
            "--industri", "makanan minuman",
            "--rasio", self.lap_json,
            "--karyawan", "120",
            "--biaya-gaji-bulanan", "900",
            "--offline",
            "--gaya", "checklist",
        )
        self.assertEqual(r_bln.returncode, 0, r_bln.stderr)
        self.assertIn("- [", r_bln.stdout)

        # Uji integrasi langsung pada analisa_sdm_budget.py --industri
        sdm_out = self.tmp / "sdm-dengan-bench.json"
        r_sdm = run(
            SDM_SCRIPT,
            "--rasio", self.rasio_json,
            "--input", csv_sdm,
            "--industri", "manufaktur garmen",
            "--wilayah", "Jawa Barat",
            "--db", db,
            "--offline",
            "--out-json", sdm_out,
            "--diam",
        )
        self.assertEqual(r_sdm.returncode, 0, r_sdm.stderr)
        sdm_data = json.loads(sdm_out.read_text(encoding="utf-8"))
        self.assertIn("benchmark_gaji_industri", sdm_data)
        self.assertTrue(sdm_data["benchmark_gaji_industri"]["pencarian_datamart_api"]["cocok"])

        # Uji integrasi pada susun_report_kombinasi.py --benchmark-gaji
        komb_html = self.tmp / "komb.html"
        komb_md = self.tmp / "komb.md"
        r_komb = run(
            KOMBINASI_SCRIPT,
            "--rasio", self.rasio_json,
            "--benchmark-gaji", out_json,
            "--out", komb_html,
            "--out-md", komb_md,
            "--diam",
        )
        self.assertEqual(r_komb.returncode, 0, r_komb.stderr)
        self.assertIn("Benchmark Biaya Gaji Industri", komb_html.read_text(encoding="utf-8"))
        self.assertIn("Benchmark Biaya Gaji Industri", komb_md.read_text(encoding="utf-8"))

    def test_portal_rest_api_datamart_dan_benchmark_gaji(self):
        db = self.tmp / "dm-portal.db"
        mock_api = _MockSalaryApiServer(expected_token="tok99")
        store = portal.JobStore()
        server = ThreadingHTTPServer(("127.0.0.1", 0), portal.buat_handler(store))
        base = f"http://127.0.0.1:{server.server_address[1]}"
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()

        def req(method: str, path: str, body: dict | None = None):
            raw = json.dumps(body).encode("utf-8") if body is not None else None
            hdrs = {"Content-Type": "application/json"} if raw is not None else {}
            r = urllib.request.Request(base + path, data=raw, headers=hdrs, method=method)
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            # API kustom dari peserta dimatikan bawaan (cegah SSRF); tes ini menyalakannya secara sadar.
            with mock.patch.dict(os.environ, {"CHC_DATAMART_GAJI_DB": str(db), "PORTAL_IZINKAN_API_KUSTOM": "1"}):
                # 1. Info fitur & template
                st, info = req("GET", "/api/info")
                self.assertEqual(st, 200)
                self.assertTrue(info["fitur"]["benchmark_gaji"])
                self.assertTrue(info["fitur"]["datamart_gaji"])

                # 2. Daftar industri & benchmark datamart
                st, dm_ind = req("GET", "/api/datamart/gaji/industri")
                self.assertEqual(st, 200)
                self.assertGreaterEqual(len(dm_ind["industri"]), 12)

                # 3. POST upsert 1 record JSON ke datamart
                st, up = req("POST", "/api/datamart/gaji", {
                    "kode_industri": "laundry_industri",
                    "nama_industri": "Jasa Laundry Industri & Hotel",
                    "sektor": "Jasa",
                    "sinonim": "laundry,binatu",
                    "porsi_gaji_pendapatan_min": 22.0,
                    "porsi_gaji_pendapatan_median": 28.0,
                    "porsi_gaji_pendapatan_max": 35.0,
                    "gaji_per_karyawan_bulan_min_jt": 3.8,
                    "gaji_per_karyawan_bulan_median_jt": 4.9,
                    "gaji_per_karyawan_bulan_max_jt": 6.2,
                    "sumber": "API Portal Test",
                })
                self.assertEqual(st, 200)
                self.assertTrue(up["ok"])
                rec_id = up["id"]

                # 4. POST impor CSV base64 ke datamart
                csv_b64 = base64.b64encode(TEMPLATE_DM.read_bytes()).decode("ascii")
                st, imp = req("POST", "/api/datamart/gaji", {
                    "file_name": "template-datamart-gaji.csv",
                    "file_b64": f"data:text/csv;base64,{csv_b64}",
                })
                self.assertEqual(st, 200)
                self.assertEqual(imp["jumlah_diimpor"], 2)

                # 5. POST sinkron-api (fallback API otomatis saat tidak ada di datamart)
                st, sync = req("POST", "/api/datamart/gaji/sinkron-api", {
                    "industri": "panel surya",
                    "wilayah": "DKI Jakarta",
                    "api_url": mock_api.url,
                    "api_key": "tok99",
                    "simpan_api": True,
                })
                self.assertEqual(st, 200)
                self.assertTrue(sync["cocok"])
                self.assertEqual(sync["sumber_pencarian"], "api_fallback_tersimpan")

                # 6. POST /api/benchmark-gaji memakai data yang baru disimpan di datamart (offline)
                st, bg = req("POST", "/api/benchmark-gaji", {
                    "sample_case": "01-manufaktur-garmen",
                    "industri": "panel surya",
                    "wilayah": "DKI Jakarta",
                    "karyawan": 100,
                    "biaya_gaji_tahunan": 14400,
                    "offline": True,
                })
                self.assertEqual(st, 200)
                self.assertTrue(bg["ok"])
                self.assertEqual(bg["data"]["pencarian_datamart_api"]["sumber_pencarian"], "datamart")
                self.assertIn("Manufaktur & EPC Panel Surya", bg["md"])

                # 7. DELETE /api/datamart/gaji/<id>
                st, d_res = req("DELETE", f"/api/datamart/gaji/{rec_id}")
                self.assertEqual(st, 200)
                self.assertTrue(d_res["ok"])
        finally:
            server.shutdown()
            server.server_close()
            store.tutup()
            mock_api.close()

    def test_laporan_html_interaktif_harga_usd_sdm_dan_emiten(self):
        out_html = self.tmp / "lap-interaktif.html"
        out_json = self.tmp / "lap-interaktif.json"
        em_fixture = ROOT / "tests" / "fixtures" / "emiten-contoh.json"
        bg_json = self.tmp / "bg-for-lap.json"
        r_bg = run(
            ANALISA_SCRIPT,
            "--db", self.tmp / "dm-lap.db",
            "--industri", "makanan minuman",
            "--wilayah", "Surabaya",
            "--rasio", self.lap_json,
            "--karyawan", "120",
            "--biaya-gaji-bulanan", "900",
            "--offline",
            "--out-json", bg_json,
            "--diam",
        )
        self.assertEqual(r_bg.returncode, 0, r_bg.stderr)

        r = run(
            LAPORAN_SCRIPT,
            SAMPLE_MAMIN / "Data-Keuangan-Bulanan.xlsx",
            "--out", out_html,
            "--json", out_json,
            "--emiten", em_fixture,
            "--benchmark-gaji", bg_json,
            "--diam",
        )
        self.assertEqual(r.returncode, 0, r.stderr)

        vm = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertIn("simulasi_basis", vm)
        self.assertIn("domain_biaya", vm)
        self.assertIn("ytd", vm["simulasi_basis"]["periode"])
        self.assertGreater(vm["simulasi_basis"]["periode"]["ytd"]["pendapatan"], 0)
        self.assertGreaterEqual(len(vm["eksternal"]["datamart_gaji"]["industri"]), 12)
        self.assertIsNotNone(vm["eksternal"]["emiten"])
        self.assertIsNotNone(vm["eksternal"]["benchmark_gaji"])

        self.assertIn("emiten_snapshot", vm["eksternal"])
        self.assertGreaterEqual(vm["eksternal"]["emiten_snapshot"]["jumlah"], 100)

        # Verifikasi analisa biaya per pos domain & 15 skenario bisnis lintas domain
        dom_ytd = vm["domain_biaya"]["ytd"]
        self.assertEqual(len(dom_ytd["struktur"]), 6)
        self.assertEqual(len(dom_ytd["skenario"]), 15)
        sk_map = {s["skenario"]: s for s in dom_ytd["skenario"]}
        self.assertLess(sk_map["Penurunan sales -10%"]["dampak_laba"], 0)
        self.assertGreater(sk_map["Kenaikan sales +10%"]["dampak_laba"], 0)
        self.assertGreater(sk_map["Harga jual dinaikkan +5%"]["dampak_laba"], 0)
        self.assertLess(sk_map["BBM & ongkos kirim mahal (+20%)"]["dampak_laba"], 0)
        self.assertLess(sk_map["Harga bahan baku naik +10%"]["dampak_laba"], 0)

        html = out_html.read_text(encoding="utf-8")
        for wajib in (
            "Simulasi Domain, Harga & USD",
            "SDM & Emiten",
            "Peta Struktur Biaya per Pos Domain",
            "Matriks Skenario Bisnis per Pos Domain",
            "BBM Mahal +25%",
            "Harga Aku Naikkan +5%",
            "Sensitivitas terhadap Kurs USD",
            "Matriks Sensitivitas 2D",
            "Perbandingan Emiten Sejenis",
            "Cek Datamart / API Fallback",
            "Bekerja 100% Offline walau TradingView Diblokir",
        ):
            self.assertIn(wajib, html)

    def test_emiten_fallback_snapshot_saat_tradingview_diblokir(self):
        ae_script = SK / "data-emiten" / "scripts" / "ambil_emiten.py"
        ringkas_script = SK / "data-emiten" / "scripts" / "ringkas_emiten.py"
        out_em = self.tmp / "emiten-offline.json"

        # 1. Mode --offline Python: daftar & ambil tetap berjalan dari Snapshot Lokal
        r_daf = run(ae_script, "daftar", "--cari", "makanan", "--limit", "5", "--offline")
        self.assertEqual(r_daf.returncode, 0, r_daf.stderr)
        self.assertIn("ICBP", r_daf.stdout)

        r_amb = run(ae_script, "ambil", "ICBP", "MYOR", "UNVR", "--offline", "--out", out_em)
        self.assertEqual(r_amb.returncode, 0, r_amb.stderr)
        em_data = json.loads(out_em.read_text(encoding="utf-8"))
        self.assertEqual(len(em_data["emiten"]), 3)
        self.assertIn("Snapshot Lokal Emiten IDX", em_data["sumber"])

        # 2. Ringkas emiten hasil snapshot dengan rasio perusahaan
        r_ring = run(ringkas_script, out_em, "--rasio", self.rasio_json)
        self.assertEqual(r_ring.returncode, 0, r_ring.stderr)
        self.assertIn("ICBP", r_ring.stdout)
        self.assertIn("Median", r_ring.stdout)

        # 3. Simulasi TradingView diblokir secara otomatis -> jatuh ke snapshot tanpa crash
        sys.path.insert(0, str(ae_script.parent))
        import ambil_emiten as ae_mod  # noqa: E402
        out_blk = self.tmp / "emiten-blocked.json"
        with mock.patch.object(ae_mod, "screener", side_effect=RuntimeError("HTTP 403 Blocked")):
            rc = ae_mod.main(["ambil", "ICBP", "INDF", "--out", str(out_blk)])
        self.assertEqual(rc, 0)
        blk_data = json.loads(out_blk.read_text(encoding="utf-8"))
        self.assertEqual(set(blk_data["emiten"].keys()), {"ICBP", "INDF"})
        self.assertIn("Snapshot Lokal Emiten IDX", blk_data["sumber"])


if __name__ == "__main__":
    unittest.main()
