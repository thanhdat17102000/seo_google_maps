"""Launch real Chrome with remote debugging and proxy."""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from app.config import settings
from app.services.screen_metrics import outer_window_size, pick_viewport_size

log = logging.getLogger(__name__)


def find_chrome_executable() -> str:
    if settings.chrome.executable_path and Path(settings.chrome.executable_path).exists():
        return settings.chrome.executable_path
    candidates = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
        / "Google"
        / "Chrome"
        / "Application"
        / "chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    raise FileNotFoundError("Google Chrome not found. Set chrome.executable_path in config.yaml")


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@dataclass
class ChromeInstance:
    process: subprocess.Popen[Any]
    debug_port: int
    user_data_dir: Path
    window_width: int
    window_height: int

    def get_ws_url(self, timeout: float = 30.0) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                resp = requests.get(f"http://127.0.0.1:{self.debug_port}/json/version", timeout=2)
                if resp.status_code == 200:
                    ws = resp.json().get("webSocketDebuggerUrl")
                    if ws:
                        return ws
            except Exception:
                pass
            if self.process.poll() is not None:
                raise RuntimeError("Chrome exited before CDP was ready")
            time.sleep(0.3)
        raise TimeoutError("Chrome CDP not ready in time")

    def close(self) -> None:
        if self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.user_data_dir.exists():
            shutil.rmtree(self.user_data_dir, ignore_errors=True)


class ChromeLauncher:
    def __init__(self) -> None:
        self.executable = find_chrome_executable()

    def launch(self, proxy_host: str | None = None, proxy_port: int | None = None) -> ChromeInstance:
        debug_port = _pick_free_port()
        profile_id = uuid.uuid4().hex[:12]
        user_data_dir = settings.chrome_profiles_path / profile_id
        user_data_dir.mkdir(parents=True, exist_ok=True)

        viewport = pick_viewport_size(
            preferred_widths=[settings.chrome.window_width_min, settings.chrome.window_width_max],
            preferred_heights=[settings.chrome.window_height_min, settings.chrome.window_height_max],
        )
        width, height = outer_window_size(viewport)

        args = [
            self.executable,
            f"--remote-debugging-port={debug_port}",
            f"--user-data-dir={user_data_dir}",
            f"--lang={settings.chrome.lang}",
            f"--window-size={width},{height}",
            "--window-position=8,8",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-sync",
            "--disable-features=TranslateUI",
            "about:blank",
        ]
        if proxy_host and proxy_port:
            args.insert(-1, f"--proxy-server=http://{proxy_host}:{proxy_port}")

        log.info("Launching Chrome port=%s proxy=%s:%s", debug_port, proxy_host, proxy_port)
        process = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        return ChromeInstance(
            process=process,
            debug_port=debug_port,
            user_data_dir=user_data_dir,
            window_width=width,
            window_height=height,
        )
