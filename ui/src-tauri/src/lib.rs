use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

use tauri::Manager;

const SIDECAR_ADDR: &str = "127.0.0.1:8765";
#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct SidecarGuard(Mutex<Option<Child>>);

fn sidecar_already_running() -> bool {
    if let Ok(addr) = SIDECAR_ADDR.parse::<SocketAddr>() {
        return TcpStream::connect_timeout(&addr, Duration::from_millis(250)).is_ok();
    }
    false
}

fn locate_bundled_sidecar(app: &tauri::App) -> Option<PathBuf> {
    if let Ok(exe_path) = std::env::current_exe() {
        if let Some(dir) = exe_path.parent() {
            let candidate = dir.join("visuopy-api-sidecar.exe");
            if candidate.is_file() {
                return Some(candidate);
            }
            let res_candidate = dir.join("resources").join("visuopy-api-sidecar.exe");
            if res_candidate.is_file() {
                return Some(res_candidate);
            }
        }
    }
    if let Ok(res_dir) = app.path().resource_dir() {
        let candidate = res_dir.join("visuopy-api-sidecar.exe");
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}

fn locate_dev_repo_root() -> Option<PathBuf> {
    if let Ok(cwd) = std::env::current_dir() {
        for ancestor in cwd.ancestors().take(4) {
            if ancestor.join("backend_api").join("server.py").is_file() {
                return Some(ancestor.to_path_buf());
            }
        }
    }
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    for ancestor in manifest_dir.ancestors().take(3) {
        if ancestor.join("backend_api").join("server.py").is_file() {
            return Some(ancestor.to_path_buf());
        }
    }
    None
}

fn spawn_sidecar(app: &tauri::App) -> Option<Child> {
    if sidecar_already_running() {
        return None;
    }

    let mut cmd = if let Some(bin) = locate_bundled_sidecar(app) {
        let mut c = Command::new(bin);
        c.args(["--host", "127.0.0.1", "--port", "8765"]);
        c
    } else {
        // Development fallback: launch local Python FastAPI sidecar
        let mut c = Command::new("python");
        c.args(["-m", "backend_api.server", "--host", "127.0.0.1", "--port", "8765"]);
        if let Some(root) = locate_dev_repo_root() {
            c.current_dir(root);
        }
        c
    };

    cmd.stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());

    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);

    cmd.spawn().ok()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(SidecarGuard(Mutex::new(None)))
        .setup(|app| {
            let child = spawn_sidecar(app);
            if let Some(state) = app.try_state::<SidecarGuard>() {
                if let Ok(mut guard) = state.0.lock() {
                    *guard = child;
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building VisuoPy application");

    app.run(|app_handle, event| {
        if let tauri::RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<SidecarGuard>() {
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        }
    });
}
