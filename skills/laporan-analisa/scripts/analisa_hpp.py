"""Analisa HPP lanjutan (sheet opsional): bahan impor, HPP per item, produksi per batch & reject.

Dipanggil dari analisa.py. Semua angka dihitung deterministik dari sheet:
- Pembelian_Impor : sensitivitas biaya bahan impor terhadap kurs dan harga valas
- Penjualan_Item  : untung/rugi per item (harga jual vs harga modal per unit)
- Produksi_Batch  : harga modal per batch dari bahan yang diambil dan reject, dibanding standar

Uang dalam satuan paket (mis. juta). Harga per unit ditampilkan dalam Rupiah penuh.
"""
from __future__ import annotations

SKENARIO_KURS = (5, 10, 15, 20)


def _id(x: float, d: int) -> str:
    return f"{x:,.{d}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def _geser(b: str, n: int) -> str:
    y, m = map(int, b.split("-"))
    t = y * 12 + (m - 1) + n
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def _faktor_unit(f) -> float:
    """Pengali dari satuan paket ke Rupiah penuh (untuk harga per unit)."""
    if f.samaran or f.juta:
        return 1_000_000.0
    if f.ribu:
        return 1_000.0
    return 1.0


def _per_unit(f, v_paket: float | None) -> str:
    if v_paket is None:
        return "-"
    v = v_paket * _faktor_unit(f)
    if f.samaran:
        return f"{_id(v, 0)} u"
    return ("Rp" if f.rp else "") + _id(v, 0)


def _bulan(a, pid):
    P = a.periode[pid]
    cur = set(P["months"])
    yoy = {_geser(b, -12) for b in P["months"]}
    return cur, yoy


def _n(v) -> float:
    return float(v) if isinstance(v, (int, float)) else 0.0


def _pct(a: float, b: float) -> float | None:
    return (a / b - 1) * 100 if b else None


