@echo off
rem Klik dua kali: pasang Python/Node bila belum ada, siapkan repo, lalu buka Portal Web.
setlocal
cd /d "%~dp0"
where python >nul 2>nul || where py >nul 2>nul || (
  echo Memasang Python 3.12 ...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements || goto :manual
)
where node >nul 2>nul || (
  echo Memasang Node.js LTS untuk skill data-emiten ...
  winget install -e --id OpenJS.NodeJS.LTS --accept-package-agreements --accept-source-agreements
)
rem winget tidak memperbarui PATH jendela ini; muat ulang dari registry.
for /f "tokens=2*" %%a in ('reg query "HKCU\Environment" /v Path 2^>nul') do set "PATH=%PATH%;%%b"
for /f "tokens=2*" %%a in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v Path 2^>nul') do set "PATH=%PATH%;%%b"
call setup.bat || goto :gagal
where python >nul 2>nul && (python tools\portal_peserta.py) || (py -3 tools\portal_peserta.py)
goto :eof
:manual
echo [GAGAL] Python belum bisa dipasang otomatis. Unduh dari https://www.python.org/downloads/ (centang "Add python.exe to PATH"), lalu klik dua kali file ini lagi.
pause
exit /b 1
:gagal
echo [GAGAL] Persiapan belum selesai. Kirim tangkapan layar jendela ini ke panitia webinar.
pause
exit /b 1
