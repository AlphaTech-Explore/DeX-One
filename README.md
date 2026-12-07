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
- [Python 3.10+](https://www.python.org/downloads/)
- [ADB](https://developer.android.com-studio/releases/platform-tools) (included with Android Studio)
- [scrcpy](https://github.com/Genymobile/scrcpy) for screen mirroring

## Installation

### Option 1: Using the Installer

1. Run `DeX One Installer.exe`
2. Follow the setup wizard
3. Launch DeX One from the Start menu or desktop shortcut

### Option 2: Manual Setup

1. Clone this repository or download the source
2. Install dependencies: `pip install -r requirements.txt` (if available)
3. Run `DeX One Launcher.bat` to start the server and Edge kiosk

## Usage

- Launch DeX One using `DeX One Launcher.bat` or `DeX One Launcher.vbs`
- Access settings via the Edge kiosk interface
- Connect your Android device via USB
- Use the web interface at `http://127.0.0.1:8765`

## Project Structure

- `dex_server.py` - Python HTTP server that handles ADB communication
- `display_profile.py` - Dynamic DPI calculation based on monitor EDID
- `src-tauri/` - Rust/Tauri desktop application framework
- `android-companion/` - Android companion app source
- `dist/` - Built web frontend (HTML/JS)
- `wallpapers/` - Live wallpaper videos
- `win32_bridge.py` - Windows API bindings for screen capture and input

## Developing

See `src-tauri/Cargo.toml` for Rust dependencies and `dex_server.py` for Python setup.

## License

MIT License - see the LICENSE file for details.