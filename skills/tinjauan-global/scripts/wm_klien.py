#!/usr/bin/env python3
"""Klien MCP World Monitor (JSON-RPC lewat HTTP) dengan pustaka standar Python.

Pengaman yang sengaja dipasang:
- Hanya tool baca dari akun gratis yang boleh dipanggil (TOOL_DIIZINKAN). Tool lain ditolak sebelum dikirim.
- API key hanya dikirim ke host worldmonitor.app lewat HTTPS, supaya key tidak bisa dibelokkan ke server lain.
- Yang dikirim ke World Monitor hanya kode negara, simbol komoditas, dan nama selat. Angka laporan keuangan
  perusahaan tidak pernah dikirim.
- Ukuran respons dibatasi agar respons yang tidak wajar tidak menghabiskan memori.

API key dibaca dari variabel lingkungan WORLDMONITOR_API_KEY (buat sendiri di https://www.worldmonitor.app/pro,
akun gratis cukup). Jangan menulis key di berkas atau di perintah yang tersimpan di riwayat terminal.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

URL_BAWAAN = "https://worldmonitor.app/mcp"
HOST_DIIZINKAN = ("worldmonitor.app", "www.worldmonitor.app", "api.worldmonitor.app")
USER_AGENT = "corporate-health-check-tinjauan-global/1.0"
BATAS_RESPONS = 8 * 1024 * 1024
VERSI_PROTOKOL = "2025-06-18"

TOOL_DIIZINKAN = frozenset({
    "get_country_macro",
    "get_market_data",
    "get_economic_data",
    "get_price_and_debt_indicators",
    "get_chokepoint_status",
    "get_energy_intelligence",
    "get_mcp_allowance",
})


class GalatWorldMonitor(RuntimeError):
    """Galat yang pesannya aman ditampilkan ke pengguna."""

    def __init__(self, pesan: str, kode: str = "GALAT") -> None:
        super().__init__(pesan)
        self.kode = kode


def validasi_url(url: str) -> str:
    p = urllib.parse.urlparse(url)
    if p.scheme != "https" or (p.hostname or "").lower() not in HOST_DIIZINKAN:
        raise GalatWorldMonitor(
            "Alamat MCP harus https://worldmonitor.app/mcp. Alamat lain ditolak agar API key tidak terkirim ke server lain.",
            "URL_DITOLAK",
        )
    if p.username or p.password or p.port not in (None, 443):
        raise GalatWorldMonitor("Alamat MCP tidak boleh memuat kredensial atau port khusus.", "URL_DITOLAK")
    return url


def _urai_respons(raw: bytes, content_type: str) -> dict[str, Any]:
    teks = raw.decode("utf-8", errors="replace")
    if "text/event-stream" in content_type:
        pesan = None
        data_baris: list[str] = []
        for baris in teks.splitlines() + [""]:
            if baris.startswith("data:"):
                data_baris.append(baris[5:].lstrip())
            elif baris == "" and data_baris:
                kandidat = json.loads("\n".join(data_baris))
                data_baris = []
                if isinstance(kandidat, dict) and ("result" in kandidat or "error" in kandidat):
                    pesan = kandidat
        if pesan is None:
            raise GalatWorldMonitor("Respons World Monitor tidak memuat hasil JSON-RPC.", "RESPONS_RUSAK")
        return pesan
    hasil = json.loads(teks)
    if not isinstance(hasil, dict):
        raise GalatWorldMonitor("Respons World Monitor bukan objek JSON.", "RESPONS_RUSAK")
    return hasil


def isi_hasil_tool(result: dict[str, Any]) -> Any:
    """Ambil isi data dari hasil tools/call (structuredContent, atau teks JSON di content)."""
    if not isinstance(result, dict):
        raise GalatWorldMonitor("Hasil tool tidak dikenali.", "RESPONS_RUSAK")
    if result.get("isError"):
        pesan = ""
        for c in result.get("content") or []:
            if isinstance(c, dict) and c.get("type") == "text":
                pesan = str(c.get("text") or "")[:300]
                break
        raise GalatWorldMonitor(f"World Monitor menolak permintaan: {pesan or 'tanpa keterangan'}", "TOOL_GAGAL")
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    for c in result.get("content") or []:
        if isinstance(c, dict) and c.get("type") == "text":
            try:
                return json.loads(c.get("text") or "")
            except json.JSONDecodeError:
                continue
    raise GalatWorldMonitor("Hasil tool tidak memuat data JSON.", "RESPONS_RUSAK")


class KlienWorldMonitor:
    def __init__(self, api_key: str | None = None, url: str | None = None, timeout: float = 30.0) -> None:
        self.url = validasi_url(url or os.environ.get("WORLDMONITOR_MCP_URL") or URL_BAWAAN)
        self.api_key = (api_key if api_key is not None else os.environ.get("WORLDMONITOR_API_KEY", "")).strip()
        if not self.api_key:
            raise GalatWorldMonitor(
                "API key World Monitor belum diatur. Buat key di https://www.worldmonitor.app/pro (akun gratis cukup), "
                "lalu simpan di variabel lingkungan WORLDMONITOR_API_KEY.",
                "BUTUH_KEY",
            )
        if any(ch in self.api_key for ch in "\r\n") or len(self.api_key) > 512:
            raise GalatWorldMonitor("Format API key tidak valid.", "BUTUH_KEY")
        self.timeout = timeout
        self.sesi: str | None = None
        self._id = 0

    def _kirim(self, metode: str, params: dict[str, Any] | None, notifikasi: bool = False) -> dict[str, Any] | None:
        badan: dict[str, Any] = {"jsonrpc": "2.0", "method": metode}
        if params is not None:
            badan["params"] = params
        if not notifikasi:
            self._id += 1
            badan["id"] = self._id
        hdr = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": USER_AGENT,
            "X-WorldMonitor-Key": self.api_key,
            "MCP-Protocol-Version": VERSI_PROTOKOL,
        }
        if self.sesi:
            hdr["Mcp-Session-Id"] = self.sesi
        req = urllib.request.Request(self.url, data=json.dumps(badan).encode("utf-8"), headers=hdr, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sesi = resp.headers.get("Mcp-Session-Id")
                if sesi and len(sesi) < 256:
                    self.sesi = sesi
                raw = resp.read(BATAS_RESPONS + 1)
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise GalatWorldMonitor("API key World Monitor ditolak. Periksa kembali WORLDMONITOR_API_KEY.", "KEY_DITOLAK") from None
            if e.code == 429:
                raise GalatWorldMonitor("Kuota harian World Monitor habis atau terlalu banyak permintaan. Coba lagi setelah reset (tengah malam UTC).", "KUOTA_HABIS") from None
            raise GalatWorldMonitor(f"World Monitor membalas HTTP {e.code}.", "HTTP_GAGAL") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise GalatWorldMonitor(f"World Monitor tidak terjangkau: {getattr(e, 'reason', e)}", "TIDAK_TERJANGKAU") from None
        if notifikasi:
            return None
        if len(raw) > BATAS_RESPONS:
            raise GalatWorldMonitor("Respons World Monitor melebihi batas ukuran.", "RESPONS_RUSAK")
        try:
            pesan = _urai_respons(raw, ctype)
        except json.JSONDecodeError:
            raise GalatWorldMonitor("Respons World Monitor bukan JSON yang valid.", "RESPONS_RUSAK") from None
        if "error" in pesan:
            err = pesan["error"] if isinstance(pesan["error"], dict) else {}
            raise GalatWorldMonitor(f"World Monitor: {str(err.get('message') or 'galat tanpa keterangan')[:300]}", "RPC_GAGAL")
        return pesan.get("result") or {}

    def mulai(self) -> None:
        if self.sesi is not None:
            return
        self._kirim("initialize", {
            "protocolVersion": VERSI_PROTOKOL,
            "capabilities": {},
            "clientInfo": {"name": "corporate-health-check", "version": "1.0"},
        })
        if self.sesi is None:
            self.sesi = ""
        self._kirim("notifications/initialized", None, notifikasi=True)

    def panggil(self, tool: str, argumen: dict[str, Any] | None = None) -> Any:
        if tool not in TOOL_DIIZINKAN:
            raise GalatWorldMonitor(f"Tool '{tool}' tidak ada dalam daftar yang diizinkan skill ini.", "TOOL_DITOLAK")
        self.mulai()
        hasil = self._kirim("tools/call", {"name": tool, "arguments": argumen or {}})
        return isi_hasil_tool(hasil or {})
