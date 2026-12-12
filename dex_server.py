import base64
import ctypes
import ctypes.wintypes
import hashlib
import json
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import urllib.request
from urllib.parse import parse_qs, quote, urlparse

from display_profile import (
    dynamic_dpi_for_stream,
    get_display_profile,
    set_display_dpi,
)

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(ROOT_DIR, "dist")
WALLPAPERS_DIR = os.path.join(ROOT_DIR, "wallpapers")
LAYOUT_FILE = os.path.join(ROOT_DIR, "layout.json")
CURSOR_SETTINGS_FILE = os.path.join(ROOT_DIR, "cursor_settings.json")
DESKTOP_SETTINGS_FILE = os.path.join(ROOT_DIR, "desktop_settings.json")
# App version for the GitHub Releases updater. Bump together with the
# release tag (vX.Y.Z) when publishing a new version.
APP_VERSION = "1.4.4"
GITHUB_REPO = "AlphaTech-Explore/DeX-One"
ICON_CACHE_DIR = os.path.join(DIST_DIR, "icon_cache")
os.makedirs(ICON_CACHE_DIR, exist_ok=True)

ADB_PATH = r"D:\tools\scrcpy\adb.exe"
SCRCPY_PATH = r"D:\tools\scrcpy\scrcpy.exe"
SCRCPY_SERVER_PATH = r"D:\tools\scrcpy\scrcpy-server"
JAVA_PATH = r"D:\Program Files\Android\Android Studio\jbr\bin\java.exe"
APKTOOL_PATH = r"D:\tools\apktool\apktool.jar"
COMPANION_PKG = "com.alphatech.dexcompanion"
COMPANION_APK_CANDIDATES = [
    os.path.join(ROOT_DIR, "dex-companion.apk"),
    os.path.join(ROOT_DIR, "android-companion", "app", "build", "outputs", "apk", "debug", "app-debug.apk"),
    os.path.join(ROOT_DIR, "android-companion", "app", "build", "outputs", "apk", "release", "app-release.apk"),
]
if not os.path.exists(ADB_PATH):
    ADB_PATH = "adb"

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

PUSHED_DEVICES = set()
COMPANION_READY = {}
COMPANION_RETRY_AFTER = {}
APPS_CACHE = {}
ACTIVE_SESSIONS = {}
PORT_LOCK = threading.Lock()
NEXT_PORT = 27200

# ---------------------------------------------------------------- Start key
# The keyboard's Windows (Start) key never reaches a web page: the OS eats it.
# A low-level hook swallows it while the DeX One kiosk window covers the screen
# and bumps a counter the UI polls, so the UI can open All Apps instead.
# Start+Shift+S / Start+Shift+R are replayed to Windows (Snipping Tool) so the
# kiosk passes those two system shortcuts through instead of eating them.
HK_LOCK = threading.Lock()
HK_STATE = {"seq": 0, "swallow_up": False, "win_down": False, "shift_down": False}
HK_HOOK_PROC = None

VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_SHIFT = 0x10
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_S = 0x53
VK_R = 0x52
KEYEVENTF_KEYUP = 0x0002
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MONITOR_DEFAULTTONEAREST = 2


class _KbdLlHookStruct(ctypes.Structure):
    _fields_ = [
        ("vkCode", ctypes.c_ulong),
        ("scanCode", ctypes.c_ulong),
        ("flags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", ctypes.wintypes.RECT),
        ("rcWork", ctypes.wintypes.RECT),
        ("dwFlags", ctypes.c_ulong),
    ]


_HK_CACHE = {"pid": 0, "is_edge": False, "stamp": 0.0}


def _process_is_msedge(pid):
    if not pid or sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(1024)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return False
        return os.path.basename(buf.value).lower() == "msedge.exe"
    finally:
        kernel32.CloseHandle(handle)


