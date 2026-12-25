#!/usr/bin/env python3
"""Cross-platform launcher for Saraswati (Windows, macOS, Linux & Chromebook).

Usage:
  python saraswati.py start [--port 3188] [--open]
  python saraswati.py stop
  python saraswati.py restart [--port 3188]
  python saraswati.py status
  python saraswati.py logs
  python saraswati.py run [--port 3188] [--open]
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PID_FILE = APP_DIR / ".saraswati.pid"
LOG_FILE = APP_DIR / "saraswati.log"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3188


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        res = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return str(pid) in res.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _read_pid() -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except ValueError:
        PID_FILE.unlink(missing_ok=True)
        return None
    if _is_pid_running(pid):
        return pid
    PID_FILE.unlink(missing_ok=True)
    return None


def start_server(host: str, port: int, open_browser: bool) -> int:
    pid = _read_pid()
    if pid:
        print(f"Saraswati is already running (PID {pid}) — http://localhost:{port}")
        if open_browser:
            webbrowser.open(f"http://localhost:{port}")
        return 0

    cmd = [sys.executable, "-m", "uvicorn", "server:app", "--host", host, "--port", str(port)]
    print("Starting Saraswati...")
    log_fh = LOG_FILE.open("a", encoding="utf-8")

    popen_kwargs: dict = {
        "cwd": str(APP_DIR),
        "stdin": subprocess.DEVNULL,
        "stdout": log_fh,
        "stderr": subprocess.STDOUT,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **popen_kwargs)
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    log_fh.close()

    time.sleep(1.2)
    if _is_pid_running(proc.pid):
        url = f"http://localhost:{port}"
        print(f"Saraswati started (PID {proc.pid}).")
        print(f"Open in browser: {url}")
        if open_browser:
            webbrowser.open(url)
        return 0

    PID_FILE.unlink(missing_ok=True)
    print("Failed to start Saraswati. Recent log output:")
    show_logs(25)
    return 1


def stop_server() -> int:
    pid = _read_pid()
    if not pid:
        print("Saraswati is not running.")
        return 0

    print(f"Stopping Saraswati (PID {pid})...")
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        for _ in range(50):
            if not _is_pid_running(pid):
                break
            time.sleep(0.1)
        if _is_pid_running(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass

    PID_FILE.unlink(missing_ok=True)
    print("Saraswati stopped.")
    return 0


def status_server(port: int) -> int:
    pid = _read_pid()
    if pid:
        print(f"Saraswati is running (PID {pid}) — http://localhost:{port}")
        return 0
    print("Saraswati is stopped.")
    return 1


def show_logs(lines: int = 50) -> int:
    if not LOG_FILE.exists():
        print(f"No log file yet at {LOG_FILE}")
        return 0
    content = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in content[-lines:]:
        print(line)
    return 0


def run_foreground(host: str, port: int, open_browser: bool) -> int:
    if open_browser:
        webbrowser.open(f"http://localhost:{port}")
    cmd = [sys.executable, "-m", "uvicorn", "server:app", "--host", host, "--port", str(port)]
    return subprocess.call(cmd, cwd=str(APP_DIR))


def main() -> int:
    parser = argparse.ArgumentParser(description="Saraswati local web book reader")
    parser.add_argument(
        "action",
        nargs="?",
        default="run",
        choices=["start", "stop", "restart", "status", "logs", "run"],
        help="Command to execute (default: run in foreground)",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"Bind host (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Bind port (default: {DEFAULT_PORT})")
    parser.add_argument("--open", action="store_true", help="Open browser automatically")
    args = parser.parse_args()

    if args.action == "start":
        return start_server(args.host, args.port, args.open)
    if args.action == "stop":
        return stop_server()
    if args.action == "restart":
        stop_server()
        return start_server(args.host, args.port, args.open)
    if args.action == "status":
        return status_server(args.port)
    if args.action == "logs":
        return show_logs()
    return run_foreground(args.host, args.port, args.open)


if __name__ == "__main__":
    raise SystemExit(main())
