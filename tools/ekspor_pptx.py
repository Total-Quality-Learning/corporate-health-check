#!/usr/bin/env python3
"""Ekspor Paket Rapat Direksi (.pptx) deterministik dari keluaran JSON Corporate Health Check.

Menghasilkan deck PowerPoint 16:9 siap edit untuk rapat direksi, komisaris, atau bank
langsung dari file JSON hasil skrip (tanpa mengarang angka):
- --rasio       : rasio.json (hitung_rasio.py)
- --laporan     : laporan.json (susun_laporan.py)
- --gejala      : gejala.json (deteksi_gejala.py)
- --kesiapan    : kesiapan.json (skor_kesiapan.py)
- --modal-kerja : modal-kerja.json (bedah_modal_kerja.py)
- --uji-kas     : uji-kas.json (uji_ketahanan_kas.py)
- --ekonomi     : risiko-ekonomi.json (analisa_risiko_ekonomi.py)
- --emiten      : pembanding.json (ringkas_emiten.py)
- --sdm         : sdm-budget.json (analisa_sdm_budget.py)

Pemakaian (dari root repo):
    python tools/ekspor_pptx.py --rasio hasil/rasio.json --gejala hasil/gejala.json --out hasil/paket-direksi.pptx
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from susun_report_kombinasi import (  # noqa: E402
    _muat_json,
    ekstrak_ringkasan_keuangan,
    fmt_uang,
)


def _impor_pptx():
    try:
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.dml.color import RGBColor
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.enum.text import PP_ALIGN
        from pptx.util import Inches, Pt
    except ImportError as exc:
        raise RuntimeError(
            "Ekspor PowerPoint (.pptx) membutuhkan paket 'python-pptx'. "
            "Jalankan /setup (python tools/setup.py) atau: pip install python-pptx"
        ) from exc
    return Presentation, CategoryChartData, RGBColor, XL_CHART_TYPE, MSO_SHAPE, PP_ALIGN, Inches, Pt


def _fmt_modal(val: float | None, satuan: str, samaran: bool) -> str:
    if val is None:
        return "-"
    s = (satuan or "juta").lower()
    skala = 1.0 if ("juta" in s or "samaran" in s) else (0.001 if s.startswith("ribu") else (1000.0 if s.startswith("miliar") else 1e-6))
    return fmt_uang(val * skala, samaran=samaran)


def susun_pptx(
    bahan: dict[str, Any],
    ringkas: dict[str, Any],
    out_path: Path,
    judul: str = "Paket Rapat Direksi",
    catatan: str = "",
) -> int:
    """Bangun file .pptx dan kembalikan jumlah slide yang dihasilkan."""
    Presentation, CategoryChartData, RGBColor, XL_CHART_TYPE, MSO_SHAPE, PP_ALIGN, Inches, Pt = _impor_pptx()

    NAVY = RGBColor(0x10, 0x37, 0x5C)
    BLUE = RGBColor(0x17, 0x54, 0x8F)
    GOLD = RGBColor(0xD7, 0xA6, 0x3C)
    BG = RGBColor(0xF4, 0xF6, 0xF9)
    WHITE = RGBColor(0xFF, 0xFF, 0xFF)
    INK = RGBColor(0x16, 0x22, 0x35)
    MUTED = RGBColor(0x5A, 0x68, 0x7C)
    OK_BG = RGBColor(0xE7, 0xF6, 0xEE)
    OK_INK = RGBColor(0x14, 0x6C, 0x43)
    WARN_BG = RGBColor(0xFF, 0xF5, 0xDB)
    WARN_INK = RGBColor(0x99, 0x65, 0x00)
    BAD_BG = RGBColor(0xFD, 0xEA, 0xEA)
    BAD_INK = RGBColor(0xB0, 0x2A, 0x37)
    LINE = RGBColor(0xDC, 0xE3, 0xEC)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    perusahaan = ringkas.get("perusahaan") or "Perusahaan"
    periode = ringkas.get("periode") or "-"
    samaran = bool(ringkas.get("samaran"))
    sumber_keu = bahan.get("keuangan") or {}
    label_data = (sumber_keu.get("meta") or {}).get("label_data") or ("DATA DISAMARKAN" if samaran else "INTERNAL DIREKSI")
    footer_txt = f"Disusun dengan TQ Board Insight | totalquality.co.id  |  {perusahaan} ({periode})"

    def set_bg(slide, color):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = color

    def tambah_header(slide, judul_slide: str, sub: str = "", notes: str = ""):
        set_bg(slide, BG)
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(1.05))
        bar.fill.solid()
        bar.fill.fore_color.rgb = NAVY
        bar.line.fill.background()

        stripe = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(1.05), Inches(13.333), Inches(0.06))
        stripe.fill.solid()
        stripe.fill.fore_color.rgb = GOLD
        stripe.line.fill.background()

        tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.14), Inches(12.2), Inches(0.82))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = judul_slide
        p.font.size = Pt(22)
        p.font.bold = True
        p.font.color.rgb = WHITE
        if sub:
            p2 = tf.add_paragraph()
            p2.text = sub
            p2.font.size = Pt(11.5)
            p2.font.color.rgb = RGBColor(0xD8, 0xE6, 0xF5)

        ft = slide.shapes.add_textbox(Inches(0.55), Inches(7.05), Inches(12.2), Inches(0.32))
        ftf = ft.text_frame
        fp = ftf.paragraphs[0]
        fp.text = footer_txt
        fp.font.size = Pt(9.5)
        fp.font.color.rgb = MUTED
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    def tambah_kartu(slide, x, y, w, h, label: str, nilai: str, ket: str = "", bg_c=WHITE, val_c=NAVY):
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        box.fill.solid()
        box.fill.fore_color.rgb = bg_c
        box.line.color.rgb = LINE
        tb = slide.shapes.add_textbox(Inches(x + 0.16), Inches(y + 0.12), Inches(w - 0.32), Inches(h - 0.24))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = label
        p0.font.size = Pt(10.5)
        p0.font.color.rgb = MUTED
        p1 = tf.add_paragraph()
        p1.text = nilai
        p1.font.size = Pt(20)
        p1.font.bold = True
        p1.font.color.rgb = val_c
        if ket:
            p2 = tf.add_paragraph()
            p2.text = ket
            p2.font.size = Pt(10)
            p2.font.color.rgb = INK

    def tambah_tabel(slide, x, y, w, h, headers: list[str], rows: list[list[str]], col_widths: list[float] | None = None):
        n_rows = 1 + len(rows)
        n_cols = len(headers)
        tbl_shape = slide.shapes.add_table(n_rows, n_cols, Inches(x), Inches(y), Inches(w), Inches(h))
        tbl = tbl_shape.table
        if col_widths:
            for i, cw in enumerate(col_widths):
                tbl.columns[i].width = Inches(cw)
        for c, htxt in enumerate(headers):
            cell = tbl.cell(0, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY
            p = cell.text_frame.paragraphs[0]
            p.text = str(htxt)
            p.font.size = Pt(10.5)
            p.font.bold = True
            p.font.color.rgb = WHITE
        for r_idx, rdata in enumerate(rows, start=1):
            bg_row = WHITE if r_idx % 2 == 1 else RGBColor(0xF8, 0xFA, 0xFC)
            for c, val in enumerate(rdata):
                cell = tbl.cell(r_idx, c)
                cell.fill.solid()
                cell.fill.fore_color.rgb = bg_row
                p = cell.text_frame.paragraphs[0]
                p.text = str(val)
                p.font.size = Pt(10)
                p.font.color.rgb = INK

    # --- SLIDE 1: COVER ---
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, NAVY)
    acc = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(6.65), Inches(13.333), Inches(0.12))
    acc.fill.solid()
    acc.fill.fore_color.rgb = GOLD
    acc.line.fill.background()

    pill = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(1.0), Inches(3.6), Inches(0.45))
    pill.fill.solid()
    pill.fill.fore_color.rgb = BLUE
    pill.line.color.rgb = GOLD
    ptf = pill.text_frame.paragraphs[0]
    ptf.text = str(label_data)
    ptf.alignment = PP_ALIGN.CENTER
    ptf.font.size = Pt(11)
    ptf.font.bold = True
    ptf.font.color.rgb = WHITE

    tb1 = s1.shapes.add_textbox(Inches(0.8), Inches(1.8), Inches(11.7), Inches(3.2))
    tf1 = tb1.text_frame
    tf1.word_wrap = True
    p = tf1.paragraphs[0]
    p.text = judul
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = WHITE

    p2 = tf1.add_paragraph()
    p2.text = perusahaan
    p2.font.size = Pt(24)
    p2.font.color.rgb = GOLD
    p2.space_before = Pt(12)

    modul_aktif = [
        lbl for k, lbl in (
            ("keuangan", "Kinerja Keuangan"),
            ("gejala", "Red Flag Operasional"),
            ("modal_kerja", "Bedah Modal Kerja"),
            ("profitabilitas", "Profitabilitas Produk"),
            ("risiko_pajak", "Risiko Pajak SP2DK"),
            ("rkap", "RKAP & Budget"),
            ("uji_kas", "Stress Test Kas"),
            ("ekonomi", "Risiko Ekonomi Daerah"),
            ("emiten", "Benchmark Emiten IDX"),
            ("sdm", "Efisiensi SDM & Budget"),
            ("kesiapan", "Kesiapan Data"),
        ) if bahan.get(k)
    ]
    p3 = tf1.add_paragraph()
    p3.text = f"Periode: {periode}  |  Tanggal Susun: {_dt.date.today().strftime('%d-%m-%Y')}"
    p3.font.size = Pt(13)
    p3.font.color.rgb = RGBColor(0xD8, 0xE6, 0xF5)
    p3.space_before = Pt(22)

    p4 = tf1.add_paragraph()
    p4.text = "Cakupan Modul: " + (", ".join(modul_aktif) or "Ringkasan Keuangan")
    p4.font.size = Pt(12)
    p4.font.color.rgb = RGBColor(0xB8, 0xCE, 0xE6)
    p4.space_before = Pt(6)

    ft1 = s1.shapes.add_textbox(Inches(0.8), Inches(6.88), Inches(11.7), Inches(0.4))
    fp1 = ft1.text_frame.paragraphs[0]
    fp1.text = "Alat bantu analisis direksi, bukan nasihat investasi atau opini audit.  |  Disusun dengan TQ Board Insight | totalquality.co.id"
    fp1.font.size = Pt(10)
    fp1.font.color.rgb = RGBColor(0xC9, 0xD8, 0xE8)
    s1.notes_slide.notes_text_frame.text = "Slide pembuka paket rapat direksi. Seluruh angka di deck ini berasal dari skrip Python deterministik."

    # --- SLIDE 2: PUTUSAN 10 DETIK & KPI UTAMA ---
    s2 = prs.slides.add_slide(blank)
    tambah_header(
        s2,
        "Putusan 10 Detik & Ringkasan Kinerja Utama",
        f"{perusahaan} | Periode {periode}",
        notes="Sampaikan putusan utama dalam 10 detik pertama rapat, lalu tunjuk 3 angka KPI yang paling membutuhkan tindakan.",
    )
    putusan_txt = catatan.strip() or ringkas.get("putusan") or "Tinjauan kesehatan keuangan terintegrasi berbasis angka deterministik."
    pbox = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(1.32), Inches(12.23), Inches(1.35))
    pbox.fill.solid()
    pbox.fill.fore_color.rgb = WHITE
    pbox.line.color.rgb = GOLD
    ptb = s2.shapes.add_textbox(Inches(0.75), Inches(1.42), Inches(11.83), Inches(1.15))
    ptf2 = ptb.text_frame
    ptf2.word_wrap = True
    pp0 = ptf2.paragraphs[0]
    pp0.text = "PUTUSAN EKSEKUTIF"
    pp0.font.size = Pt(10)
    pp0.font.bold = True
    pp0.font.color.rgb = BLUE
    pp1 = ptf2.add_paragraph()
    pp1.text = putusan_txt[:360]
    pp1.font.size = Pt(13)
    pp1.font.color.rgb = INK

    kpi_cards = [
        ("Pendapatan", fmt_uang(ringkas.get("pendapatan_juta"), samaran), f"Margin kotor: {ringkas['gross_margin']:.1f}%" if ringkas.get("gross_margin") is not None else ""),
        ("Laba Bersih", fmt_uang(ringkas.get("laba_bersih_juta"), samaran), f"Margin bersih: {ringkas['net_margin']:.1f}%" if ringkas.get("net_margin") is not None else ""),
        ("Arus Kas Operasi", fmt_uang(ringkas.get("cfo_juta"), samaran), "Kualitas kas terhadap laba"),
        ("Likuiditas & Solvabilitas", f"CR {ringkas['current_ratio']:.2f}x" if ringkas.get("current_ratio") is not None else "-", f"DER: {ringkas['der']:.2f}x" if ringkas.get("der") is not None else ""),
        ("Siklus Modal Kerja", f"DSO {ringkas['dso']:.0f} hr" if ringkas.get("dso") is not None else "-", f"DIO: {ringkas['dio']:.0f} hr" if ringkas.get("dio") is not None else ""),
        ("Skor / Grade", ringkas.get("grade") or (f"ROE {ringkas['roe']:.1f}%" if ringkas.get("roe") is not None else "-"), "Status kesehatan umum"),
    ]
    for idx, (lbl, val, ket) in enumerate(kpi_cards):
        col = idx % 3
        row = idx // 3
        x = 0.55 + col * 4.16
        y = 2.95 + row * 1.92
        val_color = BAD_INK if (lbl == "Arus Kas Operasi" and (ringkas.get("cfo_juta") or 0) < 0) else NAVY
        tambah_kartu(s2, x, y, 3.92, 1.68, lbl, val, ket, WHITE, val_color)

    # --- SLIDE 3: GRAFIK KINERJA / JEMBATAN KAS ---
    if isinstance(sumber_keu, dict):
        chart_cats: list[str] = []
        chart_vals: list[float] = []
        chart_title = ""
        if "jembatan" in sumber_keu and (sumber_keu["jembatan"].get("month") or []):
            jemb = sumber_keu["jembatan"]["month"]
            chart_cats = [str(x.get("label", "")) for x in jemb]
            chart_vals = [float(x.get("v") or 0.0) for x in jemb]
            chart_title = f"Jembatan Laba ke Arus Kas Operasi ({periode})"
        elif "pos_utama" in sumber_keu:
            per_list = (sumber_keu.get("meta") or {}).get("periode") or []
            pos = sumber_keu.get("pos_utama") or {}
            if per_list:
                p_last = per_list[-1]
                for k_pos, lbl_pos in (
                    ("pendapatan", "Pendapatan"),
                    ("laba_kotor", "Laba Kotor"),
                    ("laba_bersih", "Laba Bersih"),
                    ("arus_kas_operasi", "Arus Kas Operasi"),
                    ("kas_dan_setara_kas", "Kas Akhir"),
                ):
                    v = (pos.get(k_pos, {}).get("nilai") or {}).get(p_last)
                    if v is not None:
                        chart_cats.append(lbl_pos)
                        chart_vals.append(float(v))
                chart_title = f"Ringkasan Pos Utama Laporan Keuangan ({p_last})"

        if chart_cats:
            s3 = prs.slides.add_slide(blank)
            tambah_header(
                s3,
                chart_title,
                f"Visualisasi struktur kinerja & aliran kas ({(sumber_keu.get('meta') or {}).get('satuan', 'juta')})",
                notes="Gunakan grafik ini untuk menjelaskan selisih antara laba akuntansi dan kas riil di rekening.",
            )
            cd = CategoryChartData()
            cd.categories = chart_cats
            cd.add_series("Nilai", chart_vals)
            ch_shape = s3.shapes.add_chart(
                XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.65), Inches(1.4), Inches(12.0), Inches(5.3), cd
            )
            ch = ch_shape.chart
            ch.has_legend = False
            ch.plots[0].has_data_labels = True
            ch.plots[0].data_labels.font.size = Pt(10)

    # --- SLIDE 4: RED FLAG OPERASIONAL / CERITA UTAMA ---
    gejala = bahan.get("gejala") or {}
    temuan_gej = gejala.get("temuan") or []
    cerita_bln = sumber_keu.get("cerita") or [] if isinstance(sumber_keu, dict) else []
    if temuan_gej or cerita_bln:
        s4 = prs.slides.add_slide(blank)
        tambah_header(
            s4,
            "Sinyal Risiko & Red Flag Operasional",
            "Gejala keuangan yang perlu diverifikasi oleh tim operasional",
            notes="Setiap penyebab adalah hipotesis yang wajib dibuktikan dengan data operasional, bukan vonis.",
        )
        rows4: list[list[str]] = []
        if temuan_gej:
            for t in temuan_gej[:6]:
                tanya = (t.get("pertanyaan") or [""])[0]
                rows4.append([
                    str(t.get("tingkat") or t.get("sev") or "-").upper(),
                    str(t.get("judul") or t.get("kode") or "-"),
                    str(t.get("bukti") or t.get("fakta") or "-")[:110],
                    str(tanya)[:110],
                ])
            tambah_tabel(s4, 0.55, 1.38, 12.23, 5.2, ["Status", "Gejala Utama", "Fakta / Bukti Angka", "Pertanyaan untuk Tim"], rows4, [1.2, 2.9, 4.0, 4.13])
        else:
            for c in cerita_bln[:6]:
                rows4.append([
                    str(c.get("sev") or "-").upper(),
                    str(c.get("judul") or "-"),
                    str(c.get("fakta") or "-")[:130],
                    str(c.get("penyebab") or "-")[:120],
                ])
            tambah_tabel(s4, 0.55, 1.38, 12.23, 5.2, ["Status", "Cerita Utama", "Fakta Angka", "Penyebab / Perlu Data"], rows4, [1.2, 2.8, 4.2, 4.03])

    # --- SLIDE 5: BEDAH MODAL KERJA ---
    mk = bahan.get("modal_kerja")
    if mk:
        s5 = prs.slides.add_slide(blank)
        mk_meta = mk.get("meta") or {}
        mk_sat = mk_meta.get("satuan") or "juta"
        mk_samar = bool(mk_meta.get("samaran"))
        sim = mk.get("simulasi_kas") or {}
        tambah_header(
            s5,
            f"Bedah Modal Kerja: Aging Piutang, Stok Mati, & Potensi Kas Cair ({mk.get('status_umum', '-')})",
            f"Potensi kas cair: {_fmt_modal(sim.get('total_kas_konservatif'), mk_sat, mk_samar)} (konservatif) s.d. {_fmt_modal(sim.get('total_kas_target'), mk_sat, mk_samar)} (target)",
            notes="Fokuskan rapat pada 3 pelanggan dengan tunggakan >60 hari terbesar dan SKU >120 hari yang bisa segera dilikuidasi.",
        )
        ar = mk.get("piutang")
        inv = mk.get("persediaan")
        if ar:
            bk = ar["bucket"]
            cd5 = CategoryChartData()
            cd5.categories = ["0-30 hr", "31-60 hr", "61-90 hr", ">90 hr"]
            cd5.add_series("Piutang", [bk["0_30"]["nilai"], bk["31_60"]["nilai"], bk["61_90"]["nilai"], bk["lebih_90"]["nilai"]])
            ch5 = s5.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.4), Inches(5.8), Inches(3.6), cd5).chart
            ch5.has_legend = False
            ch5.plots[0].has_data_labels = True
            tambah_kartu(
                s5, 0.55, 5.2, 5.8, 1.55,
                "Ringkasan Piutang & Konsentrasi",
                f">60 hr: {ar['lewat_60_pct']}% ({_fmt_modal(ar['lewat_60_nilai'], mk_sat, mk_samar)})",
                f"Top 1: {ar['konsentrasi']['top1_pelanggan']} ({ar['konsentrasi']['top1_pct']}%) | Top 5: {ar['konsentrasi']['top5_pct']}%",
                BAD_BG if ar["status"] == "Kritis" else WARN_BG,
                BAD_INK if ar["status"] == "Kritis" else WARN_INK,
            )
        if inv:
            u = inv["umur"]
            tambah_kartu(
                s5, 6.65, 1.4, 6.13, 1.65,
                "Ringkasan Umur Persediaan",
                f"Stok Mati >120 hr: {u['mati_lebih_120']['porsi_pct']}% ({_fmt_modal(u['mati_lebih_120']['nilai'], mk_sat, mk_samar)})",
                f"Total {inv['jumlah_sku']} SKU ({_fmt_modal(inv['total_stok'], mk_sat, mk_samar)}) | Lambat 61-120 hr: {u['lambat_61_120']['porsi_pct']}%",
                BAD_BG if inv["status"] == "Kritis" else OK_BG,
                BAD_INK if inv["status"] == "Kritis" else OK_INK,
            )
            rows_mk = [
                [it["sku"], it["nama"][:28], f"{it['umur_hari']:g} hr", _fmt_modal(it["nilai"], mk_sat, mk_samar)]
                for it in (inv.get("prioritas_likuidasi") or [])[:5]
            ]
            if rows_mk:
                tambah_tabel(s5, 6.65, 3.25, 6.13, 3.5, ["SKU", "Prioritas Cuci Gudang", "Umur", "Nilai"], rows_mk, [1.15, 2.58, 0.9, 1.5])

    # --- SLIDE 6: STRESS TEST KAS & RISIKO EKONOMI ---
    uk = bahan.get("uji_kas")
    ek = bahan.get("ekonomi")
    if uk or ek:
        s6 = prs.slides.add_slide(blank)
        tambah_header(
            s6,
            "Ketahanan Kas (Stress Test) & Paparan Ekonomi Daerah",
            "Daya tahan saldo kas dan kovenan bank terhadap skenario guncangan",
            notes="Gunakan skenario terburuk untuk menetapkan batas kas minimum dan waktu negosiasi plafon kredit.",
        )
        if uk:
            sks = (uk.get("skenario") or [])[:6]
            rows6 = [
                [
                    str(s.get("nama", "-"))[:38],
                    f"{s.get('kas_terendah', '-'):,.1f}" if isinstance(s.get("kas_terendah"), (int, float)) else "-",
                    f"{s.get('kas_akhir', '-'):,.1f}" if isinstance(s.get("kas_akhir"), (int, float)) else "-",
                    f"{s['dscr']:.2f}x" if isinstance(s.get("dscr"), (int, float)) else "-",
                    str(s.get("status", "-")).upper(),
                ]
                for s in sks
            ]
            tambah_tabel(s6, 0.55, 1.4, 12.23, 3.3, ["Skenario Stress Test", "Kas Terendah", "Kas Akhir", "DSCR", "Status"], rows6, [5.13, 1.9, 1.9, 1.4, 1.9])
        if ek:
            ris = (ek.get("risiko") or [])[:4]
            y_ek = 4.9 if uk else 1.4
            rows_ek = [
                [str(r.get("aspek") or r.get("kategori") or "-"), str(r.get("tingkat") or r.get("level") or "-").upper(), str(r.get("ringkasan") or r.get("dampak") or "-")[:110]]
                for r in ris
            ]
            if rows_ek:
                tambah_tabel(s6, 0.55, y_ek, 12.23, 1.95 if uk else 4.8, [f"Risiko Makro ({ek.get('daerah', 'Daerah')})", "Tingkat", "Paparan ke Perusahaan"], rows_ek, [2.8, 1.6, 7.83])

    # --- SLIDE 7: EMITEN IDX & EFISIENSI SDM ---
    em = bahan.get("emiten")
    sdm = bahan.get("sdm")
    if em or sdm:
        s7 = prs.slides.add_slide(blank)
        tambah_header(
            s7,
            "Konteks Pembanding Emiten IDX & Produktivitas SDM",
            "Posisi relatif terhadap median emiten Tbk (TradingView non-resmi) & efisiensi Rp per karyawan",
            notes="Emiten Tbk adalah konteks ukuran & model bisnis, bukan target kaku bagi perusahaan tertutup.",
        )
        if em:
            med = em.get("median") or {}
            pgn = em.get("pengguna") or {}
            pos_map = em.get("posisi") or {}
            rows_em = []
            for k_m, lbl_m, unit_m in (
                ("gm", "Margin Laba Kotor", "%"),
                ("nm", "Margin Laba Bersih", "%"),
                ("roe", "ROE", "%"),
                ("cr", "Rasio Lancar", "x"),
                ("der", "DER", "x"),
                ("dso", "Hari Piutang (est.)", " hr"),
            ):
                vm = med.get(k_m)
                vp = pgn.get(k_m) if isinstance(pgn, dict) else None
                rows_em.append([
                    lbl_m,
                    f"{vm:.1f}{unit_m}" if isinstance(vm, (int, float)) else "-",
                    f"{vp:.1f}{unit_m}" if isinstance(vp, (int, float)) else "-",
                    str(pos_map.get(k_m) or "-"),
                ])
            tambah_tabel(s7, 0.55, 1.4, 6.2, 4.9, ["Metrik", "Median Tbk", "Perusahaan", "Posisi"], rows_em, [2.1, 1.3, 1.3, 1.5])
        if sdm:
            x_s = 7.0 if em else 0.55
            w_s = 5.78 if em else 12.23
            met = sdm.get("metrik") or sdm.get("ringkasan") or {}
            depts = (sdm.get("departemen") or [])[:5]
            tambah_kartu(
                s7, x_s, 1.4, w_s, 1.6,
                "Produktivitas SDM",
                f"Total Karyawan: {sdm.get('total_karyawan') or met.get('karyawan_kini') or '-'} orang",
                str(sdm.get("putusan") or "Lihat rincian KPI & arah budgeting per departemen di tabel bawah.")[:110],
                WHITE,
                NAVY,
            )
            if depts:
                rows_s = [
                    [str(d.get("nama", "-")), str(d.get("karyawan", "-")), str(d.get("arah_budget") or d.get("status") or "-")[:42]]
                    for d in depts
                ]
                tambah_tabel(s7, x_s, 3.2, w_s, 3.1, ["Departemen", "Org", "Arah Budget / KPI"], rows_s, [1.8, 0.8, w_s - 2.6])

    # --- SLIDE KOMERSIAL & PAJAK (PROFITABILITAS & SP2DK) ---
    prof = bahan.get("profitabilitas")
    pj = bahan.get("risiko_pajak")
    if prof or pj:
        s_cp = prs.slides.add_slide(blank)
        tambah_header(
            s_cp,
            "Profitabilitas Produk & Pra-Audit Risiko Pajak (SP2DK)",
            "Kebocoran margin/diskon Pareto 80/20 serta kesiapan rasio fiskal Indonesia",
            notes="Evaluasi SKU di kuadran Volume Tipis/Beban dan pastikan kertas kerja ekualisasi PPN & PMK 169 siap.",
        )
        if prof:
            w = prof.get("waterfall") or {}
            pr_meta = prof.get("meta") or {}
            tambah_kartu(
                s_cp, 0.55, 1.4, 5.9, 1.65,
                "Kebocoran Margin & Simulasi Perbaikan",
                f"Margin {w.get('margin_kotor_pct', '-')}% | Bocor {w.get('total_kebocoran_pct', '-')}%",
                f"Potensi tambahan laba (naik harga / potong diskon): {_fmt_modal((prof.get('simulasi') or {}).get('total_gabungan'), pr_meta.get('satuan', 'juta'), bool(pr_meta.get('samaran')))}",
                WARN_BG if prof.get("status") != "Aman" else OK_BG,
                WARN_INK if prof.get("status") != "Aman" else OK_INK,
            )
            rows_pr = [
                [it["nama"][:24], f"{it['kebocoran_pct']}%", f"{it['margin_kotor_pct']}%", it["kuadran"][:18]]
                for it in (prof.get("produk", {}).get("peringkat_laba") or [])[:5]
            ]
            if rows_pr:
                tambah_tabel(s_cp, 0.55, 3.25, 5.9, 3.45, ["Produk", "Bocor", "Margin", "Kuadran"], rows_pr, [2.2, 0.9, 1.0, 1.8])
        if pj:
            x_pj = 6.75 if prof else 0.55
            w_pj = 6.03 if prof else 12.23
            rows_pj = [
                [t["indikator"][:32], str(t["nilai"]), str(t["status"]).upper()]
                for t in (pj.get("temuan") or [])[:6]
            ]
            tambah_tabel(s_cp, x_pj, 1.4, w_pj, 5.3, [f"Indikator Pajak (Risiko: {pj.get('tingkat_risiko', '-')})", "Nilai", "Status"], rows_pj, [w_pj - 2.5, 1.15, 1.35])

    # --- SLIDE RKAP & BUDGET TAHUNAN ---
    rk = bahan.get("rkap")
    if rk:
        s_rk = prs.slides.add_slide(blank)
        rk_meta = rk.get("meta") or {}
        rk_sat = rk_meta.get("satuan") or "juta"
        rk_sam = bool(rk_meta.get("samaran"))
        sks_rk = rk.get("skenario") or []
        mod = sks_rk[1] if len(sks_rk) > 1 else (sks_rk[0] if sks_rk else {})
        tambah_header(
            s_rk,
            f"RKAP & Budget Tahun {rk_meta.get('tahun_target', '-')}",
            f"Skenario Moderat: Pendapatan {_fmt_modal(mod.get('pendapatan'), rk_sat, rk_sam)} | Pagu Opex {_fmt_modal(mod.get('pagu_opex_bulanan'), rk_sat, rk_sam)}/bln",
            notes="Target 12 bulan tersedia dalam CSV siap salin ke sheet Target laporan-analisa.",
        )
        rows_rk = [
            [
                s["nama"],
                f"{_fmt_modal(s['pendapatan'], rk_sat, rk_sam)} (+{s['tumbuh_pendapatan_pct']}%)",
                f"{_fmt_modal(s['laba_kotor'], rk_sat, rk_sam)} ({s['margin_kotor_pct']}%)",
                f"{_fmt_modal(s['laba_bersih'], rk_sat, rk_sam)} ({s['margin_bersih_pct']}%)",
                _fmt_modal(s["arus_kas_operasi"], rk_sat, rk_sam),
            ]
            for s in sks_rk
        ]
        if rows_rk:
            tambah_tabel(s_rk, 0.55, 1.45, 12.23, 3.0, ["Skenario RKAP", "Target Pendapatan", "Laba Kotor", "Laba Bersih", "Arus Kas Operasi"], rows_rk, [2.1, 2.7, 2.5, 2.5, 2.43])

    # --- SLIDE BENCHMARK BIAYA GAJI INDUSTRI ---
    if bahan.get("benchmark_gaji"):
        bg = bahan["benchmark_gaji"]
        an = bg.get("analisis") or {}
        pc = bg.get("pencarian_datamart_api") or {}
        bn = pc.get("benchmark") or {}
        s_bg = prs.slides.add_slide(blank)
        tambah_header(
            s_bg,
            f"Benchmark Biaya Gaji Industri ({an.get('status_keseluruhan', 'Perlu data')})",
            f"Acuan: {bn.get('nama_industri', pc.get('query', {}).get('industri', '-'))} | Sumber: {pc.get('sumber_pencarian', 'datamart')}",
            notes="Bandingkan rasio biaya gaji perusahaan terhadap acuan industri sejenis dari datamart/API.",
        )
        rows_bg = []
        for ind in (an.get("indikator") or [])[:5]:
            akt_s = f"{ind['aktual']}%" if ind["satuan"] == "%" and ind["aktual"] is not None else (fmt_uang(ind["aktual"], samaran) if ind["aktual"] is not None else "PERLU DATA")
            med_s = f"{ind['median']}%" if ind["satuan"] == "%" and ind["median"] is not None else (fmt_uang(ind["median"], samaran) if ind["median"] is not None else "PERLU DATA")
            rows_bg.append([ind["label"], akt_s, med_s, ind.get("status", "-"), ind.get("posisi", "-")])
        if rows_bg:
            tambah_tabel(s_bg, 0.55, 1.45, 12.23, 3.6, ["Indikator Biaya Gaji", "Aktual", "Median Industri", "Status", "Posisi"], rows_bg, [3.6, 1.9, 2.0, 1.6, 3.13])

    # --- SLIDE TERAKHIR: AGENDA KEPUTUSAN DIREKSI ---
    s_end = prs.slides.add_slide(blank)
    tambah_header(
        s_end,
        "Agenda Keputusan Direksi & Tindak Lanjut 30-90 Hari",
        "Pemilik keputusan dan tenggat waktu ditetapkan dalam rapat [DIISI DIREKSI]",
        notes="Tutup rapat dengan mengisi kolom PIC dan tenggat untuk minimal 3 keputusan terpenting.",
    )
    aksi_rows = [
        ["1", "Amankan likuiditas & batas kas minimum (DSCR / plafon bank)", "[DIISI DIREKSI]", "30 hari"],
        ["2", "Tagih piutang jatuh tempo >60 hari & review termin pelanggan utama", "[DIISI DIREKSI]", "30-60 hari"],
        ["3", "Hentikan PO stok lambat/mati & jalankan program likuidasi terukur", "[DIISI DIREKSI]", "60-90 hari"],
        ["4", "Lengkapi data operasional yang masih berstatus PERLU DATA", "[DIISI DIREKSI]", "30 hari"],
    ]
    tambah_tabel(s_end, 0.55, 1.45, 12.23, 3.6, ["No", "Keputusan / Aksi Prioritas", "PIC", "Target"], aksi_rows, [0.7, 7.33, 2.5, 1.7])

    cbox = s_end.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.55), Inches(5.35), Inches(12.23), Inches(1.3))
    cbox.fill.solid()
    cbox.fill.fore_color.rgb = WARN_BG
    cbox.line.color.rgb = GOLD
    ctb = s_end.shapes.add_textbox(Inches(0.75), Inches(5.47), Inches(11.83), Inches(1.05))
    ctf = ctb.text_frame
    ctf.word_wrap = True
    cp0 = ctf.paragraphs[0]
    cp0.text = "Catatan Cakupan & Sumber Data"
    cp0.font.size = Pt(11)
    cp0.font.bold = True
    cp0.font.color.rgb = WARN_INK
    cp1 = ctf.add_paragraph()
    cp1.text = (
        "Seluruh angka pada presentasi ini dihitung secara deterministik oleh skrip Python Corporate Health Check. "
        "Data emiten TradingView bersifat tidak resmi dan data World Bank bersifat proksi nasional. "
        "Bukan nasihat investasi atau opini audit."
    )
    cp1.font.size = Pt(10)
    cp1.font.color.rgb = INK

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return len(prs.slides)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Ekspor Paket Rapat Direksi (.pptx) dari keluaran JSON Corporate Health Check")
    ap.add_argument("--rasio", type=Path, help="rasio.json (hitung_rasio.py)")
    ap.add_argument("--laporan", type=Path, help="laporan.json (susun_laporan.py)")
    ap.add_argument("--gejala", type=Path, help="gejala.json (deteksi_gejala.py)")
    ap.add_argument("--kesiapan", type=Path, help="kesiapan.json (skor_kesiapan.py)")
    ap.add_argument("--modal-kerja", type=Path, help="modal-kerja.json (bedah_modal_kerja.py)")
    ap.add_argument("--uji-kas", type=Path, help="uji-kas.json (uji_ketahanan_kas.py)")
    ap.add_argument("--ekonomi", type=Path, help="risiko-ekonomi.json (analisa_risiko_ekonomi.py)")
    ap.add_argument("--emiten", type=Path, help="pembanding.json (ringkas_emiten.py)")
    ap.add_argument("--sdm", type=Path, help="sdm-budget.json (analisa_sdm_budget.py)")
    ap.add_argument("--benchmark-gaji", type=Path, help="benchmark-gaji.json (analisa_gaji_industri.py)")
    ap.add_argument("--profitabilitas", type=Path, help="profitabilitas.json (analisa_profitabilitas.py)")
    ap.add_argument("--risiko-pajak", type=Path, help="risiko-pajak.json (cek_risiko_pajak.py)")
    ap.add_argument("--rkap", type=Path, help="rkap.json (susun_rkap.py)")
    ap.add_argument("--judul", default="Paket Rapat Direksi", help="Judul slide cover")
    ap.add_argument("--catatan", default="", help="Putusan / catatan eksekutif kustom")
    ap.add_argument("--out", type=Path, required=True, help="Berkas .pptx keluaran")
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    if not a.rasio and not a.laporan:
        ap.error("Berikan minimal --rasio atau --laporan sebagai basis laporan keuangan.")

    try:
        rasio = _muat_json(a.rasio)
        laporan = _muat_json(a.laporan)
        bahan = {
            "keuangan": rasio or laporan,
            "gejala": _muat_json(a.gejala),
            "kesiapan": _muat_json(a.kesiapan),
            "modal_kerja": _muat_json(a.modal_kerja),
            "uji_kas": _muat_json(a.uji_kas),
            "ekonomi": _muat_json(a.ekonomi),
            "emiten": _muat_json(a.emiten),
            "sdm": _muat_json(a.sdm),
            "benchmark_gaji": _muat_json(a.benchmark_gaji),
            "profitabilitas": _muat_json(a.profitabilitas),
            "risiko_pajak": _muat_json(a.risiko_pajak),
            "rkap": _muat_json(a.rkap),
        }
        ringkas = ekstrak_ringkasan_keuangan(rasio, laporan)
        jml = susun_pptx(bahan, ringkas, a.out, judul=a.judul, catatan=a.catatan)
    except (FileNotFoundError, json.JSONDecodeError, RuntimeError) as e:
        print(f"GAGAL: {e}", file=sys.stderr)
        return 1

    if not a.diam:
        print(f"Presentasi PowerPoint ({jml} slide) ditulis ke {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
