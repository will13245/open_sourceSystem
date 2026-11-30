"""pytest 共享 fixture：真实启动 uvicorn 库存服务，必要时探测 Node-RED。

不依赖 TestClient，全部走真实 HTTP，便于验证并发与重启持久化。
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

NODE_RED_URL = os.getenv("NODE_RED_URL", "http://127.0.0.1:1880")


def make_client(base_url: str, timeout: float = 10.0) -> httpx.Client:
    """测试客户端：忽略系统代理，避免本地回环请求被代理劫持。"""
    return httpx.Client(base_url=base_url, timeout=timeout, trust_env=False)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class ServiceProcess:
    """管理库存服务子进程，支持停止/重启以验证持久化。"""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.port = _free_port()
        self.process: subprocess.Popen | None = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        env = dict(os.environ)
        env["INVENTORY_DB"] = str(self.db_path)
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "service.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--log-level",
                "warning",
            ],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.wait_ready()

    def wait_ready(self, timeout: float = 30.0) -> None:
        deadline = time.time() + timeout
        last_error: Exception | None = None
        while time.time() < deadline:
            try:
                with make_client(self.base_url, 2.0) as client:
                    response = client.get("/health")
                if response.status_code == 200:
                    return
            except Exception as exc:  # noqa: BLE001 - 启动期允许任意异常
                last_error = exc
            time.sleep(0.3)
        raise RuntimeError(f"库存服务未能启动：{last_error}")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None


@pytest.fixture(scope="session")
def service():
    db_file = Path(__file__).resolve().parent / "test-inventory.db"
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_file) + suffix)
        if candidate.exists():
            candidate.unlink()

    os.environ["INVENTORY_DB"] = str(db_file)
    from service.seed import seed

    seed(reset=True)

    process = ServiceProcess(db_file)
    process.start()
    yield process
    process.stop()

    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_file) + suffix)
        if candidate.exists():
            candidate.unlink()


@pytest.fixture()
def api(service) -> httpx.Client:
    with make_client(service.base_url, 10.0) as client:
        yield client


@pytest.fixture(scope="session")
def node_red_up() -> bool:
    try:
        with make_client(NODE_RED_URL, 3.0) as client:
            response = client.get("/api/products")
        return response.status_code == 200 and "items" in response.text
    except Exception:
        return False


def pytest_configure(config):
    config.addinivalue_line("markers", "nodered: 需要 Node-RED 已启动")
