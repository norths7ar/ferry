"""Runtime configuration for Ferry."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SERVICE_ID = "ferry"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 18081
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    data_dir: Path = DEFAULT_DATA_DIR


def load_runtime_config(
    *,
    host: str | None = None,
    port: int | None = None,
    data_dir: Path | str | None = None,
) -> RuntimeConfig:
    resolved_host = host or os.environ.get("FERRY_HOST", "").strip() or DEFAULT_HOST
    if port is not None:
        resolved_port = port
    else:
        raw_port = os.environ.get("FERRY_PORT", "").strip()
        resolved_port = int(raw_port) if raw_port else DEFAULT_PORT

    if data_dir is not None:
        resolved_data_dir = Path(data_dir).expanduser().resolve()
    else:
        raw_data_dir = os.environ.get("FERRY_DATA_DIR", "").strip()
        resolved_data_dir = (
            Path(raw_data_dir).expanduser().resolve() if raw_data_dir else DEFAULT_DATA_DIR
        )

    return RuntimeConfig(
        host=resolved_host,
        port=resolved_port,
        data_dir=resolved_data_dir,
    )
