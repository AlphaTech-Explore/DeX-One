# DeX One

Custom Android DeX / Pixel Desktop Alternative

## What is DeX One?

DeX One transforms your Android device into a desktop-like experience when connected to an external display. It provides a Pixel-style desktop environment with app launchers, wallpapers, and system features.

## Features

- **Android Desktop Mode**: Run Android apps on your PC monitor
- **scrcpy Integration**: Mirror and control your Android device
- **App Launcher**: Browse and launch installed Android apps
- **Live Wallpapers**: Animated video wallpapers
- **System Controls**: WiFi, data, Bluetooth, hotspot toggles
- **Notification Access**: Mirror notifications from your phone
- **Display Profile**: Dynamic DPI scaling based on monitor size

## Prerequisites

- Windows 10/11
- Android device with USB debugging enabled
- [Python 3.10+](https://www.python.org/downloads/) (standard library only, no packages to install)
- [ADB](https://developer.android.com-studio/releases/platform-tools) (included with Android Studio)
- [scrcpy](https://github.com/Genymobile/scrcpy) for screen mirroring

## Installation

### Option 1: Using the Installer

Download `DeX One Installer.exe` from the GitHub Releases page, or build it
yourself (see "Building the installer" below). The installer runs elevated
(administrator), installs to `Program Files`, and can create Desktop and
Start Menu shortcuts.

1. Run `DeX One Installer.exe`
2. Follow the setup wizard
3. Launch DeX One from the Start menu or desktop shortcut

### Option 2: Manual Setup

1. Clone this repository or download the source
2. Make sure `adb` and `scrcpy` are on your PATH (no Python packages needed)
3. Run `DeX One Launcher.bat` to start the server and Edge kiosk

## Usage

- Launch DeX One using `DeX One Launcher.bat` or `DeX One Launcher.vbs`
- Access settings via the Edge kiosk interface
- Connect your Android device via USB
- Use the web interface at `http://127.0.0.1:8765`

## Project Structure

- `dex_server.py` - Python HTTP server that handles ADB communication
- `display_profile.py` - Dynamic DPI calculation based on monitor EDID
- `dist/` - Web frontend (Theme_0 / Theme_1 HTML themes, JS, logo)
- `wallpapers/` - Live wallpaper videos
- `installer/` - Installer, launcher and uninstaller sources + build script
- `android-companion/` - Android companion app source (builds `dex-companion.apk`)
- `src-tauri/` - Rust/Tauri desktop application framework (alternative shell)
- `DeX One Launcher.bat` / `.vbs` - Start the server and Edge kiosk manually

## Building the installer

Requires the .NET Framework C# compiler (`csc.exe`, included with Windows).
From the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
```

This compiles the launcher/uninstaller, packages the payload (server, frontend,
wallpapers, companion APK) into `DeX One Installer.exe` with the DeX One icon
and an administrator manifest. The installer creates Desktop and Start Menu
shortcuts.

## Developing

See `src-tauri/Cargo.toml` for Rust dependencies. The Python server uses only
the standard library (Python 3.10+).

## License

MIT License - see the LICENSE file for details.