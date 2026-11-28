"""Read-only process ownership and health checks, plus atomic runtime persistence."""

import os
from pathlib import Path

import httpx
import psutil
from pydantic import ValidationError

from backend.config import PROJECT_ROOT, RuntimeConfig

from .contract import Health, Record, ServiceError, Status
from .windows import LockBusy, operation_lock


def same_path(left: str | Path, right: str | Path) -> bool:
    return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(
        str(Path(right).resolve())
    )


class Runtime:
    def __init__(self, config: RuntimeConfig) -> None:
        self.config = config
        self.directory = config.data_dir / "runtime"
        self.record_path = self.directory / "ferry.json"
        self.lock_path = self.directory / "ferry.lock"
        self.python = PROJECT_ROOT / ".venv/Scripts/python.exe"

    @property
    def health_url(self) -> str:
        host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(self.config.host, self.config.host)
        if ":" in host:
            host = f"[{host}]"
        return f"http://{host}:{self.config.port}/health"

    def command(self, event: str) -> list[str]:
        return [
            str(self.python),
            "-m",
            "backend",
            "serve",
            "--host",
            self.config.host,
            "--port",
            str(self.config.port),
            "--data-dir",
            str(self.config.data_dir),
            "--shutdown-event",
            event,
        ]

    def read(self) -> Record | None:
        try:
            return Record.model_validate_json(self.record_path.read_bytes())
        except FileNotFoundError:
            return None
        except ValidationError:
            raise ServiceError("运行记录无效，已保留；请检查 runtime/ferry.json。") from None

    def publish(self, record: Record) -> None:
        pending = self.directory / "ferry.pending.json"
        try:
            with pending.open("w", encoding="utf-8") as stream:
                stream.write(record.model_dump_json())
                stream.flush()
                os.fsync(stream.fileno())
            pending.replace(self.record_path)
        finally:
            pending.unlink(missing_ok=True)

    def owned(self, record: Record | None) -> psutil.Process | None:
        if record is None:
            return None
        if not (
            record.host == self.config.host
            and record.port == self.config.port
            and same_path(record.data_dir, self.config.data_dir)
            and same_path(record.root, PROJECT_ROOT)
            and same_path(record.python, self.python)
        ):
            raise ServiceError(
                "运行记录属于不同启动配置；请使用原 host、port 和 data-dir。", "warning"
            )
        try:
            process = psutil.Process(record.pid)
            if abs(process.create_time() - record.created) > 0.000001:
                raise ServiceError("记录中的 PID 已被其他进程复用，拒绝管理。", "warning")
            command = process.cmdline()
            executables = [self.python]
            for line in (
                (PROJECT_ROOT / ".venv/pyvenv.cfg").read_text(encoding="utf-8").splitlines()
            ):
                key, separator, value = line.partition("=")
                if separator and key.strip() == "home":
                    executables.append(Path(value.strip()) / "python.exe")
            # The Windows venv redirector launches the base interpreter with the same argv.
            if (
                command[1:] != self.command(record.event)[1:]
                or not same_path(process.cwd(), PROJECT_ROOT)
                or not same_path(command[0], self.python)
                or not any(same_path(process.exe(), executable) for executable in executables)
            ):
                raise ServiceError("记录中的进程身份不匹配，拒绝管理。", "warning")
            return process if process.is_running() else None
        except psutil.NoSuchProcess:
            return None

    def listeners(self) -> set[int]:
        result: set[int] = set()
        for connection in psutil.net_connections(kind="tcp"):
            if (
                connection.status == psutil.CONN_LISTEN
                and connection.laddr
                and connection.laddr.port == self.config.port
            ):
                if connection.pid is None:
                    raise ServiceError("无法识别监听进程。")
                result.add(connection.pid)
        return result

    def healthy(self, pid: int) -> bool:
        try:
            with httpx.Client(trust_env=False, timeout=2) as client:
                response = client.get(self.health_url)
            health = Health.model_validate_json(response.content)
            return (
                response.status_code == 200
                and health.ok
                and health.pid == pid
                and health.port == self.config.port
            )
        except httpx.HTTPError, ValueError:
            return False

    def status(self, *, locked: bool = False) -> Status:
        if not locked:
            try:
                with operation_lock(self.lock_path, probe=True):
                    pass
            except FileNotFoundError:
                pass
            except LockBusy:
                return Status("warning", "另一个生命周期操作正在进行。")
        process = self.owned(self.read())
        listeners = self.listeners()
        if process:
            if process.pid in listeners and self.healthy(process.pid):
                return Status("running", "进程身份、监听端口和健康检查正常。", process.pid)
            return Status("warning", "受管进程存在，但监听端口或健康检查未通过。", process.pid)
        if listeners:
            return Status("warning", "端口由未验证归属的进程占用，拒绝管理。")
        return Status("stopped", "服务已停止。")
