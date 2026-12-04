"""Uji pengaman portal terhadap masukan peserta: CSRF, DNS rebinding, datamart bersama, SSRF, batas permintaan, zip bomb."""
from __future__ import annotations

import csv
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import portal_peserta as pp  # noqa: E402

TOKEN = "token-admin-uji-1234567890"


class Server:
    def __init__(self, **kw):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = pp.JobStore(base_dir=Path(self.tmp.name), max_jobs=10)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), pp.buat_handler(self.store, **kw))
        self.port = self.srv.server_address[1]
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def req(self, method, path, body=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"Host": f"127.0.0.1:{self.port}"}
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        try:
            conn.request(method, path, body=data, headers=h)
            r = conn.getresponse()
            isi = r.read()
            try:
                return r.status, json.loads(isi.decode("utf-8") or "{}")
            except ValueError:
                return r.status, {}
        finally:
            conn.close()

    def tutup(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.t.join(timeout=5)
        self.store.tutup()
        self.tmp.cleanup()


class KeamananPortal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Server(admin_token=TOKEN)

    @classmethod
    def tearDownClass(cls):
        cls.s.tutup()

    def test_csrf_origin_lain_ditolak(self):
        st, body = self.s.req("POST", "/api/paket-ai", {"preset": "direksi", "sumber": {}},
                              headers={"Origin": "https://situs-jahat.example"})
        self.assertEqual(st, 403)
        self.assertFalse(body["ok"])
        st, _ = self.s.req("DELETE", "/api/datamart/gaji/1", headers={"Origin": "https://situs-jahat.example"})
        self.assertEqual(st, 403)

    def test_bukan_json_ditolak(self):
        # Form HTML biasa (text/plain) tidak bisa dipakai untuk memicu API dari situs lain.
        st, _ = self.s.req("POST", "/api/paket-ai", raw=b'{"preset":"direksi"}', headers={"Content-Type": "text/plain"})
        self.assertEqual(st, 415)

    def test_datamart_bersama_tidak_bisa_diubah_dari_luar(self):
        luar = {"Host": "portal.contoh.example"}  # meniru akses lewat domain publik / DNS rebinding
        st, body = self.s.req("POST", "/api/datamart/gaji", {"industri": "x"}, headers=luar)
        self.assertEqual((st, body.get("kode")), (403, "BUTUH_ADMIN"))
        st, body = self.s.req("POST", "/api/datamart/gaji/sinkron-api", {}, headers=luar)
        self.assertEqual((st, body.get("kode")), (403, "BUTUH_ADMIN"))
        st, body = self.s.req("DELETE", "/api/datamart/gaji/1", headers=luar)
        self.assertEqual((st, body.get("kode")), (403, "BUTUH_ADMIN"))
        # Token salah tetap ditolak; token benar lolos pemeriksaan izin (hasil akhirnya bergantung isi permintaan).
        st, body = self.s.req("DELETE", "/api/datamart/gaji/1", headers={**luar, "X-Admin-Token": "salah"})
        self.assertEqual(body.get("kode"), "BUTUH_ADMIN")
        with mock.patch.object(pp, "hapus_datamart_gaji", return_value=(200, {"ok": True})) as hapus:
            st, body = self.s.req("DELETE", "/api/datamart/gaji/1", headers={**luar, "X-Admin-Token": TOKEN})
        self.assertEqual(st, 200)
        hapus.assert_called_once_with("1")

    def test_datamart_get_dari_luar_tanpa_jalur_server_dan_tanpa_simpan(self):
        dipanggil = {}

        def palsu(sub, qs):
            dipanggil.update(qs)
            return 200, {"ok": True, "db_path": "/app/datamart/gaji_industri.db", "data": []}

        with mock.patch.object(pp, "ambil_datamart_gaji", side_effect=palsu):
            st, body = self.s.req("GET", "/api/datamart/gaji?simpan_api=1&api_url=http://169.254.169.254/",
                                  headers={"Host": "portal.contoh.example"})
        self.assertEqual(st, 200)
        self.assertNotIn("db_path", body)
        self.assertEqual(dipanggil.get("simpan_api"), ["0"])
        self.assertNotIn("api_url", dipanggil)

    def test_api_url_kustom_dibuang_bawaan(self):
        d = pp.bersihkan_api_kustom({"api_url": "http://169.254.169.254/", "api_key": "k", "bps_key": "b", "kota": "Bandung"})
        self.assertEqual(d, {"kota": "Bandung"})
        with mock.patch.dict(os.environ, {"PORTAL_IZINKAN_API_KUSTOM": "1"}):
            self.assertIn("api_url", pp.bersihkan_api_kustom({"api_url": "https://x"}))

    def test_kode_emiten_berisi_perintah_ditolak(self):
        with mock.patch.object(pp, "_run_emiten_cli") as cli:
            st, body = self.s.req("POST", "/api/emiten", {"kode": "UNVR --out=/etc/passwd"})
        self.assertEqual(st, 400)
        cli.assert_not_called()

    def test_zip_bomb_ditolak(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("xl/isi.xml", b"0" * (2 * 1024 * 1024))
        with mock.patch.object(pp, "BATAS_ISI_ZIP", 1024 * 1024):
            self.assertFalse(pp.zip_aman(buf.getvalue()))
        self.assertTrue(pp.zip_aman(buf.getvalue()))
        self.assertTrue(pp.zip_aman(b"bukan zip"))

    def test_header_keamanan(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=30)
        try:
            conn.request("GET", "/")
            r = conn.getresponse()
            r.read()
            self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(r.getheader("Referrer-Policy"), "no-referrer")
        finally:
            conn.close()


class BatasPermintaan(unittest.TestCase):
    def test_429_setelah_melewati_batas(self):
        s = Server(batas_per_menit=3)
        try:
            hasil = [s.req("GET", "/api/tidak-ada")[0] for _ in range(4)]
        finally:
            s.tutup()
        self.assertEqual(hasil[:3], [404, 404, 404])
        self.assertEqual(hasil[3], 429)


class SanitasiKeluaran(unittest.TestCase):
    def test_laporan_html_menetralkan_tag_dari_data(self):
        teks = (ROOT / "skills/laporan-analisa/templates/laporan.html").read_text(encoding="utf-8")
        self.assertIn("const D = bersihkan(window.__LAPORAN__)", teks)
        self.assertIn("bersihkan(await resp.json())", teks)

    def test_csv_datamart_tanpa_formula(self):
        sys.path.insert(0, str(ROOT / "skills/benchmark-gaji-industri/scripts"))
        import datamart_gaji as dg  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "g.db"
            out = Path(tmp) / "g.csv"
            dg.init_datamart(db, seed=False)
            dg.upsert_benchmark({"nama_industri": "=HYPERLINK(\"http://x.example\",\"klik\")", "wilayah": "jawa barat",
                                 "sumber": "+cmd|' /C calc'!A0", "catatan": "@SUM(1+1)",
                                 "gaji_per_karyawan_bulan_median_jt": 6}, db_path=db)
            hasil = dg.ekspor_datamart(out, db_path=db)
            self.assertTrue(hasil.get("ok"), hasil)
            isi = out.read_text(encoding="utf-8")
            self.assertIn("'@SUM(1+1)", isi)
            self.assertIn("'+cmd", isi)
            with out.open(encoding="utf-8") as f:
                for baris in csv.reader(f):
                    for sel in baris:
                        self.assertFalse(sel[:1] in ("=", "+", "@"), sel)


if __name__ == "__main__":
    unittest.main()
