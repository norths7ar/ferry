"""Detached startup and identity-checked graceful shutdown."""

import os
import subprocess
import time
import uuid
from contextlib import suppress
from datetime import UTC, datetime

import psutil

from backend.config import PROJECT_ROOT

from .contract import Record, ServiceError
from .runtime import Runtime
from .windows import request_shutdown


class Lifecycle:
    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    def start(self) -> None:
        runtime = self.runtime
        status = runtime.status(locked=True)
        if status.state == "running":
            return
        if status.state != "stopped":
            raise ServiceError(status.detail, status.state)
        if not runtime.python.is_file():
            raise ServiceError("请先在仓库运行 uv sync --frozen。")
        logs = runtime.config.data_dir / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        stdout = logs / f"ferry-{stamp}.stdout.log"
        stderr = logs / f"ferry-{stamp}.stderr.log"
        event = "Local\\ferry-" + uuid.uuid4().hex
        with stdout.open("ab", buffering=0) as out, stderr.open("ab", buffering=0) as err:
            launcher = subprocess.Popen(
                runtime.command(event),
                cwd=PROJECT_ROOT,
                env=os.environ | {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                close_fds=True,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        identity: psutil.Process | None = None
        complete = False
        try:
            identity = psutil.Process(launcher.pid)
            record = Record(
                pid=identity.pid,
                created=identity.create_time(),
                host=runtime.config.host,
                port=runtime.config.port,
                data_dir=str(runtime.config.data_dir),
                root=str(PROJECT_ROOT),
                python=str(runtime.python),
                event=event,
                stdout=str(stdout),
                stderr=str(stderr),
            )
            # Persist before readiness so an interrupted manager leaves an identifiable launch.
            runtime.publish(record)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                if launcher.poll() is not None:
                    raise ServiceError(f"后台进程启动失败；请查看 {stderr}")
                candidates = [identity, *identity.children(recursive=True)]
                listeners = runtime.listeners()
                for candidate in candidates:
                    if candidate.pid not in listeners:
                        continue
                    current = record.model_copy(
                        update={"pid": candidate.pid, "created": candidate.create_time()}
                    )
                    if runtime.owned(current) is not None and runtime.healthy(candidate.pid):
                        runtime.publish(current)
                        complete = True
                        return
                if listeners - {process.pid for process in candidates}:
                    raise ServiceError("启动过程中端口被其他进程占用。", "warning")
                time.sleep(0.2)
            raise ServiceError(f"45 秒内未就绪；请查看 {stderr}")
        finally:
            if not complete:
                # Only this invocation's process objects are terminated; psutil guards PID reuse.
                if identity is not None and identity.is_running():
                    processes = [*identity.children(recursive=True), identity]
                    for process in reversed(processes):
                        with suppress(psutil.NoSuchProcess):
                            process.kill()
                    psutil.wait_procs(processes, timeout=5)
                with suppress(subprocess.TimeoutExpired):
                    launcher.wait(timeout=5)
                runtime.record_path.unlink(missing_ok=True)

    def stop(self) -> None:
        runtime = self.runtime
        record = runtime.read()
        process = runtime.owned(record)
        if process is None or record is None:
            if runtime.listeners():
                raise ServiceError("端口由未验证归属的进程占用，拒绝停止。", "warning")
            runtime.record_path.unlink(missing_ok=True)
            return
        # An interrupted startup may have recorded the venv redirector. Its event still
        # reaches the backend, and waiting for the redirector includes its child's exit.
        try:
            request_shutdown(record.event)
        except OSError:
            raise ServiceError("无法请求优雅关闭；保留运行记录，不强制终止。", "warning") from None
        deadline = time.monotonic() + 30
        while process.is_running() and time.monotonic() < deadline:
            time.sleep(0.1)
        if process.is_running():
            raise ServiceError("30 秒内尚未完成关闭；保留运行记录，不强制终止。", "warning")
        if runtime.listeners():
            raise ServiceError("受管进程已退出，但端口仍有监听进程；保留运行记录。", "warning")
        runtime.record_path.unlink(missing_ok=True)

    def restart(self) -> None:
        self.stop()
        self.start()
