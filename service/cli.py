"""Public Service Desk v1 CLI; diagnostics never contaminate JSON stdout."""

import argparse
import json
import sys
from collections.abc import Sequence

import psutil

from backend.config import load_runtime_config

from .contract import ServiceError, Status
from .lifecycle import Lifecycle
from .runtime import Runtime
from .windows import LockBusy, operation_lock


class Options(argparse.Namespace):
    action: str
    host: str | None
    port: int | None
    data_dir: str | None
    json: bool


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m service", description="Manage Ferry locally.")
    parser.add_argument("action", choices=("start", "stop", "restart", "status"))
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--data-dir")
    parser.add_argument(
        "--json", action="store_true", help="Emit lifecycle JSON; status always emits JSON."
    )
    options = parser.parse_args(argv, namespace=Options())
    runtime: Runtime | None = None
    success = False
    try:
        config = load_runtime_config(
            host=options.host, port=options.port, data_dir=options.data_dir
        )
        if not 1 <= config.port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
        runtime = Runtime(config)
        if options.action == "status":
            status = runtime.status()
        else:
            runtime.directory.mkdir(parents=True, exist_ok=True)
            with operation_lock(runtime.lock_path):
                lifecycle = Lifecycle(runtime)
                if options.action == "start":
                    lifecycle.start()
                elif options.action == "stop":
                    lifecycle.stop()
                else:
                    lifecycle.restart()
                status = runtime.status(locked=True)
                expected = "stopped" if options.action == "stop" else "running"
                if status.state != expected:
                    raise ServiceError(status.detail, status.state)
        success = True
    except LockBusy:
        status = Status("warning", "另一个生命周期操作正在进行。")
    except ServiceError as exc:
        status = Status(exc.state, str(exc))
        success = options.action == "status" and exc.state != "unknown"
    except (OSError, ValueError, RuntimeError, psutil.Error) as exc:
        status = Status("unknown", f"操作失败（{type(exc).__name__}）；请检查配置、权限及日志。")
    if not success:
        print(status.detail, file=sys.stderr)
    payload: dict[str, str | int | bool | None] = {
        "schema_version": 1,
        "service": "ferry",
        "state": status.state,
        "detail": status.detail,
        "pid": status.pid,
        "port": runtime.config.port if runtime else options.port,
    }
    if options.action != "status":
        payload.update(action=options.action, ok=success)
    if options.json or options.action == "status":
        print(json.dumps(payload, ensure_ascii=True))
    elif success:
        print(status.detail)
    return 0 if success else 1
