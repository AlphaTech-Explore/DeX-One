mod adb;

use adb::{AdbDevice, BatteryInfo, ScreenSize};

#[tauri::command]
fn adb_list_devices() -> Result<Vec<AdbDevice>, String> {
    adb::list_devices()
}

#[tauri::command]
fn adb_get_battery(serial: String) -> Result<BatteryInfo, String> {
    adb::get_battery(&serial)
}

#[tauri::command]
fn adb_get_screen_size(serial: String) -> Result<ScreenSize, String> {
    adb::get_screen_size(&serial)
}

#[tauri::command]
fn adb_launch_app(serial: String, package: String) -> Result<String, String> {
    adb::launch_app(&serial, &package)
}

#[tauri::command]
fn adb_capture_screen(serial: String) -> Result<String, String> {
    adb::capture_screen(&serial)
}

#[tauri::command]
fn adb_send_tap(serial: String, x: i32, y: i32) -> Result<(), String> {
    adb::send_tap(&serial, x, y)
}

#[tauri::command]
fn adb_send_keyevent(serial: String, keycode: i32) -> Result<(), String> {
    adb::send_keyevent(&serial, keycode)
}

#[tauri::command]
fn adb_list_packages(serial: String) -> Result<Vec<String>, String> {
    adb::list_packages(&serial)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            adb_list_devices,
            adb_get_battery,
            adb_get_screen_size,
            adb_launch_app,
            adb_capture_screen,
            adb_send_tap,
            adb_send_keyevent,
            adb_list_packages
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