# ================================================================ impor ===
def ops_impor(a, pid: str) -> dict:
    rows = a.p.get("pembelian_impor")
    if not rows:
        return {"ada": False, "butuh": "Pembelian bahan impor per bulan: kuantitas, harga valas, kurs, bea masuk & biaya kirim",
                "sumber": "Biasanya tersedia jika pembelian, dokumen impor, dan pembayaran valas tercatat per bahan dalam satu sistem."}
    f = a.f
    fu = _faktor_unit(f)
    cur_m, yoy_m = _bulan(a, pid)
    agg = {}
    for r in rows:
        per = r.get("periode")
        if per not in cur_m and per not in yoy_m:
            continue
        k = "c" if per in cur_m else "y"
        nama = r.get("bahan") or "-"
        g = agg.setdefault(nama, {"mu": r.get("mata_uang") or "", "pemasok": r.get("pemasok") or "",
                                  "negara": r.get("negara") or "", "satuan": r.get("satuan") or "",
                                  "c": [0.0, 0.0, 0.0, 0.0], "y": [0.0, 0.0, 0.0, 0.0]})
        qty = _n(r.get("qty"))
        nilai = _n(r.get("nilai_rp"))
        valas = qty * _n(r.get("harga_valas"))
        if not valas and _n(r.get("kurs")):
            valas = nilai * fu / _n(r.get("kurs"))
        landed = r.get("nilai_landed")
        landed = _n(landed) if landed not in (None, "") else nilai * (1 + _n(r.get("biaya_impor_pct")) / 100)
        t = g[k]
        t[0] += qty
        t[1] += valas
        t[2] += nilai
        t[3] += landed
    x = a.hasil[pid]["cur"]
    tot = {k: [sum(g[k][i] for g in agg.values()) for i in range(4)] for k in ("c", "y")}
    landed_c = tot["c"][3]
    if landed_c <= 0:
        return {"ada": False, "butuh": "Pembelian bahan impor pada periode ini", "sumber": "Sheet Pembelian_Impor belum mencakup periode ini."}
    efek_kurs = efek_harga = 0.0
    bahan = []
    for nama, g in sorted(agg.items(), key=lambda kv: -kv[1]["c"][3]):
        c, y = g["c"], g["y"]
        hv_c = c[1] / c[0] if c[0] else None
        hv_y = y[1] / y[0] if y[0] else None
        ku_c = c[2] * fu / c[1] if c[1] else None
        ku_y = y[2] * fu / y[1] if y[1] else None
        lu_c = c[3] / c[0] if c[0] else None
        lu_y = y[3] / y[0] if y[0] else None
        ek = eh = None
        if None not in (hv_c, hv_y, ku_c, ku_y) and c[2]:
            muat = c[3] / c[2]  # pengali bea & biaya (ad valorem)
            ek = c[0] * hv_c * (ku_c - ku_y) * muat / fu
            eh = c[0] * (hv_c - hv_y) * ku_y * muat / fu
            efek_kurs += ek
            efek_harga += eh
        bahan.append({"nama": nama, "pemasok": g["pemasok"], "negara": g["negara"], "mata_uang": g["mu"],
                      "landed": f.uang(c[3]), "porsi": f"{_id(c[3] / landed_c * 100, 1)}%",
                      "harga_valas": (f"{g['mu']} {_id(hv_c, 2)}/{g['satuan']}" if hv_c else "-"),
                      "d_harga": f.nilai(_pct(hv_c, hv_y), "%", True) if hv_c and hv_y else "-",
                      "d_harga_v": _pct(hv_c, hv_y) if hv_c and hv_y else None,
                      "kurs": _id(ku_c, 0) if ku_c else "-",
                      "d_kurs": f.nilai(_pct(ku_c, ku_y), "%", True) if ku_c and ku_y else "-",
                      "d_landed": f.nilai(_pct(lu_c, lu_y), "%", True) if lu_c and lu_y else "-",
                      "d_landed_v": _pct(lu_c, lu_y) if lu_c and lu_y else None})
    rev = x.get("pendapatan") or 0.0
    hpp = x.get("hpp") or 0.0
    lk = x.get("laba_kotor") or (rev - hpp)
    ebit = x.get("ebit")
    gm0 = lk / rev * 100 if rev else None
    porsi_bahan = landed_c / x["hpp_bahan"] * 100 if x.get("hpp_bahan") else None
    porsi_hpp = landed_c / hpp * 100 if hpp else None
    kritis = (a.ambang.get("gross_margin") or {}).get("kritis")

    def skenario(nama, kurs_pct, harga_pct):
        d = landed_c * ((1 + kurs_pct / 100) * (1 + harga_pct / 100) - 1)
        gm = (lk - d) / rev * 100 if rev else None
        return {"nama": nama, "tambah_hpp": f.uang(d, True), "tambah_hpp_v": d,
                "gm": f.nilai(gm, "%"), "dgm": f.nilai(gm - gm0, "poin", True) if None not in (gm, gm0) else "-",
                "laba_usaha": f.uang(ebit - d) if ebit is not None else "-",
                "naik_harga": f.nilai(d / hpp * 100, "%", True) if hpp else "-",
                "status": ("kritis" if (kritis is not None and gm is not None and gm < kritis) or (ebit is not None and ebit - d < 0)
                           else ("waspada" if gm0 is not None and gm is not None and gm0 - gm >= 1 else "aman"))}

    sken = [skenario(f"Kurs melemah {k}%", k, 0) for k in SKENARIO_KURS]
    sken += [skenario("Harga valas naik 5%", 0, 5), skenario("Harga valas naik 10%", 0, 10),
             skenario("Kurs melemah 10% dan harga valas naik 5%", 10, 5)]
    impas_ebit = ebit / landed_c * 100 if ebit is not None and ebit > 0 else None
    impas_kritis = ((lk - kritis / 100 * rev) / landed_c * 100) if (kritis is not None and rev and lk > kritis / 100 * rev) else None
    ku_c_all = [g["c"][2] * fu / g["c"][1] for g in agg.values() if g["c"][1] and g["mu"] == "USD"]
    ku_y_all = [g["y"][2] * fu / g["y"][1] for g in agg.values() if g["y"][1] and g["mu"] == "USD"]
    usd_c = (sum(g["c"][2] for g in agg.values() if g["mu"] == "USD") * fu
             / (sum(g["c"][1] for g in agg.values() if g["mu"] == "USD") or 1)) if ku_c_all else None
    usd_y = (sum(g["y"][2] for g in agg.values() if g["mu"] == "USD") * fu
             / (sum(g["y"][1] for g in agg.values() if g["mu"] == "USD") or 1)) if ku_y_all else None
    mu = sorted({g["mu"] for g in agg.values() if g["mu"]})
    return {"ada": True, "bahan": bahan, "skenario": sken, "mata_uang": ", ".join(mu),
            "landed": f.uang(landed_c), "landed_v": landed_c,
            "porsi_bahan": f.nilai(porsi_bahan, "%"), "porsi_bahan_v": porsi_bahan,
            "porsi_hpp": f.nilai(porsi_hpp, "%"), "porsi_hpp_v": porsi_hpp,
            "landed_yoy": f.uang(tot["y"][3]) if tot["y"][3] else "-",
            "kurs_usd": _id(usd_c, 0) if usd_c else "-", "d_kurs_usd": f.nilai(_pct(usd_c, usd_y), "%", True) if usd_c and usd_y else "-",
            "efek_kurs": f.uang(efek_kurs, True) if tot["y"][0] else "-", "efek_kurs_v": efek_kurs if tot["y"][0] else None,
            "efek_harga": f.uang(efek_harga, True) if tot["y"][0] else "-", "efek_harga_v": efek_harga if tot["y"][0] else None,
            "efek_poin": f.nilai(-(efek_kurs + efek_harga) / rev * 100, "poin", True) if rev and tot["y"][0] else "-",
            "impas_ebit": f.nilai(impas_ebit, "%") if impas_ebit is not None else "-",
            "impas_kritis": f.nilai(impas_kritis, "%") if impas_kritis is not None else "-",
            "kritis_gm": f.nilai(kritis, "%") if kritis is not None else None,
            "gm0": f.nilai(gm0, "%")}


