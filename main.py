"""Unified launcher for the desktop, Tauri v2, web, and API runtimes.

Usage:
    python main.py                  # Desktop app window (serves built ui/dist, falls back to Vite dev)
    python main.py --dev            # Desktop dev mode (FastAPI + Vite HMR)
    python main.py --mode tauri     # Native Tauri v2 desktop shell
    python main.py --mode web       # Web server mode (FastAPI + built ui/dist SPA)
    python main.py --mode api       # Headless FastAPI backend only
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UI_DIR = ROOT / "ui"
UI_DIST = UI_DIR / "dist"


def _npm_bin() -> str:
    return shutil.which("npm.cmd" if sys.platform == "win32" else "npm") or "npm"


def _wait_for_health(url: str, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.25)
    return False


def _resolve_app_icon_path() -> Path | None:
    for rel in (
        Path("ui/src-tauri/icons/icon.ico"),
        Path("ui/public/favicon.ico"),
        Path("ui/dist/favicon.ico"),
    ):
        cand = ROOT / rel
        if cand.is_file():
            return cand
    return None


def _apply_windows_app_icon_async(ico_path: Path, window_title: str = "VisuoPy") -> None:
    """Apply the VisuoPy .ico to the visible desktop app window titlebar & taskbar."""
    if sys.platform != "win32" or not ico_path.is_file():
        return

    def _worker() -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x0010
            WM_SETICON = 0x0080
            ICON_SMALL = 0
            ICON_BIG = 1
            SM_CXSMICON = 49
            SM_CYSMICON = 50
            SM_CXICON = 11
            SM_CYICON = 12

            cx_sm = int(user32.GetSystemMetrics(SM_CXSMICON) or 16)
            cy_sm = int(user32.GetSystemMetrics(SM_CYSMICON) or 16)
            cx_big = int(user32.GetSystemMetrics(SM_CXICON) or 32)
            cy_big = int(user32.GetSystemMetrics(SM_CYICON) or 32)

            h_small = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, cx_sm, cy_sm, LR_LOADFROMFILE)
            h_big = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, cx_big, cy_big, LR_LOADFROMFILE)
            if not h_small and not h_big:
                return

            enum_proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            target_prefix = window_title.lower()
            applied_any = False

            for _ in range(24):
                found_hwnds: list[int] = []

                def _enum_cb(hwnd: int, _lparam: int) -> bool:
                    if not user32.IsWindowVisible(hwnd):
                        return True
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length <= 0:
                        return True
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value.strip().lower()
                    if title == target_prefix or title.startswith(target_prefix):
                        found_hwnds.append(hwnd)
                    return True

                user32.EnumWindows(enum_proc_t(_enum_cb), 0)
                for hwnd in found_hwnds:
                    if h_small:
                        user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
                    if h_big:
                        user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
                    applied_any = True
                if applied_any:
                    # Re-apply once more briefly in case Chromium resets the icon after load.
                    time.sleep(1.2)
                    for hwnd in found_hwnds:
                        if h_small:
                            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
                        if h_big:
                            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
                    return
                time.sleep(0.3)
        except Exception:
            pass

    threading.Thread(target=_worker, name="visuopy-win-icon", daemon=True).start()


def _open_app_window(url: str) -> None:
    """Open a clean chromeless desktop app window when Edge/Chrome is available."""
    if sys.platform == "win32":
        candidates = [
            shutil.which("msedge"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            shutil.which("chrome"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ]
        local_app_data = os.environ.get("LOCALAPPDATA")
        shell_profile = (
            Path(local_app_data) / "VisuoPy" / "app_shell_profile"
            if local_app_data
            else None
        )
        for exe in candidates:
            if exe and Path(exe).is_file():
                cmd = [exe, f"--app={url}"]
                if shell_profile is not None:
                    shell_profile.mkdir(parents=True, exist_ok=True)
                    cmd.append(f"--user-data-dir={shell_profile}")
                subprocess.Popen(cmd)
                ico_path = _resolve_app_icon_path()
                if ico_path is not None:
                    _apply_windows_app_icon_async(ico_path, "VisuoPy")
                return
    webbrowser.open(url)


def _terminate_procs(procs: list[subprocess.Popen[bytes]]) -> None:
    for proc in procs:
        if proc.poll() is None:
            proc.terminate()
    for proc in procs:
        if proc.poll() is None:
            try:
                proc.wait(timeout=4.0)
            except subprocess.TimeoutExpired:
                proc.kill()


def _run_server(host: str, port: int, *, serve_ui: bool, allow_python_lab: bool = False) -> None:
    import os
    import uvicorn

    from backend_api.server import _is_loopback_host, create_app

    static_dir = UI_DIST if (serve_ui and (UI_DIST / "index.html").is_file()) else None
    py_lab_enabled = (
        _is_loopback_host(host)
        or allow_python_lab
        or os.environ.get("ALLOW_PYTHON_LAB", "").strip() == "1"
    )
    uvicorn.run(
        create_app(static_ui_dir=static_dir, allow_python_lab=py_lab_enabled),
        host=host,
        port=port,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch VisuoPy (desktop, Tauri, web, or API)."
    )
    parser.add_argument(
        "--mode",
        choices=("desktop", "tauri", "web", "api"),
        default="desktop",
        help="Runtime mode (default: desktop)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for backend server (default: 127.0.0.1; use 0.0.0.0 for web hosting)",
    )
    parser.add_argument("--port", type=int, default=8765, help="Backend port (default: 8765)")
    parser.add_argument("--ui-port", type=int, default=1420, help="Vite dev port (default: 1420)")
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Use Vite dev server with HMR instead of prebuilt ui/dist",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open a window or browser tab",
    )
    args = parser.parse_args()

    if args.mode == "api":
        _run_server(args.host, args.port, serve_ui=False)
        return 0

    if args.mode == "web":
        if not (UI_DIST / "index.html").is_file():
            print(
                "Error: ui/dist/index.html not found. Build the frontend first:\n"
                "  npm --prefix ui install && npm --prefix ui run build",
                file=sys.stderr,
            )
            return 1
        _run_server(args.host, args.port, serve_ui=True)
        return 0

    if args.mode == "tauri":
        npm = _npm_bin()
        cmd = [npm, "--prefix", str(UI_DIR), "run", "tauri", "dev"]
        return subprocess.call(cmd)

    # Default: --mode desktop
    procs: list[subprocess.Popen[bytes]] = []
    has_dist = (UI_DIST / "index.html").is_file()
    use_dev = args.dev or not has_dist
    api_url = f"http://127.0.0.1:{args.port}"

    try:
        api_cmd = [
            sys.executable,
            "-m",
            "backend_api.server",
            "--host",
            args.host,
            "--port",
            str(args.port),
        ]
        if not use_dev:
            api_cmd.append("--serve-ui")
        procs.append(subprocess.Popen(api_cmd, cwd=str(ROOT)))

        if use_dev:
            npm = _npm_bin()
            vite_cmd = [
                npm,
                "--prefix",
                str(UI_DIR),
                "run",
                "dev",
                "--",
                "--host",
                "127.0.0.1",
                "--port",
                str(args.ui_port),
            ]
            procs.append(subprocess.Popen(vite_cmd, cwd=str(ROOT)))
            target_url = f"http://127.0.0.1:{args.ui_port}"
        else:
            target_url = api_url

        if _wait_for_health(f"{api_url}/api/health", timeout=20.0):
            if not args.no_browser:
                _open_app_window(target_url)
        else:
            print(f"Warning: backend health check timed out at {api_url}/api/health", file=sys.stderr)

        print(f"Running at {target_url}  (Press Ctrl+C to stop)")
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        _terminate_procs(procs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
