"""Uji analisa HPP lanjutan laporan-analisa: bahan impor, HPP per item, produksi per batch & reject."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SK = ROOT / "skills" / "laporan-analisa" / "scripts"
SAMPLE = ROOT / "sample-data" / "01-manufaktur-garmen" / "Data-Keuangan-Bulanan.xlsx"
sys.path.insert(0, str(SK))
sys.path.insert(0, str(ROOT / "tools"))

from analisa import Analisa  # noqa: E402
from baca_paket import baca  # noqa: E402
from format_data import TABEL_OPS  # noqa: E402

BULAN = [f"{y}-{m:02d}" for y in (2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 10)]


def data_sintetis() -> dict:
    """Satu bahan impor, dua item (B dijual rugi), produksi batch item A dengan reject 4,76% vs standar 2%."""
    impor, item, batch = [], [], []
    for b in BULAN:
        th = b.startswith("2026")
        hv, kurs = (2.2, 17000) if th else (2.0, 16000)
        nilai = 1000 * hv * kurs / 1e6
        impor.append({"periode": b, "bahan": "Bahan X", "pemasok": "Pemasok Impor Z", "negara": "Jepang", "mata_uang": "USD",
                      "qty": 1000, "satuan": "kg", "harga_valas": hv, "kurs": kurs, "nilai_rp": nilai,
                      "biaya_impor_pct": 10, "nilai_landed": nilai * 1.1, "catatan": ""})
        item.append({"periode": b, "sku": "A-1", "item": "Item A", "kelompok": "K", "qty_terjual": 1000, "satuan": "pcs",
                     "harga_jual_unit": 100000, "pendapatan": 100, "harga_modal_unit": 80000, "hpp": 80, "reject_pct": 4.8,
                     "dasar_harga_modal": "batch"})
        item.append({"periode": b, "sku": "B-1", "item": "Item B", "kelompok": "K", "qty_terjual": 500, "satuan": "pcs",
                     "harga_jual_unit": 100000, "pendapatan": 50, "harga_modal_unit": 110000, "hpp": 55, "reject_pct": None,
                     "dasar_harga_modal": "batch"})
        batch.append({"periode": b, "no_batch": f"A1-{b}", "sku": "A-1", "item": "Item A", "lini": "Lini 1", "qty_rencana": 1000,
                      "qty_output": 1050, "qty_reject": 50, "qty_baik": 1000, "satuan": "pcs", "reject_standar_pct": 2,
                      "bahan_diambil": 52.5, "bahan_standar": 50, "biaya_konversi": 27.5, "biaya_total": 80,
                      "harga_modal_unit": 80000, "penyebab_reject": "Jahitan miring"})
    return {"pembelian_impor": impor, "penjualan_item": item, "produksi_batch": batch}


class AnalisaHpp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paket = baca(SAMPLE)
        cls.paket.update(data_sintetis())
        cls.a = Analisa(cls.paket)
        cls.vm = cls.a.rakit()

    def test_item_rugi_dan_harga_modal(self):
        it = self.vm["ops"]["item"]["ytd"]
        self.assertTrue(it["ada"])
        self.assertEqual(it["jumlah_rugi"], 1)
        b = [r for r in it["rows"] if r["sku"] == "B-1"][0]
        self.assertEqual((b["gm"], b["status"], b["harga_modal"], b["harga_jual"], b["naik_impas"]),
                         ("-10,0%", "kritis", "Rp110.000", "Rp100.000", "+10,0%"))
        self.assertAlmostEqual(it["total_rugi_v"], -50.0)

    def test_erosi_batch_terurai_tepat(self):
        bt = self.vm["ops"]["batch"]["ytd"]
        self.assertTrue(bt["ada"])
        boros = 2.5 * 10
        dasar = 77.5 * 10
        baik_std = 10500 * 0.98
        reject_lebih = dasar * (1 - 10000 / baik_std)
        self.assertAlmostEqual(bt["erosi_v"], boros + reject_lebih, places=6)
        r = bt["rows"][0]
        self.assertEqual((r["reject"], r["reject_std"], r["lebih_bahan"], r["modal_aktual"]), ("4,8%", "2,0%", "+5,0%", "Rp80.000"))
        self.assertEqual(r["modal_std"], f"Rp{round(dasar / baik_std * 1e6):,}".replace(",", "."))
        self.assertAlmostEqual(r["poin_v"], (boros + reject_lebih) / 1000 * 100, places=6)

    def test_sensitivitas_dan_dekomposisi_impor(self):
        im = self.vm["ops"]["impor"]["ytd"]
        self.assertTrue(im["ada"])
        landed = 10 * 1000 * 2.2 * 17000 / 1e6 * 1.1
        self.assertAlmostEqual(im["landed_v"], landed, places=6)
        s10 = [s for s in im["skenario"] if s["nama"] == "Kurs melemah 10%"][0]
        self.assertAlmostEqual(s10["tambah_hpp_v"], landed * 0.10, places=6)
        # efek kurs + efek harga = kenaikan biaya sampai gudang untuk volume tahun ini
        landed_unit_ly = 2.0 * 16000 * 1.1 / 1e6
        self.assertAlmostEqual(im["efek_kurs_v"] + im["efek_harga_v"], landed - 10000 * landed_unit_ly, places=6)
        x = self.a.hasil["ytd"]["cur"]
        self.assertAlmostEqual(im["porsi_hpp_v"], landed / x["hpp"] * 100, places=6)
        self.assertEqual(self.vm["simulasi_basis"]["impor_pct_data"]["ytd"], round(im["porsi_hpp_v"]))

    def test_kelengkapan_dan_cerita(self):
        sumber = {k["sumber"]: k["ada"] for k in self.vm["kelengkapan"]}
        self.assertTrue(sumber["Pembelian_Impor"] and sumber["Penjualan_Item"] and sumber["Produksi_Batch"])
        self.assertEqual(self.vm["meta"]["ops_total"], 9)
        self.assertTrue(any("harga modal" in c["judul"] for c in self.vm["cerita"]))

    def test_tanpa_sheet_perlu_data(self):
        vm = Analisa(baca(SAMPLE)).rakit()
        for k in ("impor", "item", "batch"):
            self.assertFalse(vm["ops"][k]["ytd"]["ada"])
            self.assertTrue(vm["ops"][k]["ytd"]["butuh"])


class ExcelDanSamaran(unittest.TestCase):
    """Sheet baru terbaca dari Excel, dan penyamaran tidak mengubah persen/poin."""

    def test_excel_dan_samaran(self):
        from openpyxl import load_workbook
        tmp = Path(tempfile.mkdtemp())
        wb = load_workbook(SAMPLE)
        data = data_sintetis()
        for kunci, (nama, kolom) in TABEL_OPS.items():
            if kunci not in data:
                continue
            ws = wb.create_sheet(nama)
            ws.append([k for k, _ in kolom])
            ws.append([j for _, j in kolom])
            for row in data[kunci]:
                ws.append([row.get(k) for k, _ in kolom])
        asli, samar = tmp / "asli.xlsx", tmp / "samar.xlsx"
        wb.save(asli)
        r = subprocess.run([sys.executable, str(SK / "samarkan_paket.py"), str(asli), "--out", str(samar), "--faktor", "0.37"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        hasil = {}
        for f in (asli, samar):
            out = tmp / (f.stem + ".json")
            r = subprocess.run([sys.executable, str(SK / "susun_laporan.py"), str(f), "--out", str(tmp / (f.stem + ".html")),
                                "--json", str(out), "--diam"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            hasil[f.stem] = json.loads(out.read_text(encoding="utf-8"))["ops"]
        a, b = hasil["asli"], hasil["samar"]
        self.assertEqual(a["batch"]["ytd"]["poin"], b["batch"]["ytd"]["poin"])
        self.assertEqual([r["gm"] for r in a["item"]["ytd"]["rows"]], [r["gm"] for r in b["item"]["ytd"]["rows"]])
        self.assertEqual([s["dgm"] for s in a["impor"]["ytd"]["skenario"]], [s["dgm"] for s in b["impor"]["ytd"]["skenario"]])
        self.assertEqual(a["impor"]["ytd"]["kurs_usd"], b["impor"]["ytd"]["kurs_usd"])
        self.assertNotIn("Pemasok Impor Z", json.dumps(b, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
