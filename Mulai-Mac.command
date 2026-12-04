#!/usr/bin/env bash
# Klik dua kali di Finder: siapkan repo lalu buka Portal Web.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 belum ada. macOS akan menawarkan memasang Command Line Tools: klik Install, lalu buka file ini lagi."
  xcode-select --install 2>/dev/null
  read -r -p "Tekan Enter untuk menutup..."; exit 1
fi
if ! command -v node >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install node
  else echo "Node.js belum ada (hanya untuk skill data-emiten). Unduh dari https://nodejs.org lalu buka file ini lagi bila perlu."
  fi
fi
bash setup.sh || { echo "[GAGAL] Persiapan belum selesai. Kirim tangkapan layar jendela ini ke panitia webinar."; read -r -p "Tekan Enter..."; exit 1; }
python3 tools/portal_peserta.py