# ================================================================= item ===
def _agg_item(a, rows, months):
    fu = _faktor_unit(a.f)
    out = {}
    for r in rows:
        if r.get("periode") not in months:
            continue
        key = r.get("sku") or r.get("item")
        g = out.setdefault(key, {"sku": r.get("sku") or "", "item": r.get("item") or key, "kelompok": r.get("kelompok") or "",
                                 "satuan": r.get("satuan") or "", "qty": 0.0, "pend": 0.0, "hpp": 0.0, "rej_w": 0.0, "rej_q": 0.0,
                                 "dasar": r.get("dasar_harga_modal") or ""})
        q = _n(r.get("qty_terjual"))
        pend = r.get("pendapatan")
        pend = _n(pend) if pend not in (None, "") else q * _n(r.get("harga_jual_unit")) / fu
        hpp = r.get("hpp")
        hpp = _n(hpp) if hpp not in (None, "") else q * _n(r.get("harga_modal_unit")) / fu
        g["qty"] += q
        g["pend"] += pend
        g["hpp"] += hpp
        if r.get("reject_pct") not in (None, ""):
            g["rej_w"] += _n(r.get("reject_pct")) * q
            g["rej_q"] += q
    return out


def ops_item(a, pid: str) -> dict:
    rows = a.p.get("penjualan_item")
    if not rows:
        return {"ada": False, "butuh": "Penjualan per item/SKU: qty, harga jual, dan harga modal per unit (dari bahan yang diambil dan reject)",
                "sumber": "Biasanya tersedia jika penjualan, produksi, dan biaya bahan tercatat per SKU dalam satu sistem."}
    f = a.f
    fu = _faktor_unit(f)
    cur_m, yoy_m = _bulan(a, pid)
    c, y = _agg_item(a, rows, cur_m), _agg_item(a, rows, yoy_m)
    if not c:
        return {"ada": False, "butuh": "Penjualan per item pada periode ini", "sumber": "Sheet Penjualan_Item belum mencakup periode ini."}
    tot_p = sum(g["pend"] for g in c.values()) or 1
    tot_lk = sum(g["pend"] - g["hpp"] for g in c.values())
    gm_tot = tot_lk / tot_p * 100
    batas_tipis = max(5.0, gm_tot / 2)
    out = []
    for key, g in sorted(c.items(), key=lambda kv: -kv[1]["pend"]):
        lk = g["pend"] - g["hpp"]
        gm = lk / g["pend"] * 100 if g["pend"] else None
        gy = y.get(key)
        gmy = (gy["pend"] - gy["hpp"]) / gy["pend"] * 100 if gy and gy["pend"] else None
        asp = g["pend"] / g["qty"] if g["qty"] else None
        modal = g["hpp"] / g["qty"] if g["qty"] else None
        asp_y = gy["pend"] / gy["qty"] if gy and gy["qty"] else None
        modal_y = gy["hpp"] / gy["qty"] if gy and gy["qty"] else None
        dgm = gm - gmy if None not in (gm, gmy) else None
        if lk < 0:
            st, tanda = "kritis", "rugi"
        elif gm is not None and gm < batas_tipis:
            st, tanda = "waspada", "margin tipis"
        elif dgm is not None and dgm <= -3:
            st, tanda = "waspada", "margin tergerus"
        else:
            st, tanda = "aman", "untung"
        out.append({"sku": g["sku"], "nama": g["item"], "kelompok": g["kelompok"],
                    "qty": f"{_id(g['qty'], 0)} {g['satuan']}".strip(), "pendapatan": f.uang(g["pend"]),
                    "porsi": f"{_id(g['pend'] / tot_p * 100, 1)}%",
                    "harga_jual": _per_unit(f, asp), "harga_modal": _per_unit(f, modal),
                    "d_harga_jual": f.nilai(_pct(asp, asp_y), "%", True) if asp and asp_y else "-",
                    "d_harga_modal": f.nilai(_pct(modal, modal_y), "%", True) if modal and modal_y else "-",
                    "d_harga_modal_v": _pct(modal, modal_y) if modal and modal_y else None,
                    "gm": f.nilai(gm, "%"), "gm_v": gm, "dgm": f.nilai(dgm, "poin", True) if dgm is not None else "-", "dgm_v": dgm,
                    "laba_kotor": f.uang(lk), "lk_v": lk,
                    "reject": f"{_id(g['rej_w'] / g['rej_q'], 1)}%" if g["rej_q"] else "-",
                    "naik_impas": f.nilai((modal / asp - 1) * 100, "%", True) if lk < 0 and asp else "-",
                    "status": st, "tanda": tanda, "dasar": g["dasar"]})
    rugi = [r for r in out if r["lk_v"] < 0]
    rugi.sort(key=lambda r: r["lk_v"])
    tipis = [r for r in out if r["tanda"] == "margin tipis"]
    total_rugi = sum(r["lk_v"] for r in rugi)
    return {"ada": True, "rows": out, "jumlah": len(out), "jumlah_rugi": len(rugi), "jumlah_tipis": len(tipis),
            "rugi": [{"nama": r["nama"], "sku": r["sku"], "laba_kotor": r["laba_kotor"], "gm": r["gm"],
                      "harga_jual": r["harga_jual"], "harga_modal": r["harga_modal"], "naik_impas": r["naik_impas"]} for r in rugi],
            "total_rugi": f.uang(-total_rugi), "total_rugi_v": total_rugi,
            "gm_total": f.nilai(gm_tot, "%"), "batas_tipis": f.nilai(batas_tipis, "%"),
            "laba_tanpa_rugi": f.uang(tot_lk - total_rugi), "laba_kotor": f.uang(tot_lk)}


