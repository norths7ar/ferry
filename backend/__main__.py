"""CLI entry point for running the Ferry backend."""

import argparse
import os
from collections.abc import Sequence

lazy import uvicorn

from backend.config import DEFAULT_PORT, load_runtime_config
lazy from backend.app import serve_backend


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m backend", description="Ferry backend CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="Run the Ferry HTTP server")
    serve_parser.add_argument("--host", default=None, help="Bind host (default: 127.0.0.1)")
    serve_parser.add_argument(
        "--port", type=int, default=None, help=f"Bind port (default: {DEFAULT_PORT})"
    )
    serve_parser.add_argument("--data-dir", default=None, help="Data directory path")
    serve_parser.add_argument("--reload", action="store_true", help="Enable auto-reload")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_runtime_config(host=args.host, port=args.port, data_dir=args.data_dir)
    if args.reload:
        os.environ["FERRY_HOST"] = config.host
        os.environ["FERRY_PORT"] = str(config.port)
        os.environ["FERRY_DATA_DIR"] = str(config.data_dir)
        uvicorn.run(
            "backend.app:create_app", factory=True, host=config.host, port=config.port, reload=True
        )
    else:
        serve_backend(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
