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
import shutil
import subprocess
import sys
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
        for exe in candidates:
            if exe and Path(exe).is_file():
                subprocess.Popen([exe, f"--app={url}"])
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
        description="Launch the Visual Stimulus Workbench (desktop, Tauri, web, or API)."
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
