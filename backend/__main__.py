"""CLI entry point for running the Ferry backend."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence

import uvicorn

from backend.app import create_app
from backend.config import load_runtime_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m backend", description="Ferry backend CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="Run the Ferry HTTP server")
    serve_parser.add_argument("--host", default=None, help="Bind host (default: 127.0.0.1)")
    serve_parser.add_argument("--port", type=int, default=None, help="Bind port (default: 18083)")
    serve_parser.add_argument("--data-dir", default=None, help="Data directory path")
    serve_parser.add_argument("--reload", action="store_true", help="Enable auto-reload")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "serve":
        return 1

    config = load_runtime_config(host=args.host, port=args.port, data_dir=args.data_dir)
    if args.reload:
        os.environ["FERRY_HOST"] = config.host
        os.environ["FERRY_PORT"] = str(config.port)
        os.environ["FERRY_DATA_DIR"] = str(config.data_dir)
        uvicorn.run("backend.app:app", host=config.host, port=config.port, reload=True)
    else:
        uvicorn.run(create_app(config), host=config.host, port=config.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
