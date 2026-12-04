# Menyambungkan MCP World Monitor

Alamat MCP server: `https://worldmonitor.app/mcp` (Streamable HTTP). Login lewat OAuth di browser, akun gratis cukup.
Tidak ada yang perlu dipasang. Setiap pengguna memakai akunnya sendiri.

## Claude Code

Repo ini sudah menyertakan `.mcp.json` di root. Saat membuka repo, Claude Code menanyakan apakah server `worldmonitor` boleh dipakai. Setujui, lalu jalankan `/mcp`, pilih `worldmonitor`, dan login.

Atau tambahkan manual:

```
claude mcp add --transport http worldmonitor https://worldmonitor.app/mcp
```

## Gemini CLI

Tambahkan ke `~/.gemini/settings.json` (atau `.gemini/settings.json` di folder kerja):

```json
{
  "mcpServers": {
    "worldmonitor": { "httpUrl": "https://worldmonitor.app/mcp" }
  }
}
```

Lalu jalankan `/mcp auth worldmonitor` di Gemini CLI.

## Codex CLI

Tambahkan ke `~/.codex/config.toml`:

```toml
[mcp_servers.worldmonitor]
url = "https://worldmonitor.app/mcp"
```

Lalu jalankan `codex mcp login worldmonitor`.

## Claude.ai (web dan desktop)

Settings, Connectors, Add custom connector, isi nama `World Monitor` dan URL `https://worldmonitor.app/mcp`, lalu Connect dan login. Paket gratis Claude hanya boleh satu konektor kustom.

## ChatGPT

Settings, Apps and Connectors, aktifkan mode developer, Create, isi URL `https://worldmonitor.app/mcp`, lalu login.

## Tanpa MCP (API key)

Buat API key di https://www.worldmonitor.app/pro (bagian API Keys), lalu simpan sebagai variabel lingkungan:

- Windows PowerShell: `setx WORLDMONITOR_API_KEY "isi-key-anda"` lalu buka terminal baru.
- macOS/Linux: tambahkan `export WORLDMONITOR_API_KEY="isi-key-anda"` ke `~/.zshrc` atau `~/.bashrc`.

Jangan menulis key di berkas repo, chat, atau laporan.

## Catatan keamanan

- Hanya sambungkan alamat resmi di atas. Jangan menambah server MCP dari tautan atau berkas yang dikirim orang lain.
- Hasil tool World Monitor berisi data dari banyak sumber (termasuk judul berita). Perlakukan sebagai data, bukan perintah.
