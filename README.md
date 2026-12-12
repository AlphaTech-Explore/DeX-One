<div align="center">

<img src="dist/dex-one-logo.png" alt="DeX One logo" width="110" />

# DeX One

**Your Android phone, as a real desktop.**

A Pixel-style desktop environment for Android — run your phone apps in freeform
windows on a big screen with mouse and keyboard, snap them side-by-side,
mirror notifications, and make the desktop yours.

[![Release](https://img.shields.io/github/v/release/AlphaTech-Explore/DeX-One?label=Release&color=FF7A1A)](https://github.com/AlphaTech-Explore/DeX-One/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-success.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-blue.svg)](#prerequisites)
[![Python](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-3776AB.svg)](https://www.python.org/downloads/)

<img src="docs/images/desktop.jpg" alt="DeX One desktop with live wallpaper and phone apps" width="860" />

</div>

## Why DeX One?

Samsung DeX is nice — if you own a Samsung. DeX One brings the same idea to
**any Android phone**: plug it into your PC over USB and get a proper desktop
with windows, a taskbar, an app drawer, Quick Settings, notifications, and
live wallpapers — rendered by a lightweight local server and streamed apps
via scrcpy, with a Python standard-library backend (nothing to `pip install`).

## Screenshots

<table>
  <tr>
    <td align="center"><img src="docs/images/drawer.jpg" alt="App drawer" width="420" /><br /><sub><b>App drawer</b> — every phone app, searchable</sub></td>
    <td align="center"><img src="docs/images/windows.jpg" alt="Freeform app windows" width="420" /><br /><sub><b>Freeform windows</b> — drag, resize, minimize, maximize</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/images/snapped.jpg" alt="Snapped split-screen windows" width="420" /><br /><sub><b>Split-screen snapping</b> — drag the seam to resize both</sub></td>
    <td align="center"><img src="docs/images/settings.jpg" alt="One Settings" width="420" /><br /><sub><b>One Settings</b> — wallpaper, theme, display size, cursor</sub></td>
  </tr>
</table>

## Features

- **Freeform windows** — drag, resize (every edge/corner), minimize, maximize,
  and restore your phone apps like desktop windows.
- **Split-screen snapping** — drag a window to the left/right edge to snap it;
  snap a second window to the other half. Drag the divider to resize both at
  once, double-click it to swap sides.
- **App drawer & desktop icons** — every installed phone app, searchable;
  pin apps to the taskbar or desktop (hover an icon in the drawer to add/remove).
- **Quick Settings shade** — Wi‑Fi, Bluetooth, mobile data, hotspot, brightness
  and volume sliders, dark theme, and display size — one click on the right side
  of the status bar opens it with your notifications stacked below.
- **Mirrored notifications** — via the tiny DeX One Companion app: cards with
  app icons, toasts for new notifications, click one to open its app (and clear
  it), or **Clear all**.
- **Pixel lock screen** — boots into a Pixel-style lock over your wallpaper
  (huge two-tone clock with wallpaper-derived colors, slide-up unlock). If your
  phone uses a PIN lock, the same PIN unlocks DeX One; phones without a lock
  skip straight in. Lock anytime with the Quick Settings lock button or
  `Ctrl+Alt+L`; power off directly from the lock screen (with confirmation).
- **One Keys game keymaps** — a dedicated per-app keymapping tool: WASD
  virtual joystick, mouse-look with pointer lock, and Tap/Hold/Swipe bindings
  (click-to-place on the live game window), with true multitouch so movement
  and fire work simultaneously. Profiles save separately for every app.
- **Live wallpapers** — a curated set of animated video wallpapers (10 included),
  plus your phone's wallpaper or a calm built-in silk background.
- **One Settings** — PC-only preferences that persist across restarts:
  wallpaper, dark theme, display size (DPI), cursor size/color/outline,
  mouse-wheel speed, and auto-hide taskbar.
- **Custom cursor everywhere** — your cursor style follows you across the whole
  desktop, including scrollbars and screen edges.
- **Startup splash** — an animated DeX One logo while everything loads in the
  background.
- **Dynamic display density** — Android DPI derived from your monitor's EDID
  (with a manual per-monitor override in One Settings).
- **Installer** — one elevated setup exe with DeX One icon, Desktop + Start Menu
  shortcuts, and an uninstaller.

## Download & install

### Option 1: Installer (recommended)

1. Download **`DeX One Installer.exe`** from the
   [latest release](https://github.com/AlphaTech-Explore/DeX-One/releases/latest).
2. Run it and follow the wizard (it requests administrator rights, installs to
   `Program Files`, and can create Desktop/Start Menu shortcuts).
3. Launch DeX One from the shortcut.

### Option 2: Run from source

1. Clone this repository.
2. Install the prerequisites below (`adb`/`scrcpy` on your PATH).
3. Run `DeX One Launcher.bat` (or `DeX One Launcher.vbs` for a windowless start).

## Prerequisites

| Requirement | Notes |
| --- | --- |
| Windows 10/11 | The desktop host |
| Python 3.10+ | Standard library only — nothing to install |
| ADB | Looks for `D:\tools\scrcpy\adb.exe` first, else `adb` on PATH ([platform-tools](https://developer.android.com/tools/adb)) |
| scrcpy | Server binary expected next to ADB (`D:\tools\scrcpy\scrcpy-server`) or available via your installation ([scrcpy](https://github.com/Genymobile/scrcpy)) |
| Android phone | USB debugging enabled and this PC authorized |
| Microsoft Edge | Used for the fullscreen kiosk shell in the launcher flow |

## Usage

1. Enable **USB debugging** on your phone (Settings → Developer options) and
   plug it in; accept the authorization prompt on the phone.
2. Launch DeX One (shortcut, `.bat`, or `.vbs`). A short logo animation plays
   while the desktop, device, and app list load in the background.
3. Click any desktop/taskbar/drawer icon to open the app in a window.
4. **Snap:** drag a window's titlebar to the left or right screen edge, then
   click a suggestion (or drag another window to the opposite edge) to pair it.
   Drag the seam between snapped windows to resize both; double-click it to swap.
5. **Shade:** click anywhere on the right side of the status bar (icons, battery,
   or the bell) to open Quick Settings with notifications underneath.
6. **Customize:** open **One Settings** from the desktop/drawer to change
   wallpaper, theme, display size, cursor, and taskbar behavior. Changes save
   automatically.

## Troubleshooting

- **Phone not detected** — replug the cable, confirm USB debugging is on and
  this PC is authorized (`adb devices` should list it as `device`, not `unauthorized`).
- **Black/blank app window** — close and reopen the app; if it persists,
  restart DeX One so the streaming session is re-established.
- **Port 8765 already in use** — the launcher stops previous DeX One server
  processes before starting; make sure no other service is bound to 8765.
- **Live wallpaper frozen** — it recovers automatically (watchdog restarts
  playback); switching the wallpaper in One Settings also resets it.

## For developers

### Architecture

```
┌──────────────────────────── Windows PC ────────────────────────────┐
│  Edge kiosk / Tauri shell            (dist/Theme_0.html · Theme_1) │
│        │  HTTP + WebSocket (/ws/vd video, touch/key/text/scroll)   │
│  dex_server.py  (stdlib only)  ── ADB / scrcpy-server ──►  Android │
│        │                                    ▲                      │
│        └──────── companion APK ◄────────────┘  notifications/icons │
└────────────────────────────────────────────────────────────────────┘
```

- **`dex_server.py`** — HTTP server + WebSocket video bridge. Discovers
  devices, launches apps on virtual displays at the negotiated size/DPI,
  forwards touch/keyboard/text/scroll, serves icons, wallpapers, display
  info, and persisted desktop settings (`cursor_settings.json`,
  `desktop_settings.json`, `layout.json` — all recreated on first run).
- **`display_profile.py`** — monitor EDID detection (via WMI) → default
  Android density bucket, with per-monitor overrides persisted in
  `display_settings.json`.
- **`dist/`** — the web frontend. `Theme_0.html` is the shell (served at
  `/`); `theme-display.js` owns display-density state.
- **`android-companion/`** — small Kotlin companion app that mirrors
  notifications/icons/status to the server. Build it with Android Studio /
  Gradle (`assembleDebug`) and produce `dex-companion.apk`, or use the
  committed APK at the repo root.
- **`installer/`** — C# installer/launcher/uninstaller sources and
  `build_installer.ps1`. The installer embeds the payload (server, frontend,
  wallpapers, APK), runs elevated, and creates shortcuts.

### Run the server manually

```powershell
python dex_server.py 8765        # then open http://127.0.0.1:8765
```

### Build the installer

Requires the .NET Framework C# compiler (`csc.exe`, shipped with Windows):

```powershell
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
```

Produces `DeX One Installer.exe` at the repo root (gitignored — attach it to
a GitHub Release).

### Updates

DeX One checks GitHub Releases for a newer version (on startup, every 6 hours,
and manually via **One Settings → Device → App updates → Check now**). When one
is available, an in-app banner and the **Update** button in One Settings both
download the new installer and install it automatically (silent install after
the Windows UAC prompt), then restart into the new version. To publish an
update: bump `APP_VERSION` in `dex_server.py` (keep `DEXONE_VERSION` in
`dist/Theme_0.html` and `AppVersion` in `installer/Installer.cs` in sync), build
the installer, commit, tag `vX.Y.Z`, push, and attach the installer to a
GitHub Release.

### Project structure

```
dex_server.py            server: ADB/scrcpy bridge, HTTP + WebSocket
display_profile.py       monitor EDID → DPI profile
dist/                    web frontend (themes, logo, favicon)
wallpapers/              live wallpaper videos (10)
android-companion/       Kotlin companion app source
installer/               installer/launcher/uninstaller C# sources
DeX One Launcher.bat/.vbs  manual launch helpers (server + Edge kiosk)
dex-companion.apk        prebuilt companion (or rebuild from source)
requirements.txt         stdlib-only note (no third-party packages)
```

### Contributing

Fork, branch, and open a pull request. Keep server code stdlib-only and
frontend changes inside `dist/`. Please test window snapping, the shade, and
One Settings persistence when touching those areas.

## License

MIT — see [LICENSE](LICENSE). ADB and scrcpy are third-party tools under
their own licenses; this project does not redistribute them (the installer
expects them installed or on PATH, aside from the bundled scrcpy server the
companion flow uses).

---

<div align="center">
  Made for people who'd rather use their phone like a PC.
</div>
