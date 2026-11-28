from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
BACKEND_PYTHON = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
LIVE_DB_PATH = BACKEND_DIR / "dropfix.db"


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def snapshot_file_state(path: Path) -> tuple[bool, int | None, str | None]:
    if not path.exists():
        return (False, None, None)
    data = path.read_bytes()
    return (True, len(data), hashlib.sha256(data).hexdigest())


def assert_not_live_db(db_path: Path) -> None:
    if Path(db_path).resolve() == LIVE_DB_PATH.resolve():
        raise RuntimeError(f"Refusing to run E2E against live DB: {LIVE_DB_PATH}")


def kill_process_tree(proc: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            check=False,
        )
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        return
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()


@dataclass
class ServerHandle:
    proc: subprocess.Popen[str]
    url: str
    port: int
    log_path: Path

    def read_log_tail(self, max_chars: int = 4000) -> str:
        if not self.log_path.exists():
            return ""
        text = self.log_path.read_text(encoding="utf-8", errors="replace")
        return text[-max_chars:]

    def stop(self) -> None:
        kill_process_tree(self.proc)
        try:
            self.log_path.unlink(missing_ok=True)
        except OSError:
            pass


def _wait_http_ok(
    handle: ServerHandle,
    check_url: str,
    timeout: float,
    expect_status: int = 200,
) -> None:
    deadline = time.monotonic() + timeout
    last_err: str = ""
    while time.monotonic() < deadline:
        if handle.proc.poll() is not None:
            raise RuntimeError(
                f"Process exited early (code={handle.proc.returncode}) for {check_url}.\n"
                f"Log tail:\n{handle.read_log_tail()}"
            )
        try:
            res = httpx.get(check_url, timeout=1.5)
            if res.status_code == expect_status:
                return
            last_err = f"HTTP {res.status_code}: {res.text[:200]}"
        except httpx.HTTPError as exc:
            last_err = str(exc)
        time.sleep(0.25)

    handle.stop()
    raise RuntimeError(
        f"Timed out waiting for {check_url} after {timeout}s (last={last_err}).\n"
        f"Log tail:\n{handle.read_log_tail()}"
    )


def start_backend(
    db_path: Path,
    demo_mode: bool = True,
    llm_api_key: str = "",
    extra_env: dict[str, str] | None = None,
    cors_origins: str | None = None,
    wait_healthy: bool = True,
    timeout: float = 15.0,
) -> ServerHandle:
    assert_not_live_db(db_path)
    if not BACKEND_PYTHON.exists():
        raise FileNotFoundError(f"Backend Python not found at {BACKEND_PYTHON}")

    port = get_free_port()
    env = os.environ.copy()
    env["DATABASE_PATH"] = str(db_path)
    env["DROPFIX_DB_PATH"] = str(db_path)
    env["DEMO_MODE"] = "true" if demo_mode else "false"
    env["LLM_API_KEY"] = llm_api_key
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if cors_origins is not None:
        env["CORS_ORIGINS"] = cors_origins
    if extra_env:
        env.update(extra_env)

    fd, raw_log = tempfile.mkstemp(prefix="dropfix_be_", suffix=".log")
    os.close(fd)
    log_path = Path(raw_log)
    log_file = log_path.open("w", encoding="utf-8", errors="replace")
    try:
        proc = subprocess.Popen(
            [
                str(BACKEND_PYTHON),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )
    finally:
        log_file.close()

    url = f"http://127.0.0.1:{port}"
    handle = ServerHandle(proc=proc, url=url, port=port, log_path=log_path)
    if wait_healthy:
        _wait_http_ok(handle, f"{url}/health", timeout=timeout)
    return handle


def start_frontend(api_url: str, timeout: float = 25.0) -> ServerHandle:
    fe_port = get_free_port()
    env = os.environ.copy()
    env["VITE_API_URL"] = api_url
    env["BROWSER"] = "none"

    fd, raw_log = tempfile.mkstemp(prefix="dropfix_fe_", suffix=".log")
    os.close(fd)
    log_path = Path(raw_log)
    log_file = log_path.open("w", encoding="utf-8", errors="replace")
    vite_bin = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    cmd = (
        [
            "node",
            str(vite_bin),
            "--host",
            "127.0.0.1",
            "--port",
            str(fe_port),
            "--strictPort",
            "--bypass-lock",
        ]
        if vite_bin.is_file()
        else [
            "cmd",
            "/c",
            "npx",
            "vite",
            "--host",
            "127.0.0.1",
            "--port",
            str(fe_port),
            "--strictPort",
            "--bypass-lock",
        ]
    )

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(FRONTEND_DIR),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )
    finally:
        log_file.close()

    url = f"http://127.0.0.1:{fe_port}"
    handle = ServerHandle(proc=proc, url=url, port=fe_port, log_path=log_path)
    _wait_http_ok(handle, f"{url}/", timeout=timeout)
    return handle


def run_seed(db_path: Path) -> subprocess.CompletedProcess[str]:
    assert_not_live_db(db_path)
    env = os.environ.copy()
    env["DATABASE_PATH"] = str(db_path)
    env["DROPFIX_DB_PATH"] = str(db_path)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [str(BACKEND_PYTHON), "seed.py"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
