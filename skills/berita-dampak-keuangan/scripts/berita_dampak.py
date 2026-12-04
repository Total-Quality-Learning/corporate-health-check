#!/usr/bin/env python3
"""Tarik berita & analisa pihak eksternal, petakan ke pemicu keuangan, lalu hubungkan ke masalah di angka perusahaan.

Hasilnya memisahkan masalah yang punya jejak pemicu eksternal (makro, harga, regulasi) dari masalah yang
kemungkinan besar internal. Semua penghitungan deterministik; AI hanya menulis narasi bersumber.

Contoh:
    python berita_dampak.py --industri "makanan ringan" --daerah "Jawa Barat" --bahan gandum --bahan gula \\
        --bukti rasio.json --bukti gejala.json --out-json berita-dampak.json --out-md berita-dampak.md
    python berita_dampak.py --input artikel.json --offline --bukti laporan.json --out-md berita-dampak.md

Exit 0: sukses. Exit 1: berkas tidak terbaca. Exit 2: tidak ada berita sama sekali (online gagal dan tanpa --input).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

FOOTER = "Disusun dengan TQ Board Insight | totalquality.co.id"

# Pemicu eksternal: kata kunci (huruf kecil) dan metrik keuangan yang biasanya terdampak.
PEMICU = {
    "harga_bahan": {
        "nama": "Harga bahan baku & komoditas",
        "kata": ["harga bahan baku", "harga komoditas", "harga gandum", "harga gula", "harga kedelai", "harga jagung",
                 "harga cpo", "minyak sawit", "harga kapas", "harga baja", "harga plastik", "harga kemasan", "bahan baku"],
        "metrik": ["gross_margin", "dio"],
    },
    "kurs": {
        "nama": "Kurs rupiah",
        "kata": ["rupiah melemah", "rupiah anjlok", "kurs rupiah", "nilai tukar", "dolar as menguat", "rupiah terdepresiasi"],
        "metrik": ["gross_margin", "der", "net_margin"],
    },
    "suku_bunga": {
        "nama": "Suku bunga & kredit",
        "kata": ["suku bunga", "bi rate", "bi-rate", "bunga kredit", "kredit perbankan", "likuiditas perbankan"],
        "metrik": ["interest_coverage", "net_debt_ebitda", "der"],
    },
    "upah": {
        "nama": "Upah minimum & tenaga kerja",
        "kata": ["ump", "umk", "upah minimum", "kenaikan upah", "phk", "pesangon", "buruh"],
        "metrik": ["opex_ratio", "ebitda_margin", "operating_margin"],
    },
    "permintaan": {
        "nama": "Daya beli & permintaan",
        "kata": ["daya beli", "konsumsi rumah tangga", "penjualan ritel", "permintaan melemah", "deflasi",
                 "pertumbuhan ekonomi", "pdb", "pdrb", "kelas menengah", "indeks keyakinan konsumen"],
        "metrik": ["rev_growth", "dso", "dio", "asset_turnover"],
    },
    "inflasi": {
        "nama": "Inflasi",
        "kata": ["inflasi", "indeks harga konsumen", "ihk"],
        "metrik": ["gross_margin", "opex_ratio"],
    },
    "energi_logistik": {
        "nama": "BBM, listrik & logistik",
        "kata": ["harga bbm", "solar", "tarif listrik", "ongkos logistik", "biaya logistik", "tarif angkutan",
                 "biaya pengiriman", "harga gas"],
        "metrik": ["gross_margin", "opex_ratio"],
    },
    "regulasi_pajak": {
        "nama": "Regulasi & pajak",
        "kata": ["ppn", "pajak", "cukai", "tarif impor", "bea masuk", "larangan impor", "kuota impor", "regulasi",
                 "peraturan menteri", "sp2dk", "insentif"],
        "metrik": ["effective_tax", "net_margin", "gross_margin"],
    },
    "persaingan": {
        "nama": "Persaingan & impor murah",
        "kata": ["produk impor", "barang impor murah", "banjir impor", "perang harga", "pesaing", "e-commerce",
                 "persaingan"],
        "metrik": ["rev_growth", "gross_margin"],
    },
}

# Buku saku per pemicu: rantai dampak bawaan, data internal untuk membuktikan, dan pilihan tindakan.
BUKU = {
    "harga_bahan": ("Harga bahan naik, HPP per unit naik, harga jual tertahan kontrak, margin kotor turun; stok pengaman ikut menambah DIO.",
                    ["Harga beli per bahan 12 bulan terakhir", "Porsi bahan dalam HPP per produk", "Kontrak harga jual & jeda penyesuaian harga"],
                    ["Kontrak harga/hedging dengan pemasok utama", "Klausul penyesuaian harga jual", "Substitusi bahan atau resep"]),
    "kurs": ("Rupiah melemah, bahan/komponen impor dan utang valas lebih mahal dalam rupiah, margin dan beban selisih kurs memburuk.",
             ["Porsi pembelian dalam USD", "Saldo utang valas & jatuh tempo", "Rugi selisih kurs di laba rugi"],
             ["Natural hedge atau forward", "Pemasok lokal pengganti", "Percepat pelunasan utang valas"]),
    "suku_bunga": ("Bunga acuan & kredit naik, beban bunga utang mengambang naik, interest coverage turun, plafon makin ketat.",
                   ["Utang berbunga mengambang vs tetap", "Jadwal repricing & jatuh tempo", "Syarat kovenan DSCR/ICR"],
                   ["Refinancing ke bunga tetap", "Kurangi utang dengan kas dari modal kerja", "Negosiasi kovenan sebelum dilanggar"]),
    "upah": ("UMP/UMK naik, upah & tunjangan naik serentak, beban usaha dan HPP tenaga kerja naik lebih cepat dari penjualan.",
             ["Jumlah karyawan & upah per departemen", "Lembur dan tenaga kontrak", "Output per karyawan"],
             ["Produktivitas: output per jam kerja", "Tinjau lembur dan struktur shift", "Otomasi proses padat karya"]),
    "permintaan": ("Daya beli melemah, volume penjualan turun, pelanggan bayar lebih lama (DSO naik) dan stok menumpuk (DIO naik).",
                   ["Volume per produk/wilayah vs tahun lalu", "Aging piutang per pelanggan", "Umur stok barang jadi"],
                   ["Fokus pada produk/pelanggan bermargin tinggi", "Perketat kredit pelanggan berisiko", "Kurangi produksi stok lambat laku"]),
    "inflasi": ("Inflasi umum menaikkan biaya bahan, energi, dan upah sekaligus; bila harga jual tidak ikut naik, margin menyempit.",
                ["Kenaikan biaya per pos vs kenaikan harga jual", "Frekuensi penyesuaian daftar harga"],
                ["Jadwal penyesuaian harga berkala", "Program efisiensi biaya non-inti"]),
    "energi_logistik": ("BBM, listrik, atau tarif angkut naik, biaya produksi dan distribusi per unit naik, margin kotor dan beban penjualan tertekan.",
                        ["Biaya listrik/BBM per unit produksi", "Ongkos kirim per rute/pelanggan"],
                        ["Konsolidasi pengiriman & rute", "Efisiensi energi mesin", "Biaya kirim dibebankan untuk order kecil"]),
    "regulasi_pajak": ("Aturan baru (pajak, cukai, bea masuk, kuota impor) menaikkan biaya atau membatasi pasokan/penjualan.",
                       ["Pos biaya yang terkena aturan", "Tanggal berlaku & masa transisi", "Posisi SP2DK/pemeriksaan pajak"],
                       ["Hitung dampak per produk sebelum berlaku", "Konsultasi pajak resmi", "Manfaatkan insentif yang tersedia"]),
    "persaingan": ("Produk impor murah atau perang harga menekan harga jual dan volume; margin dan pertumbuhan turun bersamaan.",
                   ["Harga jual vs pesaing per produk", "Kehilangan pelanggan/kanal", "Margin per kanal (termasuk e-commerce)"],
                   ["Diferensiasi produk/layanan", "Masuk kanal baru", "Advokasi asosiasi terkait impor"]),
}

ARAH_TEKANAN = ["naik", "melonjak", "meroket", "mahal", "melemah", "anjlok", "turun", "lesu", "tertekan", "krisis",
                "defisit", "phk", "langka", "ketat", "perlambatan"]

# Nama lain metrik di laporan.json / gejala.json.
ALIAS = {"icr": "interest_coverage", "roe_ltm": "roe", "roa_ltm": "roa"}
GEJALA_KE_METRIK = [("margin", "gross_margin"), ("piutang", "dso"), ("dso", "dso"), ("persediaan", "dio"),
                    ("stok", "dio"), ("dio", "dio"), ("bunga", "interest_coverage"), ("utang", "der"),
                    ("kas", "cfo_to_ni"), ("beban", "opex_ratio"), ("penjualan", "rev_growth"),
                    ("pendapatan", "rev_growth"), ("pajak", "effective_tax")]
NAMA_METRIK = {
    "gross_margin": "Margin laba kotor", "operating_margin": "Margin operasi", "ebitda_margin": "Margin EBITDA",
    "net_margin": "Margin laba bersih", "opex_ratio": "Rasio beban usaha", "effective_tax": "Tarif pajak efektif",
    "der": "DER", "net_debt_ebitda": "Net debt/EBITDA", "interest_coverage": "Interest coverage", "dso": "DSO",
    "dio": "DIO", "dpo": "DPO", "ccc": "CCC", "rev_growth": "Pertumbuhan pendapatan", "asset_turnover": "Perputaran aset",
    "cfo_to_ni": "Kualitas kas (CFO/laba)", "current_ratio": "Current ratio", "quick_ratio": "Quick ratio",
}
# Arah memburuk: +1 bila naik itu buruk, -1 bila turun itu buruk.
ARAH_BURUK = {"dso": 1, "dio": 1, "ccc": 1, "der": 1, "net_debt_ebitda": 1, "opex_ratio": 1, "effective_tax": 1}


def _http(url: str, timeout: int = 10) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "corporate-health-check/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def google_news(kueri: str, hari: int) -> list[dict]:
    q = urllib.parse.quote(f"{kueri} when:{hari}d")
    root = ET.fromstring(_http(f"https://news.google.com/rss/search?q={q}&hl=id&gl=ID&ceid=ID:id"))
    hasil = []
    for it in root.iter("item"):
        judul = (it.findtext("title") or "").strip()
        sumber = (it.findtext("source") or "").strip()
        if sumber and judul.endswith(" - " + sumber):
            judul = judul[: -len(sumber) - 3]
        hasil.append({"judul": judul, "sumber": sumber or "Google News", "url": (it.findtext("link") or "").strip(),
                      "tanggal": _tanggal(it.findtext("pubDate")), "ringkasan": "", "kueri": kueri,
                      "jenis": "berita"})
    return hasil


def _tanggal(teks: str | None) -> str:
    if not teks:
        return ""
    try:
        return parsedate_to_datetime(teks).date().isoformat()
    except (TypeError, ValueError):
        m = re.match(r"\d{4}-\d{2}-\d{2}", teks.strip())
        return m.group(0) if m else ""


def baca_input(p: Path) -> list[dict]:
    """Artikel / analisa pihak luar dari pengguna: JSON (daftar) atau CSV kolom judul,sumber,tanggal,url,ringkasan."""
    if p.suffix.lower() == ".csv":
        with p.open(encoding="utf-8-sig", newline="") as f:
            baris = list(csv.DictReader(f))
    else:
        data = json.loads(p.read_text(encoding="utf-8"))
        baris = data.get("artikel", data) if isinstance(data, dict) else data
    out = []
    for b in baris:
        if not (b.get("judul") or "").strip():
            continue
        out.append({"judul": b["judul"].strip(), "sumber": (b.get("sumber") or "Input pengguna").strip(),
                    "url": (b.get("url") or "").strip(), "tanggal": _tanggal(b.get("tanggal")),
                    "ringkasan": (b.get("ringkasan") or "").strip(), "kueri": "input",
                    "jenis": (b.get("jenis") or "analisa eksternal").strip()})
    return out


def klasifikasi(a: dict) -> list[str]:
    teks = f" {a['judul']} {a['ringkasan']} ".lower()
    return [k for k, v in PEMICU.items() if any(re.search(r"\b" + re.escape(w) + r"\b", teks) for w in v["kata"])]


def ada_tekanan(a: dict) -> bool:
    teks = f"{a['judul']} {a['ringkasan']}".lower()
    return any(re.search(r"\b" + w + r"\b", teks) for w in ARAH_TEKANAN)


def masalah_perusahaan(berkas: list[Path]) -> dict[str, str]:
    """Metrik yang memburuk / berstatus tidak aman, dari rasio.json, laporan.json, atau gejala.json."""
    hasil: dict[str, str] = {}
    for p in berkas:
        d = json.loads(p.read_text(encoding="utf-8"))
        if "temuan" in d:  # gejala.json
            for t in d["temuan"]:
                kode = t.get("kode", "").lower()
                for kata, m in GEJALA_KE_METRIK:
                    if kata in kode:
                        hasil.setdefault(m, f"Gejala {t.get('tingkat', '')}: {t.get('ringkas', t.get('judul', kode))}")
                        break
        elif "kpi" in d:  # laporan.json
            for x in d["kpi"].get("month", {}).get("yoy", []) or d["kpi"].get("month", {}).get("prev", []):
                if x.get("status") in ("waspada", "kritis"):
                    m = ALIAS.get(x["key"], x["key"])
                    hasil.setdefault(m, f"KPI {x['status']}: {x.get('nama', m)} {x.get('cur', '')} ({x.get('delta', '')})")
        elif "rasio" in d:  # rasio.json
            for k, r in d["rasio"].items():
                ub = list((r.get("perubahan") or {}).items())
                if not ub:
                    continue
                per, u = ub[-1]
                sel = u.get("selisih")
                if sel is None or k not in NAMA_METRIK:
                    continue
                buruk = sel * ARAH_BURUK.get(k, -1) > 0
                besar = abs(u.get("persen") or 0) >= 3
                if buruk and besar:
                    hasil.setdefault(k, f"{r.get('label', k)} memburuk {u.get('dari'):.4g} ke {u.get('ke'):.4g} ({per})")
        else:
            raise ValueError(f"{p.name}: bukan rasio.json, laporan.json, atau gejala.json")
    return hasil


def analisa(artikel: list[dict], masalah: dict[str, str], maks_per_pemicu: int = 5,
            rantai: dict[str, str] | None = None) -> dict:
    unik, lihat = [], set()
    for a in artikel:
        kunci = re.sub(r"\W+", " ", a["judul"].lower()).strip()
        if kunci and kunci not in lihat:
            lihat.add(kunci)
            unik.append({**a, "pemicu": klasifikasi(a), "tekanan": ada_tekanan(a)})
    unik.sort(key=lambda a: a["tanggal"], reverse=True)

    pemicu = []
    for k, v in PEMICU.items():
        terkait = [a for a in unik if k in a["pemicu"]]
        if not terkait:
            continue
        tekanan = sum(a["tekanan"] for a in terkait)
        kena = [m for m in v["metrik"] if m in masalah]
        if kena and len(terkait) >= 3 and tekanan >= 2:
            kaitan = "kuat"
        elif kena:
            kaitan = "sedang"
        else:
            kaitan = "belum terlihat di angka"
        pemicu.append({"kode": k, "nama": v["nama"], "jumlah_berita": len(terkait), "berita_tekanan": tekanan,
                       "metrik_terdampak": v["metrik"], "masalah_terkait": {m: masalah[m] for m in kena},
                       "kaitan": kaitan, "rantai_dampak": BUKU[k][0], "cek_internal": BUKU[k][1],
                       "tindakan": BUKU[k][2], "hipotesis_ai": (rantai or {}).get(k, ""),
                       "berita": terkait[:maks_per_pemicu]})
    urut = {"kuat": 0, "sedang": 1, "belum terlihat di angka": 2}
    pemicu.sort(key=lambda p: (urut[p["kaitan"]], -p["jumlah_berita"]))

    tercakup = {m for p in pemicu if p["kaitan"] != "belum terlihat di angka" for m in p["masalah_terkait"]}
    internal = {m: t for m, t in masalah.items() if m not in tercakup}
    return {
        "ringkasan": {"jumlah_berita": len(unik), "jumlah_pemicu": len(pemicu),
                      "masalah_perusahaan": len(masalah), "masalah_ada_pemicu_eksternal": len(tercakup),
                      "masalah_kemungkinan_internal": len(internal)},
        "pemicu": pemicu,
        "masalah_kemungkinan_internal": internal,
        "berita_tanpa_pemicu": len([a for a in unik if not a["pemicu"]]),
    }


def susun_md(h: dict, konteks: dict) -> str:
    r = h["ringkasan"]
    L = ["# Berita & Analisa Eksternal: Dampak ke Keuangan", "",
         f"Konteks: {', '.join(f'{k} {v}' for k, v in konteks.items() if v) or 'umum'}.", "",
         f"**Putusan:** {r['masalah_ada_pemicu_eksternal']} dari {r['masalah_perusahaan']} masalah di angka perusahaan "
         f"punya jejak pemicu eksternal; {r['masalah_kemungkinan_internal']} kemungkinan besar internal. "
         f"Dasar: {r['jumlah_berita']} berita/analisa unik, {r['jumlah_pemicu']} pemicu terdeteksi.", ""]
    L += ["## Pemicu eksternal", "", "| Pemicu | Kaitan ke angka | Berita (tekanan) | Masalah perusahaan terkait |",
          "|---|---|---|---|"]
    for p in h["pemicu"]:
        mk = "; ".join(p["masalah_terkait"].values()) or "-"
        L.append(f"| {p['nama']} | {p['kaitan']} | {p['jumlah_berita']} ({p['berita_tekanan']}) | {mk} |")
    for p in h["pemicu"]:
        L += ["", f"### {p['nama']} ({p['kaitan']}, kode `{p['kode']}`)", ""]
        L.append(f"Rantai dampak umum: {p['rantai_dampak']}")
        if p["hipotesis_ai"]:
            L += ["", f"Hipotesis untuk perusahaan ini (ditulis AI, perlu dibuktikan): {p['hipotesis_ai']}"]
        L += ["", f"Data internal untuk membuktikan: {'; '.join(p['cek_internal'])}.", ""]
        for a in p["berita"]:
            judul = f"[{a['judul']}]({a['url']})" if a["url"] else a["judul"]
            L.append(f"- {a['tanggal'] or 'tanpa tanggal'}, {a['sumber']} ({a['jenis']}): {judul}")
    L += ["", "## Masalah yang kemungkinan internal", ""]
    if h["masalah_kemungkinan_internal"]:
        L += [f"- {t}" for t in h["masalah_kemungkinan_internal"].values()]
        L += ["", "Tidak ada berita pemicu eksternal yang cocok; cari penyebab di proses internal "
                  "(skill red-flag-operasional, bedah-modal-kerja, profitabilitas-produk-pelanggan)."]
    else:
        L.append("- Tidak ada: semua masalah yang terdeteksi punya jejak pemicu eksternal.")
    L += ["", "## Asumsi & batasan", "",
          "- Klasifikasi memakai kata kunci pada judul dan ringkasan; isi berita berbayar tidak terbaca.",
          "- Kaitan **kuat**: masalah di angka cocok dengan pemicu, minimal 3 berita dan 2 di antaranya menyebut tekanan.",
          "- Berita adalah indikasi, bukan bukti sebab-akibat. Konfirmasi dengan data internal sebelum memutuskan.",
          "", "> Alat bantu analisis, bukan nasihat investasi.", ">", f"> {FOOTER}", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--industri", default="")
    ap.add_argument("--daerah", default="")
    ap.add_argument("--bahan", action="append", default=[], help="Bahan baku utama (boleh berulang)")
    ap.add_argument("--emiten", action="append", default=[], help="Kode emiten pembanding (boleh berulang)")
    ap.add_argument("--kata", action="append", default=[], help="Kueri tambahan bebas (boleh berulang)")
    ap.add_argument("--hari", type=int, default=90, help="Rentang berita (hari), bawaan 90")
    ap.add_argument("--input", type=Path, action="append", default=[], help="Artikel/analisa eksternal JSON/CSV")
    ap.add_argument("--bukti", type=Path, action="append", default=[], help="rasio.json / laporan.json / gejala.json")
    ap.add_argument("--rantai", type=Path, help="JSON {kode_pemicu: hipotesis rantai dampak} yang ditulis AI")
    ap.add_argument("--offline", action="store_true", help="Tanpa internet: hanya --input")
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--diam", action="store_true")
    a = ap.parse_args(argv)

    try:
        artikel = [x for p in a.input for x in baca_input(p)]
        masalah = masalah_perusahaan(a.bukti)
        rantai = json.loads(a.rantai.read_text(encoding="utf-8")) if a.rantai else {}
        salah = set(rantai) - set(PEMICU)
        if salah:
            raise ValueError(f"kode pemicu tidak dikenal di --rantai: {', '.join(sorted(salah))}")
    except (OSError, ValueError, KeyError) as e:
        print(f"Berkas tidak terbaca: {e}", file=sys.stderr)
        return 1

    kueri = list(a.kata)
    ind, dae = a.industri.strip(), a.daerah.strip()
    if ind:
        kueri += [f"industri {ind} harga bahan baku", f"industri {ind} penjualan", f"{ind} regulasi"]
    if dae:
        kueri += [f"ekonomi {dae}", f"UMP {dae}"]
    kueri += [f"harga {b}" for b in a.bahan] + [f"saham {e} kinerja" for e in a.emiten]
    kueri += ["rupiah melemah", "BI rate suku bunga", "daya beli masyarakat"]
    gagal = []
    if not a.offline:
        for q in dict.fromkeys(kueri):
            try:
                artikel += google_news(q, a.hari)
            except Exception as e:  # jaringan / XML rusak: lanjut ke kueri lain
                gagal.append(f"{q}: {e}")
    batas = (datetime.now(timezone.utc) - timedelta(days=a.hari)).date().isoformat()
    artikel = [x for x in artikel if not x["tanggal"] or x["tanggal"] >= batas or x["kueri"] == "input"]
    if not artikel:
        print("Tidak ada berita: koneksi gagal dan tidak ada --input. " + "; ".join(gagal[:2]), file=sys.stderr)
        return 2

    h = analisa(artikel, masalah, rantai=rantai)
    konteks = {"industri": ind, "daerah": dae, "bahan": ", ".join(a.bahan), "emiten": ", ".join(a.emiten),
               "rentang_hari": a.hari}
    out = {"meta": {"dibuat": datetime.now().strftime("%d-%m-%Y"), "konteks": konteks,
                    "sumber": "Google News RSS" + (" + input pengguna" if a.input else ""),
                    "kueri_gagal": gagal}, **h}
    if a.out_json:
        a.out_json.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    md = susun_md(h, konteks)
    if a.out_md:
        a.out_md.write_text(md, encoding="utf-8")
    if not a.diam and not a.out_md:
        sys.stdout.reconfigure(encoding="utf-8")
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
