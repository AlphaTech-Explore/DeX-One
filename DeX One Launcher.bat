@echo off
cd /d "%~dp0"

:: Kill any existing dex_server.py processes
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*dex_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1
taskkill /F /IM scrcpy.exe >nul 2>&1

:: Resolve Python executable
set "PYEXE="
if exist "D:\eyeshine-cache\python\cpython-3.12.16-windows-x86_64-none\python.exe" set "PYEXE=D:\eyeshine-cache\python\cpython-3.12.16-windows-x86_64-none\python.exe"
if not defined PYEXE (
  for /f "delims=" %%P in ('where python 2^>nul') do set "PYEXE=%%P" & goto :foundpy
)
:foundpy
if not defined PYEXE (
  for /f "delims=" %%P in ('where py 2^>nul') do ( set "PYEXE=%%P" & goto :foundpy2 )
)
:foundpy2
if not defined PYEXE (
  if exist "%LocalAppData%\Microsoft\WindowsApps\python.exe" set "PYEXE=%LocalAppData%\Microsoft\WindowsApps\python.exe"
)
if not defined PYEXE (
  echo Python not found. Please install Python 3.10+ from https://www.python.org/downloads/
  echo and ensure it is on your PATH, then try again.
  pause
  exit /b 1
)

start "" /B "%PYEXE%" dex_server.py 8765

:: Wait for server to be ready (up to 15s)
set /a tries=0
:waitloop
set /a tries+=1
curl -s -o nul http://127.0.0.1:8765/ >nul 2>&1
if %errorlevel%==0 goto :ready
if %tries% geq 30 goto :ready
timeout /t 1 /nobreak >nul
goto :waitloop
:ready

start "" msedge --kiosk http://127.0.0.1:8765 --edge-kiosk-type=fullscreen --user-data-dir="%~dp0.edge_profile" --no-first-run --disable-features=msVisualSearch,VisualSearch,msVisualSearchHover,msEdgeSidebarV2,EdgeSidebar,msUndersideButton,EdgeShopping,msEdgeShopping,QuickSearchShowMiniMenu,msQuickSearchMiniMenu,Translate --disable-sidebar