"""Dynamic display density for DeX One.

Inspired by Pixel Desktop Mode: the default density (DPI) of an external
display is derived from the monitor's physical dimensions, which the host
receives through EDID over HDMI/DisplayPort, instead of using one hardcoded
value for every 1920x1080 panel.

The module is intentionally Windows-only in its detection path (the DeX One
host is a Windows desktop app).  If EDID/WMI is unavailable it falls back to a
resolution-based mapping so the UI remains usable.
"""

import json
import math
import os
import subprocess
import sys
import threading
import time

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(ROOT_DIR, "display_settings.json")

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

# Android quantized density buckets.  Keeping the result on a bucket avoids
# fractional densities and matches how Android reports DisplayMetrics.densityDpi.
DENSITY_BUCKETS = (120, 160, 190, 213, 240, 280, 320, 360, 400, 480, 640)

MIN_DPI = 120
MAX_DPI = 320
BASE_DPI = 190

# PPI of a typical 24" 1080p desktop monitor.  A monitor at this physical
# density gets the mdpi (160) baseline used by Pixel Desktop Mode.
REFERENCE_PPI = 92.0

DETECT_TTL_SECONDS = 30.0

_CACHE = {"timestamp": 0.0, "monitor": None, "resolution": None}
_LOCK = threading.RLock()


def clamp_dpi(value):
    try:
        value = int(round(float(value)))
    except (TypeError, ValueError):
        value = BASE_DPI
    return max(MIN_DPI, min(MAX_DPI, value))


def snap_dpi(value):
    """Snap an arbitrary density to the closest Android density bucket."""
    value = max(1.0, float(value))
    return min(DENSITY_BUCKETS, key=lambda bucket: abs(bucket - value))


def _decode_edid_string(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.replace("\x00", "").strip()
    if isinstance(value, (list, tuple)):
        chars = []
        for item in value:
            try:
                code = int(item)
            except (TypeError, ValueError):
                continue
            if code:
                chars.append(chr(code))
        return "".join(chars).replace("\x00", "").strip()
    return str(value).strip()


def _primary_resolution():
    """Return the primary display's physical pixel size."""
    if sys.platform == "win32":
        try:
            import ctypes

            try:
                # Per-monitor-v2 DPI awareness.  Fails harmlessly if the
                # process is already DPI aware.
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    ctypes.windll.user32.SetProcessDPIAware()
                except Exception:
                    pass
            width = int(ctypes.windll.user32.GetSystemMetrics(0))
            height = int(ctypes.windll.user32.GetSystemMetrics(1))
            if width > 0 and height > 0:
                return width, height
        except Exception:
            pass
    return 1920, 1080


def _read_wmi_monitors():
    """Read active monitor physical sizes from WMI (EDID-backed)."""
    if sys.platform != "win32":
        return []
    script = (
        "$ProgressPreference='SilentlyContinue';"
        "$ErrorActionPreference='SilentlyContinue';"
        "$basic=Get-CimInstance -Namespace root\\wmi -ClassName WmiMonitorBasicDisplayParams | "
        "Select-Object Active,MaxHorizontalImageSize,MaxVerticalImageSize,InstanceName;"
        "$ids=Get-CimInstance -Namespace root\\wmi -ClassName WmiMonitorID | "
        "Select-Object InstanceName,UserFriendlyName;"
        "@{basic=$basic; ids=$ids} | ConvertTo-Json -Compress -Depth 4"
    )
    try:
        res = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=12,
            creationflags=CREATE_NO_WINDOW,
        )
        raw = (res.stdout or "").strip()
        if not raw:
            return []
        start = raw.find("{")
        if start > 0:
            raw = raw[start:]
        payload = json.loads(raw)
    except Exception:
        return []

    basic = payload.get("basic") or []
    if isinstance(basic, dict):
        basic = [basic]
    ids = payload.get("ids") or []
    if isinstance(ids, dict):
        ids = [ids]

    names = {}
    for item in ids:
        if not isinstance(item, dict):
            continue
        instance = str(item.get("InstanceName") or "")
        name = _decode_edid_string(item.get("UserFriendlyName"))
        if name:
            names[instance] = name

    monitors = []
    for item in basic:
        if not isinstance(item, dict):
            continue
        instance = str(item.get("InstanceName") or "")
        try:
            h_cm = float(item.get("MaxHorizontalImageSize") or 0)
            v_cm = float(item.get("MaxVerticalImageSize") or 0)
        except (TypeError, ValueError):
            h_cm = v_cm = 0.0
        monitors.append(
            {
                "instance": instance,
                "name": names.get(instance, ""),
                "active": bool(item.get("Active", True)),
                "h_cm": h_cm,
                "v_cm": v_cm,
            }
        )
    return monitors


