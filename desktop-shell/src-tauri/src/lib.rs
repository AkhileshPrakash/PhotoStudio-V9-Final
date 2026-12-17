use serde::Serialize;
use std::net::{IpAddr, SocketAddr, TcpStream, ToSocketAddrs};
use std::path::{Component, Path};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{Manager, RunEvent};

const ALLOWED_CONTROLLER_MODULE: &str = "photostudio.services.controller_server";

struct ManagedController {
    child: Mutex<Option<Child>>,
}

impl ManagedController {
    fn new() -> Self {
        Self {
            child: Mutex::new(None),
        }
    }

    fn stop(&self) {
        if let Ok(mut guard) = self.child.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct ControllerProbeResult {
    reachable: bool,
    host: String,
    port: u16,
    managed_by_shell: bool,
    error: Option<String>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct DriveMountStatus {
    path: String,
    exists: bool,
    is_dir: bool,
    mounted: bool,
    warning: Option<String>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct DesktopRuntimeInfo {
    platform: String,
    arch: String,
    app_version: String,
    default_controller_url: String,
    online_task_manager_bind: String,
}

fn is_valid_local_or_private_host(host: &str) -> bool {
    if host.is_empty() || host.len() > 253 {
        return false;
    }
    if host == "localhost" || host == "127.0.0.1" || host == "::1" || host.ends_with(".ts.net") {
        return true;
    }
    if let Ok(ip) = host.parse::<IpAddr>() {
        return match ip {
            IpAddr::V4(v4) => {
                v4.is_loopback()
                    || v4.is_private()
                    || (v4.octets()[0] == 100 && (v4.octets()[1] & 0xC0) == 64) // Tailscale CGNAT 100.64.0.0/10
            }
            IpAddr::V6(v6) => v6.is_loopback() || (v6.segments()[0] & 0xfe00) == 0xfc00,
        };
    }
    // Allow simple local mDNS/LAN hostnames without path/control chars
    host.chars()
        .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '.')
        && !host.starts_with('-')
}

fn tcp_port_open(host: &str, port: u16, timeout_ms: u64) -> bool {
    if port == 0 || !is_valid_local_or_private_host(host) {
        return false;
    }
    if let Ok(addr) = format!("{host}:{port}").parse::<SocketAddr>() {
        return TcpStream::connect_timeout(&addr, Duration::from_millis(timeout_ms)).is_ok();
    }
    if let Ok(mut addrs) = (host, port).to_socket_addrs() {
        if let Some(addr) = addrs.next() {
            return TcpStream::connect_timeout(&addr, Duration::from_millis(timeout_ms)).is_ok();
        }
    }
    false
}

#[tauri::command]
fn check_controller_status(
    state: tauri::State<'_, ManagedController>,
    host: Option<String>,
    port: Option<u16>,
) -> ControllerProbeResult {
    let target_host = host.unwrap_or_else(|| "127.0.0.1".to_string());
    let target_port = port.unwrap_or(8765);
    let managed = state.child.lock().map(|g| g.is_some()).unwrap_or(false);

    if !is_valid_local_or_private_host(&target_host) {
        return ControllerProbeResult {
            reachable: false,
            host: target_host,
            port: target_port,
            managed_by_shell: managed,
            error: Some("Only loopback, private LAN, or Tailscale (.ts.net / 100.64/10) hosts are allowed.".to_string()),
        };
    }

    ControllerProbeResult {
        reachable: tcp_port_open(&target_host, target_port, 750),
        host: target_host,
        port: target_port,
        managed_by_shell: managed,
        error: None,
    }
}

#[tauri::command]
fn check_media_root_mounted(media_root_path: String) -> DriveMountStatus {
    // Security guard: reject null bytes and parent-directory traversal segments
    if media_root_path.is_empty() || media_root_path.contains('\0') {
        return DriveMountStatus {
            path: media_root_path,
            exists: false,
            is_dir: false,
            mounted: false,
            warning: Some("Invalid empty or malformed media root path.".to_string()),
        };
    }

    let path = Path::new(&media_root_path);
    if !path.is_absolute()
        || path
            .components()
            .any(|c| matches!(c, Component::ParentDir))
    {
        return DriveMountStatus {
            path: media_root_path,
            exists: false,
            is_dir: false,
            mounted: false,
            warning: Some("Media root must be an absolute path without '..' traversal segments.".to_string()),
        };
    }

    let exists = path.exists();
    let is_dir = path.is_dir();

    // Never create directories or initialize an empty SQLite DB if a removable drive is absent.
    let mut mounted = exists && is_dir;
    let mut warning: Option<String> = None;

    #[cfg(target_os = "linux")]
    {
        if mounted {
            if media_root_path.starts_with("/media/") || media_root_path.starts_with("/mnt/") {
                if let Ok(mounts) = std::fs::read_to_string("/proc/mounts") {
                    let has_mount = mounts.lines().any(|line| {
                        let mut parts = line.split_whitespace();
                        let _dev = parts.next();
                        if let Some(mount_point) = parts.next() {
                            mount_point != "/"
                                && (media_root_path == mount_point
                                    || media_root_path.starts_with(&format!("{mount_point}/")))
                        } else {
                            false
                        }
                    });
                    if !has_mount {
                        mounted = false;
                        warning = Some(
                            "External drive mount point is not active in /proc/mounts. Offline guard active; no records will be deleted."
                                .to_string(),
                        );
                    }
                }
            }
        } else {
            warning = Some(
                "Configured media root directory is unavailable. Mount the drive before scanning."
                    .to_string(),
            );
        }
    }

    #[cfg(not(target_os = "linux"))]
    {
        if !mounted {
            warning = Some(
                "Configured media root directory is unavailable. Reconnect the drive before scanning."
                    .to_string(),
            );
        }
    }

    DriveMountStatus {
        path: media_root_path,
        exists,
        is_dir,
        mounted,
        warning,
    }
}

#[tauri::command]
fn get_desktop_runtime_info() -> DesktopRuntimeInfo {
    DesktopRuntimeInfo {
        platform: std::env::consts::OS.to_string(),
        arch: std::env::consts::ARCH.to_string(),
        app_version: env!("CARGO_PKG_VERSION").to_string(),
        default_controller_url: "https://127.0.0.1:8765".to_string(),
        online_task_manager_bind: "127.0.0.1:8770".to_string(),
    }
}

#[tauri::command]
fn stop_managed_controller(state: tauri::State<'_, ManagedController>) -> bool {
    state.stop();
    true
}

fn maybe_spawn_local_controller(managed: &ManagedController) {
    if std::env::var("PHOTOSTUDIO_AUTO_SPAWN_CONTROLLER").ok().as_deref() != Some("1") {
        return;
    }
    if tcp_port_open("127.0.0.1", 8765, 300) {
        return;
    }

    let python_bin =
        std::env::var("PHOTOSTUDIO_PYTHON_BIN").unwrap_or_else(|_| "python3".to_string());

    // Security guard: enforce strict allowlist so env vars cannot execute arbitrary modules
    let requested_module = std::env::var("PHOTOSTUDIO_CONTROLLER_MODULE")
        .unwrap_or_else(|_| ALLOWED_CONTROLLER_MODULE.to_string());
    if requested_module != ALLOWED_CONTROLLER_MODULE {
        eprintln!("PhotoStudio security guard: blocked non-allowlisted controller module.");
        return;
    }

    if let Ok(child) = Command::new(python_bin)
        .args(["-m", ALLOWED_CONTROLLER_MODULE])
        .stdin(Stdio::null())
        .stdout(Stdio::inherit())
        .stderr(Stdio::inherit())
        .spawn()
    {
        if let Ok(mut guard) = managed.child.lock() {
            *guard = Some(child);
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let managed = ManagedController::new();
    maybe_spawn_local_controller(&managed);

    let app = tauri::Builder::default()
        .manage(managed)
        .invoke_handler(tauri::generate_handler![
            check_controller_status,
            check_media_root_mounted,
            get_desktop_runtime_info,
            stop_managed_controller
        ])
        .build(tauri::generate_context!())
        .expect("Failed to build PhotoStudio V9 desktop shell");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            let state = app_handle.state::<ManagedController>();
            state.stop();
        }
    });
}
