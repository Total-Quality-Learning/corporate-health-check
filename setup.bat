@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
  python tools\setup.py %*
  exit /b %errorlevel%
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 tools\setup.py %*
  exit /b %errorlevel%
)
echo [GAGAL] Python 3 belum terpasang di komputer ini. Unduh dari https://www.python.org/downloads/ lalu jalankan setup.bat lagi.
exit /b 1