def _parse_edid(blob):
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < 128:
        return None
    if blob[0:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return None

    h_cm = float(blob[21] or 0)
    v_cm = float(blob[22] or 0)
    if h_cm <= 0 or v_cm <= 0:
        # Some panels leave the basic block empty and only populate the first
        # detailed timing descriptor (bytes 54..71).
        if len(blob) >= 71:
            h_mm = blob[66] | ((blob[68] & 0xF0) << 4)
            v_mm = blob[69] | ((blob[71] & 0xF0) << 4)
            h_cm = h_mm / 10.0
            v_cm = v_mm / 10.0

    name = ""
    for offset in (54, 72, 90, 108):
        block = blob[offset : offset + 18]
        if len(block) >= 18 and block[0:5] == b"\x00\x00\x00\xfc\x00":
            name = block[5:18].split(b"\x0a", 1)[0].decode("ascii", "ignore").strip()
            if name:
                break

    return {"h_cm": h_cm, "v_cm": v_cm, "name": name}


def _read_registry_monitors():
    """Fallback: read raw EDID blobs from the Windows registry."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except Exception:
        return []

    monitors = []
    access = winreg.KEY_READ
    try:
        access |= winreg.KEY_WOW64_64KEY
    except AttributeError:
        pass

    try:
        display_root = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Enum\DISPLAY",
            0,
            access,
        )
    except OSError:
        return []

    try:
        vendor_count = winreg.QueryInfoKey(display_root)[0]
        for vendor_index in range(vendor_count):
            try:
                vendor = winreg.EnumKey(display_root, vendor_index)
                vendor_key = winreg.OpenKey(display_root, vendor, 0, access)
            except OSError:
                continue
            try:
                device_count = winreg.QueryInfoKey(vendor_key)[0]
                for device_index in range(device_count):
                    try:
                        device = winreg.EnumKey(vendor_key, device_index)
                        params_path = rf"{vendor}\{device}\Device Parameters"
                        params_key = winreg.OpenKey(display_root, params_path, 0, access)
                    except OSError:
                        continue
                    try:
                        blob, _ = winreg.QueryValueEx(params_key, "EDID")
                    except OSError:
                        blob = None
                    finally:
                        winreg.CloseKey(params_key)

                    if isinstance(blob, str):
                        blob = bytes(ord(ch) for ch in blob)
                    parsed = _parse_edid(blob)
                    if parsed and parsed["h_cm"] > 0 and parsed["v_cm"] > 0:
                        instance = rf"DISPLAY\{vendor}\{device}"
                        parsed.update(
                            {
                                "instance": instance,
                                "active": True,
                                "name": parsed.get("name") or device,
                            }
                        )
                        monitors.append(parsed)
            finally:
                winreg.CloseKey(vendor_key)
    finally:
        winreg.CloseKey(display_root)

    return monitors


def _detect_monitor(resolution):
    width, height = resolution
    monitors = _read_wmi_monitors() or _read_registry_monitors()
    if not monitors:
        return {
            "instance": "",
            "name": "Display",
            "active": True,
            "h_cm": 0.0,
            "v_cm": 0.0,
        }

    active = [m for m in monitors if m.get("active", True)] or monitors
    target_aspect = (height / width) if width else 9 / 16

    def score(monitor):
        h_cm = monitor.get("h_cm") or 0
        v_cm = monitor.get("v_cm") or 0
        if h_cm <= 0 or v_cm <= 0:
            return 99.0
        # EDID stores the landscape physical aspect; compare with the active
        # mode's height/width to find the monitor that matches the primary
        # display when several monitors are connected.
        aspect = v_cm / h_cm
        return abs(aspect - target_aspect)

    return min(active, key=score)


def _default_dpi_for(width, height, monitor):
    """Compute the Pixel-style default density for a monitor + mode."""
    h_cm = float(monitor.get("h_cm") or 0)
    v_cm = float(monitor.get("v_cm") or 0)
    diagonal_in = 0.0
    ppi = 0.0
    source = "fallback"

    if h_cm > 0 and v_cm > 0:
        diagonal_in = math.hypot(h_cm, v_cm) / 2.54
        if 3.0 <= diagonal_in <= 120.0:
            ppi = math.hypot(width, height) / diagonal_in
            source = "edid"

    if source == "edid":
        # 160 dpi is the mdpi baseline for a ~24" 1080p monitor.  Density
        # follows physical PPI, which keeps UI elements roughly the same
        # physical size on small portable panels and AR glasses.
        raw = BASE_DPI * (ppi / REFERENCE_PPI)

        if diagonal_in >= 30.0:
            # Large TVs are viewed from further away; don't over-scale them.
            raw = min(raw, BASE_DPI)
        elif diagonal_in >= 20.0 and ppi <= 120.0:
            # Standard 21"-27" desktop monitors use the mdpi baseline.
            raw = BASE_DPI
        elif diagonal_in <= 17.0:
            # Never downscale a genuinely small panel.
            raw = max(raw, BASE_DPI)

        dpi = clamp_dpi(snap_dpi(raw))
    else:
        # No EDID: assume a desktop monitor and scale from the short edge.
        short_edge = max(1, min(width, height))
        dpi = clamp_dpi(snap_dpi(BASE_DPI * short_edge / 1080.0))

    return dpi, {
        "source": source,
        "diagonal_inches": round(diagonal_in, 1),
        "ppi": round(ppi, 1),
    }


def _load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict) and isinstance(data.get("overrides"), dict):
            return data
    except (OSError, ValueError):
        pass
    return {"overrides": {}}


def _save_settings(settings):
    tmp = f"{SETTINGS_FILE}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=2)
        os.replace(tmp, SETTINGS_FILE)
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def _display_key(monitor, resolution):
    width, height = resolution
    identity = monitor.get("instance") or monitor.get("name") or "display"
    return f"{identity}|{width}x{height}"


def get_display_profile(force=False):
    """Return the current monitor profile and effective density."""
    with _LOCK:
        now = time.time()
        if (
            force
            or _CACHE["monitor"] is None
            or _CACHE["resolution"] is None
            or now - _CACHE["timestamp"] > DETECT_TTL_SECONDS
        ):
            resolution = _primary_resolution()
            _CACHE["resolution"] = resolution
            _CACHE["monitor"] = _detect_monitor(resolution)
            _CACHE["timestamp"] = now

        resolution = _CACHE["resolution"]
        monitor = dict(_CACHE["monitor"])
        width, height = resolution
        default_dpi, metrics = _default_dpi_for(width, height, monitor)

        key = _display_key(monitor, resolution)
        settings = _load_settings()
        override = settings["overrides"].get(key)
        if override is not None:
            try:
                override = clamp_dpi(override)
            except Exception:
                override = None

        effective = override if override is not None else default_dpi
        return {
            "width": width,
            "height": height,
            "monitor": monitor.get("name") or "Display",
            "instance": monitor.get("instance") or "",
            "physical_width_cm": round(float(monitor.get("h_cm") or 0), 1),
            "physical_height_cm": round(float(monitor.get("v_cm") or 0), 1),
            "diagonal_inches": metrics["diagonal_inches"],
            "ppi": metrics["ppi"],
            "source": metrics["source"],
            "default_dpi": default_dpi,
            "override_dpi": override,
            "effective_dpi": effective,
            "min_dpi": MIN_DPI,
            "max_dpi": MAX_DPI,
            "key": key,
        }


def set_display_dpi(dpi):
    """Persist a per-monitor density override.  ``None`` restores auto."""
    with _LOCK:
        profile = get_display_profile()
        key = profile["key"]
        settings = _load_settings()

        if dpi is None or (isinstance(dpi, str) and dpi.strip().lower() in ("", "auto")):
            settings["overrides"].pop(key, None)
        else:
            settings["overrides"][key] = clamp_dpi(dpi)

        _save_settings(settings)
        return get_display_profile()


def dynamic_dpi_for_stream(width, height):
    """Density for a scrcpy virtual display.

    Full-desktop streams follow the monitor's EDID-derived density.  Small
    phone-shaped windows keep the existing phone-friendly density so apps
    still render with a handset layout.
    """
    try:
        width = int(width)
        height = int(height)
    except (TypeError, ValueError):
        width, height = 1920, 1080

    base = get_display_profile()["effective_dpi"]
    if width >= 1600 and height >= 900:
        dpi = base
    elif width < height:
        dpi = max(320, base)
    else:
        dpi = max(280, base)
    return clamp_dpi(dpi)