# ================================================================ batch ===
def _agg_batch(rows, months):
    out = {}
    for r in rows:
        if r.get("periode") not in months:
            continue
        key = r.get("sku") or r.get("item")
        g = out.setdefault(key, {"sku": r.get("sku") or "", "item": r.get("item") or key, "lini": r.get("lini") or "",
                                 "satuan": r.get("satuan") or "", "n": 0, "out": 0.0, "rej": 0.0, "baik": 0.0, "rstd_w": 0.0,
                                 "bd": 0.0, "bs": 0.0, "konv": 0.0, "biaya": 0.0, "penyebab": {}})
        qo = _n(r.get("qty_output"))
        qr = _n(r.get("qty_reject"))
        qb = _n(r.get("qty_baik")) or max(qo - qr, 0.0)
        if not qo:
            qo = qb + qr
        bd = _n(r.get("bahan_diambil"))
        bs = _n(r.get("bahan_standar")) or bd
        konv = _n(r.get("biaya_konversi"))
        biaya = _n(r.get("biaya_total")) or (bd + konv)
        if not konv:
            konv = max(biaya - bd, 0.0)
        g["n"] += 1
        g["out"] += qo
        g["rej"] += qr
        g["baik"] += qb
        g["rstd_w"] += _n(r.get("reject_standar_pct")) * qo
        g["bd"] += bd
        g["bs"] += bs
        g["konv"] += konv
        g["biaya"] += biaya
        if r.get("penyebab_reject"):
            g["penyebab"][r["penyebab_reject"]] = g["penyebab"].get(r["penyebab_reject"], 0) + qr
    for g in out.values():
        g["rstd"] = g["rstd_w"] / g["out"] if g["out"] else 0.0
        g["r"] = g["rej"] / g["out"] * 100 if g["out"] else 0.0
        dasar = g["bs"] + g["konv"]
        baik_std = g["out"] * (1 - g["rstd"] / 100)
        g["std_unit"] = dasar / baik_std if baik_std else None
        g["boros"] = g["bd"] - g["bs"]
        g["reject_lebih"] = dasar * (1 - g["baik"] / baik_std) if baik_std else 0.0
        g["erosi"] = g["boros"] + g["reject_lebih"]
        g["unit"] = g["biaya"] / g["baik"] if g["baik"] else None
    return out