def _kiosk_is_foreground():
    """True when the foreground window is a full-screen Edge window (the kiosk)."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        now = time.time()
        if _HK_CACHE["pid"] != pid.value or now - _HK_CACHE["stamp"] > 3.0:
            _HK_CACHE.update({"pid": pid.value, "is_edge": _process_is_msedge(pid.value), "stamp": now})
        if not _HK_CACHE["is_edge"]:
            return False
        rect = ctypes.wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False
        mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(_MonitorInfo)
        if not mon or not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
            return False
        m = info.rcMonitor
        slack = 8  # kiosk windows can sit a pixel or two off the monitor rect
        return (
            abs(rect.left - m.left) <= slack
            and abs(rect.top - m.top) <= slack
            and abs(rect.right - m.right) <= slack
            and abs(rect.bottom - m.bottom) <= slack
        )
    except Exception:
        return False


def _shift_is_down():
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(VK_SHIFT) & 0x8000)
    except Exception:
        return False


def _replay_win_shift(vk):
    """Send Start+Shift+<vk> to Windows so its own shortcut handles it."""
    user32 = ctypes.windll.user32
    keys = (VK_LWIN, VK_SHIFT, vk)
    for key in keys:
        user32.keybd_event(key, 0, 0, 0)
        time.sleep(0.03)
    for key in reversed(keys):
        user32.keybd_event(key, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)


def _fire_win_shift(vk):
    """Replay off the hook thread: a low-level hook must return fast."""

    def _run():
        try:
            time.sleep(0.02)
            _replay_win_shift(vk)
        except Exception as exc:
            print("DeX One: Start+Shift shortcut failed:", exc, flush=True)

    threading.Thread(target=_run, name="win-shift-shortcut", daemon=True).start()


def _start_key_proc(nCode, wParam, lParam):
    try:
        if nCode == 0 and lParam:
            info = ctypes.cast(lParam, ctypes.POINTER(_KbdLlHookStruct)).contents
            if info.flags & 0x10:  # LLKHF_INJECTED: our own replays pass through
                return ctypes.windll.user32.CallNextHookEx(None, nCode, wParam, lParam)
            vk = info.vkCode
            down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            up = wParam in (WM_KEYUP, WM_SYSKEYUP)
            if vk in (VK_SHIFT, VK_LSHIFT, VK_RSHIFT):
                if down or up:
                    with HK_LOCK:
                        HK_STATE["shift_down"] = down
                return ctypes.windll.user32.CallNextHookEx(None, nCode, wParam, lParam)
            if vk in (VK_LWIN, VK_RWIN):
                if down:
                    if _kiosk_is_foreground():
                        with HK_LOCK:
                            HK_STATE["win_down"] = True
                            HK_STATE["swallow_up"] = True
                        return 1
                elif up:
                    with HK_LOCK:
                        if HK_STATE["swallow_up"]:
                            HK_STATE["swallow_up"] = False
                            # A plain Start tap opens All Apps; a chord does not.
                            if HK_STATE["win_down"]:
                                HK_STATE["seq"] += 1
                            HK_STATE["win_down"] = False
                            return 1
                return ctypes.windll.user32.CallNextHookEx(None, nCode, wParam, lParam)
            if down and vk in (VK_S, VK_R):
                with HK_LOCK:
                    chord = HK_STATE["win_down"] and (HK_STATE["shift_down"] or _shift_is_down())
                    if chord:
                        HK_STATE["win_down"] = False
                if chord:
                    _fire_win_shift(vk)
                    return 1
    except Exception:
        pass
    return ctypes.windll.user32.CallNextHookEx(None, nCode, wParam, lParam)


def get_start_key_seq():
    with HK_LOCK:
        return HK_STATE["seq"]


def start_start_key_hook():
    global HK_HOOK_PROC
    if sys.platform != "win32":
        return

    def _run():
        global HK_HOOK_PROC
        try:
            user32 = ctypes.windll.user32
            user32.SetWindowsHookExW.restype = ctypes.c_void_p
            user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
            user32.CallNextHookEx.restype = ctypes.c_ssize_t
            user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]
            HK_HOOK_PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)(_start_key_proc)
            hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, HK_HOOK_PROC, None, 0)
            if not hook:
                print("DeX One: Start-key hook unavailable", flush=True)
                return
            msg = ctypes.wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:
            print("DeX One: Start-key hook failed:", exc, flush=True)

    threading.Thread(target=_run, name="start-key-hook", daemon=True).start()

# Win+Shift+S (snip) and Win+Shift+R (record) are handed back to Windows by the
# Start-key hook above, so no capture code lives in the server.


KNOWN_NAMES = {
    "com.android.chrome": "Chrome",
    "com.google.android.gm": "Gmail",
    "com.google.android.youtube": "YouTube",
    "com.google.android.apps.photos": "Photos",
    "com.google.android.apps.maps": "Maps",
    "com.android.vending": "Play Store",
    "com.android.settings": "Settings",
    "com.google.android.apps.nbu.files": "Files",
    "com.google.android.documentsui": "Files",
    "com.android.documentsui": "Files",
    "com.google.android.calendar": "Calendar",
    "com.google.android.deskclock": "Clock",
    "com.android.camera2": "Camera",
    "com.sec.android.app.camera": "Camera",
    "com.whatsapp": "WhatsApp",
    "com.instagram.android": "Instagram",
    "com.spotify.music": "Spotify",
    "com.discord": "Discord",
    "org.telegram.messenger": "Telegram",
    "com.netflix.mediaclient": "Netflix",
    "com.google.android.apps.bard": "Gemini",
    "com.google.android.calculator": "Calculator",
    "com.google.android.contacts": "Contacts",
    "com.google.android.apps.messaging": "Messages",
    "com.google.android.dialer": "Phone",
    "com.google.android.apps.docs": "Drive",
    "com.google.android.keep": "Keep",
    "com.google.android.googlequicksearchbox": "Google",
    "com.google.android.apps.tachyon": "Meet",
    "com.google.android.apps.safetyhub": "Safety",
    "com.google.android.videos": "Google TV",
}


def run_adb(args, binary=False, timeout=8):
    return subprocess.run(
        [ADB_PATH, *args],
        capture_output=True,
        text=not binary,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def alloc_port():
    global NEXT_PORT
    with PORT_LOCK:
        p = NEXT_PORT
        NEXT_PORT += 1
        if NEXT_PORT > 27900:
            NEXT_PORT = 27200
        return p


def ensure_scrcpy_server(serial):
    if serial not in PUSHED_DEVICES:
        res = run_adb(["-s", serial, "push", SCRCPY_SERVER_PATH, "/data/local/tmp/scrcpy-server.jar"], timeout=10)
        if res.returncode == 0:
            PUSHED_DEVICES.add(serial)


def list_devices():
    res = run_adb(["devices", "-l"])
    devices = []
    for line in res.stdout.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = "Android Device"
        for p in parts[2:]:
            if p.startswith("model:"):
                model = p.split(":", 1)[1].replace("_", " ")
                break
        devices.append({"serial": serial, "state": state, "model": model})
    return devices


def ensure_adb_reverse(port):
    """Make the on-device companion able to reach this server at 127.0.0.1:port."""
    try:
        for d in list_devices():
            if d.get("state") == "device":
                run_adb(["-s", d["serial"], "reverse", f"tcp:{port}", f"tcp:{port}"], timeout=5)
    except Exception:
        pass


_LAST_REVERSE = [0.0]


def maybe_ensure_adb_reverse(port):
    now = time.time()
    if now - _LAST_REVERSE[0] < 20:
        return
    _LAST_REVERSE[0] = now
    threading.Thread(target=ensure_adb_reverse, args=(port,), daemon=True).start()


def get_battery(serial):
    res = run_adb(["-s", serial, "shell", "dumpsys", "battery"])
    level = 100
    charging = False
    for line in res.stdout.splitlines():
        line = line.strip()
        if line.startswith("level:"):
            try:
                level = int(line.split(":", 1)[1].strip())
            except ValueError:
                pass
        elif line.startswith("status:"):
            code = line.split(":", 1)[1].strip()
            charging = code in ("2", "5")
    return {"level": level, "charging": charging}


def get_screen_size(serial):
    res = run_adb(["-s", serial, "shell", "wm", "size"])
    for line in reversed(res.stdout.splitlines()):
        if ":" in line:
            dims = line.split(":", 1)[1].strip()
            if "x" in dims:
                w, h = dims.split("x", 1)
                try:
                    return {"width": int(w.strip()), "height": int(h.strip())}
                except ValueError:
                    pass
    return {"width": 1080, "height": 2400}


def get_hotspot_state(serial):
    """Whether Wi-Fi tethering is actually running.

    The tethering service is the only authority here: on many devices the AP is
    bridged onto wlan0 instead of a separate ap0/softap interface, so interface
    names and the ``wifi_ap_state`` settings are unreliable.  Returns None when
    the dump could not be read.
    """
    try:
        res = run_adb(["-s", serial, "shell", "dumpsys", "tethering"], timeout=6)
    except Exception:
        return None
    text = res.stdout or ""
    idx = text.find("Tether state:")
    if idx == -1:
        return None
    block = text[idx:].split("Hardware offload")[0]
    # Only Wi-Fi AP interfaces count: USB (usb0/rndis) and Bluetooth tethering
    # also report TetheredState and produced false "hotspot on" readings.
    for line in block.splitlines():
        m = re.match(r"\s*(\w+)\s*-\s*(\w+)", line)
        if m and m.group(2) == "TetheredState" and re.match(r"(wlan\d+|ap\d+|swlan\d+|softap\w*)$", m.group(1)):
            return True
    return False


def _tap_hotspot_qs_tile(serial):
    """Toggle the system hotspot tile.

    Some OEM builds remove/restrict the ``cmd wifi set-tethering`` shell command,
    so the Quick Settings tile is the last root-free way to change the state.
    """
    xml_path = "/sdcard/dex_hotspot_ui.xml"
    run_adb(["-s", serial, "shell", "cmd", "statusbar", "expand-settings"], timeout=6)
    time.sleep(1.5)
    try:
        run_adb(["-s", serial, "shell", "uiautomator", "dump", xml_path], timeout=12)
        xml = run_adb(["-s", serial, "shell", "cat", xml_path], timeout=6).stdout or ""
    except Exception:
        xml = ""
    tap = None
    for match in re.finditer(r"<node[^>]*>", xml):
        node = match.group(0)
        if 'class="android.widget.ImageView"' in node:
            continue  # status-bar icon, not the tile
        label = re.search(r'text="([^"]*)"', node)
        if not label or not label.group(1).strip().lower().startswith("hotspot"):
            continue
        bounds = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
        if not bounds:
            continue
        x1, y1, x2, y2 = (int(v) for v in bounds.groups())
        tap = ((x1 + x2) // 2, (y1 + y2) // 2)
        break
    if tap:
        run_adb(["-s", serial, "shell", "input", "tap", str(tap[0]), str(tap[1])], timeout=6)
    run_adb(["-s", serial, "shell", "cmd", "statusbar", "collapse"], timeout=6)
    return tap is not None


CELL_TECH_LABELS = {
    20: "5G",  # NR
    13: "4G",  # LTE
    19: "4G",  # LTE_CA
    14: "3G",
    12: "3G",
    15: "3G",
    10: "3G",
    8: "3G",
    9: "3G",
    3: "3G",
    1: "2G",
    2: "2G",
    4: "2G",
    7: "2G",
    11: "2G",
    16: "2G",
    17: "2G",
}
_CELL_CACHE = {}


def _signal_level(line, primary):
    """Bars (0-4) for the registered radio, preferring the primary cell type."""
    nr = re.search(r"mNr=CellSignalStrengthNr:\{([^{}]*)\}", line)
    lte = re.search(r"mLte=CellSignalStrengthLte:\s*(.*?)(?:,m\w+=|$)", line)
    blocks = {"CellSignalStrengthNr": nr.group(1) if nr else "",
              "CellSignalStrengthLte": lte.group(1) if lte else ""}
    candidates = [primary] + [k for k in blocks if k != primary]
    for name in candidates:
        level = re.search(r"\blevel\s*=\s*(-?\d+)", blocks.get(name, ""))
        if level:
            return max(0, min(4, int(level.group(1))))
    return 0


def get_cellular_state(serial):
    """Radio generation and signal bars straight from the telephony registry.

    The companion cannot read either without READ_PHONE_STATE, and the shell
    dump already carries both, so the desktop reads it the same way it reads
    the hotspot state.  Short cache: the status bar polls every few seconds.
    """
    now = time.time()
    cached = _CELL_CACHE.get(serial)
    if cached and now - cached[0] < 3:
        return dict(cached[1])
    state = {"signal": 0, "network": ""}
    try:
        out = run_adb(["-s", serial, "shell", "dumpsys", "telephony.registry"], timeout=6).stdout or ""
    except Exception:
        _CELL_CACHE[serial] = (now, state)
        return dict(state)

    label = ""
    override = re.search(r"overrideNetwork=([A-Z_0-9]+)", out)
    if override:
        if override.group(1).startswith("NR"):
            label = "5G"
        elif override.group(1).startswith("LTE"):
            label = "4G"
    if not label:
        tech = re.search(r"getRilDataRadioTechnology=(\d+)", out)
        if tech:
            label = CELL_TECH_LABELS.get(int(tech.group(1)), "")
    if not label:
        tech = re.search(r"mTelephonyDisplayInfo=\{network=([A-Z_0-9]+)", out)
        if tech:
            label = CELL_TECH_LABELS.get({"NR": 20, "LTE": 13, "WCDMA": 3, "GSM": 1}.get(tech.group(1), 0), "")

    sig_line = next((l for l in out.splitlines() if "mSignalStrength=SignalStrength:" in l), "")
    primary = re.search(r"primary=(CellSignalStrength\w+)", sig_line)
    level = _signal_level(sig_line, primary.group(1) if primary else "")

    # No registration at all: report an empty network so the UI can hide it.
    if "mDataRegState=0" not in out and "mServiceState={mVoiceRegState=0" not in out:
        label = ""
    state = {"signal": level, "network": label}
    _CELL_CACHE[serial] = (now, state)
    return dict(state)


def set_hotspot(serial, enabled):
    """Turn the Wi-Fi hotspot on or off and report the state that was reached."""
    want = "enabled" if enabled else "disabled"
    res = run_adb(["-s", serial, "shell", "cmd", "wifi", "set-tethering", want], timeout=8)
    out = ((res.stdout or "") + (res.stderr or "")).lower()
    if "exception" not in out and "does not have access" not in out:
        for _ in range(8):
            if get_hotspot_state(serial) == enabled:
                return {"ok": True, "enabled": enabled}
            time.sleep(0.5)
    if _tap_hotspot_qs_tile(serial):
        for _ in range(10):
            if get_hotspot_state(serial) == enabled:
                return {"ok": True, "enabled": enabled}
            time.sleep(0.5)
    state = get_hotspot_state(serial)
    return {
        "ok": False,
        "enabled": bool(state),
        "error": "The phone refused the hotspot change",
    }


_LOCK_TYPE_CACHE = {}
_LOCK_VERIFY_FAILS = {}


def phone_lock_type(serial):
    """Credential type on the phone: PIN / PASSWORD / PATTERN / NONE / None."""
    now = time.time()
    cached = _LOCK_TYPE_CACHE.get(serial)
    if cached and now - cached[0] < 15:
        return cached[1]
    kind = None
    try:
        out = run_adb(["-s", serial, "shell", "dumpsys", "lock_settings"], timeout=8).stdout or ""
        m = re.search(r"CredentialType:\s*(\w+)", out)
        if m:
            kind = m.group(1).upper()
            if kind in ("NONE", "NO_LOCK", "DISABLED"):
                kind = "NONE"
    except Exception:
        pass
    _LOCK_TYPE_CACHE[serial] = (now, kind)
    return kind


def verify_phone_pin(serial, pin):
    """Verify a PIN against the phone without changing it: setting the same
    PIN with --old <candidate> only succeeds when the candidate is correct.
    Rate-limited server-side (the phone's Gatekeeper throttles too)."""
    if not re.fullmatch(r"\d{4,12}", str(pin or "")):
        return {"ok": False, "error": "invalid-pin-format"}
    now = time.time()
    fails, locked_until = _LOCK_VERIFY_FAILS.get(serial, (0, 0))
    if now < locked_until:
        return {"ok": False, "throttled": True, "retry_after": int(locked_until - now)}
    try:
        res = run_adb(["-s", serial, "shell", "cmd", "lock_settings", "set-pin",
                       "--old", str(pin), str(pin)], timeout=15)
        out = ((res.stdout or "") + (res.stderr or "")).lower()
    except Exception as e:
        return {"ok": False, "error": str(e)}
    if "didn't match" in out or "incorrect" in out or res.returncode != 0:
        fails += 1
        if fails >= 5:
            _LOCK_VERIFY_FAILS[serial] = (0, now + 30)
            return {"ok": False, "throttled": True, "retry_after": 30}
        _LOCK_VERIFY_FAILS[serial] = (fails, 0)
        return {"ok": False, "attempts_left": 5 - fails}
    _LOCK_VERIFY_FAILS.pop(serial, None)
    return {"ok": True}


def _auto_genre_template(name, pkg):
    hay = f"{name} {pkg}".lower()
    def joy(x, y):
        return {"enabled": True, "up": "KeyW", "down": "KeyS", "left": "KeyA", "right": "KeyD", "x": x, "y": y, "radius": 0.13}
    def look(sens):
        return {"enabled": True, "toggleKey": "Backquote", "x": 0.72, "y": 0.45, "sensitivity": sens}

    def b(type_, code, x, y, x2=None, y2=None):
        return {"type": type_, "code": code, "x": x, "y": y, "x2": x if x2 is None else x2, "y2": y if y2 is None else y2}

    fps = {
        "joystick": joy(0.16, 0.72), "look": look(1.15),
        "bindings": [b("tap", "Mouse0", 0.84, 0.58), b("hold", "Mouse1", 0.79, 0.42),
                     b("tap", "KeyR", 0.9, 0.68), b("tap", "Space", 0.87, 0.78),
                     b("tap", "KeyC", 0.11, 0.87), b("tap", "Digit4", 0.68, 0.84)],
    }
    if any(k in hay for k in ("pubg", "battleground", "bgmi", "callofduty", "codm", "cod mobile", "freefire", "free fire", "standoff", "apex", "valorant")):
        return "fps", fps
    if any(k in hay for k in ("mobile legends", "mlbb", "arena of valor", "honor of kings", "wild rift", "league")):
        return "moba", {
            "joystick": joy(0.15, 0.75), "look": {"enabled": False, "toggleKey": "Backquote", "x": 0.72, "y": 0.45, "sensitivity": 1},
            "bindings": [b("tap", "Mouse0", 0.88, 0.5), b("tap", "KeyQ", 0.84, 0.68),
                         b("tap", "KeyE", 0.9, 0.6), b("tap", "KeyR", 0.79, 0.82), b("tap", "KeyF", 0.93, 0.74)],
        }
    if any(k in hay for k in ("asphalt", "racing", "drift", "car", "gt ", "need for speed")):
        return "racing", {
            "joystick": joy(0.2, 0.75), "look": {"enabled": False, "toggleKey": "Backquote", "x": 0.72, "y": 0.45, "sensitivity": 1},
            "bindings": [b("hold", "KeyW", 0.86, 0.7), b("hold", "KeyS", 0.72, 0.8),
                         b("tap", "Space", 0.9, 0.85), b("tap", "KeyC", 0.12, 0.88)],
        }
    if any(k in hay for k in ("genshin", "honkai", "wuthering", "rpg", "impact")):
        return "rpg", {
            "joystick": joy(0.16, 0.72), "look": look(0.95),
            "bindings": [b("tap", "Mouse0", 0.82, 0.55), b("tap", "KeyE", 0.86, 0.72),
                         b("tap", "KeyQ", 0.78, 0.82), b("tap", "Space", 0.9, 0.62),
                         b("tap", "ShiftLeft", 0.1, 0.86)],
        }
    if any(k in hay for k in ("fifa", "efootball", "football", "soccer", "dream league")):
        return "sports", {
            "joystick": joy(0.18, 0.75), "look": {"enabled": False, "toggleKey": "Backquote", "x": 0.72, "y": 0.45, "sensitivity": 1},
            "bindings": [b("tap", "Mouse0", 0.85, 0.6), b("tap", "KeyE", 0.78, 0.72),
                         b("tap", "KeyQ", 0.92, 0.55), b("tap", "Space", 0.7, 0.85)],
        }
    if any(k in hay for k in ("temple run", "subway", "platform", "mario", "runner", "talking tom", "gold run", "minion rush", "stumble guys")):
        return "runner", {
            "joystick": None, "look": {"enabled": False, "toggleKey": "Backquote", "x": 0.72, "y": 0.45, "sensitivity": 1},
            "bindings": [b("swipe", "ArrowLeft", 0.5, 0.6, 0.32, 0.6), b("swipe", "ArrowRight", 0.5, 0.6, 0.68, 0.6),
                         b("swipe", "ArrowUp", 0.5, 0.65, 0.5, 0.45), b("swipe", "ArrowDown", 0.5, 0.5, 0.5, 0.72),
                         b("tap", "Enter", 0.5, 0.86)],
        }
    if any(k in hay for k in ("temple run", "subway", "platform", "mario", "runner")):
        return "platformer", {
            "joystick": None, "look": {"enabled": False, "toggleKey": "Backquote", "x": 0.72, "y": 0.45, "sensitivity": 1},
            "bindings": [b("tap", "ArrowLeft", 0.1, 0.82), b("tap", "ArrowRight", 0.22, 0.82),
                         b("tap", "Space", 0.86, 0.82), b("tap", "KeyX", 0.76, 0.72)],
        }
    return "fps-generic", fps


def _remap_to_bbox(profile, bbox):
    """Remap template coords (authored for a full-frame game) into the
    actual content rect when the game letterboxes (portrait game inside a
    landscape display leaves black bars the template must avoid)."""
    if not isinstance(bbox, dict):
        return profile
    try:
        bx, by = float(bbox["x"]), float(bbox["y"])
        bw, bh = float(bbox["w"]), float(bbox["h"])
    except (KeyError, TypeError, ValueError):
        return profile
    if not (0 <= bx < 1 and 0 <= by < 1 and 0.15 < bw <= 1 and 0.15 < bh <= 1):
        return profile
    if bw >= 0.98 and bh >= 0.98:
        return profile

    def mx(v):
        return max(0.0, min(1.0, bx + v * bw))

    def my(v):
        return max(0.0, min(1.0, by + v * bh))

    out = {**profile}
    out["bindings"] = [
        {**b, "x": mx(b["x"]), "y": my(b["y"]), "x2": mx(b.get("x2", b["x"])), "y2": my(b.get("y2", b["y"]))}
        for b in profile.get("bindings", [])
    ]
    if profile.get("joystick"):
        out["joystick"] = {**profile["joystick"], "x": mx(profile["joystick"]["x"]), "y": my(profile["joystick"]["y"])}
    if profile.get("look"):
        out["look"] = {**profile["look"], "x": mx(profile["look"]["x"]), "y": my(profile["look"]["y"])}
    return out


def auto_keymap(serial, pkg, name, bbox=None):
    """Auto keymap for a game: genre-aware template remapped into the
    game's content rect (letterbox-aware). No network calls."""
    genre, template = _auto_genre_template(name or "", pkg or "")
    template = _remap_to_bbox(template, bbox)
    return {"profile": template, "source": f"genre-template:{genre}", "genre": genre}

def notification_access_enabled(serial):
    try:
        res = run_adb(
            ["-s", serial, "shell", "settings", "get", "secure", "enabled_notification_listeners"],
            timeout=5,
        )
    except Exception:
        return False
    return (res.stdout or "").strip().lower() not in ("", "null") and COMPANION_PKG + "/" in res.stdout


def set_notification_access(serial, enabled):
    """Grant/revoke notification-listener access from the desktop side.

    This is only ever called after the user approves the prompt in DeX One; it
    uses the same shell command the system settings toggle performs.
    """
    action = "allow_listener" if enabled else "disallow_listener"
    component = f"{COMPANION_PKG}/{COMPANION_PKG}.DexNotificationListener"
    try:
        run_adb(["-s", serial, "shell", "cmd", "notification", action, component], timeout=10)
    except Exception:
        return False
    for _ in range(8):
        if notification_access_enabled(serial) == enabled:
            return True
        time.sleep(0.4)
    return False


_VOLUME_CACHE = {}


_SVC_SWITCHES = {
    "wifi": (("svc", "wifi"), "wifi_on"),
    "data": (("svc", "data"), "mobile_data"),
    "bluetooth": (("svc", "bluetooth"), "bluetooth_on"),
}


def _switch_on(serial, key):
    try:
        res = run_adb(["-s", serial, "shell", "settings", "get", "global", key], timeout=5)
        return (res.stdout or "").strip() not in ("0", "", "null")
    except Exception:
        return None


def set_svc_switch(serial, kind, enabled):
    """Toggle wifi/data/bluetooth, then read back what the phone actually
    reached (svc can silently no-op on some builds — notably `svc data`,
    which does nothing on many devices; the global setting is reliable)."""
    argv, key = _SVC_SWITCHES[kind]
    if kind == "data":
        run_adb(["-s", serial, "shell", "settings", "put", "global", "mobile_data",
                 "1" if enabled else "0"], timeout=10)
    else:
        run_adb(["-s", serial, "shell", *argv, "enable" if enabled else "disable"], timeout=10)
    actual = None
    for _ in range(6):
        if kind == "wifi":
            # wifi_on stays 1 while the hotspot AP owns the radio; the
            # client state is what the tile must show.
            actual = get_wifi_info(serial, force=True)[0]
        else:
            actual = _switch_on(serial, key)
        if actual is not None and actual == enabled:
            break
        time.sleep(0.5)
    return {"ok": actual == enabled, "enabled": bool(actual)}


def set_media_volume(serial, level):
    """Set STREAM_MUSIC volume by stepping volume keyevents to the target.
    (`cmd media_session volume --set` reports success but does not move the
    stream level on many builds; keyevents always take effect.)"""
    limit = get_media_volume(serial, force=True)[1] or 15
    target = max(0, min(limit, int(level)))
    current = get_media_volume(serial, force=True)[0]
    if current is None:
        return {"ok": False, "enabled": False, "level": None, "max": limit}
    diff = target - current
    if diff:
        code = "24" if diff > 0 else "25"
        for _ in range(abs(diff)):
            run_adb(["-s", serial, "shell", "input", "keyevent", code], timeout=5)
            time.sleep(0.12)
    actual = get_media_volume(serial, force=True)[0]
    return {"ok": actual == target, "level": actual, "max": limit}


def get_media_volume(serial, force=False):
    """(level, max) for STREAM_MUSIC, short-cached like the cellular state."""
    now = time.time()
    cached = _VOLUME_CACHE.get(serial)
    if cached and not force and now - cached[0] < 3:
        return cached[1]
    level, maximum = None, 15
    try:
        out = run_adb(["-s", serial, "shell", "cmd", "media_session", "volume", "--stream", "3", "--get"],
                      timeout=6).stdout or ""
        m = re.search(r"volume is (\d+) in range \[0\.\.(\d+)\]", out)
        if m:
            level, maximum = int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    result = (level, maximum)
    _VOLUME_CACHE[serial] = (now, result)
    return result


_WIFI_INFO_CACHE = {}


def get_wifi_info(serial, force=False):
    """(client_enabled, ssid) from `cmd wifi status`.

    The wifi_on setting stays 1 while the hotspot AP owns the radio, so it
    cannot distinguish AP mode from a live client — the status command can
    ("Wifi is disabled" while the AP runs)."""
    now = time.time()
    cached = _WIFI_INFO_CACHE.get(serial)
    if cached and not force and now - cached[0] < 3:
        return cached[1]
    enabled, ssid = None, None
    try:
        out = run_adb(["-s", serial, "shell", "cmd", "wifi", "status"], timeout=6).stdout or ""
        low = out.lower()
        if "wifi is disabled" in low:
            enabled = False
        elif "wifi is enabled" in low:
            enabled = True
            if "not connected" not in low:
                m = re.search(r'connected to\s+"([^"]+)"', out) or re.search(r'SSID:\s*"?([^"\n,]+)"?', out)
                if m and m.group(1).strip() not in ("", "<unknown ssid>"):
                    ssid = m.group(1).strip()
    except Exception:
        pass
    result = (enabled, ssid)
    _WIFI_INFO_CACHE[serial] = (now, result)
    return result


def get_wifi_ssid(serial):
    """Connected Wi-Fi SSID (shell can read it), or None when not connected."""
    return get_wifi_info(serial)[1]


def get_device_status(serial):
    """Enabled/connected switches straight from ADB (works without the companion)."""
    cmd = (
        "echo W=$(settings get global wifi_on); "
        "echo D=$(settings get global mobile_data); "
        "echo B=$(settings get global bluetooth_on)"
    )
    res = run_adb(["-s", serial, "shell", cmd], timeout=5)
    out = res.stdout
    wifi = "W=1" in out or "W=2" in out
    data = "D=1" in out
    bt = "B=1" in out or "B=2" in out
    cell = get_cellular_state(serial)
    vol_level, vol_max = get_media_volume(serial)
    client_enabled, client_ssid = get_wifi_info(serial)
    return {
        "wifi": wifi if client_enabled is None else client_enabled,
        "wifi_ssid": client_ssid if client_enabled else None,
        "data": data,
        "bluetooth": bt,
        "hotspot": bool(get_hotspot_state(serial)),
        "signal": cell["signal"],
        "network": cell["network"],
        "volume": vol_level,
        "volume_max": vol_max,
        "lock_type": phone_lock_type(serial),
        "source": "adb",
    }


def read_companion_json(serial, route, timeout=4):
    """Read a JSON document out of the companion's content provider."""
    r = run_adb(
        ["-s", serial, "exec-out", "content", "read", "--uri", f"content://{COMPANION_PKG}.icons/{route}"],
        binary=True,
        timeout=timeout,
    )
    if r.returncode != 0 or not r.stdout:
        return None
    try:
        return json.loads(r.stdout.decode("utf-8", "replace"))
    except Exception:
        return None


def get_companion_state(serial):
    """Live switches reported by the companion, with ADB as the fallback."""
    comp = read_companion_json(serial, "status")
    if comp and all(k in comp for k in ("wifi", "data", "bluetooth", "hotspot")):
        # The companion cannot see a hotspot bridged onto wlan0, so the tethering
        # service (via ADB) stays the source of truth for that one switch.
        adb_hotspot = get_hotspot_state(serial)
        cell = get_cellular_state(serial)
        vol_level, vol_max = get_media_volume(serial)
        client_enabled, client_ssid = get_wifi_info(serial)
        return {
            "wifi": bool(comp.get("wifi")) if client_enabled is None else client_enabled,
            "wifi_ssid": client_ssid if client_enabled else None,
            "data": bool(comp.get("data")),
            "data_connected": bool(comp.get("data_connected")),
            "data_label": str(comp.get("data_label") or ""),
            "bluetooth": bool(comp.get("bluetooth")),
            "hotspot": bool(comp.get("hotspot")) if adb_hotspot is None else adb_hotspot,
            "notifications_enabled": bool(comp.get("notifications_enabled")),
            "notifications": int(comp.get("notifications") or 0),
            "signal": cell["signal"],
            "network": cell["network"],
            "volume": vol_level,
            "volume_max": vol_max,
            "lock_type": phone_lock_type(serial),
            "source": "companion",
        }
    state = get_device_status(serial)
    state["data_connected"] = False
    state["data_label"] = "On" if state["data"] else "Off"
    state["notifications_enabled"] = notification_access_enabled(serial)
    state["notifications"] = 0
    return state


def _load_desktop_settings():
    try:
        with open(DESKTOP_SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_desktop_settings(settings):
    temp_file = DESKTOP_SETTINGS_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(settings, f)
    os.replace(temp_file, DESKTOP_SETTINGS_FILE)


def _audio_output_mode():
    """Media audio routing: 'pc' (stream to the desktop) or 'phone' (play on device)."""
    return "phone" if _load_desktop_settings().get("audioOutput") == "phone" else "pc"


STREAM_RES_CAPS = {"720p": (1280, 720), "1080p": (1920, 1080), "1440p": (2560, 1440)}


def _stream_settings():
    """(max_width, max_height, fps) for VD streams, from One Settings."""
    settings = _load_desktop_settings()
    max_w, max_h = STREAM_RES_CAPS.get(str(settings.get("streamResolution") or "1080p"), (1920, 1080))
    try:
        fps = int(settings.get("refreshRate") or 60)
    except (TypeError, ValueError):
        fps = 60
    return max_w, max_h, max(24, min(144, fps))


def _dismissed_notification_keys(settings=None):
    """Phone-notification keys cleared from DeX One (kept 7 days)."""
    if settings is None:
        settings = _load_desktop_settings()
    entries = settings.get("dismissedNotifications")
    keys = set()
    if isinstance(entries, list):
        cutoff = time.time() - 7 * 24 * 3600
        for e in entries:
            if isinstance(e, dict) and e.get("key") and float(e.get("at") or 0) >= cutoff:
                keys.add(e["key"])
            elif isinstance(e, str):
                keys.add(e)
    return keys


def record_dismissed_notifications(keys):
    settings = _load_desktop_settings()
    now = time.time()
    existing = [e for e in (settings.get("dismissedNotifications") or [])
                if isinstance(e, dict) and float(e.get("at") or 0) >= now - 7 * 24 * 3600]
    seen = {e.get("key") for e in existing}
    for k in keys:
        if k and k not in seen:
            existing.append({"key": k, "at": now})
            seen.add(k)
    settings["dismissedNotifications"] = existing[-300:]
    _save_desktop_settings(settings)
    return settings


def dismiss_on_phone(serial, keys):
    """Best-effort: ask the companion listener to cancel these on the phone."""
    if not serial:
        return
    for key in keys:
        uri = f"content://{COMPANION_PKG}.icons/dismiss/{quote(str(key), safe='')}"
        try:
            run_adb(["-s", serial, "shell", "content", "delete", "--uri", uri], timeout=10)
        except Exception:
            pass


def _phone_media_items(serial):
    """Latest photos/videos on the phone, via MediaStore content queries."""
    items = []
    for kind, uri in (("image", "content://media/external/images/media"),
                      ("video", "content://media/external/video/media")):
        try:
            res = run_adb(["-s", serial, "shell",
                           f"content query --uri {uri} --projection _id:_display_name:_data:_size:date_added --sort 'date_added DESC' | head -n 60"],
                          timeout=20)
        except Exception:
            continue
        for line in (res.stdout or "").splitlines():
            if not line.startswith("Row:"):
                continue
            fields = {}
            for k, v in re.findall(r"(_\w+)=([^,]*?)(?=, _\w+=|$)", line):
                fields[k] = v.strip()
            path = fields.get("_data") or ""
            name = fields.get("_display_name") or os.path.basename(path)
            if path.startswith("/storage/") and name:
                items.append({"kind": kind, "name": name, "path": path})
            if len(items) >= 60:
                return items
    return items


def _phone_media_blob(serial, path):
    try:
        res = run_adb(["-s", serial, "exec-out", "cat", path], binary=True, timeout=60)
    except Exception:
        return None
    if res.returncode != 0 or not res.stdout:
        return None
    return res.stdout


def _make_thumb_jpeg(blob, is_video):
    ffmpeg = shutil.which("ffmpeg") or (r"D:\tools\ffmpeg\bin\ffmpeg.exe" if os.path.exists(r"D:\tools\ffmpeg\bin\ffmpeg.exe") else None)
    if not ffmpeg:
        return None
    args = [ffmpeg, "-y", "-v", "error"]
    if is_video:
        args += ["-ss", "1"]
    args += ["-i", "pipe:0", "-frames:v", "1", "-vf", "scale=320:-1", "-q:v", "5", "-f", "image2pipe", "pipe:1"]
    try:
        res = subprocess.run(args, input=blob, capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
    except Exception:
        return None
    return res.stdout if res.returncode == 0 and res.stdout else None


def _version_tuple(version):
    parts = []
    for piece in str(version or "").lstrip("Vv").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) + (0,) * (3 - len(parts))


def check_for_update():
    """Compare APP_VERSION against the latest GitHub Release."""
    result = {"current": APP_VERSION, "latest": None, "updateAvailable": False,
              "releaseUrl": None, "assetUrl": None, "assetName": None}
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
            headers={"User-Agent": "DeXOne-Updater", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            rel = json.load(resp)
    except Exception:
        return result
    latest = str(rel.get("tag_name") or "").lstrip("Vv") or None
    asset = next((a for a in rel.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")), None)
    result["latest"] = latest
    result["releaseUrl"] = rel.get("html_url")
    result["assetUrl"] = (asset or {}).get("browser_download_url") or rel.get("html_url")
    result["assetName"] = (asset or {}).get("name")
    result["updateAvailable"] = bool(latest) and _version_tuple(latest) > _version_tuple(APP_VERSION)
    return result


_update_install_lock = threading.Lock()
_update_install_state = {"running": False, "phase": "idle", "version": None, "error": None}


def _installed_launcher_exe():
    candidates = [
        os.path.join(ROOT_DIR, "DeX One.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "DeX One", "DeX One.exe"),
    ]
    return next((c for c in candidates if os.path.isfile(c)), None)


def _installed_version_and_mtime():
    """(APP_VERSION, mtime) of the installed dex_server.py, or (None, None)."""
    candidates = []
    launcher = _installed_launcher_exe()
    if launcher:
        candidates.append(os.path.join(os.path.dirname(launcher), "dex_server.py"))
    candidates.append(os.path.join(
        os.environ.get("ProgramFiles", r"C:\Program Files"), "DeX One", "dex_server.py"))
    for path in dict.fromkeys(candidates):
        try:
            with open(path, encoding="utf-8") as f:
                m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', f.read())
            if m:
                return m.group(1), os.path.getmtime(path)
        except OSError:
            continue
    return None, None


def _download_update_installer(url, latest):
    dest = os.path.join(tempfile.gettempdir(), f"DeXOne-Update-{latest}.exe")
    part = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "DeXOne-Updater"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as f:
        shutil.copyfileobj(resp, f, 1024 * 256)
    with open(part, "rb") as f:
        magic = f.read(2)
    if magic != b"MZ" or os.path.getsize(part) < 1024 * 1024:
        os.remove(part)
        raise RuntimeError("Downloaded update is not a valid installer.")
    os.replace(part, dest)
    return dest


def _run_update_install():
    with _update_install_lock:
        if _update_install_state["running"]:
            return
        _update_install_state.update({"running": True, "phase": "downloading", "version": None, "error": None})
    try:
        info = check_for_update()
        if not info.get("updateAvailable") or not info.get("assetUrl"):
            raise RuntimeError("No update available right now.")
        _update_install_state["version"] = info.get("latest")
        installer = _download_update_installer(info["assetUrl"], info.get("latest") or "update")
        _update_install_state["phase"] = "installing"
        # The installer manifest requires elevation; Start-Process -Verb RunAs
        # shows the single UAC prompt. /S is its silent-install switch.
        # NOTE: with -Verb RunAs, Start-Process -Wait returns a proxy process
        # whose ExitCode is unavailable ("Process must exit before requested
        # information can be determined"), so success is verified by polling
        # the installed version/mtime instead of trusting an exit code.
        target_version = info.get("latest")
        before_ver, before_mtime = _installed_version_and_mtime()
        install_log = os.path.join(tempfile.gettempdir(), "dexone-install.log")
        try:
            log_before = os.path.getsize(install_log)
        except OSError:
            log_before = 0
        install_started = time.time()
        quoted = installer.replace("'", "''")
        cmd = f"Start-Process -FilePath '{quoted}' -ArgumentList '/S' -Verb RunAs -Wait"
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            detail = (proc.stderr or "").strip().splitlines()
            hint = f" ({detail[-1].strip()})" if detail else ""
            raise RuntimeError(f"Installation was cancelled or could not be elevated (UAC prompt declined?).{hint}")
        # Zip extraction preserves archived timestamps, so a fresh-install
        # check must not compare mtime against "now". Success = the fixed
        # installer's SUCCESS log line, or the installed version becoming the
        # target (changed version, or changed file timestamp for same-version
        # reinstalls of installers without logging).
        deadline = time.time() + 300
        installed = False
        while time.time() < deadline:
            try:
                with open(install_log, encoding="utf-8", errors="replace") as f:
                    f.seek(log_before)
                    if "SUCCESS" in f.read():
                        installed = True
                        break
            except OSError:
                pass
            ver, mtime = _installed_version_and_mtime()
            if ver == target_version and (before_ver != target_version or mtime != before_mtime):
                installed = True
                break
            time.sleep(2)
        if not installed:
            raise RuntimeError("Installer did not finish updating the installed files.")
        _update_install_state["phase"] = "done"
        launcher = _installed_launcher_exe()
        if launcher:
            # The launcher kills this (old) server process and starts the new
            # version, so this process ends shortly after relaunch.
            subprocess.Popen([launcher], cwd=os.path.dirname(launcher),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        _update_install_state.update({"phase": "error", "error": str(e)})
    finally:
        _update_install_state["running"] = False


def start_update_install():
    if _update_install_state["running"]:
        return {"started": False, "alreadyRunning": True, "version": _update_install_state.get("version")}
    threading.Thread(target=_run_update_install, daemon=True).start()
    return {"started": True, "alreadyRunning": False}


def _maybe_notify_update_on_phone(serial, latest, release_url):
    """Push an update notification to the phone via the companion, once per
    version per device (recorded in desktop_settings.json)."""
    if not serial or not latest:
        return
    settings = _load_desktop_settings()
    notified = settings.get("updateNotified") if isinstance(settings.get("updateNotified"), dict) else {}
    serials = notified.get("serials") if isinstance(notified.get("serials"), list) else []
    if notified.get("version") == latest and serial in serials:
        return
    payload = {
        "title": f"DeX One V{latest} is available",
        "text": "Open DeX One on your PC to update.",
        "url": release_url or f"https://github.com/{GITHUB_REPO}/releases/latest",
    }
    token = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    uri = f"content://{COMPANION_PKG}.icons/update_notify/{token}"
    try:
        run_adb(["-s", serial, "shell", "content", "delete", "--uri", uri], timeout=10)
    except Exception:
        pass
    settings["updateNotified"] = {
        "version": latest,
        "serials": list(dict.fromkeys([*(serials or []), serial])),
    }
    try:
        _save_desktop_settings(settings)
    except Exception:
        pass


def get_companion_notifications(serial):
    """Notification snapshot mirrored by the companion (never rendered in QS)."""
    data = read_companion_json(serial, "notifications", timeout=5)
    if not isinstance(data, dict):
        return {"installed": False, "enabled": False, "items": []}
    items = data.get("items")
    if not isinstance(items, list):
        items = []
    dismissed = _dismissed_notification_keys()
    return {
        "installed": True,
        "enabled": bool(data.get("enabled")),
        "items": [n for n in items if isinstance(n, dict) and n.get("key") not in dismissed][:50],
    }


def friendly_app_name(pkg):
    if pkg in KNOWN_NAMES:
        return KNOWN_NAMES[pkg]
    tail = pkg.split(".")[-1]
    if tail in ("android", "app", "apps", "mobile", "client") and len(pkg.split(".")) > 2:
        tail = pkg.split(".")[-2]
    words = re.sub(r"([a-z])([A-Z])", r"\1 \2", tail).replace("_", " ").replace("-", " ")
    return words.strip().title() or pkg


def list_launchable_apps(serial):
    if serial in APPS_CACHE:
        return APPS_CACHE[serial]

    # Use scrcpy --list-apps to get exact Android PackageManager app labels (e.g., "Aura Gold", "Find Hub")
    if os.path.exists(SCRCPY_PATH):
        try:
            env = os.environ.copy()
            env["ADB"] = ADB_PATH
            env["PATH"] = os.path.dirname(ADB_PATH) + os.pathsep + env.get("PATH", "")
            res = subprocess.run(
                [SCRCPY_PATH, "-s", serial, "--list-apps"],
                capture_output=True,
                text=True,
                env=env,
                timeout=15,
                creationflags=CREATE_NO_WINDOW,
            )
            PUSHED_DEVICES.discard(serial)  # scrcpy --list-apps cleans up scrcpy-server on exit
            apps = []
            seen = set()
            for line in res.stdout.splitlines():
                m = re.match(r"^\s*([*+-])\s+(.+?)\s{2,}([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)\s*$", line)
                if m:
                    kind, name, pkg = m.group(1), m.group(2).strip(), m.group(3).strip()
                    if pkg not in seen:
                        seen.add(pkg)
                        apps.append({"pkg": pkg, "name": name, "system": kind == "*"})
            if apps:
                apps.sort(key=lambda a: a["name"].lower())
                APPS_CACHE[serial] = apps
                return apps
        except Exception:
            pass

    res = run_adb(
        ["-s", serial, "shell", "cmd", "package", "query-activities", "--brief", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER"],
        timeout=10,
    )
    pkgs = set()
    for line in res.stdout.splitlines():
        line = line.strip()
        if "/" in line and not line.startswith("priority"):
            pkg = line.split("/", 1)[0].strip()
            if pkg and "." in pkg:
                pkgs.add(pkg)

    if not pkgs:
        res2 = run_adb(["-s", serial, "shell", "pm", "list", "packages", "-e"], timeout=10)
        for line in res2.stdout.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.add(line.split(":", 1)[1].strip())

    apps = [{"pkg": p, "name": friendly_app_name(p)} for p in sorted(pkgs, key=lambda x: friendly_app_name(x).lower())]
    APPS_CACHE[serial] = apps
    return apps


def _is_valid_icon(data: bytes) -> bool:
    return (
        data.startswith(b"\x89PNG")
        or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
        or data.lstrip().startswith(b"<svg")
    )


def _load_colors(res_roots) -> dict:
    import xml.etree.ElementTree as ET
    colors = {}
    for res_root in res_roots:
        cpath = os.path.join(res_root, "values", "colors.xml")
        if os.path.exists(cpath):
            try:
                root = ET.parse(cpath).getroot()
                for child in root:
                    name = child.attrib.get("name")
                    val = (child.text or "").strip()
                    if name and val.startswith("#"):
                        colors[name] = val
            except Exception:
                pass
    return colors


def _resolve_color(c: str, colors: dict) -> str:
    if not c:
        return "none"
    if c.startswith("@color/"):
        c = colors.get(c.split("/", 1)[1], "")
    if not c.startswith("#"):
        return "none"
    h = c[1:]
    if len(h) == 8:
        return f"#{h[2:]}{h[:2]}"
    return c


def _vector_xml_to_svg(xml_path: str, bg_color: str = "", colors: dict | None = None) -> bytes | None:
    colors = colors or {}
    try:
        import xml.etree.ElementTree as ET
        tree = ET.parse(xml_path)
        root = tree.getroot()
        if not root.tag.endswith("vector"):
            return None
        ns = "{http://schemas.android.com/apk/res/android}"
        vw = root.attrib.get(f"{ns}viewportWidth", "108")
        vh = root.attrib.get(f"{ns}viewportHeight", "108")
        parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">']
        bg_css = _resolve_color(bg_color, colors)
        if bg_css != "none":
            parts.append(f'<rect width="{vw}" height="{vh}" fill="{bg_css}"/>')

        def walk(elem, group_transform=""):
            tag = elem.tag.split("}")[-1]
            if tag == "group":
                tx = elem.attrib.get(f"{ns}translateX", "0")
                ty = elem.attrib.get(f"{ns}translateY", "0")
                sx = elem.attrib.get(f"{ns}scaleX", "1")
                sy = elem.attrib.get(f"{ns}scaleY", "1")
                tr = f"{group_transform} translate({tx},{ty}) scale({sx},{sy})".strip()
                for child in elem:
                    walk(child, tr)
            elif tag == "path":
                d = elem.attrib.get(f"{ns}pathData", "")
                fill = _resolve_color(elem.attrib.get(f"{ns}fillColor", ""), colors)
                stroke = _resolve_color(elem.attrib.get(f"{ns}strokeColor", ""), colors)
                sw = elem.attrib.get(f"{ns}strokeWidth", "")
                if d:
                    attrs = [f'd="{d}"', f'fill="{fill}"']
                    if stroke != "none":
                        attrs.append(f'stroke="{stroke}"')
                    if sw:
                        attrs.append(f'stroke-width="{sw}"')
                    if group_transform:
                        attrs.append(f'transform="{group_transform}"')
                    parts.append(f'<path {" ".join(attrs)}/>')

        for child in root:
            walk(child)
        parts.append("</svg>")
        if len(parts) <= 2:
            return None
        return "".join(parts).encode("utf-8")
    except Exception:
        return None


def companion_apk_path():
    return next((p for p in COMPANION_APK_CANDIDATES if os.path.exists(p)), None)


def companion_installed(serial) -> bool:
    chk = run_adb(["-s", serial, "shell", "pm", "path", COMPANION_PKG], timeout=5)
    return "package:" in (chk.stdout or "")


def ensure_companion_installed(serial) -> bool:
    """Install/update the phone companion to the bundled APK version.

    COMPANION_READY caches the bundled APK's mtime: when a newer DeX One
    release ships a rebuilt companion, the next call reinstalls (-r) it
    automatically, even if an older companion is already on the phone.
    A failed attempt is retried after a pause."""
    apk = companion_apk_path()
    apk_mtime = os.path.getmtime(apk) if apk else None
    if apk_mtime is not None and COMPANION_READY.get(serial) == apk_mtime:
        return True
    if time.time() < COMPANION_RETRY_AFTER.get(serial, 0):
        return False
    if companion_installed(serial) and apk_mtime is None:
        COMPANION_READY[serial] = None
        return True
    if apk:
        ins = run_adb(["-s", serial, "install", "-r", apk], timeout=60)
        out = (ins.stdout or "") + (ins.stderr or "")
        if ins.returncode == 0 and "Success" in out and companion_installed(serial):
            COMPANION_READY[serial] = apk_mtime
            return True
    # Never cache the failure: the phone may still ask to allow installs, and the
    # user can grant that and hit Install again from the desktop.
    COMPANION_READY.pop(serial, None)
    COMPANION_RETRY_AFTER[serial] = time.time() + 20
    return False


def extract_app_icon(serial, pkg):
    safe_pkg = re.sub(r"[^a-zA-Z0-9._-]", "_", pkg)
    cache_path = os.path.join(ICON_CACHE_DIR, f"{safe_pkg}.png")
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 40:
        with open(cache_path, "rb") as f:
            return f.read()

    # Fetch rendered icon directly from DeX Companion ContentProvider
    if ensure_companion_installed(serial):
        r = run_adb(
            ["-s", serial, "exec-out", "content", "read", "--uri", f"content://{COMPANION_PKG}.icons/{pkg}"],
            binary=True,
            timeout=5,
        )
        if r.returncode == 0 and r.stdout.startswith(b"\x89PNG"):
            with open(cache_path, "wb") as f:
                f.write(r.stdout)
            return r.stdout

    return None


def _recvn(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("socket closed")
        buf.extend(chunk)
    return bytes(buf)


def ws_send_frame(sock, opcode, data: bytes, lock: threading.Lock):
    header = bytearray([0x80 | opcode])
    length = len(data)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    with lock:
        sock.sendall(bytes(header) + data)


def ws_recv_frame(sock):
    b1, b2 = _recvn(sock, 2)
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", _recvn(sock, 2))
    elif length == 127:
        (length,) = struct.unpack("!Q", _recvn(sock, 8))
    mask_key = _recvn(sock, 4) if masked else b""
    payload = bytearray(_recvn(sock, length)) if length else bytearray()
    if masked:
        for i in range(length):
            payload[i] ^= mask_key[i % 4]
    return opcode, bytes(payload)


def launch_app_on_display(serial, package, display_id):
    res = run_adb(
        ["-s", serial, "shell", "cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", package],
        timeout=5,
    )
    component = ""
    for line in res.stdout.splitlines():
        line = line.strip()
        if "/" in line and not line.startswith("priority"):
            component = line
            break
    if component:
        # Single-quote component so '$' in names like YouTube's Shell$HomeActivity is not expanded by sh
        run_adb(["-s", serial, "shell", f"am start --display {display_id} -f 0x10008000 -n '{component}'"], timeout=5)
    else:
        run_adb(["-s", serial, "shell", f"am start --display {display_id} -f 0x10008000 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER '{package}'"], timeout=5)


def start_scrcpy_session(serial, package, width=1920, height=1080, dpi=None):
    ensure_scrcpy_server(serial)
    cap_w, cap_h, stream_fps = _stream_settings()
    width = max(480, min(cap_w, 2560, (int(width) // 16) * 16))
    height = max(480, min(cap_h, 1440, (int(height) // 16) * 16))
    # Scale bitrate with pixel count and frame rate (~0.07 bits/pixel/frame,
    # capped) so higher resolutions/refresh rates stay sharp over USB.
    bit_rate = max(2_000_000, min(40_000_000, int(width * height * stream_fps * 0.07) // 500_000 * 500_000))
    if dpi is None or (isinstance(dpi, str) and dpi.strip().lower() in ("", "auto")):
        dpi = dynamic_dpi_for_stream(width, height)
    dpi = max(120, min(320, int(dpi)))
    # Media audio routing from One Settings: with 'phone', scrcpy does not
    # capture audio at all and the phone plays through its own speaker.
    audio_enabled = _audio_output_mode() != "phone"

    scid = f"{random.randint(0x10000000, 0x7FFFFFFF):08x}"
    port = alloc_port()
    run_adb(["-s", serial, "forward", f"tcp:{port}", f"localabstract:scrcpy_{scid}"], timeout=5)

    cmd = [
        ADB_PATH, "-s", serial, "shell",
        f"CLASSPATH=/data/local/tmp/scrcpy-server.jar app_process / com.genymobile.scrcpy.Server 5.0.1 "
        f"scid={scid} log_level=info cleanup=false tunnel_forward=true "
        f"video_codec=h264 video_bit_rate={bit_rate} max_fps={stream_fps} audio={'true' if audio_enabled else 'false'} audio_codec=raw "
        f"new_display={width}x{height}/{dpi}",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=CREATE_NO_WINDOW)

    display_id_holder = {"id": None}
    display_ready = threading.Event()

    def _watch_server():
        try:
            for line in proc.stdout:
                m = re.search(r"New display:.*\(id=(\d+)\)", line)
                if m:
                    display_id_holder["id"] = int(m.group(1))
                    display_ready.set()
        except Exception:
            pass

    threading.Thread(target=_watch_server, daemon=True).start()

    s_vid = None
    s_aud = None
    s_ctrl = None
    dummy = b""
    for _ in range(50):
        if proc.poll() is not None:
            break
        try:
            s_vid = socket.create_connection(("127.0.0.1", port), timeout=3)
            s_vid.settimeout(3.0)
            s_vid.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            dummy = s_vid.recv(1)
            if not dummy:
                s_vid.close()
                s_vid = None
                time.sleep(0.1)
                continue
            s_vid.settimeout(None)
            if audio_enabled:
                s_aud = socket.create_connection(("127.0.0.1", port), timeout=3)
                s_aud.settimeout(None)
                s_aud.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s_ctrl = socket.create_connection(("127.0.0.1", port), timeout=3)
            s_ctrl.settimeout(None)
            s_ctrl.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            break
        except OSError:
            for s in (s_vid, s_aud):
                if s:
                    s.close()
            s_vid = s_aud = None
            time.sleep(0.1)

    if not s_vid or (audio_enabled and not s_aud) or not s_ctrl or not dummy:
        if proc.poll() is None:
            proc.terminate()
        run_adb(["-s", serial, "forward", "--remove", f"tcp:{port}"], timeout=3)
        raise RuntimeError("Could not connect to your phone. Please make sure it is unlocked and connected, then try again.")

    def _launch_when_ready():
        if display_ready.wait(timeout=4.0) and display_id_holder["id"] is not None:
            time.sleep(0.25)
            launch_app_on_display(serial, package, display_id_holder["id"])

    threading.Thread(target=_launch_when_ready, daemon=True).start()

    return {"proc": proc, "s_vid": s_vid, "s_aud": s_aud, "s_ctrl": s_ctrl, "port": port, "serial": serial, "audio": audio_enabled}


def stop_scrcpy_session(sess):
    for key in ("s_vid", "s_aud", "s_ctrl"):
        s = sess.get(key)
        if s:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass
    proc = sess.get("proc")
    if proc and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        run_adb(["-s", sess["serial"], "forward", "--remove", f"tcp:{sess['port']}"], timeout=3)
    except Exception:
        pass


class ThreadedDexServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class DexHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIST_DIR, **kwargs)

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        # Never let the kiosk profile heuristic-cache the shell assets:
        # without explicit headers Edge can serve a stale Theme_0.html
        # for hours, making client fixes appear to not apply.
        path = self.path.split("?", 1)[0]
        if path in ("", "/") or path.lower().endswith((".html", ".htm", ".js", ".css")):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_websocket_vd(self, serial, pkg, width=1920, height=1080, dpi=None):
        ws_key = self.headers.get("Sec-WebSocket-Key")
        if not ws_key:
            self.send_error(400, "Missing Sec-WebSocket-Key")
            return

        accept = base64.b64encode(hashlib.sha1((ws_key + WS_MAGIC).encode("ascii")).digest()).decode("ascii")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()

        ws_sock = self.connection
        ws_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        ws_lock = threading.Lock()

        try:
            sess = start_scrcpy_session(serial, pkg, width=width, height=height, dpi=dpi)
        except Exception as e:
            ws_send_frame(ws_sock, 0x1, json.dumps({"type": "error", "message": str(e)}).encode("utf-8"), ws_lock)
            return

        key = f"{serial}:{pkg}"
        old = ACTIVE_SESSIONS.pop(key, None)
        if old:
            stop_scrcpy_session(old)
        ACTIVE_SESSIONS[key] = sess

        stop_event = threading.Event()
        meta_ready = threading.Event()
        s_vid = sess["s_vid"]
        s_aud = sess["s_aud"]
        s_ctrl = sess["s_ctrl"]
        ctrl_lock = threading.Lock()
        dims = {"w": 1920, "h": 1080}

        def video_pump():
            try:
                _recvn(s_vid, 64)  # device name (dummy byte already consumed in start_scrcpy_session)
                codec, flags, w, h = struct.unpack(">4sIII", _recvn(s_vid, 16))
                dims["w"] = w
                dims["h"] = h

                sps_pps = b""
                meta_sent = False

                while not stop_event.is_set():
                    pts_flags, sz = struct.unpack(">QI", _recvn(s_vid, 12))
                    nal = _recvn(s_vid, sz) if sz > 0 else b""
                    if not nal:
                        continue

                    nal_type = nal[4] & 0x1F if len(nal) > 4 else 0
                    is_cfg = bool(pts_flags & (1 << 62)) or nal_type in (7, 8)
                    if is_cfg:
                        sps_pps = nal
                        if not meta_sent and len(nal) >= 8:
                            avc_hex = nal[5:8].hex()
                            meta = json.dumps({"type": "meta", "width": w, "height": h, "codec": f"avc1.{avc_hex}"}).encode("utf-8")
                            ws_send_frame(ws_sock, 0x1, meta, ws_lock)
                            meta_sent = True
                            meta_ready.set()
                        continue

                    if not meta_sent:
                        meta = json.dumps({"type": "meta", "width": w, "height": h, "codec": "avc1.428020"}).encode("utf-8")
                        ws_send_frame(ws_sock, 0x1, meta, ws_lock)
                        meta_sent = True
                        meta_ready.set()

                    is_key = bool(pts_flags & (1 << 61)) or nal_type == 5
                    payload = (sps_pps + nal) if (is_key and sps_pps) else nal
                    pts = pts_flags & ((1 << 60) - 1)
                    pkt = struct.pack("<BQ", 1 if is_key else 0, pts) + payload
                    ws_send_frame(ws_sock, 0x2, pkt, ws_lock)
            except Exception:
                pass
            finally:
                stop_event.set()

        def audio_pump():
            try:
                _recvn(s_aud, 4)  # audio codec id (0x00 'r' 'a' 'w')
                meta_ready.wait(timeout=5.0)
                while not stop_event.is_set():
                    pts_flags, sz = struct.unpack(">QI", _recvn(s_aud, 12))
                    pcm = _recvn(s_aud, sz) if sz > 0 else b""
                    if not pcm or (pts_flags & (1 << 62)):
                        continue
                    ws_send_frame(ws_sock, 0x2, b"\x02" + pcm, ws_lock)
            except Exception:
                pass

        t_vid = threading.Thread(target=video_pump, daemon=True)
        t_vid.start()
        if sess.get("audio", True) and s_aud is not None:
            t_aud = threading.Thread(target=audio_pump, daemon=True)
            t_aud.start()

        try:
            while not stop_event.is_set():
                opcode, data = ws_recv_frame(ws_sock)
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    ws_send_frame(ws_sock, 0xA, data, ws_lock)
                    continue
                if opcode != 0x1:
                    continue

                msg = json.loads(data.decode("utf-8"))
                mtype = msg.get("type")
                w, h = dims["w"], dims["h"]

                if mtype == "touch":
                    action = int(msg.get("action", 0))
                    x = max(0, min(w - 1, int(msg.get("x", 0))))
                    y = max(0, min(h - 1, int(msg.get("y", 0))))
                    pressure = 0 if action == 1 else 0xFFFF
                    buttons = 0 if action == 1 else 1
                    try:
                        pointer_id = int(msg.get("pointer_id", -1))
                    except (TypeError, ValueError):
                        pointer_id = -1
                    pkt = struct.pack(">BBqiiHHHII", 2, action, pointer_id, x, y, w, h, pressure, 1, buttons)
                    with ctrl_lock:
                        s_ctrl.sendall(pkt)
                elif mtype == "scroll":
                    x = max(0, min(w - 1, int(msg.get("x", w // 2))))
                    y = max(0, min(h - 1, int(msg.get("y", h // 2))))
                    dy = max(-32767, min(32767, int(msg.get("dy", 0))))
                    pkt = struct.pack(">BiiHHhhI", 3, x, y, w, h, 0, dy, 0)
                    with ctrl_lock:
                        s_ctrl.sendall(pkt)
                elif mtype == "key":
                    kc = int(msg.get("keycode", 4))
                    p1 = struct.pack(">BBiii", 0, 0, kc, 0, 0)
                    p2 = struct.pack(">BBiii", 0, 1, kc, 0, 0)
                    with ctrl_lock:
                        s_ctrl.sendall(p1 + p2)
                elif mtype == "text":
                    tb = str(msg.get("text", "")).encode("utf-8")
                    if tb:
                        pkt = struct.pack(">BI", 1, len(tb)) + tb
                        with ctrl_lock:
                            s_ctrl.sendall(pkt)
        except Exception:
            pass
        finally:
            stop_event.set()
            if ACTIVE_SESSIONS.get(key) is sess:
                ACTIVE_SESSIONS.pop(key, None)
            stop_scrcpy_session(sess)

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        serial = qs.get("serial", [""])[0]
        pkg = qs.get("pkg", [""])[0]

        if parsed.path == "/ws/vd" and serial and pkg:
            w = int(qs.get("w", ["1920"])[0] or 1920)
            h = int(qs.get("h", ["1080"])[0] or 1080)
            raw_dpi = qs.get("dpi", ["auto"])[0]
            dpi = None if str(raw_dpi).strip().lower() in ("", "auto") else int(raw_dpi)
            self._handle_websocket_vd(serial, pkg, width=w, height=h, dpi=dpi)
            return

        if parsed.path == "/api/hotkey":
            self._send_json({"seq": get_start_key_seq()})
            return

        if parsed.path == "/api/display_info":
            try:
                self._send_json(get_display_profile())
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/api/wallpaper_poster":
            # Cached first-frame JPEG for a wallpaper video, extracted once
            # with ffmpeg (when available) so the settings gallery never has
            # to instantiate/decode ten 4K video elements at once.
            name = qs.get("name", [""])[0]
            rel = os.path.normpath(os.path.join(WALLPAPERS_DIR, name)) if name else ""
            try:
                inside = bool(name) and os.path.commonpath([rel, WALLPAPERS_DIR]) == WALLPAPERS_DIR
            except ValueError:
                inside = False
            if not inside or not os.path.isfile(rel):
                self._send_json({"error": "not found"}, 404)
                return
            thumbs_dir = os.path.join(WALLPAPERS_DIR, ".thumbs")
            os.makedirs(thumbs_dir, exist_ok=True)
            cache_path = os.path.join(thumbs_dir, name.replace("/", "_") + ".jpg")
            if not (os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0):
                ffmpeg = shutil.which("ffmpeg") or (r"D:\tools\ffmpeg\bin\ffmpeg.exe" if os.path.exists(r"D:\tools\ffmpeg\bin\ffmpeg.exe") else None)
                if not ffmpeg:
                    self._send_json({"error": "unavailable"}, 404)
                    return
                tmp_path = cache_path + ".tmp.jpg"
                res = subprocess.run([ffmpeg, "-y", "-v", "error", "-ss", "1", "-i", rel, "-frames:v", "1", "-q:v", "5", tmp_path],
                                     capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
                if res.returncode != 0 or not os.path.isfile(tmp_path):
                    self._send_json({"error": "poster failed"}, 404)
                    return
                os.replace(tmp_path, cache_path)
            with open(cache_path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if parsed.path == "/api/wallpapers":
            items = []
            if os.path.isdir(WALLPAPERS_DIR):
                for fn in sorted(os.listdir(WALLPAPERS_DIR)):
                    if fn.lower().endswith((".mp4", ".webm", ".jpg", ".jpeg", ".png", ".gif")):
                        try:
                            mt = int(os.path.getmtime(os.path.join(WALLPAPERS_DIR, fn)))
                        except OSError:
                            mt = 0
                        items.append({"name": fn, "url": f"/wallpapers/{quote(fn)}", "live": fn.lower().endswith((".mp4", ".webm")), "mtime": mt})
                custom_dir = os.path.join(WALLPAPERS_DIR, "custom")
                if os.path.isdir(custom_dir):
                    for fn in sorted(os.listdir(custom_dir)):
                        if fn.lower().endswith((".mp4", ".webm", ".jpg", ".jpeg", ".png", ".gif")):
                            try:
                                mt = int(os.path.getmtime(os.path.join(custom_dir, fn)))
                            except OSError:
                                mt = 0
                            items.append({"name": f"custom/{fn}", "url": f"/wallpapers/custom/{quote(fn)}", "live": fn.lower().endswith((".mp4", ".webm")), "custom": True, "mtime": mt})
            self._send_json(items)
            return

        if parsed.path.startswith("/wallpapers/"):
            rel = parsed.path[len("/wallpapers/"):]
            fpath = os.path.normpath(os.path.join(WALLPAPERS_DIR, rel))
            try:
                inside = os.path.commonpath([fpath, WALLPAPERS_DIR]) == WALLPAPERS_DIR
            except ValueError:
                inside = False
            if inside and os.path.isfile(fpath):
                fname = os.path.basename(fpath)
                ext = os.path.splitext(fname)[1].lower()
                ctype = {".mp4": "video/mp4", ".webm": "video/webm", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}.get(ext, "application/octet-stream")
                size = os.path.getsize(fpath)
                start, end = 0, size - 1
                status = 200
                rng = self.headers.get("Range") or ""
                if rng.startswith("bytes="):
                    try:
                        a, _, b = rng[len("bytes="):].partition("-")
                        if a.strip():
                            start = int(a)
                            if b.strip():
                                end = min(int(b), size - 1)
                        elif b.strip():
                            start = max(size - int(b), 0)
                        if start <= end:
                            status = 206
                        else:
                            start, end, status = 0, size - 1, 200
                    except ValueError:
                        pass
                length = max(end - start + 1, 0)
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(length))
                self.send_header("Accept-Ranges", "bytes")
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                with open(fpath, "rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = f.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if parsed.path == "/api/devices":
            try:
                threading.Thread(
                    target=ensure_adb_reverse,
                    args=(self.server.server_address[1],),
                    daemon=True,
                ).start()
                self._send_json(list_devices())
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/api/apps" and serial:
            try:
                self._send_json(list_launchable_apps(serial))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/":
            self.path = "/Theme_0.html"
            super().do_GET()
            return

        if parsed.path == "/api/layout":
            if os.path.exists(LAYOUT_FILE):
                try:
                    with open(LAYOUT_FILE, "r", encoding="utf-8") as f:
                        self._send_json(json.load(f))
                        return
                except Exception:
                    pass
            self._send_json({})
            return

        if parsed.path == "/api/cursor_settings":
            if os.path.exists(CURSOR_SETTINGS_FILE):
                try:
                    with open(CURSOR_SETTINGS_FILE, "r", encoding="utf-8") as f:
                        self._send_json(json.load(f))
                        return
                except Exception:
                    pass
            self._send_json({})
            return

        if parsed.path == "/api/desktop_settings":
            if os.path.exists(DESKTOP_SETTINGS_FILE):
                try:
                    with open(DESKTOP_SETTINGS_FILE, "r", encoding="utf-8") as f:
                        self._send_json(json.load(f))
                        return
                except Exception:
                    pass
            self._send_json({})
            return

        if parsed.path == "/api/companion_status" and serial:
            installed = companion_installed(serial)
            apk_path = companion_apk_path()
            apk_available = apk_path is not None
            if installed and apk_path:
                apk_mtime = os.path.getmtime(apk_path)
                if COMPANION_READY.get(serial) != apk_mtime:
                    COMPANION_READY[serial] = apk_mtime
                    threading.Thread(target=lambda: run_adb(["-s", serial, "install", "-r", apk_path], timeout=25), daemon=True).start()
            self._send_json({
                "installed": installed,
                "apkAvailable": apk_available,
                "enabled": notification_access_enabled(serial) if installed else False,
            })
            return

        if parsed.path == "/api/companion_settings" and serial:
            chk = run_adb(["-s", serial, "shell", "pm", "path", COMPANION_PKG], timeout=4)
            if chk.returncode == 0 and "package:" in chk.stdout:
                r = run_adb(
                    ["-s", serial, "exec-out", "content", "read", "--uri", f"content://{COMPANION_PKG}.icons/settings"],
                    timeout=4,
                )
                if r.returncode == 0 and r.stdout.strip().startswith("{"):
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(r.stdout.encode("utf-8"))))
                    self.end_headers()
                    self.wfile.write(r.stdout.encode("utf-8"))
                    return
            self._send_json({"theme": "Theme_0", "wp_mtime": 0})
            return

        if parsed.path == "/api/wallpaper" and serial:
            chk = run_adb(["-s", serial, "shell", "pm", "path", COMPANION_PKG], timeout=4)
            if chk.returncode == 0 and "package:" in chk.stdout:
                r = run_adb(
                    ["-s", serial, "exec-out", "content", "read", "--uri", f"content://{COMPANION_PKG}.icons/wallpaper"],
                    binary=True,
                    timeout=6,
                )
                if r.returncode == 0 and len(r.stdout) > 100:
                    ctype = "image/png" if r.stdout.startswith(b"\x89PNG") else "image/jpeg"
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Content-Length", str(len(r.stdout)))
                    self.end_headers()
                    self.wfile.write(r.stdout)
                    return
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if parsed.path == "/api/icon" and serial and pkg:
            data = extract_app_icon(serial, pkg)
            if data:
                ctype = "image/svg+xml" if data.lstrip().startswith(b"<svg") else ("image/webp" if data.startswith(b"RIFF") else "image/png")
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
            return

        if parsed.path == "/api/battery" and serial:
            try:
                self._send_json(get_battery(serial))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/api/screen_size" and serial:
            try:
                self._send_json(get_screen_size(serial))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/api/theme" and serial:
            try:
                res = run_adb(["-s", serial, "shell", "cmd", "uimode", "night"], timeout=4)
                is_dark = "yes" in res.stdout.lower()
                self._send_json({"dark": is_dark})
            except Exception as e:
                self._send_json({"dark": True, "error": str(e)})
            return

        if parsed.path == "/api/status" and serial:
            try:
                maybe_ensure_adb_reverse(self.server.server_address[1])
                self._send_json(get_device_status(serial))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/api/companion_state" and serial:
            try:
                self._send_json(get_companion_state(serial))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if parsed.path == "/api/companion_notifications" and serial:
            self._send_json(get_companion_notifications(serial))
            return

        if parsed.path == "/api/update_check":
            result = check_for_update()
            if result.get("updateAvailable"):
                _maybe_notify_update_on_phone(serial, result.get("latest"), result.get("releaseUrl"))
            self._send_json(result)
            return

        if parsed.path == "/api/update_install_status":
            self._send_json(dict(_update_install_state))
            return

        if parsed.path == "/api/phone_media" and serial:
            self._send_json({"items": _phone_media_items(serial)})
            return

        if parsed.path == "/api/phone_media_thumb" and serial:
            path = qs.get("path", [""])[0]
            kind = qs.get("kind", ["image"])[0]
            if not path.startswith("/storage/") or ".." in path:
                self._send_json({"error": "not found"}, 404)
                return
            thumbs_dir = os.path.join(WALLPAPERS_DIR, ".thumbs")
            os.makedirs(thumbs_dir, exist_ok=True)
            cache_path = os.path.join(thumbs_dir, "phone_" + hashlib.md5(path.encode("utf-8")).hexdigest() + ".jpg")
            if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0:
                with open(cache_path, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            blob = _phone_media_blob(serial, path)
            if not blob:
                self._send_json({"error": "not found"}, 404)
                return
            thumb = _make_thumb_jpeg(blob, kind == "video")
            if thumb:
                try:
                    with open(cache_path, "wb") as f:
                        f.write(thumb)
                except OSError:
                    pass
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(thumb)))
                self.end_headers()
                self.wfile.write(thumb)
                return
            if kind == "video":
                self._send_json({"error": "unavailable"}, 404)
                return
            ext = os.path.splitext(path)[1].lower()
            ctype = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(blob)))
            self.end_headers()
            self.wfile.write(blob)
            return

        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        serial = payload.get("serial", "")

        if parsed.path == "/api/update_install":
            try:
                self._send_json({"ok": True, **start_update_install()})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/display_info":
            try:
                dpi = payload.get("dpi", None)
                self._send_json(set_display_dpi(dpi))
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/layout":
            try:
                with open(LAYOUT_FILE, "w", encoding="utf-8") as f:
                    json.dump(payload, f)
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/cursor_settings":
            try:
                if not isinstance(payload, dict):
                    raise ValueError("cursor settings must be a JSON object")
                temp_file = CURSOR_SETTINGS_FILE + ".tmp"
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(payload, f)
                os.replace(temp_file, CURSOR_SETTINGS_FILE)
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/desktop_settings":
            try:
                if not isinstance(payload, dict):
                    raise ValueError("desktop settings must be a JSON object")
                # Preserve server-side dismissal records a plain settings
                # save from the client does not know about.
                existing = _load_desktop_settings()
                if "dismissedNotifications" not in payload and "dismissedNotifications" in existing:
                    payload = {**payload, "dismissedNotifications": existing["dismissedNotifications"]}
                _save_desktop_settings(payload)
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/wallpaper_upload":
            try:
                raw_name = os.path.basename(str(payload.get("name") or ""))
                safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name) or "wallpaper.mp4"
                if not safe_name.lower().endswith((".mp4", ".webm", ".png", ".jpg", ".jpeg", ".gif")):
                    raise ValueError("Unsupported file type")
                encoded = str(payload.get("data") or "")
                if "," in encoded and encoded.startswith("data:"):
                    encoded = encoded.split(",", 1)[1]
                blob = base64.b64decode(encoded)
                if not blob or len(blob) > 100 * 1024 * 1024:
                    raise ValueError("File is empty or larger than 100 MB")
                custom_dir = os.path.join(WALLPAPERS_DIR, "custom")
                os.makedirs(custom_dir, exist_ok=True)
                with open(os.path.join(custom_dir, safe_name), "wb") as fh:
                    fh.write(blob)
                self._send_json({"ok": True, "name": f"custom/{safe_name}", "url": f"/wallpapers/custom/{quote(safe_name)}"})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/phone_media_pick":
            try:
                path = str(payload.get("path") or "")
                if not serial or not path.startswith("/storage/") or ".." in path:
                    raise ValueError("Invalid phone media path")
                blob = _phone_media_blob(serial, path)
                if not blob or len(blob) > 100 * 1024 * 1024:
                    raise ValueError("File is empty or larger than 100 MB")
                safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(path)) or "phone_wallpaper.jpg"
                if not safe_name.lower().endswith((".mp4", ".webm", ".png", ".jpg", ".jpeg", ".gif")):
                    raise ValueError("Unsupported file type")
                custom_dir = os.path.join(WALLPAPERS_DIR, "custom")
                os.makedirs(custom_dir, exist_ok=True)
                with open(os.path.join(custom_dir, safe_name), "wb") as fh:
                    fh.write(blob)
                self._send_json({"ok": True, "name": f"custom/{safe_name}", "url": f"/wallpapers/custom/{quote(safe_name)}"})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/notifications_dismiss":
            raw_keys = payload.get("keys") if isinstance(payload.get("keys"), list) else []
            keys = [str(k) for k in raw_keys if k][:100]
            try:
                record_dismissed_notifications(keys)
                dismiss_on_phone(serial, keys)
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/wifi" and serial:
            enabled = bool(payload.get("enabled", True))
            try:
                self._send_json(set_svc_switch(serial, "wifi", enabled))
            except Exception as e:
                self._send_json({"ok": False, "enabled": enabled, "error": str(e)}, 500)
            return

        if parsed.path == "/api/data" and serial:
            enabled = bool(payload.get("enabled", True))
            try:
                self._send_json(set_svc_switch(serial, "data", enabled))
            except Exception as e:
                self._send_json({"ok": False, "enabled": enabled, "error": str(e)}, 500)
            return

        if parsed.path == "/api/bluetooth" and serial:
            enabled = bool(payload.get("enabled", True))
            try:
                self._send_json(set_svc_switch(serial, "bluetooth", enabled))
            except Exception as e:
                self._send_json({"ok": False, "enabled": enabled, "error": str(e)}, 500)
            return

        if parsed.path == "/api/hotspot" and serial:
            enabled = bool(payload.get("enabled", True))
            try:
                self._send_json(set_hotspot(serial, enabled))
            except Exception as e:
                self._send_json({"ok": False, "enabled": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/onekeys_auto" and serial:
            try:
                result = auto_keymap(serial, str(payload.get("pkg") or ""), str(payload.get("name") or ""),
                                     payload.get("bbox"))
                self._send_json({"ok": True, **result})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/lock_verify" and serial:
            try:
                self._send_json(verify_phone_pin(serial, str(payload.get("pin") or "")))
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/notification_access" and serial:
            enabled = bool(payload.get("enabled", True))
            try:
                ok = set_notification_access(serial, enabled)
                self._send_json({"ok": ok, "enabled": enabled})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/theme" and serial:
            dark = bool(payload.get("dark", True))
            run_adb(["-s", serial, "shell", "cmd", "uimode", "night", "yes" if dark else "no"])
            self._send_json({"ok": True, "dark": dark})
            return

        if parsed.path == "/api/volume" and serial:
            action = payload.get("action", "up")
            if "level" in payload:
                self._send_json(set_media_volume(serial, int(payload["level"])))
                return
            code = {"up": 24, "down": 25, "mute": 164}.get(action, 24)
            run_adb(["-s", serial, "shell", "input", "keyevent", str(code)])
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/install_companion" and serial:
            # An explicit Install click always retries, even after a failed try.
            COMPANION_READY.pop(serial, None)
            COMPANION_RETRY_AFTER.pop(serial, None)
            ok = ensure_companion_installed(serial)
            if ok:
                APPS_CACHE.pop(serial, None)
            self._send_json({"ok": ok, "installed": companion_installed(serial)})
            return

        if parsed.path == "/api/quit":
            self._send_json({"ok": True})
            def _shutdown():
                time.sleep(0.15)
                for sess in list(ACTIVE_SESSIONS.values()):
                    stop_scrcpy_session(sess)
                os._exit(0)
            threading.Thread(target=_shutdown, daemon=True).start()
            return

        self._send_json({"error": "Not found"}, 404)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = ThreadedDexServer(("127.0.0.1", port), DexHandler)
    print(f"DeX One server running on http://127.0.0.1:{port}")
    sys.stdout.flush()
    threading.Thread(target=ensure_adb_reverse, args=(port,), daemon=True).start()
    start_start_key_hook()
    server.serve_forever()
