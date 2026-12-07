@echo off
:: Add DeX One to Windows Start Menu
set "APP_DIR=%~dp0"
:: Normalize path - remove trailing backslash if present
set "APP_DIR=%APP_DIR:~0,-1%"

:: Determine Start Menu folder
set "START_MENU=%APPDATA%\Microsoft\Windows\Start Menu\Programs"
if not exist "%START_MENU%" set "START_MENU=%ProgramData%\Microsoft\Windows\Start Menu\Programs"

:: Create DeX One folder in Start Menu
set "DEX_START=%START_MENU%\DeX One"
if not exist "%DEX_START%" mkdir "%DEX_START%"

:: Create shortcut to Launcher.bat
set "SHORTCUT=%DEX_START%\DeX One.lnk"
if not exist "%SHORTCUT%" (
    :: Use PowerShell to create the shortcut since WScript is not always available
    powershell -NoProfile -Command ^
        " \$wshell = New-Object -ComObject WScript.Shell ^
          \$shortcut = \$wshell.CreateShortcut('%SHORTCUT%') ^
          \$shortcut.TargetPath = '%APP_DIR%\\DeX One Launcher.bat' ^
          \$shortcut.WorkingDirectory = '%APP_DIR%' ^
          \$shortcut.IconLocation = '%APP_DIR%\\DeX One.ico' ^
          \$shortcut.Save() "
    if %errorlevel% equ 0 (
        echo Successfully created Start Menu shortcut: %SHORTCUT%
    ) else (
        echo Failed to create shortcut. Please run as administrator.
    )
) else (
    echo Start Menu shortcut already exists: %SHORTCUT%
)

echo.
echo DeX One Start Menu installation complete.
echo You can now find DeX One in your Windows Start Menu.