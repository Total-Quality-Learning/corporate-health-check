#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  exec python3 tools/setup.py "$@"
elif command -v python >/dev/null 2>&1; then
  exec python tools/setup.py "$@"
else
  echo "[GAGAL] Python 3 belum terpasang. Pasang Python 3.8+ lalu jalankan ./setup.sh lagi." >&2
  exit 1
fi