def ops_batch(a, pid: str) -> dict:
    rows = a.p.get("produksi_batch")
    if not rows:
        return {"ada": False, "butuh": "Hasil produksi per batch: qty keluar, reject, bahan yang diambil vs standar, dan biaya batch",
                "sumber": "Biasanya tersedia jika pengambilan bahan, hasil produksi, dan QC dicatat per batch/job order dan terhubung ke biaya."}
    f = a.f
    cur_m, yoy_m = _bulan(a, pid)
    c, y = _agg_batch(rows, cur_m), _agg_batch(rows, yoy_m)
    if not c:
        return {"ada": False, "butuh": "Produksi per batch pada periode ini", "sumber": "Sheet Produksi_Batch belum mencakup periode ini."}
    item_c = _agg_item(a, a.p.get("penjualan_item") or [], cur_m)
    rev = a.hasil[pid]["cur"].get("pendapatan") or 0.0
    out, lini = [], {}
    for key, g in sorted(c.items(), key=lambda kv: -kv[1]["erosi"]):
        gy = y.get(key)
        pend = (item_c.get(key) or {}).get("pend")
        poin = g["erosi"] / pend * 100 if pend else None
        lebih_bahan = (g["bd"] / g["bs"] - 1) * 100 if g["bs"] else 0.0
        penyebab = max(g["penyebab"], key=g["penyebab"].get) if g["penyebab"] else ""
        st = ("kritis" if (poin is not None and poin >= 5) or g["r"] >= 2 * max(g["rstd"], 0.5) else
              ("waspada" if (poin is not None and poin >= 2) or g["r"] > g["rstd"] * 1.3 or lebih_bahan >= 3 else "aman"))
        out.append({"sku": g["sku"], "nama": g["item"], "lini": g["lini"], "batch": g["n"],
                    "output": f"{_id(g['out'], 0)} {g['satuan']}".strip(), "reject": f"{_id(g['r'], 1)}%", "reject_v": g["r"],
                    "reject_std": f"{_id(g['rstd'], 1)}%", "reject_ly": f"{_id(gy['r'], 1)}%" if gy else "-",
                    "lebih_bahan": f.nilai(lebih_bahan, "%", True), "lebih_bahan_v": lebih_bahan,
                    "modal_aktual": _per_unit(f, g["unit"]), "modal_std": _per_unit(f, g["std_unit"]),
                    "boros": f.uang(g["boros"]), "reject_rp": f.uang(g["reject_lebih"]),
                    "erosi": f.uang(g["erosi"]), "erosi_v": g["erosi"], "erosi_ly": f.uang(gy["erosi"]) if gy else "-",
                    "poin": f.nilai(-poin, "poin", True) if poin is not None else "-", "poin_v": poin,
                    "penyebab": penyebab, "status": st})
        L = lini.setdefault(g["lini"] or "-", {"out": 0.0, "rej": 0.0, "erosi": 0.0, "rstd_w": 0.0})
        L["out"] += g["out"]
        L["rej"] += g["rej"]
        L["erosi"] += g["erosi"]
        L["rstd_w"] += g["rstd"] * g["out"]
    tot_erosi = sum(g["erosi"] for g in c.values())
    tot_boros = sum(g["boros"] for g in c.values())
    tot_rej = sum(g["reject_lebih"] for g in c.values())
    tot_y = sum(g["erosi"] for g in y.values()) if y else None
    rev_y = (a.hasil[pid]["comps"].get("yoy") or {}).get("pendapatan")
    poin_y = tot_y / rev_y * 100 if tot_y is not None and rev_y else None
    poin_c = tot_erosi / rev * 100 if rev else None
    batch_buruk = []
    for r in rows:
        if r.get("periode") not in cur_m:
            continue
        qo = _n(r.get("qty_output")) or (_n(r.get("qty_baik")) + _n(r.get("qty_reject")))
        rr = _n(r.get("qty_reject")) / qo * 100 if qo else 0.0
        std = _n(r.get("reject_standar_pct"))
        if rr > max(std * 1.5, std + 1):
            batch_buruk.append((rr, r, std))
    batch_buruk.sort(key=lambda t: -t[0])
    return {"ada": True, "rows": out,
            "lini": [{"nama": k, "reject": f"{_id(v['rej'] / v['out'] * 100, 1)}%" if v["out"] else "-",
                      "reject_std": f"{_id(v['rstd_w'] / v['out'], 1)}%" if v["out"] else "-", "erosi": f.uang(v["erosi"])}
                     for k, v in sorted(lini.items(), key=lambda kv: -kv[1]["erosi"])],
            "erosi": f.uang(tot_erosi), "erosi_v": tot_erosi, "boros": f.uang(tot_boros), "reject_rp": f.uang(tot_rej),
            "poin": f.nilai(-poin_c, "poin", True) if poin_c is not None else "-", "poin_v": poin_c,
            "erosi_ly": f.uang(tot_y) if tot_y is not None and y else "-",
            "poin_ly": f.nilai(-poin_y, "poin", True) if poin_y is not None else "-",
            "d_poin": f.nilai(-(poin_c - poin_y), "poin", True) if None not in (poin_c, poin_y) else "-",
            "d_poin_v": (poin_c - poin_y) if None not in (poin_c, poin_y) else None,
            "jumlah_batch": sum(g["n"] for g in c.values()),
            "batch_buruk": [{"periode": r.get("periode"), "batch": r.get("no_batch") or "-", "nama": r.get("item") or r.get("sku"),
                             "lini": r.get("lini") or "", "reject": f"{_id(rr, 1)}%", "reject_std": f"{_id(std, 1)}%",
                             "penyebab": r.get("penyebab_reject") or ""} for rr, r, std in batch_buruk[:8]]}


