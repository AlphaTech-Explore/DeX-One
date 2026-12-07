use base64::{engine::general_purpose::STANDARD, Engine as _};
use serde::Serialize;
use std::process::Command;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x08000000;

#[derive(Debug, Serialize, Clone)]
pub struct AdbDevice {
    pub serial: String,
    pub state: String,
    pub model: String,
}

#[derive(Debug, Serialize, Clone)]
pub struct BatteryInfo {
    pub level: u8,
    pub charging: bool,
}

#[derive(Debug, Serialize, Clone)]
pub struct ScreenSize {
    pub width: u32,
    pub height: u32,
}

fn adb_command() -> Command {
    let mut cmd = Command::new("adb");
    #[cfg(target_os = "windows")]
    {
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd
}

pub fn list_devices() -> Result<Vec<AdbDevice>, String> {
    let output = adb_command()
        .args(["devices", "-l"])
        .output()
        .map_err(|e| format!("Failed to run adb: {e}"))?;

    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).to_string());
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let mut devices = Vec::new();

    for line in stdout.lines().skip(1) {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let parts: Vec<&str> = trimmed.split_whitespace().collect();
        if parts.len() < 2 {
            continue;
        }
        let serial = parts[0].to_string();
        let state = parts[1].to_string();
        let model = parts
            .iter()
            .find_map(|p| p.strip_prefix("model:"))
            .unwrap_or("Android Device")
            .replace('_', " ");

        devices.push(AdbDevice {
            serial,
            state,
            model,
        });
    }

    Ok(devices)
}

pub fn get_battery(serial: &str) -> Result<BatteryInfo, String> {
    let output = adb_command()
        .args(["-s", serial, "shell", "dumpsys", "battery"])
        .output()
        .map_err(|e| format!("adb dumpsys battery failed: {e}"))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let mut level: u8 = 100;
    let mut charging = false;

    for line in stdout.lines() {
        let trimmed = line.trim();
        if let Some(val) = trimmed.strip_prefix("level:") {
            if let Ok(parsed) = val.trim().parse::<u8>() {
                level = parsed;
            }
        } else if let Some(val) = trimmed.strip_prefix("status:") {
            // 2 = charging, 5 = full
            let code = val.trim();
            charging = code == "2" || code == "5";
        }
    }

    Ok(BatteryInfo { level, charging })
}

pub fn get_screen_size(serial: &str) -> Result<ScreenSize, String> {
    let output = adb_command()
        .args(["-s", serial, "shell", "wm", "size"])
        .output()
        .map_err(|e| format!("adb wm size failed: {e}"))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    for line in stdout.lines().rev() {
        if let Some(idx) = line.find(':') {
            let dims = line[idx + 1..].trim();
            if let Some((w, h)) = dims.split_once('x') {
                if let (Ok(width), Ok(height)) = (w.trim().parse(), h.trim().parse()) {
                    return Ok(ScreenSize { width, height });
                }
            }
        }
    }

    Ok(ScreenSize {
        width: 1080,
        height: 2400,
    })
}

pub fn launch_app(serial: &str, package: &str) -> Result<String, String> {
    let output = adb_command()
        .args([
            "-s",
            serial,
            "shell",
            "monkey",
            "-p",
            package,
            "-c",
            "android.intent.category.LAUNCHER",
            "1",
        ])
        .output()
        .map_err(|e| format!("Failed to launch {package}: {e}"))?;

    if !output.status.success() {
        return Err(String::from_utf8_lossy(&output.stderr).to_string());
    }

    Ok(format!("Launched {package}"))
}

pub fn capture_screen(serial: &str) -> Result<String, String> {
    let output = adb_command()
        .args(["-s", serial, "exec-out", "screencap", "-p"])
        .output()
        .map_err(|e| format!("screencap failed: {e}"))?;

    if !output.status.success() || output.stdout.is_empty() {
        return Err("Empty screencap output".to_string());
    }

    let b64 = STANDARD.encode(&output.stdout);
    Ok(format!("data:image/png;base64,{b64}"))
}

pub fn send_tap(serial: &str, x: i32, y: i32) -> Result<(), String> {
    adb_command()
        .args(["-s", serial, "shell", "input", "tap", &x.to_string(), &y.to_string()])
        .output()
        .map_err(|e| format!("input tap failed: {e}"))?;
    Ok(())
}

pub fn send_keyevent(serial: &str, keycode: i32) -> Result<(), String> {
    adb_command()
        .args(["-s", serial, "shell", "input", "keyevent", &keycode.to_string()])
        .output()
        .map_err(|e| format!("input keyevent failed: {e}"))?;
    Ok(())
}

pub fn list_packages(serial: &str) -> Result<Vec<String>, String> {
    let output = adb_command()
        .args(["-s", serial, "shell", "pm", "list", "packages", "-3"])
        .output()
        .map_err(|e| format!("pm list packages failed: {e}"))?;

    let stdout = String::from_utf8_lossy(&output.stdout);
    let pkgs = stdout
        .lines()
        .filter_map(|l| l.trim().strip_prefix("package:"))
        .map(|s| s.to_string())
        .collect();
    Ok(pkgs)
}