# ============================================================ ringkasan ===
def penyebab_margin(a, ops: dict) -> list[str]:
    """Kalimat penyebab tambahan untuk cerita 'Margin kotor tergerus' (periode YTD)."""
    out = []
    b = (ops.get("batch") or {}).get("ytd") or {}
    it = (ops.get("item") or {}).get("ytd") or {}
    im = (ops.get("impor") or {}).get("ytd") or {}
    if b.get("ada") and b["rows"]:
        w = b["rows"][0]
        out.append(f"Reject dan pemakaian bahan di atas standar menggerus {b['erosi']} ({b['poin']} margin; tahun lalu "
                   f"{b['poin_ly']}); terbesar {w['nama']} (reject {w['reject']} vs standar {w['reject_std']}, bahan {w['lebih_bahan']}).")
    if it.get("ada") and it["jumlah_rugi"]:
        nama = ", ".join(f"{r['nama']} ({r['gm']})" for r in it["rugi"][:2])
        out.append(f"{it['jumlah_rugi']} item dijual di bawah harga modal: {nama}; rugi kotor {it['total_rugi']}.")
    if im.get("ada") and im.get("efek_kurs_v") is not None:
        out.append(f"Bahan impor {im['porsi_bahan']} dari biaya bahan; kurs menambah biaya {im['efek_kurs']} dan harga valas "
                   f"{im['efek_harga']} dibanding tahun lalu.")
    return out
